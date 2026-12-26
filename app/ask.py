"""Turn a plain-English question into a query on the shared metric layer.

Fine-tuned phrase classification feeds a typed, deterministic query executor.
Every word must be used, or be on a short list of words that cannot change the answer. Words that do change it
(percent, total, average, per, how many) pick a different calculation or cause a refusal. They are never skipped.
"""
from copy import copy
import json
import re
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd

import metrics as m
import interpret as ip
import language
import conditions
import shared_query

TABLES = Path(__file__).resolve().parents[1] / "report" / "tables"
EXAMPLES = ("What share of all night orders that missed their promised time came from Mumbai?", "What was the mean basket amount for day orders in Mumbai?", "What share of all night orders were refunded in Mumbai?", "What share of night orders in Mumbai were refunded?",
            "How many users were in the control group?", "What is the AOV for night buyers?",
            "Which city had the lowest share of orders at night?", "What share of orders since launch were placed at night in week 16?",
            "What percent of orders are at night?", "What share of refunded orders were at night?", "How many day orders did night buyers place?", "Which city has the worst night margin per order?", "Compare AOV for night and day",
            "Night orders by week in Mumbai", "Did free delivery work?", "How many night stores should we run?",
            "Forecast night orders for the next 4 weeks", "How many duplicate rows were removed?")

# Rewrites run first, so one meaning has one wording below.
REWRITES = [
    (r"\b(?:got|had|received) no (?:money back|refunds?)\b","were unrefunded"),
    (r"\b(?:(?:had|got|received) no (?:discounts?|markdowns?)|never had a (?:discount|markdown))\b","were undiscounted"),
    (r"\barrived (late|on[- ]time)\b",r"delivered \1"),
    (r"\b(?:(?:came|arrived|delivered) )?exactly (?:at|on) (?:their |the )?(?:deadline|promised (?:minute|time)|eta)\b","promise equality"),
    (r"\b(?:arrived |delivered )?(?:early|earlier than promised|before (?:their |the )?(?:promised time|deadline|eta))\b|\bbeat (?:the |their )?(?:promised time|deadline|eta)\b","ahead of promise"),
    (r"\b(?:partially refunded|refunded in part|(?:received |got |had |with )?(?:a )?partial refunds?)\b","partial reimbursement"),
    (r"\b(?:fully refunded|refunded in full|(?:received |got |had |with )?(?:a )?full refunds?)\b","complete reimbursement"),
    (r"\b(?:average |mean )?(?:gross spend|spend|gmv) per (?:active buyer|active customer|buyer)\b","buyerbasket"),
    (r"\b(?:profit|contribution|margin) per (?:purchase|delivery|transaction)\b","margin per order"),
    (r"\b(?:mean|average) (?:basket|ticket|transaction) (?:amount|value)\b","aov"),
    (r"\b(?:how many|number of) ((?:(?:night|day) )?orders) (?:were )?(?:not in|not from)\b",r"how many \1 outside"),
    (r"\b(?:not discounted|without (?:any |a )?discounts?|with no discounts?)\b","undiscounted"),
    (r"\b(?:not refunded|without (?:any |a )?refunds?|with no refunds?)\b","unrefunded"),
    (r"\bnot late\b","on-time"),
    (r"\bnot (?:delivered )?on[- ]time\b","late"),
    (r"\b(?:both )?(?:refunded and discounted|discounted and refunded)\b","double adjustment"),
    (r"\bfirst ordered (?:at|during) (?:the )?(night|day)\b",r"made their first \1 order"),
    (r"\b(?:between|from) midnight (?:and|to) (?:4|four) am\b","at night"),
    (r"\bmidnight (?=and|to)","12 am "),
    (r"\b(?:over|during|in|for) (?:the )?first ([1-8]) weeks (?:since|after|of|following) (?:the )?launch\b",
     lambda match: f"during weeks 9 to {8+int(match[1])}"),
    (r"\b(?:first|initial) ([1-8]) (?:launch|post-launch) weeks\b", lambda match:f"weeks 9 to {8+int(match[1])}"),
    (r"\b(?:only ever|ever only) ordered\b","ordered only"),
    (r"\b(?:orders|deliveries) which\b","orders that"),
    (r"\b(?:after|in more than|taking more than) (?:fifteen|15) minutes\b","over fifteen"),
    (r"\b(?:after|in more than|taking more than) (?:ten|10) minutes\b","over ten"),
    (r"(?<!net )\b(gmv) (?:from|of) (all )?(day|night) orders(?= (?:was|is) refunded\b)",r"\2\3 \1"),
    (r"\ball all\b","all"),
    (r"\b(?:generate|generated) (?=at night|between|from )",""),
    (r"\bon[- ]time (?:percentage|rate) (?:of|among|for) refunded\b","punctual refunded"),
    (r"\b(?:all )?(?:assigned )?(?:customers|buyers|users) who ordered (?:at|during) (?:the )?(night|day)(?=,? (?:what|were|came|are))", r"\1 purchasers"),
    (r"\borders (?:that were |which were )?delivered (late|on[- ]time)(?: (?:at|during) (?:the )?(night|day))?(?=,| (?:were|are|came|come|was|did))",r"\1 \2 orders"),
    (r"\b(?:never ordered|did not order)(?= (?:since launch|in week|during week)|[?.]?$)","never placed any orders"),
    (r"^\s*(?:out of|of|among)\s+(.+?)[, ]+\s*what (percentage|share|proportion|fraction|percent)\b",r"what \2 of \1"),
    (r"^\s*(?:out of|of|among)\s+(?:the )?(.+?)[, ]+\s*how many\b",r"how many \1"),
    (r"\bacross (?=weeks? \d)", "during "),
    (r"\b(?:the )?first week (?:of (?:night (?:delivery|service)|launch)|since launch)\b","week 9"),
    (r"\bdid we deliver\b","were delivered"),
    (r"\bbefore (\d+) (am|pm)\b",r"from 12 am to \1 \2"),
    (r"\b(?:in )?(?:at most|no more than) (?=(?:10|ten|15|fifteen) min)", "within "),
    (r"\b(?:in )?(?:under|less than|fewer than) (?:15|fifteen) min(?:ute)?s?\b","under 15 minutes"),
    (r"(?<=from )(?:buyers|users|customers) assigned to (?:the )?(control|treatment|free delivery)\b",r"\1 group"),
    (r"\b(?:accounted|accounts) for the (?=(?:largest|highest|lowest|smallest) )","had the "),
    (r"\b(?:generate|generated) (?=from )", ""),
    (r"\bboth periods\b","both night and day"),
    (r"\b(ordered|placed|made) (?:at least (?:one|1)|a) (night|day) order\b",r"\1 a \2 order"),
    (r"\b(?:in|across) all (?:four |4 )?cities\b", "networkwide"),
    (r"\b(?:got|get|became) (?=refunded|discounted|delivered|late)\b","were "),
    (r"\b(?:got|received|had) (?:a )?discount\b","were discounted"),
    (r"\bgot (?:a )?refund\b","were refunded"),
    (r"\b(?:portion|rate) of (?=(?:late|on[- ]time|refunded|discounted) )", "percent of "),
    (r"\bportion of\b", "percent of"),
    (r"\brefund rate (?:by|based on|as a percent of) gmv\b", "refund rate"),
    (r"\b(?:unique|distinct) (?=(?:night |day )?(?:users|buyers|customers))", "active "),
    (r"\b(?:placed|made|had) (?:an? )?order (?:at|during) (?:the )?(night|day)\b",r"placed a \1 order"),
    (r"\b(?:but|and) (?:never|did not) order(?:ed)? (?:at|during) (?:the )?(night|day)\b",r"but no \1 orders"),
    (r"\b(?:placed|made|had) no (night|day) (?:orders?|purchases?)\b",r"never placed a \1 order"),
    (r"\b(customers|buyers|users) who ordered (?:at|during) (?:the )?(night|day) also\b",r"\2 \1 also"),
    (r"\b(?:recorded|registered|saw|reported|experienced)\b", "had"),
    (r"\bover (?=(?:the )?(?:last|past|latest|weeks?)\b)", "during "),
    (r"\b(?:placed|made) orders? only (?:at|during) (?:the )?(night|day)\b",r"ordered only at \1"),
    (r"\b(?:ordered|shopped) (?:at|during) (?:the )?(night|day) (?:more than once|at least (?:two|2) times|twice or more)\b",r"made at least two \1 orders"),
    (r"\b(?:did we )?(?:collect|receive|earn) (?:in |from )?(?=delivery fees?\b)", ""),
    (r"\b(?:at least two|at least 2|two or more|2 or more) (night|day) purchases\b",r"at least two \1 orders"),
    (r"\b(?:in|during) the (night|day)\b",r"at \1"),
    (r"\b(night|day) purchases?\b",r"\1 order"),
    (r"\b(?:at least one|at least 1) order (?:at|during) (?:the )?(night|day)\b", r"a \1 order"),
    (r"\borders per active (?:user|customer|buyer)\b", "orders per buyer"),
    (r"\bnet (gmv|sales)(.*?) (?:after|minus|net of) refunds\b", r"net \1\2"),
    (r"\b((?:contribution )?margin) (?:did|do) (?:we|zippto) (?:make|earn) per order\b",r"\1 per order"),
    (r"\b(?:both )?(?:late and refunded|refunded and late)\b","joint outcome"),
    (r"\b(?:in )?exactly (?:10|ten) (?:min(?:ute)?s?)\b","exact ten"),
    (r"\b(?:from|by) (bengaluru|bangalore|mumbai|gurgaon|gurugram|hyderabad) (?:customers|users|buyers)\b",r"from \1"),
    (r"\b(?:total )?delivery fees?(?: (?:collected|paid|earned))?\b", "delivery charges"),
    (r"\b(?:per cent|percentage|proportion|fraction|share) of ((?:all |total )?(?:(?:night|day) )?gmv(?: since launch)?) (?:was|is) refunded\b",r"percent of \1 was refunded"),
    (r"\bacross all (?:four |4 )?cities\b", ""),
    (r"\ballocated\b","assigned"),
    (r"\b(?:under|less than|fewer than) (?:ten|10) (?:minutes?|mins?)\b","under 10 minutes"),
    (r"\borders (?:with|(?:that|which) (?:had|have|received)) (?:a )?refund\b","refunded orders"),
    (r"\borders with (?:a )?discount\b","discounted orders"),
    (r"\b(?:customers|users|buyers) with a (night|day) order (?:placed|made) another \1 order\b", r"\1 repeat customers"),
    (r"\b(night|day) orders did (?:buyers|users|customers) with at least (?:2|two) \1 orders place\b",r"\1 orders from repeat buyers"),
    (r"\bexcluding (?:the )?control(?: group)?\b","free delivery group"),
    (r"\bexcluding (?:the )?(?:treatment|free delivery)(?: group)?\b","control group"),
    (r"\bhow many orders did (?:customers|users|buyers) place on average\b", "orders per customer"),
    (r"\b(?:at least one|at least 1) (night|day) order\b", r"a \1 order"),
    (r"\b(?:shoppers|individuals)\b", "customers"),
    (r"\b(?:treatment|waiver|free shipping)\b", "free delivery"),
    (r"\b(?:experiment arm|arm)\b", "group"),
    (r"\b(?:in|within) (?:fifteen|15) (?:mins?|minutes?)\b", "within 15 minutes"),
    (r"\b(?:in|within) (10|15) minutes or less\b", r"within \1 minutes"),
    (r"\brepeat purchases\b", "repeat orders"),
    (r"\b(?:from|by) (?:customers|buyers|users) in (?:the )?(free delivery|control) group\b", r"from \1 group"),
    (r"\b(?:how much (?:did|do) we (?:lose|make|earn)|loss|profit) per order\b", "margin per order"),
    (r"\b(?:how much )?discount (?:was |is )?(?:given |applied )?per order\b", "discount per order"),
    (r"\b(?:contribution )?margin per order before refunds\b", "margin per order"),
    (r"\bpeople\b", "customers"), (r"\bdaytime\b", "day"),
    (r"\b(?:in|within) (?:ten|10) (?:mins?|minutes?)\b", "within 10 minutes"),

    (r"\b(?:returning|repeat(?:ing)?) (night|day) (customers?|buyers?|users?)\b", r"\1 repeat \2"),
    (r"\b(customers|buyers|users) who (?:repeat(?:ed)?|ordered more than once)\b", r"repeat \1"),
    (r"\b(customers|buyers|users) (?:placed|made|had) (?:at least (?:two|2)|(?:two|2) or more) ((?:night |day )?)orders\b", r"\2repeat \1"),
    (r"\breturning (buyers?|customers?|users?)\b", r"repeat \1"),
    (r"\b(repeat|subsequent) (night|day) orders\b", r"\2 \1 orders"),
    (r"\b(?:value of refunds|refund value|amount refunded|refunded gmv)\b", "refund amount"),
    (r"\bfree-delivery\b", "free delivery"),
    (r"\btotal (night|day) (?:contribution )?margin\b", r"total margin at \1"),
    (r"\b(?:last|past|latest) 16 weeks\b", "all 16 weeks"),
    (r"\borders at (night|day) (?=(?:are|were|came|come|is|was) )", r"\1 orders "),
    (r"\b(?:had|have|with|received) (?:a )?refund\b", "were refunded"),
    # Only rewrite the restrictive clause after fronted bases, amounts and
    # speed thresholds have been normalized. Preserve the following predicate.
    (r"\borders (?:that|which) (?:(?:were|are|got) )?(?:delivered )?"
     r"(complete reimbursement|partial reimbursement|ahead of promise|promise equality|late|discounted|refunded|on[- ]time|unrefunded|undiscounted|(?:under|within) (?:10|15) minutes)"
     r"(?= (?:were|are|came|come|occurred|happened|by|at|in|from))", r"\1 orders"),
    (r"\borders (?:that|which) (?:were|are) ", "orders were "),
    (r"%", " percent "), (r"\bper cent\b|\bpercentage\b|\bproportion\b|\bfraction\b|\bshare\b", "percent"),
    (r"\bpercent of (night|day) gmv (?:was|is) refunded\b", r"refund rate at \1"),
    (r"\bpercent of orders in (?:the )?(control|free delivery) group", r"percent of \1 orders"),
    (r"\bbusiest hours?(?: bands?)?\b|\bpeak hours?\b", "which hour band highest orders"),
    (r"\b(which|what) hours?(?: bands?)? (is|are) (?:the )?busiest\b", "which hour band highest orders"),
    (r"\bbusiest (city|store|week)\b", r"which \1 highest orders"), (r"\b(which|what) (city|store|week) is (?:the )?busiest\b", r"which \2 highest orders"),
    (r"\bhow (?:did|do|does|have|has) (.+?) (?:changed?|trend|evolved?|moved?)(?: over time| by week| each week)?\b", r"\1 by week"),
    (r"\bat midnight\b|\bovernight\b", "at night"), (r"\bdeliver(?:y|ies) (?:orders)\b", "orders"),
    (r"\b(top|bottom) \d+ (stores|cities|weeks)\b", r"\1 \2"), (r"\b(?:come|comes|came|coming) back\b", "repeat"),
    (r"\bon[- ]time performance\b", "on-time"), (r"\bthe 4 cities\b|\bfour cities\b|\ball cities\b", "by city"),
]
METRIC_WORDS = [
    ("promise_rate","promise equality"),
    ("early_rate", "ahead of promise"),
    ("partial_rate", "partial reimbursement"),
    ("full_rate", "complete reimbursement"),
    ("gmv_per_buyer", "buyerbasket"),
    ("fee_total", r"delivery charges"),
    ("joint_rate", r"joint outcome"),
    ("exact_rate", r"exact ten"),
    ("full_price_rate",r"undiscounted"),
    ("no_refund_rate",r"unrefunded"),
    ("refund_discount_rate",r"double adjustment"),
    ("over15_rate",r"over fifteen"),
    ("over10_rate",r"over ten"),
    ("under_rate", r"under 10 minutes"),
    ("late_rate", r"late(?! evenings?)(?: delivery)?(?: rate)?"),
    ("discounted_rate", r"discounted"),
    ("strict15_rate", r"under 15 minutes"),
    ("fifteen_rate", r"within 15 minutes"),
    ("discount_per_order", r"(?:average )?discount per order"),
    ("ten_rate", r"within 10 (?:min|minutes)"),
    ("orders_per_customer", r"(?:average )?orders per (?:customer|user|buyer)|order frequency"),
    ("delivery_minutes", r"(?:average )?delivery (?:time|minutes|speed)|how long (?:does|do|did) (?:delivery|deliveries|orders?) take"),
    ("discount_total", r"total discounts?|discount amount"),
    ("discount_rate", r"discount (?:rate|percent)|percent (?:of )?discount(?:ed)?|discounts?"),
    ("net_gmv", r"(?:total )?(?:net gmv|net sales|gmv (?:after|minus|net of) refunds)"),
    ("refund_amount", r"refund amount"),
    ("refund_rate", r"refund(?:ed)? (?:rate|percent)|percent (?:of )?(?:gmv )?(?:is |was |were )?refund(?:ed|s)?"),
    ("refund_amount", r"(?:total |value of |amount of )?(?:refund amount|refunded gmv|refunds?|refunded)"),
    ("repeat_customers", r"(?:how many|number of) (?:repeat (?:customers?|users?|buyers?)|(?:customers?|users?|buyers?) (?:repeat(?:ed)?|came back|reorder(?:ed)?))|repeat (?:customers?|users?|buyers?)"),
    ("repeat_rate", r"(?:percent of )?(?:customers?|users?|buyers?) (?:who |that )?repeat(?:ed)?|repeat(?: purchase)?(?: rate| percent)?"),
    ("margin_total", r"total (?:contribution )?(?:margin|profit|loss)|money|cash|(?:lose|loses|losing|lost)|burn(?:s|ing)?"),
    ("margin_per_order", r"(?:average )?(?:contribution )?(?:margin|profitability|profitable|profit)(?: per (?:night |day )?order)?|unit economics"),
    ("aov", r"aov|average order values?|average gmv per order|gmv per order|average basket(?: size)?|basket size|order value"),
    ("net_revenue", r"(?:total )?(?:net )?revenue"),
    ("gmv", r"(?:total )?(?:gmv|sales)"),
    ("on_time", r"on[- ]time(?: rate| delivery| deliveries| percent)?|punctual(?:ity)?"),
    ("customers", r"(?:total )?(?:customers?|users?|buyers?)"),
    ("orders", r"(?:total )?(?:orders?|deliveries|demand|volume)"),
]
CITY_WORDS = {"Bengaluru": r"bengaluru|bangalore|blr", "Mumbai": r"mumbai|bombay",
              "Gurugram": r"gurugram|gurgaon", "Hyderabad": r"hyderabad|hyd"}
