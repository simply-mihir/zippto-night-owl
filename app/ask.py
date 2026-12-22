"""Turn a plain-English question into a query on the shared metric layer.

Rule-based on purpose: no API key, no cost, and the same question always gives the same answer.
Every meaningful word must be understood. If one is not, the question is refused, never half-answered.
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

import metrics as m

TABLES = Path(__file__).resolve().parents[1] / "report" / "tables"
EXAMPLES = ("Which city has the worst night margin per order?", "Compare AOV for night and day",
            "Night orders by week in Mumbai", "Repeat rate for night orders", "On-time by hour band in Bengaluru",
            "Did free delivery work?", "Forecast night orders for the next 4 weeks", "How many duplicate rows were removed?")

METRIC_WORDS = [
    ("net_gmv", r"net gmv|net sales|gmv (?:after|minus|net of) refunds"),
    ("refund_rate", r"refund(?:ed)? (?:rate|share|percentage)|refunds?"),
    ("margin_total", r"total (?:contribution )?(?:margin|profit|loss)|money|(?:lose|loses|losing|lost)|burn(?:s|ing)?"),
    ("margin_per_order", r"(?:contribution )?(?:margin|profit|profitability|profitable)(?: per order)?|unit economics"),
    ("aov", r"aov|average order values?|average basket(?: size)?|basket size|order value"),
    ("gmv", r"gmv|sales|revenue"),
    ("repeat_rate", r"repeat(?:s| rate| purchase rate)?"),
    ("on_time", r"on[- ]time(?: rate| delivery| share)?|punctual(?:ity)?|late(?:ness)?"),
    ("customers", r"customers?|users?|buyers?"),
    ("orders", r"orders?|deliveries|demand|volume"),
]
CITY_WORDS = {"Bengaluru": r"bengaluru|bangalore|blr", "Mumbai": r"mumbai|bombay",
              "Gurugram": r"gurugram|gurgaon", "Hyderabad": r"hyderabad|hyd"}
BAND_WORDS = {"06-11 Morning": r"mornings?", "11-16 Afternoon": r"afternoons?",
              "16-22 Evening": r"evenings?", "22-24 Late evening": r"late evenings?"}
DIMENSION_WORDS = [
    ("hour_band", r"(?:by|per|each|every|which|what|across|best|worst|top) (?:hour bands?|hours?|time of day|time bands?)"),
    ("week", r"(?:by|per|each|every|which|what|across|best|worst|top|highest|lowest) weeks?|weekly|over time|trend"),
    ("store", r"(?:by|per|each|every|which|what|across|best|worst|top|highest|lowest) stores?"),
    ("city", r"(?:by|per|each|every|which|what|across|best|worst|top|highest|lowest) (?:city|cities)|(?:rank|ranked) (?:the )?cities|cities"),
    ("group", r"(?:by|per|each|which|across) (?:experiment )?groups?|(?:free(?: delivery)?|control) (?:vs|versus|and|or) (?:free(?: delivery)?|control)"),
    ("period", r"(?:night|day)(?:time)?s? (?:vs|versus|and|or|with|to|against) (?:night|day)(?:time)?s?"),
]
FILLER = set("""a an the is are was were do does did of for in at on to from and or by per with during show me give tell what whats which
who how many much please have has had there their our we us i it its that this since launch after number count total overall all any placed
delivered delivery made make get compare comparison versus vs between rate percentage percent share value average mean each every highest
lowest most least best worst top bottom biggest smallest largest negative positive higher lower high low rank ranked can you find list
ordered zippto app data per be been than group when up only just same""".split())
GOOD_IS_LOW = {"refund_rate"}


@dataclass
class Answer:
    text: str
    table: pd.DataFrame | None = None
    metric: str | None = None
    by: str | None = None
    sql: str | None = None
    understood: bool = True


def _refuse(reason: str) -> Answer:
    return Answer(f"{reason}\n\nI can answer questions about orders, GMV, AOV, margin, repeat rate, on-time and refunds, "
                  "by city, store, week, hour band or experiment group. I can also explain the experiment, forecast and recommendation.",
                  understood=False)


class _Reader:
    """Removes each phrase it recognises, so whatever is left was not understood."""
    def __init__(self, question: str):
        self.text = " " + re.sub(r"[^a-z0-9\- ]+", " ", question.lower().replace("’", "'").replace("'s", "")) + " "
        self.text = re.sub(r"\s+", " ", self.text)

    def take(self, pattern: str) -> re.Match | None:
        match = re.search(rf"(?<![a-z0-9])(?:{pattern})(?![a-z0-9])", self.text)
        if match:
            self.text = re.sub(r"\s+", " ", self.text[:match.start()] + " " + self.text[match.end():])
        return match

    def unknown(self) -> list[str]:
        return [w for w in re.findall(r"[a-z0-9]+", self.text) if w not in FILLER]


def _weeks(reader: _Reader) -> tuple[int, int] | None:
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


def _topic(reader: _Reader) -> Answer | None:
    """Questions answered from the saved analyses instead of the order data."""
    if reader.take(r"duplicates?(?: order)?(?: rows?)?|utc|test orders?|cancelled(?: orders?)?|cancellations?"):
        reader.take(r"rows?|raw|timestamps?|removed?|orders?|stamped")
        while reader.take(r"rows?|raw|timestamps?|removed?|orders?|stamped"):
            pass
        text = (TABLES.parent / "data_quality.md").read_text().split("## Issues")[1]
        return Answer("Data issues found in the raw file. A row can appear in more than one line.\n\n" + text.split("\n\n", 1)[1])
    if reader.take(r"forecasts?|predict(?:ed|ion)?|next (?:4|four) weeks|next month"):
        while reader.take(r"next (?:4|four) weeks|next month|nights?|orders?|demand|volume|forecasts?|4 weeks?"):
            pass
        cities = [c for c, words in CITY_WORDS.items() if reader.take(words)] or list(m.CITIES)
        f = pd.read_csv(TABLES / "forecast_forecast.csv")
        f = f[f["city"].isin(cities)][["scenario", "city", "orders", "lo80", "hi80", "margin"]].round(0)
        f.columns = ["Scenario", "City", "Orders", "80% low", "80% high", "Margin (₹)"]
        return Answer("Night orders forecast for 23 November to 20 December 2026, with 80% ranges. "
                      "Margin is after store cost and before refunds.", f)
    if reader.take(r"(?:did|does|is|was|has) (?:the )?(?:free|offer|experiment)(?: night)?(?: delivery)?(?: offer| experiment)? "
                   r"(?:work(?:ed|ing)?|pay(?: for itself| back| off)?|worth it|successful)|experiment(?: results?)?|lift|novelty(?: effect)?|a b test"):
        while reader.take(r"results?|free delivery|night|orders?|effect|free|offer"):
            pass
        s, e = _scalars(), pd.read_csv(TABLES / "experiment_primary.csv").set_index("metric").loc["Night orders per user"]
        late = s["experiment_novelty"]["weeks_7_8"]
        money = s["experiment_economics"]
        return Answer(f"**No, it did not pay.** Free delivery raised night orders per user by {e.lift:.1%} "
                      f"({e.lift_lo:.1%} to {e.lift_hi:.1%}), but cut night margin by ₹{-money['net_per_user']:.2f} per user. "
                      f"The lift was down to {late['lift']:.1%} in the last two weeks. "
                      f"It would need a {money['lift_needed_to_pay_back']:.0%} lift to pay for itself.")
    if reader.take(r"should (?:we|zippto|i) (?:keep|stop|continue|end|close|run|pause)|recommend(?:ation|ed)?|decision|break[- ]?even"):
        while reader.take(r"night(?:s|time)?|delivery|deliveries|free|city|cities|stores?|orders?|running"):
            pass
        cities = [c for c, words in CITY_WORDS.items() if reader.take(words)] or list(m.CITIES)
        t = pd.read_csv(TABLES / "economics_scenarios.csv")
        t = t[t["scenario"].str.contains("pays") & t["city"].isin(cities)]
        t = t[["city", "orders_per_store_night", "break_even_orders", "margin_per_order", "lo", "hi"]].round(2)
        t.columns = ["City", "Orders per store-night", "Break-even orders", "Margin per order (₹)", "95% low", "95% high"]
        return Answer("**Recommendation:** end free delivery, keep nights in Bengaluru, trial Mumbai at the ₹25 fee, and pause Gurugram "
                      "and Hyderabad. The table shows each city if every user paid the fee.", t)
    return None


def answer(con, question: str) -> Answer:
    if not question.strip():
        return _refuse("Please type a question.")
    reader = _Reader(question)
    if topic := _topic(reader):
        unknown = reader.unknown()
        return _refuse(f"I did not understand: **{', '.join(unknown)}**.") if unknown else topic

    weeks = _weeks(reader)
    if not (m.FIRST_WEEK <= weeks[0] <= weeks[1] <= m.LAST_WEEK):
        return _refuse("The data covers weeks 1 to 16 (3 August to 22 November 2026). Night delivery began in week 9.")
    direction_words = {name: bool(re.search(rf"\b(?:{words})\b", reader.text)) for name, words in
                       {"high": "highest|most|top|biggest|largest", "low": "lowest|least|bottom|smallest", "best": "best", "worst": "worst|negative"}.items()}
    dims = [name for name, words in DIMENSION_WORDS if reader.take(words)]
    cities = tuple(c for c, words in CITY_WORDS.items() if reader.take(words))
    group = "free_delivery" if reader.take(r"free(?:[- ]delivery)?(?: group| users)?") else "control" if reader.take(r"control(?: group| users)?") else None
    bands = [band for band in ("22-24 Late evening", "06-11 Morning", "11-16 Afternoon", "16-22 Evening") if reader.take(BAND_WORDS[band])]
    night = bool(reader.take(r"(?:at |mid)?night(?:s|time)?"))
    day = bool(reader.take(r"day(?:s|time)?"))
    losing = bool(re.search(r"\b(?:lose|loses|losing|lost|burn|burns|burning|loss)\b", reader.text))
    late = bool(re.search(r"\blate(?:ness)?\b", reader.text))
    specific = "|".join(words for name, words in METRIC_WORDS if name not in ("orders", "customers"))
    paired = re.search(rf"\b(?:(?:{specific}) and orders?|orders? and (?:{specific}))\b", reader.text)
    chosen = [name for name, words in METRIC_WORDS if reader.take(words)]
    while any(reader.take(words) for _, words in METRIC_WORDS):
        pass

    if unknown := reader.unknown():
        return _refuse(f"I did not understand: **{', '.join(unknown)}**.")
    if not chosen:
        return _refuse("I could not tell which number you want.")
    named = {"margin_total" if c == "margin_per_order" and "margin_total" in chosen else c for c in chosen} - {"orders", "customers"}
    if len(named) > 1 or paired:
        return _refuse("I can answer one number at a time. Please ask about each separately.")
    if night and day and "period" not in dims:
        dims.append("period")
        night = day = False
    if len(cities) > 1 and not dims:
        dims.append("city")
    if len(dims) > 1:
        return _refuse("I can split by one thing at a time. Try one of: " + ", ".join(m.DIMENSIONS[d][0].lower() for d in dims) + ".")
    if late:
        return _refuse("I report the on-time share, not the late share. Try asking for on-time %.")

    # "orders" and "customers" usually describe the metric ("margin on night orders"), so a more specific metric wins.
    metric = chosen[0]
    by = dims[0] if dims else None
    if by == "group":
        group = None
    band_filter = tuple(bands) or ((m.NIGHT_BAND,) if night else tuple(b for b in m.BANDS if b != m.NIGHT_BAND) if day else m.BANDS)
    if night and bands:
        band_filter = (m.NIGHT_BAND, *bands)
    filters = m.Filters(cities=cities or m.CITIES, bands=band_filter, weeks=weeks, group=group)
    result = m.query(con, filters, by)
    if result.data.empty:
        return Answer("No delivered orders match that. Night delivery only began in week 9.", sql=result.sql)

    name = m.METRICS[metric]
    scope = [("Night" if band_filter == (m.NIGHT_BAND,) else "Day" if day else ", ".join(band_filter)) if band_filter != m.BANDS else "All hours",
             ", ".join(cities) if cities else "all cities",
             f"weeks {weeks[0]} to {weeks[1]}" if weeks[0] != weeks[1] else f"week {weeks[0]}"]
    if weeks == (m.LAUNCH_WEEK, m.LAST_WEEK):
        scope[-1] += " (since launch)"
    if group:
        scope.append(f"{m.GROUPS[group].lower()} group")
    if metric.startswith("margin"):
        scope.append("after store cost" if result.store_cost_included else "before store cost, which cannot be split by group")
    note = f"\n\n*{name} · {' · '.join(scope)}*"

    if by is None:
        return Answer(f"**{m.show(metric, result.data[metric].iloc[0])}**{note}", metric=metric, sql=result.sql)
    data = result.data[["dim", metric]].copy()
    ranked = direction_words["high"] or direction_words["low"] or direction_words["best"] or direction_words["worst"] or losing
    lead = ""
    if ranked:
        good_low = metric in GOOD_IS_LOW
        ascending = (direction_words["low"] or (direction_words["best"] and good_low)
                     or (direction_words["worst"] and not good_low) or (losing and not direction_words["low"]))
        data = data.sort_values(metric, ascending=ascending)
        first = data.iloc[0]
        lead = f"**{'Week ' if by == 'week' else ''}{first['dim']}: {m.show(metric, first[metric])}**"
    elif by != "week":
        data = data.sort_values(metric, ascending=False)
    shown = data.rename(columns={"dim": m.DIMENSIONS[by][0], metric: name}).reset_index(drop=True)
    return Answer((lead or f"{name} by {m.DIMENSIONS[by][0].lower()}:") + note, shown, metric, by, result.sql)
