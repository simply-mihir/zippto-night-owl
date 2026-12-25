"""Typed query plans. A buyer qualification never becomes an order-time predicate."""
from dataclasses import dataclass, replace
import re

import pandas as pd
import metrics as m
from conditions import Expression


@dataclass(frozen=True)
class Population:
    filters: m.Filters
    buyers: str = "active"
    hours: tuple[int,int] | None = None
    # Fixed qualification window for the precomputed behavioural cohorts.
    qualification: tuple[int, int] = (m.LAUNCH_WEEK, m.LAST_WEEK)


@dataclass(frozen=True)
class Plan:
    metric: str
    numerator: Population
    denominator: Population | None = None
    base_metric: str | None = None
    split: str | None = None
    rank: str | None = None
    limit: int | None = None
    local_hours: bool = False
    outcome: Expression | None = None
    reference: Expression | None = None

    def validate(self):
        """An order share is meaningful only when its selection belongs to its base."""
        if self.denominator and self.outcome is not None:
            part, base = self.numerator.filters, self.denominator.filters
            if not (set(part.cities)<=set(base.cities) and set(part.bands)<=set(base.bands)
                    and base.weeks[0]<=part.weeks[0]<=part.weeks[1]<=base.weeks[1]
                    and base.group in (None,part.group)):
                raise ValueError("The selected orders must fall inside the reference population.")
        return self

    def ordered(self, frame):
        if self.rank or self.split != "week":
            frame = frame.sort_values(self.metric, ascending=self.rank == "low", kind="stable")
        return frame.head(self.limit) if self.limit else frame


WINDOW = (m.LAUNCH_WEEK, m.LAST_WEEK)


@dataclass(frozen=True)
class Intent:
    """Resolve the unit and the reference population before removing metric words."""
    unit: str | None
    subset: str | None
    denominator: str
    predicate: str = ""
    network: bool = False

    @staticmethod
    def buyer_base(text):
        tail = text.partition("percent of ")[2]
        return re.split(r"\b(?:made|placed|had|ordered|shopped|never|did not)\b",tail,1)[0]

    @classmethod
    def read(cls, text):
        head = re.search(r"(?:how many|count of|number of) (?:[a-z-]+ )*?(orders?|deliveries|users?|buyers?|customers?)\b", text)
        unit = None if not head else ("orders" if head[1].startswith(("order","deliver")) else "customers")
        part = re.search(r"percent of (.+?) (?:were|are|is|was|came|come|occurred|happened|did)\b", text)
        # A fragment such as "share of refunded orders by city" has
        # no linking verb. Only a modifier before the head noun belongs
        # to its reference set. Trailing outcomes describe incidence.
        fragment = re.search(r"percent of (.+?\borders?)\b", text)
        noun = re.search(r"percent of (.*?)(?: (?:in|from|at|by) |$)",text)
        base = part[1] if part else fragment[1] if fragment else noun[1] if noun else ""
        subset = None
        if re.search(r"\borders?\b", base):
            if "ahead of promise" in base:
                subset = "early_count"
            elif "promise equality" in base:
                subset = "exact_promise"
            elif "complete reimbursement" in base:
                subset = "full_refunds"
            elif "partial reimbursement" in base:
                subset = "partial_refunds"
            elif "unrefunded" in base:
                subset = "no_refund"
            elif "undiscounted" in base:
                subset = "full_price"
            elif "double adjustment" in base:
                subset = "refund_discount"
            elif "refunded" in base:
                subset = "refunded_orders"
            elif re.search("on[- ]time",base):
                subset = "on_time_count"
            elif re.search(r"\blate (?:night |day )?orders?\b",base):
                subset = "late_count"
            elif "discounted" in base:
                subset = "discounted_count"
            elif "under 15 minutes" in base:
                subset = "strict15_count"
            elif "within 15 minutes" in base:
                subset = "fifteen_count"
            elif "under 10 minutes" in base:
                subset = "under_ten"
            elif "within 10 minutes" in base:
                subset = "within_ten"
        predicate = text[part.end():].strip() if part else ""
        # "percentage of late orders in X" normally asks for local incidence.
        # A verb, "of all", a destination, or an explicit distribution instead
        # selects an outcome-defined base ("of late orders, how many came from X").
        if subset and not part and not re.search(r"\b(?:all|total)\b",base):
            tail = text[fragment.end():] if fragment else ""
            ranking = re.search(r"\b(?:worst|best|highest|lowest|largest|smallest|biggest|top|bottom|most|least)\b",text)
            location = re.search(r"\b(?:in|during|for|among|within)\b",tail)
            distribution = re.search(r"\b(?:from|came|occurred|happened|placed|by)\b",tail)
            if (ranking or location) and not distribution:
                subset = None
        return cls(unit, subset, base, predicate)


