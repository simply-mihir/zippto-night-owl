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


WINDOW = (m.LAUNCH_WEEK, m.LAST_WEEK)


@dataclass(frozen=True)
class Intent:
    """Resolve the unit and the reference population before removing metric words."""
    unit: str | None
    subset: str | None
    denominator: str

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
            if "refunded" in base:
                subset = "refunded_orders"
            elif re.search("on[- ]time",base):
                subset = "on_time_count"
            elif re.search(r"\blate (?:night |day )?orders?\b",base):
                subset = "late_count"
            elif "discounted" in base:
                subset = "discounted_count"
            elif "within 15 minutes" in base:
                subset = "fifteen_count"
            elif "under 10 minutes" in base:
                subset = "under_ten"
            elif "within 10 minutes" in base:
                subset = "within_ten"
        return cls(unit, subset, base)


@dataclass(frozen=True)
class Scope:
    """Only constraints outside the reference phrase can narrow the numerator."""
    text: str
    whole: str
    filters: m.Filters
    split: str | None
    city_pattern: str

    def project(self, *, incidence=False, cohort=False, day_base=False):
        f = self.filters
        prefix = self.text.partition("percent of ")[0]
        fixed = prefix + " " + self.whole
        joint = bool(re.search(r"\b(?:all|total)\b", self.whole))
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
        if week_is_slice(self.text, f.weeks, self.split, distribution=bool(axes) and not cohort):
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
    before = tail[:pos.start()]
    link = re.search(r"\b(were|was|are|is|occurred|happened|came|come|placed|made|did)\b", before)
    if link:
        # A trailing week and a destination in the predicate jointly
        # identify a slice. Keep weeks before the verb in the reference.
        if distribution:
            return True
        return bool(re.search(r"\b(?:since launch|all|total)\b", before[:link.start()])) or not re.search(
            r"\b(?:at night|day|night|refunded|on[- ]time|from|delivery|control|by|in [a-z]+ in)\b", before[link.end():])
    return bool(re.search(r"\b(?:since launch|all)\b", before)) and not before.strip().endswith("orders placed in")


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
    simple = re.sub(r"\b(?:since launch|in|for|the|group|to|by|across)\b", "", clean)
    simple = " ".join(simple.split())
    both = rf"(?:how many|number of) {PEOPLE} (?:made|placed|ordered) (?:orders? )?(?:at |during )?(?:both )?(?:a )?(night|day)(?: orders?)? and (?:a )?(night|day)(?: orders?)?"
    pair = re.fullmatch(both,simple)
    conversion = re.fullmatch(rf"(?:what (?:is |was )?)?night conversion(?: rate)?(?: assigned)?(?: {PEOPLE})?",simple)
    never = re.fullmatch(rf"(?:how many|number of) (?:assigned )?{PEOPLE} (?:never|did not) (?:order(?:ed)? at night|(?:place|placed|make|made) a night order)",simple)
    converted = re.fullmatch(rf"(?:what )?percent of (?:all )?(assigned |active )?{PEOPLE} (?:made|placed|had|ordered) (?:an? night orders?|night orders?|at night)",simple)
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
        return Plan("assigned",Population(filters,"night"),Population(filters,kind),"assigned",split)
    if re.search(r"\b(?:assigned|experiment|control|group|free delivery|treatment)\b", clean) or group or split=="group":
        clean = re.sub(r"^what (?:is|was) the number of ", "number of ", clean)
        if group and not split and re.fullmatch(r"(?:what )?percent of (?:all )?(?:assigned )?(?:users|customers) (?:were|are)(?: assigned)?", simple):
            base, _ = Scope(original,intent.denominator,filters,split,city_pattern).project()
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
    if re.fullmatch(r"(?:how many|number of) (?:night|day) "+PEOPLE+r" (?:also )?(?:ordered|bought|shopped|placed orders?) (?:at|during|in) (?:the )?(?:day|night)", clean) and {"night","day"} <= set(clean.split()):
        if weeks != (m.LAUNCH_WEEK,m.LAST_WEEK) or split == "week":
            raise ValueError("The intersection of night and day buyers is available over weeks 9–16 together.")
        return Plan("both", Population(filters,"both"), split=split)
    if not re.search(r"\b(?:orders|gmv|sales|aov|average order value|revenue)\b", clean):
        return None
    clean = re.sub(PEOPLE+r" who (?:ordered|shopped) only (?:at|during) (?:the )?(night|day)\b",r"only-\1 buyers",clean)
    clean = re.sub(PEOPLE+r" who never (?:placed|made|had) a (night|day) order\b",r"no-\1 buyers",clean)
    match = re.search(r"\b((?:only|no)-(?:night|day)) buyers\b|"+COHORT, clean)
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
        base, _ = Scope(original,intent.denominator,selected,split,city_pattern).project(cohort=True)
    return Plan(metric, Population(selected, cohort), base, metric if percent else None, split)


def evaluate(plan, saved, con):
    """Evaluate only published aggregate cells. No user-provided SQL is executed."""
    f = plan.numerator.filters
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
        label += f" · buyers qualified over weeks {first}–{last}"
    if plan.denominator:
        ref = plan.denominator.filters
        if plan.metric=="assigned":
            label += " · active buyers" if plan.denominator.buyers=="active" else " · assigned users including non-buyers"
        else:
            label += " · base hours: " + ("all" if ref.bands==m.BANDS else "night" if ref.bands==m.BANDS[:1] else "day")
        label += f" · denominator: {m.GROUPS.get(ref.group,'both arms')}, {', '.join(ref.cities) if ref.cities != m.CITIES else 'all cities'}, weeks {ref.weeks[0]}–{ref.weeks[1]}"
    dim = {"week":"week_no","group":"experiment_group","city":"city"}.get(plan.split)
    if plan.denominator and plan.denominator.buyers=="dual" and not dim:
        active = int(m.query(con,f).data.customers.iloc[0])
        n, assigned = int(data.assigned.sum()), int(total.assigned.sum())
        return (f"**{n/assigned:.2%}** of assigned users ({n:,} / {assigned:,}) and "
                f"**{n/active:.2%}** of active buyers ({n:,} / {active:,}) ordered at night · {label}. "
                "Sources: day_orders_cohorts.csv and order metrics."), None
    if plan.denominator and plan.denominator.buyers=="active":
        total = m.query(con,f,plan.split).data.rename(columns={"customers":"assigned","dim":dim or "total"})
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
