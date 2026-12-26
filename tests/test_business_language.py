"""Independent order-grain checks of business wording and composable filters."""
import csv
from pathlib import Path

import pytest

import shared_query


def test_finance_service_and_treatment(con):
    cases = [
        ("How much did we lose per night delivery in Gurugram in week 12?",
         "(sum(margin_before_store)-4*7*2300)/count(*)", "city='Gurugram' and week_no=12 and is_night"),
        ("What was the mean ticket size for the treated arm in Bengaluru during week 9 at night?",
         "avg(gmv)", "city='Bengaluru' and week_no=9 and is_night and experiment_group='free_delivery'"),
        ("How many late deliveries were there in Mumbai at night in week 11 excluding refunds?",
         "count(*)", "city='Mumbai' and week_no=11 and is_night and not is_on_time and refund_amount=0"),
        ("Count orders on Friday or Saturday nights in Gurugram in week 12",
         "count(*)", "city='Gurugram' and week_no=12 and is_night and isodow(order_date) in (5,6)"),
        ("Count day orders in Mumbai on Mondays, Wednesdays and Fridays in week 10",
         "count(*)", "city='Mumbai' and week_no=10 and not is_night and isodow(order_date) in (1,3,5)"),
        ("Count all orders in Bengaluru on Saturday or Sunday before 2 am during week 10",
         "count(*)","city='Bengaluru' and week_no=10 and order_hour<2 and isodow(order_date)>5"),
        ("What share of Mumbai night sales was returned as refunds?",
         "100*sum(refund_amount)/sum(gmv)", "city='Mumbai' and is_night"),
    ]
    answers=shared_query.batch([q for q,_,_ in cases])
    for (q,expr,scope),r in zip(cases,answers,strict=True):
        n=con.execute(f"SELECT {expr} FROM fct_orders WHERE is_post_launch AND {scope}").fetchone()[0]
        assert r.get('value')==pytest.approx(float(n),abs=.005),(q,r,n)


def test_rank_direction_and_scope(con):
    expected=con.execute("""SELECT city,100*sum(refund_amount)/sum(gmv)
        FROM fct_orders WHERE is_night AND week_no=13 GROUP BY 1 ORDER BY 2 DESC""").fetchall()
    for suffix in ('',' descending',' in ascending order'):
        result=shared_query.query('Rank cities by night refund rate for week 13'+suffix)
        ordered=expected[::-1] if 'ascending' in suffix else expected
        assert [r['label'] for r in result['rows']]==[k for k,_ in ordered]
        assert [r['value'] for r in result['rows']]==pytest.approx([x for _,x in ordered])


def test_clock_windows(con):
    cases=[
        ('How many orders did Mumbai get from 03:30 to 04:30 in week 13?', 'Mumbai',13,210,270,'true'),
        ('Count orders in Gurgaon between 23:45 and 00:15 during week 15','Gurugram',15,1425,15,'true'),
        ('How many night orders did Hyderabad receive between 12:20 am and 1:34 am in week 10?',
         'Hyderabad',10,20,94,'is_night'),
        ('How many orders in Mumbai were placed between 09:15 and 10:45 in week 14, excluding refunds?',
         'Mumbai',14,555,645,'refund_amount=0'),
        ('Count control deliveries in Bengaluru from 08:14 to 12:03 in week 9 that were late or refunded',
         'Bengaluru',9,494,723,"experiment_group='control' and (not is_on_time or refund_amount>0)"),
    ]
    for (q,c,w,l,h,extra),r in zip(cases,shared_query.batch([a[0] for a in cases]),strict=True):
        n=con.execute(f"""WITH orders AS (SELECT *,hour(created_ist)*60+minute(created_ist) t FROM fct_orders)
             SELECT count(*) FROM orders WHERE city=? AND week_no=? AND ({extra})
             AND (t>=? {'AND' if l<h else 'OR'} t<?)""",[c,w,l,h]).fetchone()[0]
        assert r.get('value')==n,(q,r,n)


def test_window_and_policy():
    first,last,paid,free=shared_query.batch([
        'What happened to night orders per assigned user in the opening fortnight under free delivery?',
        'Did the waiver still boost night volume in the final fortnight?',
        'Forecast the number of overnight orders next month if everybody pays',
        'Estimate night demand over the next four weeks with free delivery for all'])
    assert first['value']==pytest.approx(31.895,abs=.001)
    assert 'Inconclusive' in last['text']
    with (Path(__file__).parents[1]/'report/tables/forecast_network.csv').open() as f:
        expected=[float(r['orders']) for r in csv.DictReader(f) if r['period']=='All 28 nights']
    assert [paid['value'],free['value']]==expected[1:]
    assert '28 nights' in paid['detail']


def test_multi_slot_followups_and_rejections():
    q=shared_query.follow_up('Show the day GMV in Mumbai in week 12','do that for the next week in Bengaluru')
    assert q['value']==pytest.approx(3499539.16)
    for r in shared_query.batch([
        'Count deliveries in Delhi from 03:15 to 04:00',
        'Count orders in week 10 from 01:72 to 03:40',
        'Count late orders from 9:00 to 11:30 pm',
        'GMV in Mumbai between 02:20 and 02:30',
        'Estimate night orders next month if everyone pays in Chennai',
        'What percentage of buyers were 23 years old?',
        'Will reversing the fee waiver definitely increase conversion?',
        'How many cancelled orders in Mumbai?']):
        assert not r['ok'],r


def test_financial_denominators_and_choice_prompts():
    for unit in ('transaction','purchase','checkout','shipment'):
        result=shared_query.query(f'Earnings on each {unit} in Hyderabad at night')
        assert result['value']==pytest.approx(-52.14,abs=.005)
    r=shared_query.follow_up('', 'What was the sales amount in Bombay in week 14?')
    assert not r['ok'] and 'gross GMV' in r['text']
    assert r['options']==['Mumbai gmv in week 14','Mumbai net gmv in week 14']
    assert not shared_query.query('Earnings on each rider in Hyderabad at night')['ok']


def test_spend_denominators(con):
    queries = ['How much did each shopper spend in Mumbai in week 12?',
               'Net GMV per active buyer in Mumbai in week 12',
               'Mean basket value in Mumbai in week 12']
    observed=shared_query.batch(queries)
    expected=con.execute("""SELECT sum(gmv)/count(distinct customer_id),
        sum(gmv-refund_amount)/count(distinct customer_id),avg(gmv)
        FROM fct_orders WHERE city='Mumbai' AND week_no=12""").fetchone()
    assert [r['value'] for r in observed]==pytest.approx(expected,abs=.005)