@dataclass(frozen=True)
class Scope:
    """Only constraints outside the reference phrase can narrow the numerator."""
    text: str
    whole: str
    filters: m.Filters
    split: str | None
    city_pattern: str

    network: bool = False
    predicate: str | None = None

    def project(self, *, incidence=False, cohort=False, day_base=False):
        f = self.filters
        prefix = self.text.partition("percent of ")[0]
        fixed = prefix + " " + self.whole
        joint = self.network or bool(re.search(r"\b(?:all|total)\b", self.whole))
        active = {
            "band": (f.bands != m.BANDS, r"\b(?:night|day|morning|afternoon|evening)\b"),
            "city": (f.cities != m.CITIES, self.city_pattern),
            "group": (bool(f.group), r"\b(?:free|control)\b"),
        }
        axes = [key for key,(used,pattern) in active.items() if used and not re.search(pattern, fixed)]
        if not joint:
            # Local incidence and qualified buyer shares inherit the location and arm.
            if incidence:
                axes = []
            elif cohort:
                axes = [x for x in axes if x == "band"]
            elif axes in (["band","city"],["band","group"]) and re.search(
                    r"\b(?:at|during) (?:the )?(?:night|day) (?:in|for) ", self.text):
                axes = ["band"]
            elif axes == ["city","group"] and re.search(r"\bfrom (?:the )?(?:control|free delivery)(?: group)? in ", self.text):
                axes = ["group"]
            if len(axes)>1:
                raise ValueError("Say ‘of all orders’ for a joint share, or put the reference city or group before ‘were’.")
        fixed_week = re.search(r"\b(?:weeks? \d+|(?:past|last|latest) (?:\d+ )?weeks?)\b",fixed)
        if self.predicate is None:
            slice_week = week_is_slice(self.text, f.weeks, self.split, distribution=bool(axes) and not cohort)
        else:
            # The parser already found the reference clause. Its week is shared.
            slice_week = (joint or bool(axes)) and f.weeks[0]>=m.LAUNCH_WEEK and f.weeks!=WINDOW
        if not fixed_week and slice_week:
            axes.append("week")
        if day_base and "day" in self.whole and "band" not in axes:
            axes.append("band")
        if self.split in axes or (self.split in ("period","hour_band") and "band" in axes):
            raise ValueError("Select a different breakdown from the slice being measured.")
        base = replace(f, weeks=WINDOW if "week" in axes else f.weeks,
            bands=(m.BANDS[1:] if day_base else m.BANDS) if "band" in axes else f.bands,
            cities=m.CITIES if "city" in axes else f.cities,
            group=None if "group" in axes else f.group)
        return Population(base,"all"), tuple(axes)

    def conversion(self, period, kind, metric):
        # A purchase verb separates the assigned/active base from its destination.
        scope = replace(self, whole=Intent.buyer_base(self.text))
        ref, _ = scope.project(cohort=True)
        if kind != "active":
            ref = replace(ref,filters=replace(ref.filters,weeks=WINDOW))
        return Plan(metric,Population(self.filters,period),replace(ref,buyers=kind),"assigned",self.split)

    def compile(self, metric, share, ratio, rank, limit, day_base=False):
        denominator = reference = None
        axes = ()
        if share or ratio:
            base, axes = self.project(incidence=bool(ratio), day_base=day_base)
            if axes:
                denominator = base
                metric, reference = ratio or (metric, metric)
            elif share:
                if not self.split:
                    raise ValueError("Specify the part of the total, for example ‘percent of orders at night’.")
                reference = metric
        return Plan(metric, Population(self.filters), denominator, reference, self.split, rank, limit), axes


def predicate_boundary(text):
    """Locate the main predicate, keeping coordinated verbs inside relative clauses."""
    head = re.search(r"\borders?\b",text)
    verbs = list(re.finditer(r"\b(came|come|occurred|happened|were|are|had|received|got|arrived|was|is|made|did)\b",text))
    for match in verbs:
        if head and match.start()<head.end():
            continue
        if re.search(r"\b(?:that|which|and|or|nor|but|yet|who)\s+$",text[:match.start()]):
            continue
        return match
    return None


def week_is_slice(text, selected, by, *, distribution=False):
    """Distinguish 'of orders in week X' from 'of all orders ... in week X'."""
    if selected == (m.LAUNCH_WEEK, m.LAST_WEEK) or by == "week":
        return False
    if selected[0] < m.LAUNCH_WEEK:
        return False
    _, sep, tail = text.partition("percent of ")
    if not sep:
        return False
    pos = re.search(r"\b(?:(?:last|past|latest) (?:\d+ )?weeks?|weeks? \d+)", tail)
    if not pos:
        return False
    # Attach the window to its grammatical clause. "Placed" can be
    # attributive, as in "all orders placed in W were ...".
    link = predicate_boundary(tail)
    if link is None or pos.start() < link.start():
        return False
    reference = tail[:link.start()]
    if distribution or re.search(r"\b(?:since launch|all|total)\b",reference):
        return True
    # A bare time predicate asks what fraction occurred then. When a
    # service outcome or cohort precedes it, report the within-window rate.
    predicate = tail[link.end():pos.start()].strip()
    return bool(re.fullmatch(r"(?:(?:placed|made|delivered) )?(?:in|during|over|on)?(?: the)?",predicate))


