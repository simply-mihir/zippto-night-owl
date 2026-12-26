"""Regression examples and independent order-level checks for released counts."""
import json
from pathlib import Path

import pandas as pd
import pytest

import shared_query

ROOT = Path(__file__).resolve().parents[1]


def test_joint_calendar_and_outcomes(con):
    cases = [
        ("How many Gurugram night orders exceeded ₹617 and arrived late?",
         "city='Gurugram' AND is_night AND gmv>617 AND NOT is_on_time"),
        ("Count late night orders above ₹617 in Gurugram",
         "city='Gurugram' AND is_night AND gmv>617 AND NOT is_on_time"),
        ("How many night orders in Hyderabad were placed on Sundays in week 11?",
         "is_night AND city='Hyderabad' AND week_no=11 AND isodow(order_date)=7"),
        ("How many night orders in Bengaluru came from first-time buyers in week 13?",
         "is_night AND city='Bengaluru' AND week_no=13 AND seq=1"),
    ]
    for op, sign in [('above','>'),('below','<'),('at least','>='),('at most','<=')]:
        for phrase, condition in [('late','NOT is_on_time'), ('on time','is_on_time'),
                                  ('refunded','refund_amount>0'),('late and refunded','NOT is_on_time AND refund_amount>0')]:
            cases.append((f"How many orders {op} ₹500 were {phrase}?",f"gmv {sign} 500 AND {condition}"))
    answers=shared_query.batch([q for q,_ in cases])
    for (question,where),result in zip(cases,answers,strict=True):
        expected=con.execute(f"""WITH numbered AS (
            SELECT *,row_number() OVER(PARTITION BY customer_id ORDER BY created_ist,order_id) seq
            FROM fct_orders)
            SELECT count(*) FROM numbered WHERE is_post_launch AND {where}""").fetchone()[0]
        assert result.get('value')==expected,(question,result,expected)


def test_semantic_roles():
    a,b,c,d=shared_query.batch([
        'In week 14 what did a typical Hyderabad night basket cost on average?',
        'Which city bled the most cash per night delivery once store costs are included?',
        'Rank the cities by contribution margin per night order, worst first please',
        'Did waiving the fee cause more people to try nights or just more orders per person?'])
    assert a['value']==pytest.approx(487.07,abs=.005)
    for reply in [b,c]:
        assert reply['rows'][0]['label']=='Hyderabad'
        assert reply['value']==pytest.approx(-52.14,abs=.005)
    assert '14.85%' in d['text'] and 'inconclusive' in d['text']
    result=shared_query.follow_up('Hyderabad night AOV for the control group during week 14',
                                  'And one week earlier, keeping the same arm?')
    assert result['value']==pytest.approx(491.55,abs=.005)


def test_staffing_grid():
    tables=ROOT/'report/tables'
    frame=pd.read_csv(tables/'forecast_staffing.csv')
    check=json.loads((tables/'scalars.json').read_text())['forecast_check']
    assert frame.shape==(4,6)
    assert (frame.iloc[:,1:5].sum(axis=1)==frame.total).all()
    assert frame.total.sum()==round(check['ensemble'])


def test_composed_filters(con):
    tests = [
        ('Count Mumbai night orders on weekends above ₹483 in week 12',
         "city='Mumbai' and is_night and gmv>483 and week_no=12 and isodow(order_date)>5"),
        ('How many night orders in Gurugram during week 11 were not on Sundays?',
         "city='Gurugram' and is_night and week_no=11 and isodow(order_date)<>7"),
        ('Count late day orders in Hyderabad excluding Fridays at most ₹601',
         "city='Hyderabad' and not is_night and not is_on_time and isodow(order_date)<>5 and gmv<=601"),
        ('How many Mumbai night orders were placed before 2 am in week 13?',
         "city='Mumbai' and order_hour<2 and week_no=13"),
        ('Count Bengaluru night orders on Mondays above ₹420 that were refunded',
         "city='Bengaluru' and is_night and isodow(order_date)=1 and gmv>420 and refund_amount>0"),
    ]
    for (prompt,where),reply in zip(tests,shared_query.batch([q for q,_ in tests]),strict=True):
        n=con.execute(f"select count(*) from fct_orders where is_post_launch and {where}").fetchone()[0]
        assert reply.get('value')==n,(prompt,reply,n)


def test_roles_and_followups():
    r=shared_query.batch([
        'How many Hyderabad night buyers made exactly four purchases at night since launch?',
        'Which market lost the least per overnight delivery after paying for stores?',
        'For every hundred night orders in Hyderabad, how many missed the promise?',
        'What did we give up in margin per assigned customer by dropping the midnight fee?',
    ])
    assert [v['value'] for v in r]==pytest.approx([273,-1.77,19.92,-12.48],abs=.005)
    f=shared_query.follow_up('Count night orders in Mumbai in week 14',
                            'Same city but switch to day and go back a week')
    assert f['value']==5472


