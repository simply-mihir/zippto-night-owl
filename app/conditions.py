"""Compile supported joint outcomes into masks on disjoint aggregate cells."""
from dataclasses import dataclass
import re

import metrics as m


@dataclass(frozen=True)
class Condition:
    label: str
    field: str
    values: tuple

    def mask(self, frame):
        return frame[self.field].isin(self.values)


# The same state space covers inclusive OR, negation and conditional rates.
# The words in a reference clause must never become a global order base.
RULES = {
    "fully refunded": Condition("full","refund",(2,)),
    "partially refunded": Condition("partial","refund",(1,)),
    "refunded": Condition("refunded","refund",(1,2)),
    "discounted": Condition("discounted","discounted",(True,)),
    "late": Condition("late","timing",(1,)),
    "early": Condition("early","timing",(-1,)),
    "exactly on promise": Condition("exact","timing",(0,)),
    "on time": Condition("ontime","timing",(-1,0)),
    "waived": Condition("waived","fee",(0,)),
    "paid": Condition("paid","fee",(15,25)),
    "fee15": Condition("fee15","fee",(15,)),
    "fee25": Condition("fee25","fee",(25,)),
}
PRED = re.compile(r"\b(?P<neg>not |no |without )?(?P<term>"+"|".join(RULES)+r")\b")
NORMAL = [
    (r"(?:delivery )?(?:fees?|charges?) (?:of |was |were |equal to )?(?:₹|rs\.? )?(zero|0|15|25)(?: rupees?)?",lambda x:{"zero":"waived","0":"waived","15":"fee15","25":"fee25"}[x[1]]),
    (r"(?:(?:the )?delivery (?:fee|charge) (?:was )?waived|(?:no|zero|without a|waived) delivery (?:fee|charge)|fee[- ]free)","waived"),
    (r"(?:paid (?:a |the )?delivery (?:fee|charge)|(?:a )?non[- ]?zero delivery fee)","paid"),
    (r"refunded in (full|part)",lambda x:"fully refunded" if x[1]=="full" else "partially refunded"),
    (r"(?:a )?partial refund","partially refunded"),(r"(?:a )?full refund","fully refunded"),
    (r"(?:a )?(?:discount|markdown)","discounted"),(r"(?:a )?refund","refunded"),
    (r"(?:exactly (?:at|on) (?:the |their )?(?:promised (?:time|minute)|deadline)|exactly on promise)","exactly on promise"),
    (r"(?:by (?:the |their )?promised time|on-time|within the promised minutes)","on time"),
    (r"earlier than promised","early"),(r"later than promised","late"),
    (r"(?:unrefunded|undiscounted)",lambda x:"not "+x[0][2:]),
    (r"\b(?:but|yet) (?:were |was )?(?:not |no |without )","and not "),

]
# Only rewrite complete terms. Unknown qualifiers survive validation.
def normalize(text):
    text = re.sub(r"\b(had|got|received|with) free delivery\b(?! (?:users|customers|group|arm|buyers))",r"\1 waived",text)
    text = re.sub(r"\bbut (?:had|received|got) ","and ",text)
    text = re.sub(r"\bnon[- ]?zero delivery (?:fee|charge)\b","paid",text)
    for pattern, replacement in NORMAL:
        text = re.sub(r"\b(?:"+pattern+r")(?!\w)",replacement,text)
    text = re.sub(r"\b(?:neither|nor)\b",lambda x:"not" if x[0]=="neither" else "and not",text)
    text = re.sub(r"\bbut (?:were |was )?(?=not |no |without )","and ",text)
    text = re.sub(r"\bor later\b","or late",text)
    return re.sub(r"\b(?:without|no) (?:a |any )?", "not ",text)


def data(con, name):
    if m.BROWSER:
        return getattr(con,name)
    # Table names are constants selected by the executor.
    return con.cursor().execute(f"SELECT * FROM {name}").df()


def scope(frame,f):
    return (frame.city.isin(f.cities) & frame.week_no.between(*f.weeks)
            & frame.is_night.isin([True,False] if f.bands==m.BANDS else [m.NIGHT_BAND in f.bands])
            & (frame.experiment_group.eq(f.group) if f.group else True))


def describe(f):
    return " · ".join([", ".join(f.cities) if f.cities!=m.CITIES else "all cities",
                     "all hours" if f.bands==m.BANDS else "night" if f.bands==m.BANDS[:1] else "day" if f.bands==m.BANDS[1:] else ", ".join(f.bands),
                     f"weeks {f.weeks[0]}–{f.weeks[1]}",m.GROUPS.get(f.group,"both groups")])


