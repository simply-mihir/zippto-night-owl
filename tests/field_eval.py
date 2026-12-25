"""Blind-bank replay. SQL fragments here are reviewer fixtures, never user input."""
from pathlib import Path
import json
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT/"tests/fixtures/field200.psv"
CITIES = dict(mu="Mumbai",be="Bengaluru",gu="Gurugram",hy="Hyderabad")
ALIASES = {**{k:f"city='{v}'" for k,v in CITIES.items()},
    'mh':"city in ('Mumbai','Hyderabad')",'mb':"city in ('Mumbai','Bengaluru')",
    'd':'not n','free':'not ctrl','r':'r>0','exact':'t=promise',
    'full':'fullr','paid25':'fee=25','paid15':'fee=15','zero':'fee=0','paid':'fee>0',
    'union':'(late or r>0)','either':'(r>0 or disc)','xor':'late<>disc','earlypart':'(early or part)'}


def predicate(tag):
    if tag.startswith("!"):
        return "not ("+predicate(tag[1:])+")"
    if tag in ALIASES:
        return ALIASES[tag]
    if tag in ('ctrl','n','late','early','timely','disc','part'):
        return tag
    if match:=re.fullmatch(r'([wh])(\d+)(?::(\d+))?',tag):
        key,lo,hi=match.groups()
        return f"{key} between {lo} and {int(hi)-(key=='h') if hi else lo}"
    op,value = tag[:2],int(tag[2:])
    return ('t' if value<100 else 'g')+dict(gt='>',lt='<',ge='>=',le='<=',eq='=')[op]+str(value)


def setup(con):
    con.execute("""create or replace temp view qa as select customer_id,city,week_no w,order_hour h,
        is_night n, experiment_group='control' ctrl, gmv g, refund_amount r, discount>0 disc,
        discount disc_amount,delivery_fee fee, delivered_minutes t, promised_minutes promise,
        delivered_minutes<=promised_minutes timely, delivered_minutes>promised_minutes late,
        delivered_minutes<promised_minutes early, refund_amount=gmv fullr,
        refund_amount>0 and refund_amount<gmv part, 0.22*(gmv-discount)+delivery_fee rev,
        0.22*(gmv-discount)+delivery_fee-packaging_cost-rider_cost cm
        from fct_orders""")


def prepare(con, tags, metric):
    parts=tags.split()
    if not any(t.startswith('w') for t in parts):
        parts.append('w9:16')
    where=' and '.join('('+predicate(t)+')' for t in parts)
    def scalar(sql):
        return float(con.execute(sql).fetchone()[0])
    def agg(expr):
        return scalar('select '+expr+' from qa where '+where)
    if metric.startswith(('pair:', 'gap:')):
        kind, right, measure = metric.split(':')
        l, r = [prepare(con, side, measure)[0] for side in (tags, right)]
        return (l-r if kind=='gap' else l), [l,r]
    if metric=='orders':
        return agg("count(*)"),None
    if re.fullmatch('p[0-9]+',metric):
        return agg(f'quantile_cont(g::double,{int(metric[1:])/100})'),None
    if metric.startswith('%'):
        expr=' and '.join('('+predicate(t)+')' for t in metric[1:].split())
        pair=con.execute(f'select countif({expr}),count(*) from qa where {where}').fetchone()
        return 100*pair[0]/pair[1],list(pair)
    if metric.startswith('both'):
        lo,hi=map(int,metric[4:].split(':'))
        return scalar(f'select count(*) from (select customer_id from qa where {where} group by 1 having bool_or(w={lo}) and bool_or(w={hi}))'),None
    if metric in ('repeat','repeatpct','repeatvolume','subsequent'):
        expr=dict(repeat='countif(k>1)',repeatpct='100*avg((k>1)::int)',repeatvolume='sum(if(k>1,k,0))',subsequent='sum(k-1)')[metric]
        return scalar(f'select {expr} from (select customer_id,count(*) k from qa where {where} group by 1)'),None
    if metric in ('assigned','perassigned','conversion'):
        filt=' and '.join(predicate(t) for t in parts if t in (*CITIES,'free','ctrl'))
        total=scalar(f"""select count(*) from (select city,experiment_group='control' ctrl
            from dim_customer join dim_experiment using(customer_id)) where {filt}""")
        if metric=='conversion':
            return 100*agg('count(distinct customer_id)')/total,None
        return (total if metric=='assigned' else agg('count(*)')/total),None
    if metric in ('total','unit'):
        # Independently charge all 4 enabled stores per city and all 7 nights per week.
        total=agg("sum(cm)")-2300*4*7*agg("count(distinct (city,w))")
        if metric=='conversion':
            return 100*agg('count(distinct customer_id)')/total,None
        return (total if metric=='total' else total/agg('count(*)')),None
    if ':' in metric.replace('::',''):
        rank,expr=metric.split(':',1)
        if '-' in rank:
            a,b=rank.split('-')
            return prepare(con,tags+' '+a,expr)[0]-prepare(con,tags+' '+b,expr)[0],None
        vals={city:prepare(con,tags+' '+c,expr)[0] for c,city in CITIES.items()}
        target=(min if rank=='low' else max)(vals.values())
        return target,[c for c,v in vals.items() if v==target]
    expr={'buyers':'count(distinct customer_id)','frequency':'count(*)/count(distinct customer_id)',
          'sum(disc)':'sum(disc_amount)'}.get(metric,metric or 'count(*)')
    return agg(expr),None


def cases(bank=BANK):
    for line in bank.read_text().splitlines():
        if line.startswith('#'):
            kind=line[2:]
        elif line:
            yield (kind,*(line+'|').split('|')[:3])


def evaluate(con, engine, source=BANK):
    setup(con)
    bank=list(cases(source))
    runner="""const m=require(process.argv[1]),db=require('./app/data/instant.json');
    for(const q of JSON.parse(require('fs').readFileSync(0,'utf8')))
      console.log(JSON.stringify(m.run(db,q)));"""
    results=subprocess.check_output(['node','-e',runner,str(engine.resolve())],cwd=ROOT,text=True,
             input=json.dumps([r[1] for r in bank])).splitlines()
    for i,((kind,q,tags,metric),line) in enumerate(zip(bank,results,strict=True),1):
        a=json.loads(line)
        target,extra=prepare(con,tags,metric)
        status='declined'
        if a['ok']:
            correct=abs(target-a['value'])<0.00001
            if extra and isinstance(extra[0],str):
                correct &= a['rows'][0]['label'] in extra
            if metric.startswith('%'):
                correct &= a['rows'][0]['ratio']==extra
            if metric.startswith(('pair:', 'gap:')):
                correct &= len(a['rows'])==2 and all(abs(x-r['value'])<.00001 for x,r in zip(extra,a['rows']))
            status='correct' if correct else 'wrong'
        yield dict(id=i,topic=kind,question=q,expected=round(target,6),check=extra,
                   status=status,response=a['text'].splitlines()[0])


if __name__=='__main__':
    import duckdb, sys
    from collections import Counter
    with duckdb.connect(str(ROOT/'data/zippto.duckdb'),read_only=True) as con:
        rows=list(evaluate(con,Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'app/semantic.js', Path(sys.argv[3]) if len(sys.argv)>3 else BANK))
        for r in rows:
            if r['status']!='correct':
                print(r['id'],r['status'],r['question'],r['expected'],r['response'][:49])
        print(Counter(r['status'] for r in rows))
        if len(sys.argv)>2:
            Path(sys.argv[2]).write_text(json.dumps(rows,ensure_ascii=False,indent=1)+'\n')
