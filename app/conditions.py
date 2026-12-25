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
    "at least 10 minutes": Condition("ge10","duration",(1,2,3,4)),
    "at least 15 minutes": Condition("ge15","duration",(3,4)),
    "under 10 minutes": Condition("lt10","duration",(0,)),
    "under 15 minutes": Condition("lt15","duration",(0,1,2)),
    "within 10 minutes": Condition("le10","duration",(0,1)),
    "within 15 minutes": Condition("le15","duration",(0,1,2,3)),
    "over 10 minutes": Condition("gt10","duration",(2,3,4)),
    "over 15 minutes": Condition("gt15","duration",(4,)),
    "exactly 10 minutes": Condition("eq10","duration",(1,)),
    "exactly 15 minutes": Condition("eq15","duration",(3,)),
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
    # Currency may precede or follow the noun. Keep assignment language separate.
    text = re.sub(r"(?<!\w)(?:₹\s*|rs\.?\s*)?(0|15|25)(?: rupees?)?[- ]+(?:delivery )?(?:fee|charge)\b",r"fee of \1",text)
    text = re.sub(r"\bbut (?=(?:no|zero|without a) delivery (?:fee|charge))","and ",text)
    text = re.sub(r"\b(?:charged|paid|incurred) (?:a |the )?(?=(?:delivery )?(?:fee|charge) of )","had ",text)
    text = re.sub(r"\b(?:no|without) (?:a )?(refund|discount) or (?:a )?(refund|discount)\b",r"not (\1 or \2)",text)
    text = re.sub(r"\b(fully|partially) (nor|or|and) (fully|partially) refunded\b",r"\1 refunded \2 \3 refunded",text)
    text = re.sub(r"\bstill (?=(?:delivered )?(?:late|early|on time|on-time))","",text)
    text = re.sub(r"\b(?:actually )?(?:charged|incurred|paid) (?:a |the )?(?:delivery )?(?:fee|charge)\b(?! (?:of |was |were |₹|\d))","paid",text)
    text = re.sub(r"\b(?:in |took |taking |within )?(?:strictly )?(less than|fewer than|more than|at least|at most|under|over|exactly|no more than|no less than) (ten|fifteen|10|15) min(?:ute)?s?\b",
                  lambda m:{"less than":"under","fewer than":"under","more than":"over","at most":"within","no more than":"within","no less than":"at least"}.get(m[1],m[1])+" "+{"ten":"10","fifteen":"15"}.get(m[2],m[2])+" minutes",text)
    text = re.sub(r"\b(?:but|yet) (?:not|never) both\b","xorflag",text)
    text = re.sub(r"\b(?:but|yet) (?=(?:were |was |are |also )?(?:delivered |refunded|late|early|discounted|on time|had |received ))","and ",text)
    text = re.sub(r"\b(not|never) (?:delivered|received|given|arriving|arrive|arrived|charged) ","not ",text)
    text = re.sub(r"\b(?:did not|didn't) (?:receive|get|have) ","not ",text)
    text = re.sub(r"\b(had|got|received|with) free delivery\b(?! (?:users|customers|group|arm|buyers))",r"\1 waived",text)
    text = re.sub(r"\bbut (?:had|received|got) ","and ",text)
    text = re.sub(r"\bnon[- ]?zero delivery (?:fee|charge)\b","paid",text)
    for pattern, replacement in NORMAL:
        text = re.sub(r"\b(?:"+pattern+r")(?!\w)",replacement,text)
    text = re.sub(r"\b(?:neither|nor)\b",lambda x:"not" if x[0]=="neither" else "and not",text)
    text = re.sub(r"\bbut (?:were |was )?(?=not |no |without )","and ",text)
    text = re.sub(r"\bor later\b","or late",text)
    text = re.sub(r"\b(?:without|no) (?:a |any )?", "not ",text)
    text = re.sub(r"\bnot any (?=discounted|refunded)","not ",text)
    return " ".join(text.split())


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
            elif self.op=="xor":
                result = result ^ mask
            elif self.op=="or":
                result = result | mask
            else:
                result = result & mask
        return True if result is None else result

    def mask(self,frame):
        return self.evaluate(frame)

    def label(self):
        def describe_term(node):
            if isinstance(node,Expression):
                return "("+node.label()+")"
            return next(name for name,value in RULES.items() if value==node)
        return (" "+self.op+" ").join(("not " if neg else "")+describe_term(node)
                                       for node,neg in self.terms) or "matching"