PEOPLE = r"(?:customers?|buyers?|users?|shoppers?)"
COHORT = (rf"\b(?:(night|day|repeat) {PEOPLE}|{PEOPLE} (?:who|that|with) "
          r"(?:(?:have |had )?(?:made|placed|had|ordered|bought) )?"
          r"(?:(?:at least )?(?:an?|one|1|any) )?(night|day) orders?|"
          rf"{PEOPLE} (?:who|that) (?:(?:have|had) )?(?:ordered|bought|shopped|(?:made|placed) (?:an? |at least one )?orders?) (?:at|during|in) (?:the )?(night|day))\b")


def population_plan(text, cities, group, weeks, split, original, city_pattern, intent):
    """Parse closed-world populations before falling back to the order grammar."""
    filters = m.Filters(cities=tuple(cities) or m.CITIES, group=group, weeks=weeks)
    clean = " ".join(text.replace("|", " ").split())
    if len(cities)>1:
        if re.search(COHORT, clean) or "assigned" in clean:
            raise ValueError("Choose one city or ask for a breakdown by city.")
        return None
    clean = re.sub(r"\b(buyers|customers|users) (?:in |from )+(?=who |that )",r"\1 ",clean)
    simple = re.sub(r"\b(?:since launch|in|from|for|the|group|to|by|across|among|within)\b", "", clean)
    simple = " ".join(simple.split())
    scope = Scope(original,intent.denominator,filters,split,city_pattern,intent.network)
    if group:
        # Attach assignment to the person whether it precedes or follows
        # the noun. Leave the original denominator intact for arm shares.
        simple = re.sub(rf"\b({PEOPLE}) (?:assigned|randomized|randomised)(?= (?:who |that )?(?:ordered|placed|made|had|shopped|never|did))",r"assigned \1",simple)
    negative = re.fullmatch(rf"(?:what )?percent of (?:all )?(?:assigned )?(?:users|customers) (?:never|did not) (?:(?:place|placed|make|made|have|had) (?:a |any )?(night|day) orders?|order(?:ed)? (?:at|during) (night|day))",simple)
    if negative:
        if split or weeks[0]<m.LAUNCH_WEEK:
            raise ValueError("Select one launch window for non-purchasers.")
        period = negative[1] or negative[2]
        return scope.conversion(period,"assigned","nonconversion")
    inactive = re.fullmatch(rf"how many (?:assigned )?(?:users|customers) (?:never|did not) (?:place(?:d)? |make |made |have |had )?(?:any )?orders?",simple)
    if inactive:
        if weeks[0]<m.LAUNCH_WEEK or split:
            raise ValueError("Choose a launch window without a breakdown.")
        return Plan("inactive",Population(filters,"assigned"))
    first = re.fullmatch(rf"how many (?:assigned )?{PEOPLE} (?:made|placed|had) (?:their |a )?first (?:(night|day) )?(?:order|purchase)",simple)
    if first:
        if weeks[0]<m.LAUNCH_WEEK or split:
            raise ValueError("Select a launch window without a breakdown for first purchases.")
        return Plan("first",Population(filters,first[1] or "all"))
    # Counts over the same order window use set differences. Each active
    # buyer is in day or night, so |night only| = |active| - |day|.
    simple = re.sub(r"\b(?:at|during) (?:the )?(night|day) but no ",r"\1 but no ",simple)
    only = re.fullmatch(rf"(?:how many|number of) (?:active )?{PEOPLE} (?:who )?(?:(?:placed|made|had) a (night|day) order (?:but|and) (?:no|never placed a) (day|night) orders?|(?:ordered|shopped) only (?:at|during) (night|day)|(?:never|did not) (?:order(?:ed)? (?:at|during) (night|day)|(?:place|placed|make|made|have|had) a (night|day) order))",simple)
    if only and (only[1] or only[3] or "active" in simple or "buyers" in simple):
        if only[1] and only[1]==only[2]:
            raise ValueError("Choose two different order periods.")
        positive = only[1] or only[3]
        excluded = ("day" if positive=="night" else "night") if positive else only[4] or only[5]
        return Plan("unique",Population(filters,"only-day" if excluded=="night" else "only-night"),split=split)
    purchased = re.fullmatch(rf"(?:how many|number of|count of) (?:active |assigned )?{PEOPLE} (?:who |that )?(?:(?:made|placed|had) (?:a )?(night|day) orders?|(?:ordered|shopped) (?:at|during) (night|day))",simple)
    repeated = re.fullmatch(rf"(?:how many|number of) (night|day) {PEOPLE} (?:ordered|bought|shopped) again (?:at|during) \1",simple)
    twice = re.fullmatch(rf"(?:how many|number of) (?:active |assigned )?{PEOPLE} (?:made|placed|had) (?:at least (?:two|2)|(?:two|2) or more) (night|day) orders",simple)
    if twice:
        return Plan("repeat_customers",Population(filters,twice[1]),split=split)
    if purchased or repeated:
        period = (purchased[1] or purchased[2]) if purchased else repeated[1]
        return Plan("repeat_customers" if repeated else "unique",Population(filters,period),split=split)
    both = rf"(?:how many|number of) {PEOPLE} (?:made|placed|ordered) (?:orders? )?(?:at |during )?(?:both )?(?:a )?(night|day)(?: orders?)? and (?:a )?(night|day)(?: orders?)?"
    pair = re.fullmatch(both,simple.replace("how many active ","how many "))
    conversion = re.fullmatch(rf"(?:what (?:is |was )?)?night conversion(?: rate)?(?: assigned)?(?: {PEOPLE})?",simple)
    never = re.fullmatch(rf"(?:how many|number of) (?:assigned )?{PEOPLE} (?:never|did not) (?:order(?:ed)? at night|(?:place|placed|make|made) a night order)",simple)
    converted = re.fullmatch(rf"(?:what )?percent of (?:all )?(assigned |active )?{PEOPLE} (?:made|placed|had|ordered) (?:an? night orders?|night orders?|at night)",simple)
    uptake = re.fullmatch(rf"(?:what )?percent of (?:all )?(assigned |active )?{PEOPLE} (?:who |that )?(?:(?:made|placed|had|ordered) (?:a )?(night|day) orders?|(?:ordered|shopped) (?:at|during) (night|day))",simple)
    if (uptake or conversion) and (weeks!=WINDOW or split=="week" or "day" in simple or (uptake and not converted)):
        if weeks[0]<m.LAUNCH_WEEK:
            raise ValueError("Experiment conversion is available from week 9.")
        period = (uptake[2] or uptake[3]) if uptake else "night"
        base_kind = "active" if uptake and (uptake[1]=="active " or (not uptake[1] and "buyers" in simple)) else "assigned"
        return scope.conversion(period,base_kind,"unique")
    if (pair and pair[1]!=pair[2]) or never or converted or (conversion and (cities or group or split=="city")):
        if weeks != WINDOW or split not in (None,"city","group"):
            raise ValueError("Assignment and buyer overlap cover weeks 9–16 together.")
        if pair:
            return Plan("both",Population(filters,"both"),split=split)
        if never:
            return Plan("assigned",Population(filters,"never"),split=split)
        kind = "assigned"
        if converted and converted[1] != "assigned ":
            kind = "active" if converted[1] or "buyers" in simple else "dual"
        return scope.conversion("night",kind,"assigned")
    if cities and not split and re.fullmatch(rf"(?:what )?percent of (?:all )?(?:assigned )?{PEOPLE}(?: assigned)? (?:were|are)(?: assigned)?",simple) and not re.search(city_pattern,intent.denominator):
        if not (group or "assigned" in simple):
            return None
        base, _ = scope.project()
        if group and "assigned" in intent.denominator and re.search(r"\b(?:free|control)\b",intent.denominator):
            base = Population(replace(filters,cities=m.CITIES))
        return Plan("assigned",Population(filters,"assigned"),Population(base.filters,"assigned"),"assigned")
    if re.search(r"\b(?:assigned|experiment|control|group|free delivery|treatment)\b", clean) or group or split=="group":
        clean = re.sub(r"^what (?:is|was) the number of ", "number of ", clean)
        if group and not split and re.fullmatch(r"(?:what )?percent of (?:all )?(?:assigned )?(?:users|customers) (?:were|are)(?: assigned)?", simple):
            base, _ = scope.project()
            if base.filters.group:
                raise ValueError("Name the experiment group after ‘were assigned to’.")
            return Plan("assigned", Population(filters, "assigned"), Population(base.filters,"assigned"),"assigned")
        assignment = re.fullmatch(
            rf"(?:(?:what (?:is|was) the |show |how many |number of |count of |total )?)(?:assigned |randomized |randomised )?{PEOPLE}"
            r"(?: (?:were|are|assigned|randomized|randomised|there|to|in|the|each|experiment|group|arm|for|since launch|by|overall))*", clean)
        if assignment and not re.search(r"\b(?:night|day|active)\b", clean):
            if "week" in original or weeks != (m.LAUNCH_WEEK, m.LAST_WEEK) or split not in (None,"group","city"):
                raise ValueError("Assignment is fixed for the experiment. Ask for assigned users by group or city.")
            return Plan("assigned", Population(filters, "assigned"), split=split)
    overlap = re.fullmatch(r"(?:how many|number of) (night|day) "+PEOPLE+r" (?:also )?(?:ordered|bought|shopped|placed orders?|placed a|made a) (?:(?:at|during) )?(night|day)(?: order)?",simple)
    if overlap and overlap[1]!=overlap[2]:
        return Plan("unique",Population(filters,"both"),split=split)
    if not re.search(r"\b(?:orders|gmv|sales|aov|average order value|revenue)\b", clean):
        return None
    clean = re.sub(PEOPLE+r" who (?:ordered|shopped) only (?:at|during) (?:the )?(night|day)\b",r"only-\1 buyers",clean)
    clean = re.sub(PEOPLE+r" who never (?:placed|made|had) a (night|day) order\b",r"no-\1 buyers",clean)
    clean = re.sub(PEOPLE+r" who (?:never|did not) (?:order(?:ed)?|shop(?:ped)?) (?:at|during) (?:the )?(night|day)\b",r"no-\1 buyers",clean)
    clean = re.sub(PEOPLE+r" (?:who|that|with) (?:(?:placed|made|ordered) )?(?:at least (?:2|two)|(?:2|two) or more) orders (?:that|the same|each) week\b","weekly-repeat buyers",clean)
    match = re.search(r"\b(weekly-repeat|(?:only|no)-(?:night|day)) buyers\b|"+COHORT, clean)
    if not match:
        if re.search(r"\borders\b.*\b"+PEOPLE+r" (?:who|that|with) ", clean) and not re.search(r"\brepeat\b", clean):
            raise ValueError("Please specify a supported cohort, such as night buyers or day buyers.")
        return None
    cohort = next(x for x in match.groups() if x)
    rest = (clean[:match.start()]+" "+clean[match.end():]).strip()
    if cohort == "weekly-repeat" and "week" not in original:
        raise ValueError("Specify the order week.")
    if cohort == "repeat" and not re.search(r"\b(?:aov|gmv|sales|average order value)\b", rest):
        return None
    if not re.search(r"\b(?:orders|gmv|aov|sales|revenue|average order value)\b", rest):
        return None
    if re.search(r"\b(?:repeat rate|per assigned|repeat buyers|repeat customers)\b", clean) and cohort not in ("repeat","weekly-repeat"):
        return None
    if split not in (None, "city", "week", "group"):
        raise ValueError("Buyer cohorts support city, week or experiment group breakdowns.")
    if re.search(PEOPLE+r" (?:who|that|with) (?:(?!\b(?:place|make|generate|contribute)\b).)*?(?:in|during|last) (?:the )?weeks?(?: \d+)?\b", original):
        raise ValueError("Buyer membership is measured over weeks 9–16. Put the week on the orders, e.g. ‘week 16 GMV from night buyers’.")
    if weeks[0] < m.LAUNCH_WEEK:
        raise ValueError("Buyer cohorts cover launch weeks only.")
    if re.search(r"\b(?:repeat|returning) (?:night|day) "+PEOPLE, rest):
        raise ValueError("Specify a single buyer qualification.")
    metrics = re.findall(r"\b(?:average order value|orders|gmv|sales|aov)\b", rest)
    if len(metrics) != 1:
        raise ValueError("Choose one cohort measure, such as orders, GMV or AOV.")
    metric = {"average order value":"aov","sales":"gmv"}.get(metrics[0],metrics[0])
    percent = "percent" in rest
    if (percent and metric=="aov") or ("how many" in rest and metric!="orders"):
        raise ValueError("Use order counts or GMV for cohort shares.")
    if percent and match.start() < clean.find(metrics[0]):
        raise ValueError("Specify a share of orders or GMV from a buyer cohort.")
    words = re.sub(r"\b(?:how many|number of|count of|average order value|since launch)\b"," ",rest)
    allowed = set("how what is was are were did do does show give me the which of from came generate generated contribute contributed much spent come for by at placed ordered place made make have has had in total all orders night day gmv sales aov percent during group".split())
    if set(words.split()) - allowed or {"night","day"} <= set(words.split()):
        raise ValueError("I can measure orders, AOV or GMV for a single buyer cohort. Specify the order period separately.")
    bands = m.BANDS[:1] if "night" in words.split() else m.BANDS[1:] if "day" in words.split() else m.BANDS
    selected = replace(filters,bands=bands)
    base = None
    if percent:
        base, _ = replace(scope,filters=selected).project(cohort=True)
    return Plan(metric, Population(selected, cohort), base, metric if percent else None, split)