@dataclass(frozen=True)
class Expression:
    terms: tuple
    op: str = "and"

    def evaluate(self, frame):
        result = None
        for condition,negative in self.terms:
            mask = condition.mask(frame)
            if negative:
                mask = ~mask
            if result is None:
                result = mask
            elif self.op=="or":
                result = result | mask
            else:
                result = result & mask
        return True if result is None else result

    def label(self):
        return (" "+self.op+" ").join(("not " if neg else "")+name
            for cond,neg in self.terms for name,value in RULES.items() if cond==value) or "matching"


def calculate(con, filters, terms, operator, reference, reference_op, percentage, base, split=None):
    frame = data(con,"outcomes")
    selected = scope(frame,filters)
    ref = scope(frame,base)
    def total(mask):
        return int(frame.loc[mask,"n"].sum())
    if reference:
        qualifier = Expression(terms[:reference],reference_op)
        ref &= qualifier.evaluate(frame)
        selected &= qualifier.evaluate(frame)
        terms = terms[reference:]
        denominator = qualifier.label()
    else:
        denominator = "all"
    d = total(ref)
    def render(expr):
        n = total(selected & expr.evaluate(frame))
        if not percentage:
            return f"**{n:,}** · {expr.label()} orders"
        if not d:
            return "Undefined · no matching orders in the reference population."
        return f"**{n/d:.2%}** ({n:,} / {d:,}) · {expr.label()} among {denominator} orders"
    if split:
        if operator=="versus":
            raise ValueError("Choose a single condition for each breakdown.")
        import pandas as pd
        column = {"city":"city","week":"week_no","group":"experiment_group"}[split]
        if (split=="city" and filters.cities!=base.cities or split=="week" and filters.weeks!=base.weeks
                or split=="group" and filters.group!=base.group):
            raise ValueError("Choose a breakdown different from the destination filter.")
        expr = Expression(terms,operator)
        def grouped(mask):
            return frame.loc[mask].groupby(column).n.sum()
        counts = grouped(selected & expr.evaluate(frame))
        totals = grouped(ref)
        result = pd.DataFrame({"Orders":counts.reindex(totals.index,fill_value=0)})
        if percentage:
            result["Denominator"] = totals
            result["Share (%)"] = (100*result.Orders/totals).round(2)
        result.index.name = split.capitalize()
        title = f"{expr.label()} among {denominator} orders · {describe(filters)} · outcomes"
        if percentage:
            title += f" · denominator within each {split} · {describe(base)}"
        return title,result.reset_index()
    if operator=="versus":
        lines = [render(Expression((item,))) for item in terms]
    else:
        lines = [render(Expression(terms,operator))]
    lines.append("*Selection · "+describe(filters)+"*")
    if percentage:
        lines.append("*Denominator · "+denominator+" orders · "+describe(base)+"*")
    return "\n\n".join(lines)+"\n\nSource · outcomes (aggregate order counts).",None


def amounts(con, f, label, measure):
    if f.cities!=m.CITIES or f.bands!=m.BANDS or f.group:
        raise ValueError("Conditional basket amounts cover all cities, groups and hours. Try total GMV of discounted orders last week.")
    frame = data(con,"amounts")
    rows = frame[frame.week_no.between(*f.weeks) & frame.outcome.eq(label)]
    col = "net" if measure=="net gmv" else "gross"
    if rows.empty or rows[col].isna().any():
        raise ValueError("No publishable amount for this selection. Try a post-launch week or request an order count.")
    n = int(rows.n.sum())
    amount = rows[col].sum() / (n if measure=="aov" else 1)
    return f"**₹{amount:,.2f}** · {measure.upper()} · {label} · {n:,} orders · {describe(f)} · amounts"


def audience(con,f,kind):
    if f.weeks[0]<m.LAUNCH_WEEK:
        raise ValueError("Choose a launch week or the full launch period.")
    frame = data(con,"audiences")
    if kind=="late_buyers" and (f.bands==m.BANDS or (f.weeks!=(9,16) and f.weeks[0]!=f.weeks[1])):
        raise ValueError("For distinct late buyers specify day or night, and one launch week or all eight.")
    if f.weeks==(9,16):
        from dataclasses import replace
        mask = scope(frame,replace(f,weeks=(0,0)))
    else:
        mask = scope(frame,f)
    label = "distinct buyers with a late delivery" if kind=="late_buyers" else "orders by customers with no night order in weeks 9–16"
    return f"**{int(frame.loc[mask,kind].sum()):,}** · {label} · {describe(f)} · audiences"