BAND_WORDS = {"22-24 Late evening": r"late evenings?", "06-11 Morning": r"mornings?", "11-16 Afternoon": r"afternoons?", "16-22 Evening": r"evenings?"}
SPLIT = r"(?:by|per|each|every|which|what|across|best|worst|top|bottom|highest|lowest|biggest|largest|smallest)"
DIMENSION_WORDS = [
    ("hour_band", rf"{SPLIT} (?:hour bands?|hours?|time of day|time bands?)|hour bands?"),
    ("week", rf"{SPLIT} weeks?|weekly|over time|trend"),
    ("store", rf"{SPLIT} stores?"),
    ("city", rf"{SPLIT} (?:city|cities)|(?:rank|ranked) (?:the )?cities|cities"),
    ("group", r"(?:by|per|each|which|across) (?:experiment )?groups?|(?:free(?: delivery)?|control) (?:vs|versus|and|or|against) (?:free(?: delivery)?|control)"),
    ("period", r"(?:night|day)(?:time)?s? (?:orders? )?(?:vs|versus|and|or|with|to|against|than) (?:the |at |of |for |during )*(?:night|day)(?:time)?s?"),
]
# Words that cannot change which number is being asked for.
FILLER = set("""a an the is are was were be been do does did of for in at on to from and with during me us we our i it its this that
show give tell what whats which who how much many please have has had there since launch all any overall placed ordered place delivered made make
get receive compare comparison versus vs between each you can find list zippto rank ranked by data performance company business
come comes came coming""".split())
RANK_WORDS = {"high": r"highest|most|top|biggest|largest", "low": r"lowest|least|bottom|smallest|fewest", "best": r"best", "worst": r"worst|negative"}
COMPARE_WORDS = r"higher|lower|better|worse|more|less|bigger|smaller|faster|slower"
LOW_IS_GOOD = {"partial_rate","full_rate","partial_refunds","full_refunds","over15_rate","over10_rate","joint_rate", "refunded_orders", "late_rate", "late_count", "refund_incidence", "refund_rate", "refund_amount", "delivery_minutes", "discount_rate"}
CAN_BE_SHARED = {"partial_refunds","full_refunds","early_count","exact_promise","full_price","no_refund","refund_discount","fee_total","over15","over10","late_refunded","exact_ten","under_ten","late_count","discounted_count","strict15_count","fifteen_count","refunded_orders","on_time_count","within_ten","discount_total","orders", "gmv", "net_revenue", "net_gmv", "refund_amount"}  # parts of these add up to the whole
RATES = {"promise_rate","full_mix","partial_mix","early_rate","partial_rate","full_rate","gmv_per_buyer","no_refund_rate","full_price_rate","refund_discount_rate","over15_rate","over10_rate","joint_rate","exact_rate","under_rate", "late_rate", "discounted_rate", "strict15_rate", "fifteen_rate", "discount_per_order", "repeat_share", "subsequent_share", "refund_incidence", "ten_rate", "margin_pct", "aov", "margin_per_order", "on_time", "refund_rate", "repeat_rate", "orders_per_customer", "delivery_minutes", "discount_rate"}


@dataclass
class Answer:
    text: str
    table: pd.DataFrame | None = None
    metric: str | None = None
    by: str | None = None
    sql: str | None = None
    understood: bool = True
    interpretations: tuple = ()
    plan: ip.Plan | None = None


def _refuse(reason: str) -> Answer:
    return Answer(f"{reason}\n\nI can answer questions about orders, GMV, AOV, margin, repeat rate, on-time, delivery time, discounts and refunds, "
                  "by city, store, week, hour band or experiment group. I can also explain the experiment, forecast, night stores and recommendation.",
                  understood=False)


class _Reader:
    """Removes each phrase it recognises, so whatever is left was not understood."""
    def __init__(self, question: str):
        text = question.lower().replace("’", "'").replace("'s", "")
        self.original = text
        numbers = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen".split()
        text = re.sub(r"\b(?:"+"|".join(numbers)+r")\b(?= weeks?\b)|(?<=week )\b(?:"+"|".join(numbers)+r")\b",
                      lambda match:str(numbers.index(match[0])),text)
        text = re.sub(r"\bweeks ("+"|".join(numbers)+r")\b",lambda m:"weeks "+str(numbers.index(m[1])),text)
        text = re.sub(r"\b(weeks? \d+ (?:through|to|and) )("+"|".join(numbers)+r")\b",
                      lambda match:match[1]+str(numbers.index(match[2])),text)
        # Resolve a restrictive clause before splitting the reference population.
        text = re.sub(r"\b(?:that|which) (?:were|are) delivered (?:in )?(within|under) (ten|fifteen|\d+) minutes",
                      lambda m:"that were "+m[1]+" "+{"ten":"10","fifteen":"15"}.get(m[2],m[2])+" minutes",text)
        for pattern, wording in REWRITES:
            text = re.sub(pattern, wording, text)
        text = " ".join(text.split())
        self.network = "networkwide" in text or "network-wide" in text
        text = re.sub(r"\bnetwork-?wide\b","",text)
        self.text = " " + re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\- ]+", " ", text)).strip() + " "

    def has(self, pattern: str) -> bool:
        return re.search(rf"(?<![a-z0-9])(?:{pattern})(?![a-z0-9])", self.text) is not None

    def take(self, pattern: str) -> re.Match | None:
        match = re.search(rf"(?<![a-z0-9])(?:{pattern})(?![a-z0-9])", self.text)
        if match:
            self.text = re.sub(r"\s+", " ", self.text[:match.start()] + " | " + self.text[match.end():])
        return match

    def take_all(self, pattern: str) -> None:
        while self.take(pattern):
            pass

    def unknown(self) -> list[str]:
        return [w for w in re.findall(r"[a-z0-9]+", self.text) if w not in FILLER]