def evaluate(plan, saved, con):
    """Evaluate only published aggregate cells. No user-provided SQL is executed."""
    f = plan.numerator.filters
    if plan.metric=="nonconversion":
        rows = saved("day_orders_cohorts")
        def size(scope):
            subset = rows[rows.city.isin(scope.cities)]
            if scope.group:
                subset = subset[subset.experiment_group==scope.group]
            return int(subset.assigned.sum())
        period = plan.numerator.buyers
        buyers = m.query(con,replace(f,bands=m.BANDS[:1] if period=="night" else m.BANDS[1:])).data
        n = size(f)-int(buyers.customers.sum())
        d = size(plan.denominator.filters)
        return (f"**{n/d:.2%}** ({n:,} / {d:,}) assigned users without a {period} order · "
                f"{', '.join(f.cities)} · {m.GROUPS.get(f.group,'both groups')} · weeks {f.weeks[0]}–{f.weeks[1]}"),None
    if plan.metric=="inactive":
        rows = saved("day_orders_cohorts")
        rows = rows[rows.city.isin(f.cities)]
        if f.group:
            rows = rows[rows.experiment_group==f.group]
        assigned = int(rows.assigned.sum())
        active = int(m.query(con,f).data.customers.sum())
        return (f"**{assigned-active:,}** inactive users ({assigned:,} assigned − {active:,} buyers) · "
                f"{', '.join(f.cities)} · {m.GROUPS.get(f.group,'both groups')} · weeks {f.weeks[0]}–{f.weeks[1]}"),None
    if plan.metric in ("unique","repeat_customers"):
        period = plan.numerator.buyers
        complement = period.startswith("only-")
        night = period in ("night","only-day")
        band = m.BANDS[:1] if night else m.BANDS[1:]
        key = "customers" if plan.metric=="unique" else "repeat_customers"
        def counts(scope):
            table = m.query(con,scope,plan.split).data
            return table.set_index("dim")[key] if not table.empty else pd.Series(dtype=float)
        values = counts(replace(f,bands=band))
        if period=="both":
            values = values.add(counts(replace(f,bands=m.BANDS[:1])),fill_value=0).subtract(counts(f),fill_value=0)
        if complement:
            values = counts(f).subtract(values,fill_value=0)
        title = ("Repeat " if key=="repeat_customers" else "") + period + " buyers"
        if period=="both":
            title = "Buyers active in both periods"
        label = f"{title} · weeks {f.weeks[0]}–{f.weeks[1]} · {', '.join(f.cities)} · {m.GROUPS.get(f.group,'both groups')}. Source: distinct buyer counts."
        if plan.denominator:
            kind = plan.denominator.buyers
            ref = plan.denominator.filters
            if kind=="active":
                totals = counts(ref)
            else:
                t = saved("day_orders_cohorts")
                t = t[t.city.isin(ref.cities)]
                if ref.group:
                    t = t[t.experiment_group==ref.group]
                if plan.split=="city":
                    totals = t.groupby("city").assigned.sum()
                elif plan.split=="group":
                    totals = t.groupby("experiment_group").assigned.sum().rename(index=m.GROUPS)
                else:
                    totals = pd.Series(t.assigned.sum(),index=values.index)
            values = values.reindex(totals.index, fill_value=0)
            label += f" Denominator: {kind} users ({m.GROUPS.get(ref.group,'both groups')}, {', '.join(ref.cities)})" + (" from day_orders_cohorts.csv." if kind=="assigned" else ".")
            if not plan.split:
                n,d = int(values.sum()), int(totals.sum())
                return (f"**{n/d:.2%}** ({n:,} / {d:,}) · {label}" if d else "No matching population."),None
            return label,pd.DataFrame({m.DIMENSIONS[plan.split][0]:values.index,
                                       "Conversion":(values/totals).map("{:.2%}".format),
                                       "Numerator":values,"Denominator":totals}).reset_index(drop=True)
        if plan.split:
            return label, values.rename_axis(m.DIMENSIONS[plan.split][0]).reset_index(name=title)
        return f"**{int(values.sum()):,}** · {label}",None
    source = "day_orders_cohorts" if plan.metric in ("assigned","both") else "day_orders_segments"
    raw = saved(source)
    def select(pop):
        scope = pop.filters
        rows = raw[raw.city.isin(scope.cities)]
        if scope.group:
            rows = rows[rows.experiment_group.eq(scope.group)]
        if plan.metric=="assigned" and pop.buyers in ("never","night"):
            rows = rows[rows.night_buyer.eq(pop.buyers=="night")]
        if plan.metric not in ("assigned","both"):
            excluded = {"only-night":"day","only-day":"night","no-night":"night","no-day":"day"}.get(pop.buyers)
            if excluded:
                return pd.concat([select(replace(pop,buyers="all")),
                    select(replace(pop,buyers=excluded)).assign(orders=lambda x:-x.orders,gmv=lambda x:-x.gmv)])
            rows = rows[rows.week_no.between(*scope.weeks) & rows.cohort.eq(pop.buyers)]
            if scope.bands != m.BANDS:
                rows = rows[rows.is_night.eq(scope.bands == m.BANDS[:1])]
        return rows
    data = select(plan.numerator)
    total = select(plan.denominator) if plan.denominator else None
    label = f"{', '.join(f.cities) if f.cities != m.CITIES else 'all cities'} · {m.GROUPS.get(f.group,'both arms')}"
    if plan.metric == "both":
        title = "Buyers active in both periods, weeks 9–16"
    elif plan.metric == "assigned":
        title = {"never":"Assigned users with no night order", "night":"Night conversion"}.get(
            plan.numerator.buyers, "Assigned users including non-buyers")
    else:
        band = "all hours"
        if f.bands != m.BANDS:
            night = f.bands == m.BANDS[:1]
            band = "night" if night else "day"
        label += f" · {band} · order weeks {f.weeks[0]}–{f.weeks[1]}"
        title = ("Share of " if plan.denominator else "") + m.METRICS[plan.metric] + " for " + plan.numerator.buyers + " buyers"
        first, last = plan.numerator.qualification
        label += " · 2+ orders across all hours in each order week" if plan.numerator.buyers=="weekly-repeat" else f" · buyers qualified over weeks {first}–{last}"
    if plan.denominator:
        ref = plan.denominator.filters
        if plan.metric=="assigned":
            label += " · active buyers" if plan.denominator.buyers=="active" else " · assigned users including non-buyers"
        else:
            label += " · base hours: " + ("all" if ref.bands==m.BANDS else "night" if ref.bands==m.BANDS[:1] else "day")
        label += f" · denominator: {m.GROUPS.get(ref.group,'both arms')}, {', '.join(ref.cities) if ref.cities != m.CITIES else 'all cities'}, weeks {ref.weeks[0]}–{ref.weeks[1]}"
    dim = {"week":"week_no","group":"experiment_group","city":"city"}.get(plan.split)
    if plan.denominator and plan.denominator.buyers=="dual" and not dim:
        active = int(m.query(con,ref).data.customers.iloc[0])
        n, assigned = int(data.assigned.sum()), int(total.assigned.sum())
        return (f"**{n/assigned:.2%}** of assigned users ({n:,} / {assigned:,}) and "
                f"**{n/active:.2%}** of active buyers ({n:,} / {active:,}) ordered at night · {label}. "
                "Sources: day_orders_cohorts.csv and order metrics."), None
    if plan.denominator and plan.denominator.buyers=="active":
        total = m.query(con,ref,plan.split).data.rename(columns={"customers":"assigned","dim":dim or "total"})
        if plan.split=="group":
            total[dim] = total[dim].map({v:k for k,v in m.GROUPS.items()})
        label += " · active total from order metrics"
    rows = []
    detail = ""
    for key, part in (data.groupby(dim) if dim else [(None,data)]):
        row = {}
        if dim:
            row[m.DIMENSIONS[plan.split][0]] = m.GROUPS.get(key,key)
        if plan.metric in ("assigned","both"):
            value = int(part[plan.metric].sum())
            row[title] = value
            display = f"{value:,}"
            if plan.denominator:
                den = int((total[total[dim].eq(key)] if dim else total).assigned.sum())
                display = f"{value/den:.2%}"
                row.update({title:display,"Numerator":value,"Denominator":den})
                detail = f" ({value:,} / {den:,})"
        else:
            selected = part
            num = selected["gmv" if plan.metric=="aov" else plan.metric].sum()
            if plan.denominator or plan.metric=="aov":
                if plan.denominator:
                    den = (total[total[dim].eq(key)] if dim else total)[plan.metric].sum()
                else:
                    den = selected.orders.sum()
                display = "undefined" if not den else (f"{num/den:.2%}" if plan.denominator else f"₹{num/den:,.2f}")
                row.update({title:display,"Numerator":num,"Denominator":den})
                fmt = ",.2f" if plan.metric=="gmv" else ",.0f"
                detail = f" ({num:,.2f} / {den:,})" if plan.metric == "aov" else f" ({num:{fmt}} / {den:{fmt}})"
            else:
                display = f"{num:,.0f}" if plan.metric=="orders" else f"₹{num:,.2f}"
                row[title] = num
        rows.append(row)
    if not rows:
        return "No matching orders for this cohort.", None
    note = f"{title} · {label}. Source: {source}.csv."
    if dim:
        return note, pd.DataFrame(rows)
    return f"**{display}**{detail} · {note}", None


