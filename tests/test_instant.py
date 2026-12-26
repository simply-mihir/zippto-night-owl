"""Check the deployed calculator without using its parser to generate expected results."""
import json
from pathlib import Path
import re
import subprocess
import pytest
import pandas as pd
from field_eval import evaluate, BANK, ROOT, cases
from zippto.release import instant_bundle

ENGINE=ROOT/"app/semantic.js"
BANKS=(BANK,BANK.with_name("transfer200.psv"),BANK.with_name("blind200.psv"),BANK.with_name("composition200.psv"),BANK.with_name("sealed200.psv"),BANK.with_name("final200.psv"))


@pytest.mark.parametrize('source',BANKS)
def test_field_replay(con,source):
    rows=list(evaluate(con,ENGINE,source))
    assert len(rows)==200
    assert not [r for r in rows if r['status']!='correct']


def test_unique_questions():
    before=[s.split('|')[0] for s in BANK.with_name("order_questions.psv").read_text().splitlines()]
    now=[q for f in BANKS for _,q,*_ in cases(f)]
    norm=lambda q:re.sub(r'[^a-z0-9]','',q.lower())
    assert len(set(map(norm,now))-set(map(norm,before)))==1200


def instant(questions):
    js="""const m=require('./app/semantic.js'),data=require('./app/data/instant.json');
    console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0,'utf8')).map(q=>m.run(data,q))))"""
    return json.loads(subprocess.check_output(['node','-e',js],input=json.dumps(questions),text=True,cwd=ROOT))


def test_protect_unavailable_metrics():
    for reply in instant(['AOV in Delhi','What is the average age of night buyers?', 'Orders for week 25',
                          'How many orders over ₹517.31 in week 10?', 'Night orders that were late or refunded and discounted',
                          'How many deliveries at night took over 12 minutes?', 'Night orders in March',
                          'What was the weather?', 'How many orders took less than 15 minutes and cost above ₹500?',
                          'How many orders were refunded in Mumbai and late in Hyderabad?', 'How many orders before week 1?',
                          'How many orders cost over ₹250.50?', 'How many users ordered only at night on Fridays?',
                          'Orders between 8 AM and 10 AM at night', 'Number of test orders in Bengaluru']):
        assert not reply['ok'],reply
        assert reply['suggestion']


def test_instant_clauses(con):
    rows=BANK.with_name('order_questions.psv').read_text().splitlines()
    con.execute("""CREATE OR REPLACE TEMP VIEW instant_dev AS SELECT customer_id,created_ist t,
      is_night n,week_no w,gmv g,discount disc,city='Gurugram' gu,city='Bengaluru' be,
      city='Mumbai' mu,city='Hyderabad' hy,experiment_group='control' ctrl,delivery_fee fee,
      refund_amount ref,refund_amount=gmv fullr,refund_amount>0 and refund_amount<gmv part,
      delivered_minutes mins,promised_minutes promise,not is_on_time late,
      delivered_minutes<promised_minutes early,margin_before_store cm
      FROM fct_orders WHERE is_post_launch""")
    for row,result in zip(rows,instant([r.split('|')[0] for r in rows]),strict=True):
        q,base,dest,agg=(row+'|||').split('|')[:4]
        assert result['ok'],q
        measure=agg or (f'countif({dest}),count(*)' if dest else 'count(*)')
        query=f'SELECT {measure} FROM instant_dev WHERE {base}'
        if agg=='repeat':
            query=f'SELECT 100*avg((k>=2)::int) FROM (SELECT customer_id,count(*) k FROM instant_dev WHERE {base} GROUP BY 1)'
        expected=con.execute(query).fetchone()
        if dest:
            assert list(expected)==result['rows'][0]['ratio'],q
        else:
            assert result['value']==pytest.approx(float(expected[0]),abs=.005),q


def test_embedded_program():
    page=(ROOT/'.github/fixtures/browser.html').read_text()
    assert instant_bundle() in page
    package=json.loads((ROOT/'browser-text.json').read_text())
    assert 'app/data/instant.json' not in package
    assert package['app/semantic.js']==ENGINE.read_text()
    assert "files['app/data/instant.json']=JSON.stringify(instantData)" in page
    program=page.split('<script type="module">')[1].split('</script>')[0]
    subprocess.run(['node','--input-type=module','--check'],input=program,text=True,check=True)
    assert 'modulepreload' not in page and "el('open').onclick=launch" in program
    assert 'submitQuestion(question.value)' in program
    assert 'import(' not in program.split('async function launch(')[0]
    assert all(q in program for q in ['chat-ready','chat-reply'])


def test_replay_audit_in_both_streamlit_engines(monkeypatch):
    import ask, browser_db, metrics
    data=json.loads((BANK.parent/'prior_audit.json').read_text())
    replies=instant(list(data))
    with metrics.connect() as sql:
        web=browser_db.Connection()
        for (question,expected),result in zip(data.items(),replies,strict=True):
            assert result['value']==pytest.approx(expected,abs=.005),question
            for browser,db in [(False,sql),(True,web)]:
                monkeypatch.setattr(metrics,'BROWSER',browser)
                a=ask.answer(db,question)
                assert a.understood and re.search(r'(?<!\d)'+re.escape(str(expected))+r'(?!\d)',a.text.replace(',','')),a.text


def test_forecast_horizon_selection():
    df=pd.read_csv(ROOT/'report/tables/forecast_nested.csv')
    weekly=pd.read_csv(ROOT/'report/tables/forecast_weekly.csv')
    assert df.groupby('horizon').size().to_dict()=={7:6,14:5,21:4,28:3}
    for r in df.itertuples():
        settled=weekly.loc[weekly.training+7<=r.training]
        assert settled.training.nunique()==r.inner_weeks
        best='Same night last week' if r.inner_weeks<2 else settled.groupby('model').absolute_error.mean().idxmin()
        assert r.selected==best
        assert r.covered==int(r.low<=r.actual<=r.high)
        assert r.score80==pytest.approx(r.high-r.low+10*max(r.low-r.actual,0,r.actual-r.high))