def _weeks(reader: _Reader) -> tuple[int, int]:
    if reader.take(r"before (?:the )?launch|pre[- ]launch"):
        return m.FIRST_WEEK, m.LAUNCH_WEEK - 1
    if reader.take(r"(?:all|whole|full|entire) (?:16 weeks|weeks|time|period)|16 weeks|all time"):
        return m.FIRST_WEEK, m.LAST_WEEK
    if span := reader.take(r"weeks? (\d+) ?(?:to|-|and|through) ?(\d+)"):
        return int(span[1]), int(span[2])
    if last := reader.take(r"(?:last|past|latest) (\d+) weeks"):
        return m.LAST_WEEK - int(last[1]) + 1, m.LAST_WEEK
    if reader.take(r"(?:last|latest) week"):
        return m.LAST_WEEK, m.LAST_WEEK
    if one := reader.take(r"week (\d+)"):
        return int(one[1]), int(one[1])
    return m.LAUNCH_WEEK, m.LAST_WEEK


def _scalars() -> dict:
    return json.loads((TABLES / "scalars.json").read_text())


def _saved(name: str) -> pd.DataFrame:
    return pd.read_csv(TABLES / f"{name}.csv")


def _cities(reader: _Reader) -> list[str]:
    return [c for c, words in CITY_WORDS.items() if reader.take(words)]


def _topic(reader: _Reader) -> ip.Plan | Answer | None:
    """Questions answered from the saved analyses instead of the order data."""
    if reader.take(r"(?:night )?orders per assigned (?:user|customer)|night conversion(?: rate)?|night (?:contribution )?margin per assigned user"):
        label = ("Night conversion (share of users)" if "conversion" in reader.original else
                 "Night margin per user, before store cost (Rs)" if "margin" in reader.original else "Night orders per user")
        if "night" not in reader.original:
            return _refuse("Specify night orders per assigned user for the experiment.")
        reader.take_all(r"by (?:experiment )?group|free delivery|control|versus|vs|(?:percent )?lift|since launch|groups?|experiment|place")
        return ip.Plan(label,ip.Population(m.Filters(),"report"))
    if issue := reader.take(r"duplicates?(?: order)?(?: rows?)?|utc|test orders?|cancelled(?: orders?)?|cancellations?"):
        reader.take_all(r"rows?|raw|timestamps?|removed?|orders?|stamped|number of")
        kind = "UTC timestamps" if issue[0]=="utc" else "Duplicate rows" if issue[0].startswith("duplicate") else ""
        return ip.Plan("quality"+kind,ip.Population(m.Filters(),"report"))
    if reader.take(r"forecasts?|predict(?:ed|ion)?|(?:next|coming) (?:4|four) weeks|next month"):
        reader.take_all(r"(?:next|coming) (?:4|four) weeks|next month|nights?|orders?|demand|volume|forecasts?|4 weeks?|expected?|by city")
        cities = _cities(reader) or list(m.CITIES)
        return ip.Plan('projection',ip.Population(m.Filters(tuple(cities)),"report"))
    free = r"(?:the )?(?:free|offer|experiment)(?: night)?(?: delivery)?(?: offer| experiment)?"
    if reader.take(rf"(?:did|does|is|was|has) {free} (?:work(?:ed|ing)?|pay(?: for itself| back| off)?|worth it|successful|profitable)"
                   rf"|(?:impact|effect|result|results|cost|lift) (?:of|from) {free}|how much (?:did|does|has) {free} (?:cost|lose|lost)"
                   r"|experiment(?: results?)?(?! groups?)|lift|novelty(?: effect)?|a b test"):
        reader.take_all(r"results?|free delivery|nights?|orders?|effect|free|offer|experiment|lift")
        return ip.Plan('experiment',ip.Population(m.Filters(),"report"))
    if reader.take(r"(?:do|does|did) night (?:users|customers|buyers) (?:order|buy) more (?:in|during|by|at) (?:the )?day(?:time)?(?: too)?"):
        return ip.Plan('daytime',ip.Population(m.Filters(),"report"))
    asks_stores = reader.take(r"how many (?:night )?stores (?:should|do|would) (?:we|zippto|i) (?:run|need|keep|open|have)|(?:store plan|consolidat(?:e|ion)|fewer stores)")
    if asks_stores or reader.take(r"(?:should|can) (?:we|zippto|i) (?:keep|stop|continue|end|close|run|pause|shut(?: down)?)|(?:what|which) (?:city|cities|stores?) should (?:we|zippto) (?:close|keep|pause|stop)"
                                  r"|what (?:do|would) you recommend|what should (?:we|zippto) do|recommend(?:ation|ed)?|decision|break[- ]?even"):
        reader.take_all(r"night(?:s|time)?|delivery|deliveries|free|cit(?:y|ies)|stores?|orders?|running|open|number of|in each|per|by|point")
        cities = _cities(reader) or list(m.CITIES)
        return ip.Plan('policy',ip.Population(m.Filters(tuple(cities)),"report"))
    return None


def _share(con, plan: ip.Plan) -> Answer:
    """Recompute the reference population with all numerator-only constraints removed."""
    filters, metric, by = plan.numerator.filters, plan.metric, plan.split
    whole = plan.denominator.filters if plan.denominator else None
    reference = plan.base_metric
    if by and whole is not None:
        part = m.query(con, filters, by)
        total = m.query(con, whole, by)
        if total.data.empty:
            return Answer("No delivered orders match that selection. A share is undefined.")
        sql = (f"SELECT b.dim, 100.0 * coalesce(a.{metric},0) / nullif(b.{reference},0) AS share_pct "
               f"FROM ({total.sql}) b LEFT JOIN ({part.sql}) a USING(dim) ORDER BY 1")
        data = total.data[["dim", reference]].rename(columns={reference: metric}).copy()
        numerator = data["dim"].map(part.data.set_index("dim")[metric]).fillna(0)
        data["Numerator"], data["Denominator"] = numerator, data[metric]
        data[metric] = 100 * numerator / data[metric].replace(0, float("nan"))
        return Answer("", data, sql=sql)
    if by:
        result = m.query(con,filters,by)
        data = result.data[["dim", metric]].copy()
        if data.empty or not data[metric].sum():
            return Answer("No positive total in this selection. A share is undefined.")
        data["Numerator"], data["Denominator"] = data[metric], data[metric].sum()
        data[metric] = 100 * data[metric] / data[metric].sum()
        sql = f"SELECT dim, 100.0 * {metric} / nullif(sum({metric}) OVER (), 0) AS share_pct FROM ({result.sql})"
        return Answer("", data, sql=sql)
    if whole is None:
        return None
    part, total = m.query(con, filters), m.query(con, whole)
    if total.data.empty or not total.data[reference].iloc[0]:
        return Answer("No positive total in this selection. A share is undefined.")
    sql = f"SELECT 100.0 * coalesce(a.{metric}, 0) / nullif(b.{reference}, 0) AS share_pct FROM ({total.sql}) b LEFT JOIN ({part.sql}) a USING(dim)"
    fmt = ",.0f" if metric in COUNTS else ",.2f"
    a, b = (0 if part.data.empty else part.data[metric].iloc[0]), total.data[reference].iloc[0]
    return Answer(f"**{100*a/b:.2f}%** ({a:{fmt}} / {b:{fmt}})"
                  f"\n\n*Numerator · {m.METRICS[metric]} · {conditions.describe(filters)}*"
                  f"\n\n*Denominator · {m.METRICS[reference]} · {conditions.describe(whole)}*", sql=sql)


COUNTS = {"exact_promise","early_count","partial_refunds","full_refunds","full_price","no_refund","refund_discount","over15","over10","late_refunded","exact_ten","under_ten", "late_count", "discounted_count", "strict15_count","fifteen_count", "repeat_volume", "subsequent", "orders","customers","repeat_customers","refunded_orders","on_time_count","within_ten"}
RATIOS = {
    "promise_rate":("exact_promise","orders"),
    "full_mix":("full_refunds","refunded_orders"), "partial_mix":("partial_refunds","refunded_orders"),
    "early_rate":("early_count","orders"), "partial_rate":("partial_refunds","orders"),
    "full_rate":("full_refunds","orders"),
    "no_refund_rate":("no_refund","orders"),"full_price_rate":("full_price","orders"),
    "refund_discount_rate":("refund_discount","orders"),
    "over15_rate":("over15","orders"),"over10_rate":("over10","orders"),
    "joint_rate": ("late_refunded","orders"), "exact_rate": ("exact_ten","orders"),
    "under_rate": ("under_ten","orders"),
    "late_rate": ("late_count","orders"), "discounted_rate": ("discounted_count","orders"),
    "strict15_rate": ("strict15_count","orders"),
    "fifteen_rate": ("fifteen_count","orders"),
    "repeat_share": ("repeat_volume", "orders"), "subsequent_share": ("subsequent", "orders"),
    "refund_incidence": ("refunded_orders", "orders"), "on_time": ("on_time_count","orders"),
    "ten_rate": ("within_ten","orders"), "repeat_rate": ("repeat_customers","customers"),
    "refund_rate": ("refund_amount","gmv"), "margin_pct": ("margin_total","gmv"),
    "discount_rate": ("discount_total","gmv"),
}


OUTCOMES = {"late":"late_count","refunded":"refunded_orders","discounted":"discounted_count",
            "under 10 minutes":"under_ten","within 10 minutes":"within_ten",
            "under 15 minutes":"strict15_count","within 15 minutes":"fifteen_count"}


def service_plan(scoped, cities, weeks, intent, original):
    interval = scoped.take(r"(?:from|between) (\d+) (am|pm) (?:and|to) (\d+) (am|pm)")
    median = scoped.take(r"median (?:night |day )?delivery (?:time|minutes|speed)")
    if not (interval or median):
        return None
    if (interval and median) or weeks[0]<m.LAUNCH_WEEK or len(cities)>1:
        raise ValueError("Choose one launch-period city or the network and one measure.")
    if median:
        scoped.text = re.sub(r"\b(control|free delivery)(?: group)? (?:users|buyers|customers)\b",r"\1",scoped.text)
    group = "control" if scoped.take("control") else "free_delivery" if scoped.take("free delivery") else None
    night = scoped.take("night") or (median and "night" in median[0])
    day = scoped.take("day") or (median and "day" in median[0])
    if night and day:
        raise ValueError("Choose day or night.")
    bands = m.BANDS[:1] if night else m.BANDS[1:] if day else m.BANDS
    f = m.Filters(tuple(cities) or m.CITIES,bands,weeks,group)
    scoped.take_all("group|since launch")
    if median:
        scoped.take_all("orders?")
        if scoped.unknown() or (weeks!=ip.WINDOW and weeks[0]!=weeks[1]):
            raise ValueError("Select one launch week or all launch weeks for median delivery time.")
        return ip.Plan("median",ip.Population(f))
    share = scoped.take("percent of")
    orders = scoped.take("orders")
    outcomes = [key for phrase,key in OUTCOMES.items() if scoped.take(phrase)]
    for phrase,key in (("unrefunded","no_refund"),("undiscounted","full_price"),
                       ("over ten","over10"),("over fifteen","over15")):
        if scoped.take(phrase):
            outcomes.append(key)
    if scoped.take("on[- ]time"):
        outcomes.append("on_time_count")
    scoped.take_all("number of|count of|total|occurred|happened")
    if not orders or scoped.unknown() or len(outcomes)>1 or not all(1<=int(interval[i])<=12 for i in (1,3)):
        raise ValueError("Choose one order outcome and whole hours with AM or PM at both ends.")
    start,end = [int(interval[i])%12 + 12*(interval[i+1]=="pm") for i in (1,3)]
    if start==end:
        raise ValueError("Choose distinct start and end hours.")
    metric = outcomes[0] if outcomes else "orders"
    base = None
    if share:
        scope = ip.Scope(original,intent.denominator,f,None,"|".join(CITY_WORDS.values()),intent.network)
        base,_ = scope.project(incidence=True)
        if interval[0] in (original.partition("percent of ")[0]+" "+intent.denominator):
            base = replace(base,hours=(start,end))
            if base.filters==f and metric==(intent.subset or "orders"):
                raise ValueError("Specify the subset of orders within those hours.")
    local = not re.search(r"\b(?:all|total|since launch)\b",intent.denominator)
    return ip.Plan(metric,ip.Population(f,hours=(start,end)),base,intent.subset or "orders",local_hours=local)