def history_plan(text,cities):
    """Bind each period to its own week before removing calendar tokens."""
    arms = re.findall(r"\b(?:free delivery|control)\b",text)
    if len(cities)>1 or len(arms)>1:
        return None
    group = arms[0].replace(" ","_") if arms else None
    clean = re.sub(r"\b(?:since launch|in|during|the|from|for|group|control|free delivery)\b|\|"," ",text)
    clean = " ".join(clean.split())
    head = rf"how many (?:active |assigned )?{PEOPLE} "
    cross = re.fullmatch(head+r"(?:ordered|shopped|placed orders) (?:at )?(day|night) week (\d+) and (?:ordered )?(?:at )?(day|night) week (\d+)",clean)
    f = m.Filters(tuple(cities) or m.CITIES,group=group)
    if cross and cross[1]!=cross[3]:
        day,night = (int(cross[2]),int(cross[4])) if cross[1]=="day" else (int(cross[4]),int(cross[2]))
        if not all(m.LAUNCH_WEEK<=i<=m.LAST_WEEK for i in (day,night)):
            raise ValueError("Select launch weeks 9–16 for both periods.")
        return Plan("cross",Population(f,"history",qualification=(day,night)))
    window = WINDOW
    span = re.search(r"\bweeks? (\d+)(?: (?:to|through|-) (\d+))?\b",clean)
    if span:
        window = int(span[1]),int(span[2] or span[1])
        clean = " ".join((clean[:span.start()]+" "+clean[span.end():]).split())
    period = "night" if "night" in clean.split() else "day" if "day" in clean.split() else "all"
    if re.fullmatch(head+r"(?:ordered|shopped|placed orders) on (?:at least )?(?:two|2) (?:different|distinct|separate) nights",clean):
        metric = "dated"
        period = "night"
    elif re.fullmatch(head+r"(?:placed|made|had) (?:their |a )?first (?:purchase|order) (?:at )?(?:night|day)",clean):
        metric = "debut"
    elif re.fullmatch(r"(?:what )?percent of (?:all )?(?:night |day )?orders (?:came |were placed by |were )?(?:buyers|customers|users) who (?:had )?never ordered at night before (?:that|this) week",clean):
        if window[0]!=window[1]:
            raise ValueError("Choose one week for prior night activity.")
        period = "night" if "night orders" in clean else "day" if "day orders" in clean else "all"
        metric = "prior"
    elif re.fullmatch(r"(?:what )?percent of (?:night|day) purchasers (?:were|came|are)",clean) and cities and not group:
        metric = "buyer_share"
    elif re.fullmatch(r"(?:what (?:was |is )?)?punctual refunded (?:night |day )?orders",clean):
        metric = "punctual_refunds"
    else:
        return None
    if not m.LAUNCH_WEEK<=window[0]<=window[1]<=m.LAST_WEEK:
        raise ValueError("Choose one window within the launch period.")
    bands = m.BANDS[:1] if period=="night" else m.BANDS[1:] if period=="day" else m.BANDS
    return Plan(metric,Population(replace(f,bands=bands,weeks=window),"history"))