def expression(clause):
    """Compile one clause. Parentheses bind explicitly. Never guess mixed precedence."""
    atoms = list(PRED.finditer(clause))
    if not atoms:
        return Expression(())
    if len(atoms)>24 or clause.count("(")>8 or clause.count("(")!=clause.count(")"):
        raise ValueError("Use balanced parentheses and at most 24 conditions.")
    stack = []
    terms, ops = [], []
    def finish():
        if len(set(ops))>1 or len(ops)!=len(terms)-1:
            raise ValueError("Group mixed conditions with parentheses, for example (late or refunded) and discounted.")
        op = ops[0] if ops else "and"
        if op=="or" and terms[0][1] and not stack and not all(neg for _,neg in terms):
            raise ValueError("Which conditions should be excluded? Use ‘neither late nor refunded’ or ‘(not late) or refunded’.")
        if op=="versus" and stack:
            raise ValueError("Compare only at the outer level.")
        return Expression(tuple(terms),op)
    pos=0
    for i,atom in enumerate(atoms):
        gap=clause[pos:atom.start()]
        for _ in range(gap.count(")")):
            if not stack:
                raise ValueError("Check the placement of parentheses.")
            child=finish()
            terms,ops,neg=stack.pop()
            terms.append((child,neg))
        if i:
            links=re.findall(r"\b(and|or|versus|vs|xor)\b",gap)
            if not links and "," in gap and i+1<len(atoms):
                next_link = re.findall(r"\b(and|or)\b",clause[atom.end():atoms[-1].start()])
                if next_link:
                    links = [next_link[-1]]
            if len(links)>1:
                raise ValueError("Choose one connector between each pair of conditions.")
            if not links and not (atom["neg"] or re.search(r"\b(?:orders?|were|had|with|arrived|received|are|delivered|got|was|came|is)\b",gap)):
                raise ValueError("Join conditions with AND or OR.")
            op=links[0] if links else "and"
            ops.append("versus" if op=="vs" else op)
        for opening in re.finditer(r"(not )?\(",gap):
            stack.append((terms,ops,bool(opening[1])))
            terms,ops=[],[]
        terms.append((RULES[atom["term"]],bool(atom["neg"])))
        pos=atom.end()
    for _ in range(clause[pos:].count(")")):
        if not stack:
            raise ValueError("Check the placement of parentheses.")
        child=finish()
        terms,ops,neg=stack.pop()
        terms.append((child,neg))
    if stack:
        raise ValueError("Check the placement of parentheses.")
    result=finish()
    if "xorflag" in clause:
        if result.op!="or" or len(result.terms)!=2:
            raise ValueError("Use ‘A or B but not both’ for two alternatives.")
        return Expression(result.terms,"xor")
    return result


def calculate(con, plan):
    filters = plan.numerator.filters
    percentage = plan.denominator is not None
    base = plan.denominator.filters if percentage else filters
    expr, qualifier, split = plan.outcome, plan.reference, plan.split
    operator = expr.op
    frame = data(con,"outcomes")
    selected = scope(frame,filters)
    ref = scope(frame,base)
    def total(mask):
        return int(frame.loc[mask,"n"].sum())
    if qualifier and qualifier.terms:
        mask = qualifier.evaluate(frame)
        ref &= mask
        selected &= mask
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
        lines = [render(Expression((item,))) for item in expr.terms]
    else:
        lines = [render(expr)]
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