def _report(plan):
    label = plan.metric
    cities, weeks = plan.numerator.filters.cities, plan.numerator.filters.weeks
    if label.startswith("Night "):
        row = _saved("experiment_primary").set_index("metric").loc[label]
        fmt = ".2%" if "conversion" in label else ".4f" if "orders" in label else ".2f"
        lift = f" Relative lift {row.lift:+.2%}." if "orders" in label else ""
        return Answer(f"**{label}** · Free {row.treatment:{fmt}}, control {row.control:{fmt}}.{lift} "
                      f"Difference {row['diff']:{fmt}} (95% CI {row.lo:{fmt}} to {row.hi:{fmt}}). "
                      f"All {_saved('day_orders_cohorts').assigned.sum():,} assigned users, weeks 9–16. Source: experiment_primary.csv.")
    if label.startswith("quality"):
        text = (TABLES.parent / "data_quality.md").read_text().split("## Issues")[1].split("\n## ")[0]
        kind = label.removeprefix("quality")
        lead = ""
        if kind:
            count = int(next(line.split("|")[2] for line in text.splitlines() if line.startswith("| "+kind+" |")))
            lead = f"**{kind} · {count:,}** in the raw file. "
        return Answer(lead+"Data issues found in the raw file. A row can appear in more than one line.\n\n" + text.split("\n\n", 1)[1])
    if label=="projection":
        f = _saved("forecast_forecast")
        f = f[f["city"].isin(cities)][["scenario", "city", "orders", "lo80", "hi80", "margin"]].round(0)
        f.columns = ["Scenario", "City", "Orders", "80% low", "80% high", "Margin (₹)"]
        if len(cities) == len(m.CITIES):
            net = _saved("forecast_network").iloc[0]
            check = _scalars()["forecast_check"]
            headline = (f"At unchanged fees, plan staffing for **{check['ensemble']:,.0f} orders** across four cities. "
                        f"This averages the seasonal benchmark ({check['seasonal']:,}) and the fee model "
                        f"({net.orders:,.0f} orders, simulated 80% range {net.lo80:,.0f}–{net.hi80:,.0f}). "
                        f"The 28-night holdout exceeded the model’s upper estimate of {check['high']:,.0f} "
                        f"with {check['actual']:,} actual orders. Allow spare capacity. ")
        else:
            headline = ""
        return Answer(headline + "Night orders forecast for 23 November to 20 December 2026, with 80% ranges. "
                      "Margin is after store cost with all 16 night stores open, and before refunds.", f)
    if label=="experiment":
        s, e = _scalars(), _saved("experiment_primary").set_index("metric").loc["Night orders per user"]
        late, money = s["experiment_novelty"]["weeks_7_8"], s["experiment_economics"]
        return Answer(f"**No, it did not pay.** Free delivery raised night orders per user by {e.lift:.1%} "
                      f"({e.lift_lo:.1%} to {e.lift_hi:.1%}), but cut night margin by ₹{-money['net_per_user']:.2f} per user, "
                      f"about {m.rupees(money['cost_over_8_weeks'])} over 8 weeks. The lift was down to {late['lift']:.1%} in the last two weeks. "
                      f"It would need a {money['lift_needed_to_pay_back']:.0%} lift to pay for itself.")
    if label=="daytime":
        d = _saved("day_orders_groups").iloc[0]
        return Answer(f"**No sign of it.** After launch, night users placed {d.day_orders_after:.2f} day orders each, about the same as everyone else. "
                      f"Compared with users who never ordered at night, their day orders changed by {d.did_vs_never:+.3f} each "
                      f"(95% range {d.lo:.3f} to {d.hi:.3f}).")
    if label=="policy":
        t = _saved("stores_plans")
        t = t[t["city"].isin(cities) & t["stores"].ge(2)][["city", "stores", "orders_per_store_night", "value_all_kept", "value_half_kept"]].round(0)
        t.columns = ["City", "Night stores", "Orders per store-night", "8-week margin if all orders move (₹)", "If half the closed stores' orders move (₹)"]
        stop = _scalars()["stores_fee_test"]
        return Answer("**Recommendation:** end free delivery and run fewer night stores: a pilot of 3 each in Bengaluru and Mumbai, and a trial of 2 each in "
                      f"Hyderabad and Gurugram. After the refund adjustment, target {stop['stop_hyderabad']:.0f} orders per open store-night in Hyderabad and {stop['stop_gurugram']:.0f} in Gurugram. "
                      "The table assumes every user pays that fee.", t)
    if label=="conversion_delta":
        cohort = _saved("day_orders_cohorts")
        cohort = cohort[cohort.city==cities[0]]
        rates = []
        variance = 0
        for arm in ("free_delivery","control"):
            rows = cohort[cohort.experiment_group==arm]
            total = rows.assigned.sum()
            rate = rows[rows.night_buyer].assigned.sum()/total
            rates.append(rate)
            variance += rate*(1-rate)/(total-1)
        diff = rates[0]-rates[1]
        half = 1.96*variance**0.5
        return Answer(f"**{100*diff:+.2f} percentage points** · {cities[0]} night conversion, weeks 9–16. "
                      f"Free {rates[0]:.2%}, control {rates[1]:.2%}. Relative change {rates[0]/rates[1]-1:+.2%}. "
                      f"Exploratory pointwise 95% CI {100*(diff-half):+.2f} to {100*(diff+half):+.2f} pp. Source: day_orders_cohorts.csv.")
    if label=="city_lift":
        row = _saved("experiment_by_city").set_index("city").loc[cities[0]]
        return Answer(f"**{row.lift:+.2%}** night orders per assigned user in {cities[0]} · "
                      f"free {row.treatment:.4f}, control {row.control:.4f} · pointwise 95% CI "
                      f"{row.lift_lo:+.2%} to {row.lift_hi:+.2%}. Exploratory, weeks 9–16. Source: experiment_by_city.csv.")
    if label=="calendar":
        return Answer(f"**{7*(weeks[1]-weeks[0]+1)}** calendar nights · weeks {weeks[0]}–{weeks[1]}.")
    raise ValueError("Unknown report")


def execute(con, plan):
    """Common executor for scoped plans. Only the storage adapter varies by grain."""
    plan.validate()
    f = plan.numerator.filters
    if plan.outcome is not None:
        return Answer(*conditions.calculate(con,plan))
    if plan.numerator.buyers=="conditional_amount":
        return Answer(conditions.amounts(con,f,plan.base_metric,plan.metric))
    if plan.numerator.buyers=="audience":
        return Answer(conditions.audience(con,f,plan.metric))
    if plan.numerator.buyers=="report":
        return _report(plan)
    if plan.numerator.buyers=="history":
        text = ip.evaluate_history(plan,con)
        return Answer(text)
    if plan.metric in ("first","intersection","median") or plan.numerator.hours:
        info = json.loads((m.DATA/"service.json").read_text())
        label = f"{', '.join(f.cities)} · {m.GROUPS.get(f.group,'both arms')} · weeks {f.weeks[0]}–{f.weeks[1]} · service.json"
        if plan.metric in ("first","intersection"):
            period = plan.numerator.buyers
            n = sum(n for city,arm,p,a,b,n in info["events"] if city in f.cities and (not f.group or f.group==arm)
                    and p==period and ((a,b)==f.weeks if plan.metric=="intersection" else b==0 and f.weeks[0]<=a<=f.weeks[1]))
            event = f"buyers in both weeks {f.weeks[0]} and {f.weeks[1]}" if plan.metric=="intersection" else "buyers making their first purchase since launch in the selected window"
            return Answer(f"**{n:,}** · {period} hours · {event} · {label}")
        period = "all" if f.bands==m.BANDS else "night" if f.bands==m.BANDS[:1] else "day"
        if plan.metric=="median":
            key = "|".join([f.cities[0] if len(f.cities)==1 else "All",f.group or "All",str(0 if f.weeks==ip.WINDOW else f.weeks[0]),period])
            return Answer(f"**{info['medians'][key]:g} minutes** · median delivery time · {period} orders · {label}")
        def count(pop,key):
            scope = pop.filters
            value = 0
            for (city,arm,week,hour,n),cols in zip(info["hours"],info["outcomes"]):
                if city not in scope.cities or (scope.group and arm!=scope.group) or not scope.weeks[0]<=week<=scope.weeks[1]:
                    continue
                if scope.bands!=m.BANDS and (hour<4)!=(scope.bands==m.BANDS[:1]):
                    continue
                if pop.hours and (hour-pop.hours[0])%24 >= (pop.hours[1]-pop.hours[0])%24:
                    continue
                counts = dict(zip(OUTCOMES.values(),cols))
                counts.update(orders=n,on_time_count=n-counts["late_count"],
                              no_refund=n-counts["refunded_orders"],full_price=n-counts["discounted_count"],
                              over10=n-counts["within_ten"],over15=n-counts["fifteen_count"])
                value += counts[key]
            return value
        n = count(plan.numerator,plan.metric)
        display = f"**{n:,}**"
        if plan.denominator:
            d = count(plan.denominator,plan.base_metric)
            ref = plan.denominator.filters
            display = f"**{n/d:.2%}** ({n:,} / {d:,})" if d else "Undefined (empty base)"
            label += (f" · base: {m.METRICS[plan.base_metric]}, {', '.join(ref.cities)}, {m.GROUPS.get(ref.group,'both groups')}, "
                      f"weeks {ref.weeks[0]}–{ref.weeks[1]}, {'selected hours' if plan.denominator.hours else 'full period'}, "
                      f"{'all hours' if ref.bands==m.BANDS else period}")
            if (plan.metric!="orders" and not plan.denominator.hours and ref==f
                    and plan.base_metric=="orders" and plan.local_hours):
                local = count(plan.numerator,"orders")
                if local:
                    display = (f"**{n/local:.2%}** ({n:,} / {local:,}) within the selected hours. "
                               f"Across the full period the same orders represent {display}")
        start,end = plan.numerator.hours
        return Answer(f"{display} · {m.METRICS[plan.metric]} · {period} · {start:02d}:00 to {end:02d}:00 IST, end excluded · {label}")
    if plan.numerator.buyers=="active":
        if plan.base_metric:
            return _share(con,plan)
        return m.query(con,f,plan.split)
    text, frame = ip.evaluate(plan, _saved, con)
    return Answer(text, frame)


