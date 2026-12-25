"""Replay the frozen public list. Expected values come from the cleaned fact grain."""
import json
from pathlib import Path
import subprocess

import pytest

ROOT=Path(__file__).resolve().parents[1]


def test_live_list(con):
    con.execute("""create or replace temp table live_numbered as select *,
        row_number() over(partition by customer_id order by created_ist,order_id) as seq
        from fct_orders""")
    cases=[]
    for i in range(200):
        j,k=divmod(i,8)
        c=['Gurugram','Mumbai','Bengaluru','Hyderabad'][(k+j)%4]
        w=9+(k*3+j)%8
        b='night' if (k//2+j)%2 else 'day'
        arm='control' if k%2 else 'free_delivery'
        t=281+((i*67)%419)
        base=f"city='{c}' and week_no={w} and is_night={b=='night'}"
        armfilter=f"experiment_group='{arm}'"
        expressions=[
        ("count(*)",f"not is_on_time and gmv>{t}"),
        ("count(*)",f"refund_amount>0 and gmv<{t}"),
        ("count(*)",f"is_on_time and gmv>={t}"),
        ("count(*)",f"not is_on_time and gmv<={t}"),
        ("count(*)","isodow(order_date)=6"),
        ("count(*)","isodow(order_date)<6 and not is_on_time"),
        ("count(*)","isodow(order_date)>5 and refund_amount>0"),
        ("count(*)","isodow(order_date)=2 and is_on_time"),
        ("avg(gmv)",armfilter),
        ("sum(gmv-refund_amount)",'true'),
        ("avg(gmv)",'true'),
        ("count(*)",armfilter),
        ("count(distinct customer_id)",'true'),
        ("sum(gmv)",armfilter),
        ("avg(delivered_minutes)",'true'),
        ("100*sum(refund_amount)/sum(gmv)",'true'),
        ("100*avg(is_on_time::int)",'true'),
        ("quantile_cont(gmv::double,0.9)",'true'),
        ("count(*)","not is_on_time or refund_amount>0"),
        ("count(*)",f"gmv>{t} and gmv<{t+172}"),
        ("avg(gmv)",armfilter),
        ("count(*)",f"gmv>{t}"),
        ("sum(gmv)",'true'),
        ("count(*)","seq=1"),
        ("count(*)","not is_on_time and refund_amount=0") ]
        m,f=expressions[j]
        x=con.execute(f"""select {m} from live_numbered where {base} and ({f})""").fetchone()[0]
        cases.append(round(float(x)+1e-9,2))
    prompts=(ROOT/"tests/fixtures/live_list.txt").read_text().splitlines()
    assert len(prompts)==len(set(prompts))==200
    script="""
    const engine=require('./app/semantic'),db=require('./app/data/instant.json');
    const prompts=JSON.parse(require('fs').readFileSync(0,'utf8'));
    console.log(JSON.stringify(prompts.map(line=>{
        const [start,follow]=line.split(' → ');
        const r=engine.turn(db,start,'');
        return follow&&r.ok?engine.turn(db,follow,r.question):r;
    })));
    """
    output=subprocess.check_output(['node','-e',script],cwd=ROOT,text=True,input=json.dumps(prompts))
    for q,expected,result in zip(prompts,cases,json.loads(output),strict=True):
        assert result.get("value")==pytest.approx(expected,abs=.0051),(q,expected,result)