def test_staffing_error_distribution():
    from itertools import product
    import numpy as np
    tables=ROOT/'report/tables'
    check=json.loads((tables/'scalars.json').read_text())['forecast_check']
    weekly=pd.read_csv(tables/'forecast_weekly.csv')
    blend=weekly[weekly.model=='Equal seasonal and decay']
    draws=[check['ensemble']+sum(p) for p in product(blend.actual-blend.predicted,repeat=4)]
    assert len(draws)==check['staff_paths']==1296
    assert np.quantile(draws,[.1,.9])==pytest.approx([check['staff_low'],check['staff_high']],abs=.001)


def test_semantic_composition(con):
    queries = [
            "Which city came closest to breaking even per order overnight including store overhead?",
            "What portion of the money spent on night baskets in Mumbai came back as refunds?",
            "If we scrap the delivery charge, how much contribution do we forfeit per randomized user?",
            "Did the waiver still boost night volume in the final fortnight?",
            "Count Mumbai night orders that were late in week 16 across all days of the week.",
            "How many Mumbai night orders after 1 am but before 3 am were late in week 12?",
            "GMV for Hyderabad night orders in week 14 → keep the same week but make it Mumbai daytime",
            "Count Hyderabad night orders placed on weekdays or refunded in week 15",
            "What was the total GMV of late night orders over ₹733 in Gurugram in week 9?"
    ]
    answers = shared_query.batch(queries)
    answers[6] = shared_query.follow_up(*queries[6].split(' → '))
    sql = [
        "count(*) FROM fct_orders WHERE city='Mumbai' AND week_no=16 AND is_night AND NOT is_on_time",
        "count(*) FROM fct_orders WHERE city='Mumbai' AND week_no=12 AND hour(created_ist) IN (1,2) AND NOT is_on_time",
        "sum(gmv) FROM fct_orders WHERE city='Mumbai' AND week_no=14 AND NOT is_night",
        "count(*) FROM fct_orders WHERE city='Hyderabad' AND week_no=15 AND is_night AND (isodow(order_date)<=5 OR refund_amount>0)",
        "sum(gmv) FROM fct_orders WHERE city='Gurugram' AND week_no=9 AND is_night AND gmv>733 AND NOT is_on_time",
    ]
    expected = [-1.77,2.82,-12.48,3.665] + [float(con.execute("SELECT "+s).fetchone()[0]) for s in sql]
    assert [r['value'] for r in answers] == pytest.approx(expected, abs=.005)
    assert 'Inconclusive' in answers[3]['text']


def test_generated_plans_are_untrusted():
    import subprocess
    subprocess.run(['node','-e',"""
      const api=require('./app/semantic.js'),db=require('./app/data/instant.json');
      const assert=require('node:assert/strict');
      for(const metric of api.schema.metric){
        const q=api.proposal(db,{metric,city:'Mumbai',week:13,period:'night',arm:'control'});
        assert(q && api.run(db,q).ok);
      }
      for(const p of [null,{},[],{metric:'gmv',sql:'SELECT 1'},{metric:'orders',week:99},
        {metric:'orders',city:'Delhi'},{metric:'gmv',outcome:'late'},{metric:'orders',week:13,by:'week'}])
        assert.equal(api.proposal(db,p),null);
    """],cwd=ROOT,check=True)


def test_explicit_scope_beats_generated_scope():
    import subprocess
    subprocess.run(['node','-e',"""
      const api=require('./app/semantic.js'),db=require('./app/data/instant.json');
      const assert=require('node:assert/strict');
      const wrong={metric:'orders',by:'city',period:'night'};
      for (const [q,expected] of [
        ['In Bangalore what did the average midnight basket cost?', 'Bengaluru night aov'],
        ['How many orders reached customers late in Mumbai in week 15?', 'count Mumbai late orders in week 15'],
        ['Break down night GMV by city','night gmv by city'],
        ['How many night orders were refunded in Gurgaon in week 11?', 'count Gurugram refunded night orders in week 11']
      ]) {
        assert.equal(api.grounded(db,q),expected);
        assert.equal(api.grounded(db,q,wrong),expected);
      }
      assert.equal(api.grounded(db,'Sales in Hyderabad at night',{metric:'aov'}),null);
      const options=api.salesChoices('What was the sales figure in Bengaluru during week 11?');
      assert.deepEqual(options.map(q=>api.grounded(db,q)),['Bengaluru gmv in week 11','Bengaluru net gmv in week 11']);
      assert.equal(api.grounded(db,'Sales in week 13 except Mumbai',{metric:'gmv'}),null);
      assert.equal(api.grounded(db,'Sales by city',{metric:'unsupported'}),null);
    """],cwd=ROOT,check=True)
