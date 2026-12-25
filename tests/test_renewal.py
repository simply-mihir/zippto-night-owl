"""Read-only contract checks for the released chat and untouched forecast horizon."""
import json
from datetime import timedelta
from pathlib import Path

import pytest
from zippto.prospective import CITIES, START, evaluate
import shared_query
import ask

ROOT=Path(__file__).resolve().parents[1]


def test_prospective_guardrails():
    # Synthetic inputs only. No future actuals shipped with the challenge.
    rows=[dict(date_ist=str(START+timedelta(days=i)), city=c, policy="original_assignment",
               open_stores="4", delivered_night_orders="125") for i in range(28) for c in CITIES]
    result=evaluate(rows)
    assert result["actual"]==14000 and result["policy_covered"]
    assert result["errors"]["seasonal"]["absolute"]==152
    for bad in (rows[:-1],rows+[rows[0]],[dict(rows[0],policy="all_paid")]+rows[1:],
                [dict(rows[0],open_stores="3")]+rows[1:],[dict(rows[0],delivered_night_orders="-3")]+rows[1:]):
        with pytest.raises(ValueError):
            evaluate(bad)
    rows[0]['delivered_night_orders']='0'
    rows[1]['delivered_night_orders']='1500'
    assert not evaluate(rows)['policy_covered']


def test_audit_handoff():
    for question, numbers in [
        ("Which city recorded the smallest night basket on average in week 10?", ["Mumbai","469.87"]),
        ("Compare Mumbai night AOV in week 9 with Bengaluru night AOV in week 16.",["460.65","483.89"]),
        ("What was the median order value at night for Gurugram in week 15?",["429.10"]),
        ("In week 10, count night orders in Mumbai worth at least ₹525.",["362"]),
        ("How many users ordered only at night?",["1,228"]),
        ("median order value",["503.67"]),
        ("What is the AOV for night buyers?",["526.14"]),
        ("How many orders did night customers place in the daytime?",["30,842"]),
        ("How many assigned customers in Hyderabad did not order at night in week 12?",["6,953"]),
    ]:
        reply=ask.dashboard_answer(None,question)
        assert reply.understood and all(n in reply.text for n in numbers),reply


def test_histogram_all_bins(con):
    data=json.loads((ROOT/"app/data/instant.json").read_text())
    counts={}
    for row,encoded in zip(data['facts'],data['hist'],strict=True):
        c,w,b,a=row[:4]
        amount=0
        for code in encoded.split(','):
            values=[int(x,36) for x in code.split('.')]
            amount+=values[0]
            counts[data['cities'][c],w,b,a,amount]=(values[1] if len(values)>1 else 1, values[2] if len(values)>2 else 0)
    expected=con.execute("""select city,week_no,is_night,experiment_group='free_delivery',
        floor(gmv)::int,count(*),countif((gmv*100)::bigint%100=0) from fct_orders group by all""").fetchall()
    assert counts=={tuple(r[:5]):tuple(r[5:]) for r in expected}


def test_cutoff_boundary_semantics(con):
    prompts,expected=[],[]
    for v in [1,53,350,517,525,642,999,1502,4089]:
        for phrase,symbol in [('above','>'),('under','<'),('at least','>='),('at most','<='),('exactly','=')]:
            prompts.append(f'Count orders worth {phrase} ₹{v} in all 16 weeks')
            expected.append(con.execute(f'select count(*) from fct_orders where gmv {symbol} ?', [v]).fetchone()[0])
    assert [r.get('value') for r in shared_query.batch(prompts)]==expected


def test_price_and_quantile_safety():
    questions=['P87 order value for Mumbai in week 11','P90 order value in Kolkata',
        'Median order value of refunded orders in week 10','Average basket for night orders in week 77',
        'Compare Mumbai AOV in W9 with Hyderabad GMV in W16','Count night orders above ₹512.45',
        'Median night basket value across weeks 10 to 13','P75 night order value for Friday']
    for q,r in zip(questions,shared_query.batch(questions),strict=True):
        assert not r['ok'],(q,r)