def evaluate_history(plan,con):
    import json
    f = plan.numerator.filters
    start,end = f.weeks
    scope = f"{', '.join(f.cities)} · {m.GROUPS.get(f.group,'both arms')}"
    period = "all" if f.bands==m.BANDS else "night" if f.bands==m.BANDS[:1] else "day"
    if plan.metric=="buyer_share":
        n = int(m.query(con,f).data.customers.sum())
        d = int(m.query(con,replace(f,cities=m.CITIES)).data.customers.sum())
        title = f"{period} buyers as a share of all cities"
    elif plan.metric=="punctual_refunds":
        rows = m.query(con,f).data
        d = int(rows.refunded_orders.sum())
        n = d-int(rows.late_refunded.sum())
        title = f"on-time among refunded orders · {period}"
    else:
        data = json.loads((m.DATA/"service.json").read_text())
        def selected(key):
            return [r for c,g,*r in data[key] if c in f.cities and (not f.group or g==f.group)]
        if plan.metric=="cross":
            day,night = plan.numerator.qualification
            n = sum(n for a,b,n in selected("cross") if (a,b)==(day,night))
            return f"**{n:,}** buyers · day week {day} and night week {night} · {scope} · service.json"
        if plan.metric=="dated":
            n = sum(n for a,b,n,_ in selected("dated") if (a,b)==f.weeks)
            return f"**{n:,}** buyers on 2+ separate nights · weeks {start}–{end} · {scope} · service.json"
        rows = [(a,b,n) for w,p,a,b,n in selected("first") if start<=w<=end and period in ("all",p)]
        if plan.metric=="debut":
            n = sum(a for a,_,_ in rows)
            return (f"**{n:,}** buyers whose first order since launch was at {period} · weeks {start}–{end} · "
                    f"{scope} · service.json. Earlier lifetime history is unavailable.")
        n,d = sum(b for _,b,_ in rows),sum(n for _,_,n in rows)
        title = f"{period} orders by buyers without an earlier launch-week night purchase · service.json"
    display = f"**{n/d:.2%}** ({n:,} / {d:,})" if d else "Undefined (empty base)"
    return f"{display} · {title} · {scope} · weeks {start}–{end}"
