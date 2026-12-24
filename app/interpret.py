"""Typed query plans. A buyer qualification never becomes an order-time predicate."""
from dataclasses import dataclass, replace
import re

import pandas as pd
import metrics as m


@dataclass(frozen=True)
class Population:
    filters: m.Filters
    buyers: str = "active"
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

    def ordered(self, frame):
        if self.rank or self.split != "week":
            frame = frame.sort_values(self.metric, ascending=self.rank == "low", kind="stable")
        return frame.head(self.limit) if self.limit else frame


def share_plan(metric, reference, filters, by, axes, rank, limit, day_base=False):
    """Project only numerator-specific constraints out of the reference query."""
    base = replace(filters,
        weeks=(m.LAUNCH_WEEK, m.LAST_WEEK) if "week" in axes else filters.weeks,
        bands=(m.BANDS[1:] if day_base else m.BANDS) if "band" in axes else filters.bands,
        cities=m.CITIES if "city" in axes else filters.cities,
        group=None if "group" in axes else filters.group)
    return Plan(metric, Population(filters), Population(base) if axes else None, reference, by, rank, limit)


def week_is_slice(text, selected, by):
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
    before = tail[:pos.start()]
    link = re.search(r"\b(were|was|are|is|occurred|happened|came|come|placed|made|did)\b", before)
    if link:
        return bool(re.search(r"\b(?:since launch|all|total)\b", before[:link.start()])) or not re.search(
            r"\b(?:at night|day|night|refunded|on[- ]time|from|delivery|control|by|in [a-z]+ in)\b", before[link.end():])
    return bool(re.search(r"\b(?:since launch|all)\b", before)) and not before.strip().endswith("orders placed in")


PEOPLE = r"(?:customers?|buyers?|users?|shoppers?)"
COHORT = (rf"\b(?:(night|day|repeat) {PEOPLE}|{PEOPLE} (?:who|that|with) "
          r"(?:(?:have |had )?(?:made|placed|had|ordered|bought) )?"
          r"(?:(?:at least )?(?:an?|one|1|any) )?(night|day) orders?|"
          rf"{PEOPLE} (?:who|that) (?:(?:have|had) )?(?:ordered|bought|shopped|(?:made|placed) (?:an? |at least one )?orders?) (?:at|during|in) (?:the )?(night|day))\b")


def population_plan(text, cities, group, weeks, split, original):
    """Parse closed-world populations before falling back to the order grammar."""
    filters = m.Filters(cities=tuple(cities) or m.CITIES, group=group, weeks=weeks)
    clean = " ".join(text.replace("|", " ").split())
    if re.search(r"\b(?:assigned|experiment|control|group|free delivery|treatment)\b", clean) or group or split=="group":
        clean = re.sub(r"^what (?:is|was) the number of ", "number of ", clean)
        if group and not split and re.fullmatch(r"(?:what )?percent of (?:all )?(?:assigned )?(?:users|customers) (?:were|are)(?: assigned)?(?: to| in)?(?: the)?(?: group)?", clean):
            return Plan("assigned", Population(filters, "assigned"), Population(filters.without_group(),"assigned"),"assigned")
        assignment = re.fullmatch(
            rf"(?:(?:what (?:is|was) the |show |how many |number of |count of |total )?)(?:assigned |randomized |randomised )?{PEOPLE}"
            r"(?: (?:were|are|assigned|randomized|randomised|there|to|in|the|each|experiment|group|arm|for|since launch|by|overall))*", clean)
        if assignment and not re.search(r"\b(?:night|day|active)\b", clean):
            if "week" in original or weeks != (m.LAUNCH_WEEK, m.LAST_WEEK) or split not in (None,"group","city"):
                raise ValueError("Assignment is fixed for the experiment. Ask for assigned users by group or city.")
            return Plan("assigned", Population(filters, "assigned"), split=split)
    if re.fullmatch(r"(?:how many|number of) (?:night|day) "+PEOPLE+r" (?:also )?(?:ordered|bought|shopped|placed orders?) (?:at|during|in) (?:the )?(?:day|night)", clean) and {"night","day"} <= set(clean.split()):
        if weeks != (m.LAUNCH_WEEK,m.LAST_WEEK) or split == "week":
            raise ValueError("The intersection of night and day buyers is available over weeks 9–16 together.")
        return Plan("both", Population(filters,"both"), split=split)
    if not re.search(r"\b(?:orders|gmv|sales|aov|average order value|revenue)\b", clean):
        return None
    match = re.search(COHORT, clean)
    if not match:
        if re.search(r"\borders\b.*\b"+PEOPLE+r" (?:who|that|with) ", clean) and not re.search(r"\brepeat\b", clean):
            raise ValueError("Please specify a supported cohort, such as night buyers or day buyers.")
        return None
    cohort = next(x for x in match.groups() if x)
    rest = (clean[:match.start()]+" "+clean[match.end():]).strip()
    if cohort == "repeat" and not re.search(r"\b(?:aov|gmv|sales|average order value)\b", rest):
        return None
    if not re.search(r"\b(?:orders|gmv|aov|sales|revenue|average order value)\b", rest):
        return None
    if re.search(r"\b(?:repeat rate|per assigned|repeat buyers|repeat customers)\b", clean) and cohort != "repeat":
        return None
    if split not in (None, "city", "week", "group"):
        raise ValueError("Buyer cohorts support city, week or experiment group breakdowns.")
    if re.search(PEOPLE+r" (?:who|that|with) .*?(?:in|during|last) (?:the )?weeks?(?: \d+)?\b", original):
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
    reference = selected
    if percent and week_is_slice(original, weeks, split):
        reference = replace(reference, weeks=(m.LAUNCH_WEEK,m.LAST_WEEK))
    if percent and re.search(r"percent of (?:all |total )(?:orders|gmv|sales)(?: since launch)? (?:came|were|did|was|are|is) ", original):
        reference = replace(reference, cities=m.CITIES, group=None, bands=m.BANDS)
    base = Population(reference, "all") if percent else None
    return Plan(metric, Population(selected, cohort), base, metric if percent else None, split)


def evaluate(plan, saved):
    """Evaluate only published aggregate cells. No user-provided SQL is executed."""
    f = plan.numerator.filters
    source = "day_orders_cohorts" if plan.metric in ("assigned","both") else "day_orders_segments"
    raw = saved(source)
    def select(pop):
        scope = pop.filters
        rows = raw[raw.city.isin(scope.cities)]
        if scope.group:
            rows = rows[rows.experiment_group.eq(scope.group)]
        if plan.metric not in ("assigned","both"):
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
        title = "Assigned users including non-buyers"
    else:
        band = "all hours"
        if f.bands != m.BANDS:
            night = f.bands == m.BANDS[:1]
            band = "night" if night else "day"
        label += f" · {band} · order weeks {f.weeks[0]}–{f.weeks[1]}"
        title = ("Share of " if plan.denominator else "") + m.METRICS[plan.metric] + " for " + plan.numerator.buyers + " buyers"
        first, last = plan.numerator.qualification
        label += f" · buyers qualified over weeks {first}–{last}"
    if plan.denominator:
        ref = plan.denominator.filters
        label += f" · denominator: {m.GROUPS.get(ref.group,'both arms')}, {', '.join(ref.cities) if ref.cities != m.CITIES else 'all cities'}, weeks {ref.weeks[0]}–{ref.weeks[1]}"
    dim = {"week":"week_no","group":"experiment_group","city":"city"}.get(plan.split)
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
                den = int(total.assigned.sum())
                display = f"{value/den:.2%}"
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