def structured_population(con, reader, intent):
    """Resolve user membership before the generic metric tokenizer consumes it."""
    scoped = copy(reader)
    cities = _cities(scoped)
    history = ip.history_plan(scoped.text,cities)
    if history:
        return execute(con,history)
    weeks = _weeks(scoped)
    scoped.text = re.sub(r"\b(?:during|over|throughout|within) (?:the )?\|", "|",scoped.text)
    if not m.FIRST_WEEK <= weeks[0] <= weeks[1] <= m.LAST_WEEK:
        return _refuse("Select weeks between 1 and 16.")
    try:
        service = service_plan(copy(scoped),cities,weeks,intent,reader.text)
    except ValueError as exc:
        return _refuse(str(exc))
    if service:
        return execute(con,service)
    if scoped.has("night conversion") and scoped.has("change|difference|effect|impact|lift") and cities:
        scoped.take_all(r"night conversion(?: rate)?|change|difference|effect|impact|lift|free delivery|control|since launch")
        if len(cities)!=1 or weeks!=ip.WINDOW or scoped.unknown():
            return _refuse("Ask for the change in night conversion in one city over weeks 9–16.")
        return execute(con,ip.Plan("conversion_delta",ip.Population(m.Filters(tuple(cities) or m.CITIES,weeks=weeks),"report")))
    if scoped.has(r"lift") and cities and scoped.has("experiment|free delivery|night orders"):
        scoped.take_all(r"experiment|free delivery|night orders|lift|since launch")
        if len(cities)!=1 or scoped.unknown() or weeks != (m.LAUNCH_WEEK,m.LAST_WEEK):
            return _refuse("Ask for the night order lift in one city over the launch period.")
        return execute(con,ip.Plan("city_lift",ip.Population(m.Filters(tuple(cities) or m.CITIES,weeks=weeks),"report")))
    if scoped.has("how many nights|number of nights"):
        scoped.take_all("how many nights|number of nights|since launch")
        if scoped.unknown() or weeks[0] < m.LAUNCH_WEEK:
            return _refuse("Specify a launch-period week range for calendar nights.")
        return execute(con,ip.Plan("calendar",ip.Population(m.Filters(tuple(cities) or m.CITIES,weeks=weeks),"report")))
    if not scoped.has(ip.PEOPLE+"|conversion"):
        return None
    split = next((key for key,pattern in DIMENSION_WORDS if key in ("week","city","group") and scoped.take(pattern)),None)
    group = "free_delivery" if scoped.take("free delivery") else "control" if scoped.take("control") else None
    if reader.has("buyers?") and not reader.has("assigned|experiment|percent|orders?|gmv|sales|aov|average order value|night|day"):
        reader.take("active")
        return None
    if reader.has(r"active (?:buyers|users|customers)") and not reader.has("percent|never|only|did not|no|night|day"):
        reader.take("active")
        return None
    try:
        plan = ip.population_plan(scoped.text,cities,group,weeks,split,reader.text,"|".join(CITY_WORDS.values()),intent)
    except ValueError as exc:
        return _refuse(str(exc))
    if plan:
        result = execute(con,plan)
        if plan.denominator and not split and not intent.network:
            # A trailing location can modify the cohort or the entire question.
            ref = plan.denominator
            fixed = reader.text.partition("percent of ")[0]+" "+intent.denominator
            if plan.metric in ("assigned","unique","nonconversion"):
                fixed += " " + intent.buyer_base(reader.text)
            if cities and not re.search("|".join(CITY_WORDS.values()),fixed) and (
                ref.buyers=="dual" or not re.search(r"\b(?:all|total)\b",intent.denominator)):
                alternate = replace(ref,filters=replace(ref.filters,cities=m.CITIES if ref.filters.cities!=m.CITIES else tuple(cities)))
                other = execute(con,replace(plan,denominator=alternate))
                result = replace(result,text=result.text+"\n\nAlternative city base · "+other.text)
        return result
    if reader.has(ip.PEOPLE):
        reader.take("active")
    return None


# A metric refinement inherits an already validated plan, including exclusions,
# group and time window. Never infer an unrestricted total after a failed edit.
REFINE = {"gmv":"gmv","net gmv":"net_gmv","aov":"aov","average order value":"aov",
          "margin per order":"margin_per_order","contribution margin per order":"margin_per_order",
          "total margin":"margin_total","orders":"orders","repeat rate":"repeat_rate",
          "on time":"on_time","on-time":"on_time","refund rate":"refund_rate",
          "delivery fees":"fee_total","net revenue":"net_revenue","buyers":"customers",
          "discounts":"discount_total","gmv per active buyer":"gmv_per_buyer"}


def render_plan(plan):
    f = plan.numerator.filters
    if plan.base_metric or plan.numerator.hours or plan.numerator.buyers!="active" or f.store or f.before_store or plan.rank:
        return "ambiguous followup"
    key = next((name for name,value in REFINE.items() if value==plan.metric),None)
    if not key:
        return "ambiguous followup"
    periods = {m.BANDS:"",m.BANDS[:1]:"night",m.BANDS[1:]:"day"}
    if f.bands in periods:
        band = periods[f.bands]
    elif len(f.bands)==1:
        band = f.bands[0].split(" ",1)[1].lower()
    else:
        return "ambiguous followup"
    if len(f.cities)>1 and f.cities!=m.CITIES and plan.split!="city":
        return "ambiguous followup"
    places = "" if f.cities==m.CITIES else "in "+" and ".join(f.cities)
    first,last = f.weeks
    window = "since launch" if f.weeks==ip.WINDOW else f"week {first}" if first==last else f"weeks {first} to {last}"
    split = "by "+m.DIMENSIONS[plan.split][0].lower() if plan.split else ""
    return " ".join(filter(bool,[band,key,places,window,m.GROUPS.get(f.group,"").lower(),split]))


def _condition_scope(residual):
    reader = _Reader(residual)
    cities = _cities(reader)
    weeks = _weeks(reader)
    group = "control" if reader.take("control") else "free_delivery" if reader.take("free delivery") else None
    bands = m.BANDS[:1] if reader.take("night") else m.BANDS[1:] if reader.take("day") else m.BANDS
    if reader.has("since launch") and weeks[0]<m.LAUNCH_WEEK:
        raise ValueError("Choose either a launch period or a pre-launch period.")
    if len(cities)>1 or not 1<=weeks[0]<=weeks[1]<=16:
        raise ValueError("Choose one city and a valid week range from 1 through 16.")
    reader.take_all("since launch|group|orders?|arrived|received|got|sold|applied|charged|also|both|xor|took|taking|that|happened|either|number of|count of|percent|or|versus|occurred|had")
    unknown = reader.unknown()
    if unknown or reader.has("which|each|by|rank|compare|between|any"):
        hint = "Unrecognized qualifiers: "+", ".join(dict.fromkeys(unknown))+". " if unknown else ""
        raise ValueError(hint+"Choose one city, day or night, and one group. Try ‘How many night orders in Mumbai were late or refunded?’")
    return m.Filters(tuple(cities) or m.CITIES,bands,weeks,group)


def _condition_plan(text):
    """Use disjoint counts when an expression needs more than marginal KPIs."""
    raw = conditions.normalize(text.strip(" ?."))
    raw = re.sub(r"\b(?:unique|distinct) (?=customers|users|buyers|people)","",raw)
    raw = re.sub(r"\b(users|buyers|customers|people) ((?:in|from) \w+) (?:who )?(had|received|with) ((?:at least (?:one|1) |a )?late (?:night |day )?(?:delivery|orders?))\b",r"\1 \3 \4 \2",raw)
    raw = re.sub(r"\b(?:that|which) (?=(?:had|received|got|arrived|were|are) )","that ",raw)
    raw = re.sub(r"^(?:out of|among|of) (.+?),? what (percent(?:age)?|share|fraction|proportion) ",r"what \2 of \1 ",raw)
    if re.search(r"\b(?:users|buyers|people|customers)\b",raw):
        raw = re.sub(r"\blate (night|day) (orders?|delivery)\b",r"late \2 at \1",raw)
    audience = re.search(r"\b(?:buyers|customers|users|people) (?:who |that )?(?:had |with |received )?(?:at least (?:one|1) |a |any )?late (?:delivery|order)s?\b",raw)
    never = re.search(r"\b(?:from|by) (?:people|customers|users|buyers) who (?:never|did not) (?:bought|ordered|shopped) at night\b",raw)
    if (audience or never) and re.search(r"\b(?:how many|number of|count of)\b",raw):
        match = audience or never
        f = _condition_scope(raw[:match.start()]+raw[match.end():])
        return ip.Plan("late_buyers" if audience else "never_night",ip.Population(f,"audience"))
    matches = list(conditions.PRED.finditer(raw))
    if not matches or not re.search(r"\borders?\b",raw):
        return None
    money = re.search(r"\b(?:total )?(net gmv|gmv|aov|average order value) (?:of|from|for|on) ",raw)
    terms = tuple((conditions.RULES[x["term"]],bool(x["neg"])) for x in matches)
    fee = any(c.field=="fee" for c,_ in terms)
    special = terms[0][0].field=="duration" and terms[0][0].label.startswith(("ge","eq"))
    special |= terms[0][1] and terms[0][0].label in ("partial","full","early","exact")
    if len(terms)==1 and not (money or fee or special):
        return None
    if re.search(r"\b(?:buyers|people|users|customers|assigned|rank|highest|lowest|best|worst)\b",raw):
        return None
    percentage = bool(re.search(r"%|\b(?:percent(?:age)?|share|fraction|proportion|portion)\b",raw))
    count = bool(re.search(r"\b(?:how many|number of|count of)\b",raw))
    if money and len(terms)==1 and not terms[0][1] and not percentage:
        f = _condition_scope(conditions.PRED.sub(" ",raw.replace(money[0]," ")))
        return ip.Plan("aov" if money[1]=="average order value" else money[1],ip.Population(f,"conditional_amount"),base_metric=terms[0][0].label)
    if money and (len(terms)>1 or terms[0][1]):
        raise ValueError("Only positive single-outcome amounts are published. Ask for the order count with these conditions, or a single outcome for GMV.")
    if not (percentage or count) or money:
        return None
    split = re.search(r"\b(?:by|for each|in each) (?:experiment )?(week|city|group)\b",raw)
    if re.search(r"\b(?:by|each) store\b",raw):
        return None
    if percentage and re.search(r"\b(?:percent(?:age)?|share|fraction|proportion) of\b",raw[matches[0].end():]):
        return None  # leading metric, e.g. on-time percentage of refunded orders
    residual = conditions.PRED.sub(" ",raw).replace("xorflag"," ")
    residual = re.sub(r"\bnot \(","(",residual)
    if split:
        residual = residual.replace(split[0]," ",1)
    reference = 0
    boundary = None
    if percentage:
        # Separate a restrictive relative clause from the destination predicate.
        boundary = ip.predicate_boundary(raw)
        if boundary:
            cut = boundary.start()
            reference = sum(x.end()<=cut for x in matches)
        if reference==1 and len(terms)==2 and terms[0][0].field==terms[1][0].field=="refund":
            return None
        if 0<reference<len(terms) and re.search(r"\b(?:at|during) (?:the )?(?:night|day)\b",raw[matches[reference].end():]) and "all " not in raw:
            raise ValueError("Specify the period in the denominator, for example ‘of refunded night orders’ or ‘of all refunded orders’.")
    qualifier = conditions.expression(raw[:cut] if boundary else "")
    outcome = conditions.expression(raw[cut:] if boundary else raw)
    if qualifier.op=="versus":
        raise ValueError("Choose one reference population.")
    f = _condition_scope(residual)
    base = f
    if boundary:
        # Bind time before removing predicates. Otherwise a dangling "or"
        # can turn the following destination verb into a coordinate verb.
        head = _Reader(conditions.PRED.sub(" ",raw[:cut])).text
        clause = head.partition("percent of ")[2]
        parsed = head + " " + _Reader(raw[cut:]).text
        distribution = boundary[1] in ("came","come","occurred","happened") or reference==len(terms)
        projected,_ = ip.Scope(parsed,clause,f,None,"|".join(CITY_WORDS.values()),
                               "networkwide" in raw, predicate=_Reader(raw[cut:]).text).project(incidence=not distribution)
        base = projected.filters
    if percentage and qualifier.terms and not outcome.terms and f==base and split is None:
        raise ValueError("Name a destination or outcome, for example ‘What share of late and discounted orders came from Mumbai?’")
    return ip.Plan("orders",ip.Population(f),ip.Population(base) if percentage else None,
                   "orders" if percentage else None,split[1] if split else None,
                   outcome=outcome,reference=qualifier)


