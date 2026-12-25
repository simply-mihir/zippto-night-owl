from datetime import timedelta
import pytest
import shared_query
from zippto.prospective import CITIES, START, extend


def test_sequence():
    q="Mumbai night AOV in week 10"
    for text,expected in [("same for Bengaluru in week 11",478.25),("next week",None),("what about Mumbai",472.74)]:
        reply=shared_query.follow_up(q,text)
        assert reply["ok"],reply
        if expected:
            assert reply["value"]==pytest.approx(expected,abs=.005)
        q=reply["question"]
    for base,turn in [("Compare Mumbai versus Hyderabad night AOV","next week"),
                      ("Night AOV week 16","next week"),("Orders in week 12","previous week in Delhi")]:
        assert not shared_query.follow_up(base,turn)["ok"]


def test_rolling_actuals():
    rows=[dict(date_ist=str(START+timedelta(days=i)),city=c,policy="original_assignment",
               open_stores="4",delivered_night_orders=str(10+i//28)) for i in range(56) for c in CITIES]
    score=extend(reversed(rows))
    assert score['observed_weeks']==16
    assert score['seasonal_checks'][1]['expected']==1120
    assert score['seasonal_checks'][1]['city_night_mae']==1
    assert score['next_28_weekday_mean']['Mumbai']==[11]*28
    for bad in [rows[:-1], rows[:-1]+[rows[-2]], rows[:-1]+[dict(rows[-1],policy='changed')]]:
        with pytest.raises(ValueError):
            extend(bad)


def test_followup_sql_matrix(con):
    import subprocess,json
    from pathlib import Path
    cases=[]
    cities=["Hyderabad","Mumbai","Gurugram","Bengaluru"]
    for j,city in enumerate(cities):
        for w in range(10,15):
            for b in ['day','night']:
                for m,metric in [('AOV','avg(gmv)'),('GMV','sum(gmv)'),('orders','count(*)'),
                                 ('net GMV','sum(gmv-refund_amount)'),('refund rate','100*sum(refund_amount)/sum(gmv)')]:
                    q=f"{cities[j-1]} {b} {m} in week {w-1}"
                    prompt=f"How about {city} next week?"
                    value=con.execute(f"select {metric} from fct_orders where week_no=? and city=? and is_night=?",
                                      [w,city,b=='night']).fetchone()[0]
                    cases.append((q,prompt,float(value)))
    script="""
    const planner=require('./app/semantic.js'),db=require('./app/data/instant.json');
    const turns=JSON.parse(require('fs').readFileSync(0,'utf8'));
    console.log(JSON.stringify(turns.map(([q,p])=>planner.turn(db,p,q))));
    """
    result=json.loads(subprocess.check_output(['node','-e',script],input=json.dumps(cases),text=True,
                                              cwd=Path(__file__).resolve().parents[1]))
    assert len(cases)==200
    for r,(q,p,value) in zip(result,cases,strict=True):
        assert r['ok'] and r['value']==pytest.approx(value,abs=.005),(q,p,r)