def follow_up(question: str, previous: str, prior: Answer | None = None) -> str:
    """Only inherit an explicit, standalone refinement."""
    term = re.sub(r"^(?:and |what about |how about |same for |now |instead )", "", question.lower().strip().rstrip("?."))
    base = previous.rstrip("?. ")
    if not base:
        return question
    term = re.sub(r"^the ","",term)
    if term in REFINE:
        if prior and prior.plan:
            return render_plan(replace(prior.plan,metric=REFINE[term]))
        # Stateless callers can recover filters only from simple unambiguous scopes.
        clean = _business_terms(base)
        metric = re.search(r"\b(?:total )?("+"|".join(sorted(REFINE,key=len,reverse=True))+r")\b",clean)
        if metric:
            try:
                f = _condition_scope(clean[:metric.start()]+" "+clean[metric.end():])
                return render_plan(ip.Plan(REFINE[term],ip.Population(f)))
            except ValueError:
                pass
        if prior or term!=question.lower().strip().rstrip("?."):
            return "ambiguous followup"
    for pattern in (r"by (?:week|city|store|hour band|group)", "|".join(CITY_WORDS.values()),
                    r"week \d+|weeks \d+ to \d+|last (?:week|\d+ weeks)|since launch|before launch",
                    r"(?:free delivery|control)(?: group)?", r"night|day"):
        value = re.sub(r"^(?:in |for |at |the )", "", term)
        if re.fullmatch(pattern,value):
            search = r"\b(?:" + pattern + r")\b"
            if len(re.findall(search,base,re.I))>1:
                return "ambiguous followup"
            if re.search(search,base,re.I):
                return re.sub(search,value,base,flags=re.I)
            return base+" "+value
    if term in ("gmv","aov","margin per order","orders","repeat rate","on time","refund rate"):
        # Only simple metric phrases can safely inherit a new measure.
        match = re.fullmatch(r"(night |day )?(gmv|aov|margin per order|orders|repeat rate|on time|refund rate)( .*)?",base,re.I)
        if match:
            return (match[1] or "")+term+(match[3] or "")
    return question


def _business_terms(question):
    """Normalize definitions only when they restate the named metric exactly."""
    text = re.sub(r"^(?:q(?:uestion)?\s*)?\d{1,2}[.:)]\s+", "", question.replace("**","").lower())
    text = re.sub(r"^(?:please )?(?:count|tally|give me the count of) (?!of )","how many ",text)
    text = re.sub(r"\b(?:missed|overshot|breached|failed to meet) (?:the |their |its )?(?:promise|sla|deadline)\b","were late",text)
    text = re.sub(r"\b(?:met|kept|hit) (?:the |their )?(?:promise|sla)\b","were on time",text)
    text = re.sub(r"\b(?:strictly )?(longer|shorter) than (?=\w+ min)",lambda x: "more than " if x[1]=="longer" else "less than ",text)
    text = re.sub(r"\bbut (?=(?:no more than|no less than|under|over|at most|at least|within) \w+ min)","and ",text)
    text = re.sub(r"(?<!\()(?<!net )\bgmv (?:after (?:subtracting |removing |deducting )?|less |minus |net of )(?:all )?refunds?\b","net gmv",text)
    text = re.sub(r"^(?:among|of|out of) (?:the )?(night|day)s?(?: orders)? (.+?), what (fraction|share|proportion|percentage) of (.+?) orders (came|come|originated) ",
                  r"what \3 of \4 \1 orders \2 \5 ",text)
    # Normalize order nouns before the classifier AND the reference parser.
    text = re.sub(r"\bdeliveries\b","orders",text)
    text = re.sub(r"\brepeat rate (?:among|of|for) (night|day) (?:customers|users|buyers)\b",r"\1 repeat rate",text)
    text = re.sub(r"\bacross (?=(?:the )?(?:last|past|latest) )","during ",text)
    text = re.sub(r"\b(?:after|past|beyond) (?:the |their )?deadline\b","late",text)
    text = re.sub(r"\b(orders? (?:were |are )?)(?:completed|fulfilled|booked|recorded|logged|received|processed)(?= (?:in|during|since|at|from|by|for|last)\b|[?.]?$)",r"\1placed",text)
    text = re.sub(r"\b(?:record|register|log|see)(?:ed)?(?= (?:during|in|over|since|last|for)\b|[?.]?$)","",text)
    text = re.sub(r"\b(?:originated|originating|originates|stemmed|coming) (?:from|in)\b","came from",text)
    text = re.sub(r"\b(?:came in|showed up|ran) (late|early)\b",r"arrived \1",text)
    text = re.sub(r"\b(?:after|past|beyond) (?:the |their )?(?:promised|scheduled) (?:time|deadline|window|eta)\b","late",text)
    text = re.sub(r"\b(?:before|ahead of) (?:the |their )?(?:promised|scheduled) (?:time|deadline|window|eta)\b","early",text)
    text = re.sub(r"\b(?:took|taking|took exactly) (?:strictly )?(?=(?:less than|under|more than|over|at least|at most|exactly) )","delivered in ",text)
    text = re.sub(r"\b(?:after|from) (?:order )?placement\b","",text)
    text = re.sub(r"\b(?:not|never) (?:delivered|arriving|arrived) (on[- ]time|early|late)\b",r"not \1",text)
    text = re.sub(r"\b(?:missed|breached|overshot) (?:their |the )?(?:promised |agreed )?delivery (?:window|deadline|target)\b","were late",text)
    text = re.sub(r"\b(?:were )?sold (?:at|with) (?:a )?discount\b","were discounted",text)
    text = re.sub(r"\b(?:more than|over) (10|15|ten|fifteen) minutes after (?:they were |being )?placed\b",r"after \1 minutes",text)
    text = re.sub(r"\bnet contribution per ((?:night |day )?order)\b",r"contribution margin per \1",text)
    text = re.sub(r"\b(?:largest|highest|biggest) (?:absolute |total )?loss (?:on|from|for)\b","lowest total margin for",text)
    definitions = [
        (r"net gmv", r"gmv (?:minus|-) refunds"),
        (r"average order value", "gmv"),
        (r"on[- ]time(?: %| percentage| rate)?", r"delivered within (?:the )?promised minutes"),
        (r"refund rate", r"refunded gmv as (?:%|percent) of gmv"),
        (r"contribution margin per order", r"net revenue after discounts,? minus rider(?: cost)?, packaging and night store costs?(?:,? including store[- ]nights with no orders)?"),
    ]
    for metric, gloss in definitions:
        text = re.sub(rf"\b({metric}(?: for (?:night|day) and (?:for )?(?:night|day) orders since launch)?) \({gloss}\)", r"\1", text)
    text = re.sub(r"\b(share|percentage|fraction|proportion) of (.+) \(%\)(?=[?.]?$)",r"\1 of \2",text)
    text = re.sub(r"\b(night|day)(?: orders)? and (?:of |for )?(day|night) orders\b",r"\1 and \2 orders",text)
    text = re.sub(r"\b(night|day) repeat rate: of customers with (?:at least one|a) \1 order( since launch)?, what (?:%|percent) placed (?:2|two) or more\b",r"\1 repeat rate\2",text)
    text = " ".join(text.split())
    text = re.sub(r"\bby city( since launch)?[.,?]? rank(?: the cities|ed)\b",r"by city\1 ranked",text)
    text = re.sub(r"\b(?:over |across |during )?all (?:16|sixteen) weeks\b","all 16 weeks",text)
    text = re.sub(r"\b(?:after cleaning|after data cleaning|cleaned)\b","",text)
    return " ".join(text.split())


def _numeric_plan(con, text):
    """Handle a legacy order-count comparison for extended Python queries."""
    if re.search(r"\b(?:outnumber(?:ed)?|exceeded?|more orders? .* than)\b",text) and "orders" in text:
        operands = re.findall(r"\b("+"|".join(CITY_WORDS.values())+r")\b",text)
        if len(operands)!=2 or len(re.findall(r"\bweeks?\b",text))>1:
            raise ValueError("Use two cities and a shared week or range.")
        cleaned = re.sub(r"\b(?:outnumber(?:ed)?|exceeded?|those|more|than|by how many|and by how many|and if so)\b", " ", text)
        cleaned = re.sub(r"\b("+"|".join(CITY_WORDS.values())+r")\b"," ",cleaned)
        vals=[]
        if re.search(r"\b(?:gmv|customers|users|buyers|aov|percent|share|margin|per)\b",cleaned):
            raise ValueError("Use a common order outcome and one shared time window.")
        for city in operands:
            query="how many "+cleaned+" in "+city
            plan=_condition_plan(query)
            reply=execute(con,plan) if plan else _answer(con,query)
            if not reply.understood or not re.match(r"^\*\*[\d,]+\*\*",reply.text):
                raise ValueError("Ask for order counts in two cities with a shared selection.")
            vals.append(int(reply.text.split("**")[1].replace(",","")))
        return Answer(f"**{vals[0]-vals[1]:,}** · {operands[0].title()} ({vals[0]:,}) minus {operands[1].title()} ({vals[1]:,})")
    return None


def common_result(result):
    """Render the same numeric results, denominator and population in both UIs."""
    return Answer(result['text'].replace('\n','  \n')+'\n\n'+result['detail'])


def dashboard_answer(con, question: str) -> Answer:
    return resolve_result(con, question, shared_query.query(question))


def resolve_result(con, question, result):
    """Apply identical validation and fallbacks to single and batch queries."""
    if result and result.get("metric") == "report":
        result = None
    if result and result['ok']:
        return common_result(result)
    if result and 'unavailable' in result:
        fallback = answer(con, question, shared=False)
        return replace(fallback, text='Shared calculator unavailable ('+result['unavailable']+'). Using Python only.\n\n'+fallback.text)
    # A failed price or quantile binding must not turn into an ordinary count
    # or an average. Python handles additional cohort, store and report queries.
    if result and (_distribution(question) or re.search(r'\d:\d', question)):
        return Answer(result['text'],understood=False)
    extended=answer(con, question, shared=False)
    if result and not extended.understood:
        return Answer(result['text']+'\n\n'+extended.text,understood=False)
    return extended


def _distribution(question):
    if re.search(r"\b(?:minutes?|delivery (?:time|duration)|delivery fees?)\b",question,re.I):
        return False
    return re.search(r"₹|\b(?:median|quartile|percentile|p\d+|inr|rupees|rs\.?)\b",question,re.I)


def answer(con, question: str, *, shared=True) -> Answer:
    if shared and _distribution(question):
        result=shared_query.query(question)
        if result and result['ok']:
            return common_result(result)
    if question=="ambiguous followup":
        return _refuse("The previous question had multiple matching filters. Please specify which one to replace.")
    if not question.strip():
        return _refuse("Please type a question.")
    normalized = " ".join(question.lower().replace("’","'").split())
    # Explicit question numbers retrieve the published snapshot and its source SQL.
    # A question with any other words must pass through the normal planner.
    if match := re.fullmatch(r"(?:show (?:me )?)?q(?:uestion)?\s*(1[0-2]|[1-9])[?.]?", normalized):
        number = int(match[1])
        table = (TABLES.parent / "answer_table.md").read_text()
        section = table.split(f"## Q{number}. ",1)[1].split("## Q",1)[0]
        body, sql = section.split("```sql",1)
        return Answer(f"**Q{number}. {body.strip().splitlines()[0]}**\n\n"+body.split("\n",1)[1],sql=sql.split("```")[0].strip())
    prepared = _business_terms(normalized)
    # Bind conditions on intact clauses. Canonical phrases from the language
    # model pass through the same compiler and plan validation.
    interpretations = ()
    try:
        numeric = _numeric_plan(con, prepared)
        if numeric is not None:
            return numeric
        plan = _condition_plan(prepared)
        if plan is None:
            canonical, interpretations = language.interpret_phrases(prepared)
            if interpretations:
                operators = r"\b(?:and|or|nor|neither|without|not)\b"
                if re.findall(operators,canonical)!=re.findall(operators,prepared.replace("on or before","by")):
                    raise ValueError("Please separate your conditions with AND or OR and spell out each exclusion.")
                plan = _condition_plan(canonical)
        if plan is not None:
            return replace(execute(con,plan),interpretations=interpretations)
        if re.fullmatch(r"(?:did|does|can) (?:charging no fee|free delivery|the (?:fee )?waiver) (?:cause users to |help users )?(?:form|build|create|drive) (?:a )?(?:lasting |long.term )?habit\??",canonical):
            habit = _scalars()["experiment_novelty"]["both_late"]
            result = Answer(f"**No evidence of a lasting habit from the fee waiver.** In both final weeks, {habit['treatment']:.2%} of all free-delivery users and {habit['control']:.2%} of controls ordered at night. Both groups had access. Eight weeks cannot establish persistence after withdrawal. See Experiment.")
        else:
            result = _answer(con,canonical)
    except ValueError as exc:
        return _refuse(str(exc))
    return replace(result,interpretations=interpretations)


def _answer(con,question):
    question = re.sub(r"(?i)per (night|day) order\b", r"per order at \1", question)
    limit = re.search(r"(?i)\b(?:top|bottom) (\d+) (?:stores|cities|weeks)\b", question)
    question = re.sub(r"(?i)\bnight (?:order )?share(?= by|$|[?])", "percent of orders at night", question)
    reader = _Reader(question)
    if re.search(r"\d+:\d+",question):
        return _refuse("Use whole hours, such as between 11 PM and 2 AM. Minute-level order times are unavailable.")
    if reader.has(r"both weeks? \d+") and reader.has(r"\b(?:night|day) (?:users|buyers|customers)\b.*\b(?:day|night) orders?"):
        return _refuse("Specify one order period for both weeks.")
    if reader.has(r"(?:by|per|each|which) hours?(?! bands?)"):
        return _refuse("I group by hour band. Try orders by hour band.")
    if pair := reader.take(r"both weeks? (\d+) and (?:week )?(\d+)"):
        w1,w2=sorted(map(int,pair.groups()))
        cities = _cities(reader)
        arm = "control" if reader.take("control") else "free_delivery" if reader.take("free delivery") else None
        period = "night" if reader.take("night") else "day" if reader.take("day") else "all"
        reader.take_all("group|orders?")
        reader.text = " ".join(reader.text.replace("|"," ").split())
        if (not reader.take("how many (?:assigned |active )?(?:customers|users|buyers)") or reader.unknown()
                or not m.LAUNCH_WEEK<=w1<w2<=m.LAST_WEEK or len(cities)>1):
            return _refuse("Specify two distinct launch weeks and one buyer period.")
        return execute(con,ip.Plan("intersection",ip.Population(m.Filters(tuple(cities) or m.CITIES,weeks=(w1,w2),group=arm),period)))
    if reader.has(r"weeks? (\d+) and (\d+)"):
        return _refuse("Use a continuous range such as weeks 9 to 12.")
    if reader.has(r"night percent of orders"):
        reader.text = reader.text.replace("night percent of orders", "percent of orders at night")
    if reader.has(r"percent of (?:all )?(?:(?:night|day) )?refunds?\b(?! amount)"):
        return _refuse("Do you mean refunded orders (count) or refund amount (rupees)?")
    if reader.has(r"percent of (?:all )?assigned") and reader.has(r"weeks?|before launch|pre[- ]launch") and not reader.has("night|day"):
        return _refuse("Assignment is fixed across weeks 9–16. Ask about assigned users over the full launch window.")
    if reader.has(r"before launch|pre[- ]launch") and reader.has("since launch"):
        return _refuse("Choose a single time window.")
    if reader.has(r"orders? .*?(?:repeat|returning) (?:night|day) (?:users|customers|buyers)") or re.search(r"orders? .*?(?:repeat|returning) (?:night|day) (?:users|customers|buyers)", reader.original):
        return _refuse("Specify night orders from repeat buyers or all orders from night buyers.")
    intent = replace(ip.Intent.read(reader.text),network=reader.network)
    try:
        if special := structured_population(con, reader, intent):
            return special
    except ValueError as exc:
        return _refuse(str(exc))
    if reader.has("customer spend|spend per customer"):
        return _refuse("Do you mean GMV or net GMV? I can show total GMV from repeat buyers or their AOV.")
    if reader.has("percent of") and reader.has("night") and reader.has("day") and not reader.has(r"(?:night|day) (?:and|vs|versus) (?:day|night)"):
        return _refuse("Night and day are mutually exclusive. Ask for a comparison by period.")
    people = r"(?:buyers|users|customers)"
    if reader.has(rf"percent of (?:all )?(?:(?:night|day|repeat|active|assigned|control|free delivery) )*{people}"):
        if reader.has(r"refunded|refunds?|on[- ]time|under 10 minutes|within 10 minutes|discounted|delivered"):
            return _refuse("Service outcomes are available per order. I cannot identify distinct affected buyers.")
        if reader.has(rf"percent of (?:all )?repeat {people}"):
            return _refuse("Ask for the repeat rate within one selected population. I cannot split a preselected repeat cohort.")
    if reader.has(r"orders? .*?(?:night|day) (?:buyers|users|customers)") and not reader.has(r"repeat (?:buyers|users|customers)"):
        return _refuse("For a cohort, ask how many day orders or total orders night buyers placed since launch.")
    # A modifier on the buyer describes whose orders to count, not a second unit.
    if reader.has("orders?"):
        reader.text = re.sub(r"\borders did (?:the )?(free delivery|control)(?: group)? (?:customers|users|buyers) place\b", r"orders were from \1 group", reader.text)
        reader.text = re.sub(r"\b(free delivery|control)(?: group)? (?:customers|users|buyers)\b", r"\1 group", reader.text)
    repeat_volume = reader.has(r"orders?.*\brepeat (?:buyers|customers|users)\b")
    subsequent = reader.has(r"(?:subsequent|repeat) orders?\b|orders? after (?:the |their )?first\b")
    if repeat_volume and re.search(r"\borders\b.*\b(?:returning|repeat) (?:night|day) (?:customers|users|buyers)\b", reader.original):
        return _refuse("Specify the order period first, for example ‘night orders by repeat buyers’.")
    if repeat_volume and reader.has(r"percent of (?:all )?(?:night |day )?orders? (?:from|by) repeat .* (?:were|are|came)"):
        return _refuse("Specify the buyer cohort separately from the share breakdown.")
    if repeat_volume:
        if reader.has(r"percent of .*repeat (?:buyers|users|customers).* orders") or reader.has(r"orders? (?:that|which) .*repeat"):
            return _refuse("Ask for orders placed by repeat buyers within one selection.")
        reader.take_all(r"repeat (?:buyers|customers|users)")
    if subsequent:
        reader.take_all(r"subsequent|repeat|after (?:the |their )?first")
    if reader.has(r"(?:percent of (?:assigned )?(?:users|customers|buyers).*orders?|orders?.*percent of (?:customers|users|buyers))"):
        return _refuse("For both denominators ask ‘What percent of users placed a night order?’")
    if topic := _topic(reader):
        unknown = reader.unknown()
        if unknown:
            return _refuse(f"I did not understand: **{', '.join(unknown)}**.")
        return execute(con,topic) if isinstance(topic,ip.Plan) else topic

    refund_adjusted = bool(reader.take("after refunds|net of refunds")) if reader.has("margin") else False
    before_store = bool(reader.take(r"(?:before|excluding) (?:the )?(?:night )?store costs?"))
    raw_scope = reader.text
    weeks = _weeks(reader)
    if not (m.FIRST_WEEK <= weeks[0] <= weeks[1] <= m.LAST_WEEK):
        return _refuse("The data covers weeks 1 to 16 (3 August to 22 November 2026). Night delivery began in week 9.")
    if reader.has(r"per (?:night|day|hour)(?! orders?)|nightly|daily|per (?:week|store) per"):
        return _refuse("I report totals and per-order figures, not averages per night or day.")
    # "percent of night orders in Mumbai": the words after "of" are the whole, the rest is the part.
    whole_text = intent.denominator
    if reader.has("day") and reader.has("night") and reader.has("customers|users|buyers") and reader.has("orders"):
        return _refuse("For a buyer cohort, ask ‘How many day orders did night customers place?’")
    refund_mix = intent.subset == "refunded_orders" and bool(re.fullmatch(
        r"(?:complete|partial) reimbursement(?: by (?:city|week|group))?",intent.predicate))
    if refund_mix:
        reader.take("refunded")
        intent = replace(intent,subset=None)
    if intent.subset and not reader.has(r"night|day|morning|evening|afternoon|free|control|by|from|in|weekly|each|per"):
        return _refuse("Which part of that total do you want? Try the share placed at night.")
    if intent.subset:
        if sum(bool(reader.has(p)) for p in ("complete reimbursement","partial reimbursement","ahead of promise","promise equality","refunded", "on[- ]time", "within 10 minutes", "under 10 minutes", "late", "discounted", "under 15 minutes", "within 15 minutes")) > 1:
            return _refuse("I cannot measure the intersection of two service outcomes.")
        reader.take_all(r"percent of|complete reimbursement|partial reimbursement|ahead of promise|promise equality|unrefunded|undiscounted|double adjustment|refunded|on[- ]time|under 10 minutes|within 10 minutes|late|discounted|under 15 minutes|within 15 minutes")
        reader.take_all("occurred|happened")
    ranks = {name: reader.has(words) for name, words in RANK_WORDS.items()}
    losing = reader.has(r"lose|loses|losing|lost|burn|burns|burning|loss")
    counting_refunds = reader.has(r"(?:how many|number of|count of) (?:night |day )?(?:orders? (?:were |are |get |got )?)?refund(?:s|ed)?")
    if reader.has(r"orders per (?:user|customer)") and reader.has(r"free|control|experiment"):
        return _refuse("For both arms including nonbuyers, ask for night orders per assigned user.")
    if reader.has(r"per (?:customer|user|buyer)") and not reader.has(r"orders per (?:customer|user|buyer)"):
        return _refuse("Specify orders per customer or GMV per active buyer.")
    paired = re.search(r"\b(gmv|sales|revenue|aov|margin|refunds?|repeat rate|on-time) and (?:night |day )?orders?\b"
                       r"|\borders? and (?:the )?(gmv|sales|revenue|aov|margin|refunds?|repeat rate|on-time)\b", reader.text)
    paired = paired or reader.has(r"(?:gmv|orders?|margin|aov|sales|revenue|refunds?) and (?:customers|buyers|users)|(?:customers|buyers|users) and (?:gmv|orders?|margin|aov|sales|revenue|refunds?)")
    wants_count = reader.has(r"how many|number of|count of")
    if reader.has(r"(?:most|fewest) (?:[a-z-]+ ){0,3}orders") and not reader.has("percent|rate"):
        wants_count = True
    affected_orders = reader.has(r"refunded|refunds?") and reader.has(r"orders?") and not reader.has(r"gmv|refund rate|total refunds?|amount")
    money_refund = reader.has(r"percent of (?:all |total )?(?:(?:night|day) )?gmv .*?refunded") and not reader.has("orders?")
    if money_refund:
        reader.take_all("refunded|gmv")
    dims = [name for name, words in DIMENSION_WORDS if reader.take(words)]
    chosen = [name for name, words in METRIC_WORDS if reader.take(words)]
    if money_refund:
        chosen.append("refund_rate")
    for _, words in METRIC_WORDS:
        reader.take_all(words)
    exclusion = reader.take(r"(?:outside|excluding|except|other than|apart from) (?:the city of )?("+"|".join(CITY_WORDS.values())+")")
    cities = tuple(_cities(reader))
    if exclusion:
        if "margin_per_order" in chosen and "per order" not in raw_scope and "total" not in raw_scope:
            return _refuse("Specify total margin or margin per order for the remaining cities.")
        if cities or reader.has("percent") or reader.has("by city|which city"):
            return _refuse("Use a single excluded city for a pooled measure.")
        cities = tuple(c for c,pattern in CITY_WORDS.items() if not re.fullmatch(pattern,exclusion[1]))
    group = "free_delivery" if reader.take(r"free(?:[- ]delivery)?(?: group)?") else "control" if reader.take(r"control(?: group)?") else None
    bands = [band for band, words in BAND_WORDS.items() if reader.take(words)]
    night = bool(reader.take(r"night(?:s|time)?"))
    day = bool(reader.take(r"day(?:s|time)?"))
    comparing = bool(reader.take(COMPARE_WORDS))
    percent = bool(reader.take(r"percent"))
    average = bool(reader.take(r"average|mean|typical"))
    total = bool(reader.take(r"total|sum of|combined"))
    count = bool(reader.take(r"number of|count of"))
    for words in RANK_WORDS.values():
        reader.take_all(words)
    reader.take_all(r"group|than|positive|too")

    if unknown := reader.unknown():
        hint = " I work in weeks, not months or dates." if re.search(r"august|september|october|november|december|month|yesterday|today", " ".join(unknown)) else ""
        return _refuse(f"I did not understand: **{', '.join(unknown)}**.{hint}")
    if not chosen:
        return _refuse("I could not tell which number you want.")
    if night and day and "period" not in dims:
        dims.append("period")
    if "period" in dims:
        night = day = False
    if comparing and not dims and len(cities) > 1:
        dims.append("city")
    elif comparing and not dims and (night or day):  # "Is AOV higher at night?" needs both sides
        dims, night, day = ["period"], False, False
    elif comparing and not dims and len(cities) < 2:
        return _refuse("I need two things to compare, such as night and day, or two cities.")
    if len(cities) > 1 and not dims and not (percent or total or exclusion):
        dims.append("city")
    if len(dims) > 1:
        return _refuse("I can split by one thing at a time. Try one of: " + ", ".join(m.DIMENSIONS[d][0].lower() for d in dims) + ".")
    if counting_refunds and not affected_orders:
        return _refuse("I report the value of refunds and the refund rate, not the number of refunds.")

    # "orders" and "customers" usually describe the metric ("margin on night orders"), so a more specific metric wins.
    named = {"margin_total" if c == "margin_per_order" and "margin_total" in chosen else c for c in chosen} - {"orders", "customers"}
    if len(named) > 1 or paired:
        return _refuse("I can answer one number at a time. Please ask about each separately.")
    metric = named.pop() if named else chosen[-1] if percent and "orders" in chosen else chosen[0]
    by = dims[0] if dims else None
    if by == "group":
        group = None

    if repeat_volume or subsequent:
        if metric != "orders" or intent.subset or (repeat_volume and subsequent) or average or comparing:
            return _refuse("Choose a single repeat-order measure.")
        metric = ("repeat_share" if percent else "repeat_volume") if repeat_volume else ("subsequent_share" if percent else "subsequent")
    elif intent.subset:
        if metric != "orders":
            return _refuse("Ask for one share at a time.")
        metric, percent = intent.subset, True
    elif set(chosen) == {"orders","customers"}:
        if not intent.unit:
            return _refuse("Do you want order volume or distinct buyers?")
        metric = intent.unit
    if intent.unit == "customers" and metric == "orders":
        return _refuse("Specify the buyer population.")
    if affected_orders and metric in ("refund_amount", "refund_rate"):
        if wants_count or (not percent and metric == "refund_amount" and "refunded" in reader.original):
            metric = "refunded_orders"
        elif percent or metric == "refund_rate":
            metric = "refund_incidence"
        else:
            return _refuse("Specify refunded orders, total refunds or refund rate by GMV.")
    if metric in ("promise_rate","early_rate","partial_rate","full_rate","full_price_rate","no_refund_rate","refund_discount_rate","joint_rate","exact_rate","over15_rate","over10_rate","under_rate", "late_rate", "discounted_rate", "strict15_rate", "fifteen_rate"):
        if intent.unit == "customers" or "customers" in chosen:
            return _refuse("Only order counts are available for this outcome.")
        if wants_count:
            metric = RATIOS[metric][0]
    if refund_mix:
        if metric not in ("full_rate","partial_rate"):
            return _refuse("Choose full or partial refunds among refunded orders.")
        metric = "full_mix" if metric=="full_rate" else "partial_mix"
    if metric == "ten_rate" and wants_count:
        metric = "within_ten"
    if intent.unit == "customers" and metric in ("on_time","ten_rate","refunded_orders","refund_amount"):
        return _refuse("I can count affected orders only. Do you want that instead?")
    if metric == "on_time" and wants_count:
        metric = "on_time_count"
    if metric == "margin_per_order" and total:
        metric = "margin_total"
    if metric == "margin_per_order" and percent:
        metric = "margin_pct"
    if wants_count and metric not in COUNTS and metric != "orders_per_customer":
        return _refuse("Please specify a countable quantity such as orders or customers.")
    # Words that change the calculation must fit the metric.
    if metric in ("repeat_customers", "repeat_rate") and "orders" in chosen and intent.unit != "customers" and "repeat rate" not in question.lower():
        return _refuse("Specify repeat buyers, orders by repeat buyers or repeat orders.")
    if percent and metric == "repeat_customers":
        metric = "repeat_rate"
    if average and metric in ("orders", "customers", "gmv", "net_revenue", "net_gmv", "margin_total", "refund_amount", "repeat_customers"):
        return _refuse(f"I can give the total for {m.METRICS[metric].lower()}, but not an average. For the average order, ask for AOV.")
    if total and metric in RATES:
        return _refuse(f"{m.METRICS[metric]} is a rate, so it has no total.")
    if count and metric not in COUNTS and metric != "orders_per_customer":
        return _refuse("I can count orders and customers only.")
    share = percent and metric not in RATES
    if share and metric not in CAN_BE_SHARED:
        return _refuse(f"I cannot give {m.METRICS[metric].lower()} as a percent of a total.")

    day_bands = tuple(b for b in m.BANDS if b != m.NIGHT_BAND)
    band_filter = tuple(bands) or ((m.NIGHT_BAND,) if night else day_bands if day else m.BANDS)
    if night and bands:
        return _refuse("Select a single hour band or compare by hour band.")
    if before_store and not metric.startswith("margin"):
        return _refuse("Store cost applies to contribution margin.")
    filters = m.Filters(cities=cities or m.CITIES, bands=band_filter, weeks=weeks, group=group, before_store=before_store)
    if share and ((len(cities)>1 and not total) or len(bands)+int(night)>1):
        return _refuse("Choose one slice or ask for a breakdown by city or hour band.")
    direction = None
    if any(ranks.values()) or losing:
        low_good = metric in LOW_IS_GOOD
        direction = "low" if (ranks["low"] or losing or (ranks["best"] and low_good)
                              or (ranks["worst"] and not low_good)) else "high"
    if limit and int(limit[1]) < 1:
        return _refuse("Choose a positive ranking limit.")
    ratio = RATIOS.get(metric) if percent else None
    scope_plan = ip.Scope(raw_scope,whole_text,filters,by,"|".join(CITY_WORDS.values()),intent.network)
    try:
        plan, relax = scope_plan.compile(metric,share,ratio if ratio and ratio[1] in ("orders","gmv") else None,
                                         direction,int(limit[1]) if limit else None,day_base=bool(day and bands))
    except ValueError as exc:
        return _refuse(str(exc))
    metric, reference = plan.metric, plan.base_metric
    share = reference is not None
    name = m.METRICS[metric]
    band_name = ", ".join(bands) if bands else "Night" if band_filter == (m.NIGHT_BAND,) else "Day" if day else ", ".join(band_filter)
    scope = [band_name if band_filter != m.BANDS else "All hours", ", ".join(cities) if cities else "all cities",
             f"weeks {weeks[0]} to {weeks[1]}" if weeks[0] != weeks[1] else f"week {weeks[0]}"]
    if weeks == (m.LAUNCH_WEEK, m.LAST_WEEK):
        scope[-1] += " (since launch)"
    if group:
        scope.append(f"{m.GROUPS[group].lower()} group")

    if share and by and not relax:
        scope.append("share of selected total")
    if share:
        result = execute(con,plan)
        label = f"Percent of {name if name.isupper() or 'GMV' in name else name.lower()}"
        if reference != metric:
            label = f"{name} as a percent of all {m.METRICS[reference].lower()}"
        against = " and ".join({"band": "day hours" if day and bands else "all hours", "city": "all cities", "group": "both groups", "week": "all launch weeks"}[k] for k in relax)
        note = f"\n\n*{label} · {' · '.join(scope)}{f' · as a share of {against}' if against else ''}*"
        if result.table is None:
            # Show both valid readings when an unqualified trailing week
            # could describe either the destination or the entire population.
            if (not by and "week" in relax and len(relax)>1 and plan.denominator
                    and not re.search(r"\b(?:all|total|since launch)\b",whole_text)):
                local = replace(plan.denominator,filters=replace(plan.denominator.filters,weeks=weeks))
                within = execute(con,replace(plan,denominator=local))
                note += f"\n\nWithin the selected week window alone, the share is {within.text}."
            return replace(result, text=result.text + note)
        shown = plan.ordered(result.table)
        lead = ""
        if plan.rank and not shown.empty and pd.notna(shown.iloc[0][metric]):
            category = shown.dim.iloc[0]
            lead = f"**{'Week ' if by == 'week' else ''}{category}: {shown.iloc[0][metric]:.2f}%** "
        shown = shown.assign(**{metric: shown[metric].map(lambda x: "undefined" if pd.isna(x) else f"{x:.2f}%")}).rename(columns={"dim": m.DIMENSIONS[by][0], metric: label})
        return Answer(f"{lead}{label} by {m.DIMENSIONS[by][0].lower()}:{note}", shown.reset_index(drop=True), sql=result.sql)

    result = execute(con,plan)
    if result.data.empty:
        return Answer("No delivered orders match that. Night delivery only began in week 9.", sql=result.sql)
    if metric in {"repeat_volume", "repeat_share", "subsequent", "subsequent_share", "repeat_rate", "repeat_customers"}:
        scope.append("repeat status within each displayed selection")
    if metric == "refund_rate":
        scope.append("refunded GMV / GMV")
    if metric in ("full_mix","partial_mix") and by is None and not result.data.refunded_orders.iloc[0]:
        return Answer("No refunded orders in this selection. The percentage is undefined.",sql=result.sql)
    if metric in RATIOS and by is None:
        num, den = RATIOS[metric]
        row = result.data.iloc[0]
        fmt = ",.2f" if den == "gmv" else ",.0f"
        scope.append(f"{row[num]:{fmt}} / {row[den]:{fmt}}")
    if metric == "gmv_per_buyer":
        scope.append("gross basket value / distinct purchasing customers")
    if metric in ("early_count","early_rate"):
        scope.append("strictly before the promised minute")
    if metric in ("full_mix","partial_mix","full_rate","full_refunds","partial_rate","partial_refunds"):
        scope.append("full means refunded GMV equals original GMV")
    if metric == "orders_per_customer":
        scope.append("buyers only")
    if metric == "net_revenue":
        scope.append("22% × (GMV − discounts) + fees")
    if refund_adjusted:
        if metric not in ("margin_per_order","margin_total"):
            return _refuse("Use total margin or margin per order for the refund sensitivity.")
        scale = "orders" if metric=="margin_per_order" else "1"
        rate = m.SETTINGS["gross"]
        adjusted = result.data.copy()
        adjusted[metric] -= rate * adjusted.refund_amount / (adjusted.orders if scale=="orders" else 1)
        sql = f"SELECT * REPLACE ({metric} - {rate} * refund_amount / {scale} AS {metric}) FROM ({result.sql})"
        result = replace(result,data=adjusted,sql=sql)
        scope.append("sensitivity deducting 22% of refunded GMV")
    if metric.startswith("margin"):
        scope.append("after store cost" if result.store_cost_included else "before store cost" if before_store else "before store cost, which cannot be split by group")
    note = f"\n\n*{name} · {' · '.join(scope)}*"
    if by is None:
        value = result.data[metric].iloc[0]
        precision = f" · ₹{value:,.2f}" if metric in ("net_gmv","gmv") else ""
        return Answer(f"**{m.show(metric, value)}**{precision}{note}", metric=metric, sql=result.sql,plan=plan if not refund_adjusted else None)

    data = result.data[["dim", metric]].copy()
    if metric in RATIOS:
        num, den = RATIOS[metric]
        data["Numerator"] = result.data[num]
        data["Denominator"] = result.data[den]
    lead = ""
    data = plan.ordered(data)
    if plan.rank:
        first = data.iloc[0]
        lead = f"**{'Week ' if by == 'week' else ''}{data['dim'].iloc[0]}: {m.show(metric, first[metric])}**"
    shown = data.rename(columns={"dim": m.DIMENSIONS[by][0], metric: name}).reset_index(drop=True)
    return Answer((lead or f"{name} by {m.DIMENSIONS[by][0].lower()}:") + note, shown, metric, by, result.sql,plan=plan if not refund_adjusted else None)
