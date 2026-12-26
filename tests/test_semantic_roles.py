"""Business phrasing should preserve scope and denominator across both measures."""
import pytest
import shared_query


def test_metric_pairs(con):
    for city,week,group,arm in [('Hyderabad',12,'comparison','control'),('Mumbai',10,'treatment','free_delivery')]:
        scope=f'in {city} at night for the {group} group in week {week}'
        typical,refund=shared_query.batch([
            f'What was the typical checkout value {scope}?',
            f'How much of GMV {scope} did we give back in refunds?'])
        expected=con.execute("""SELECT avg(gmv),median(gmv),sum(refund_amount),
                100*sum(refund_amount)/sum(gmv) FROM fct_orders
                WHERE city=? AND week_no=? AND experiment_group=? AND is_night""",
                [city,week,arm]).fetchone()
        assert [m['value'] for r in (typical,refund) for m in r['measures']]==pytest.approx(
            list(map(float,expected)),abs=.0051)


def test_role_binding(con):
    rank,count,forecast=shared_query.batch([
        'Which city earned the least contribution per daytime order in week 15?',
        'In week 14 how many Mumbai night baskets cleared ₹588 without a refund?',
        'If we give everyone free delivery how many overnight orders should we plan for over the next 28 days?'])
    cities=con.execute("""SELECT city,avg(margin_before_store) FROM fct_orders
        WHERE week_no=15 AND NOT is_night GROUP BY 1 ORDER BY 2""").fetchall()
    assert [r['label'] for r in rank['rows']]==[c for c,_ in cities]
    assert count['value']==con.execute("""SELECT count(*) FROM fct_orders
        WHERE city='Mumbai' AND is_night AND week_no=14 AND gmv>588 AND refund_amount=0""").fetchone()[0]
    assert round(forecast['value'])==14017


def test_unsupported_scopes():
    for r in shared_query.batch(['How much of GMV in Nagpur was refunded?',
                               'How many night orders contained milk in Mumbai?',
                               'Forecast night orders over 90 days if we give everyone free delivery',
                               'Did free delivery permanently improve retention?',
                               'Count orders for premium subscribers in Mumbai']):
        assert not r['ok'],r


def test_ratio_grain_and_ranking(con):
    result=shared_query.query('Which city posted the highest revenue per order at night during week 14?')
    truth=con.execute("""SELECT city,avg(net_revenue) FROM fct_orders
        WHERE is_night AND week_no=14 GROUP BY city ORDER BY 2 DESC""").fetchall()
    assert [r['label'] for r in result['rows']]==[c for c,_ in truth]
    assert [r['value'] for r in result['rows']]==pytest.approx([x for _,x in truth])
    queries=[]
    expected=[]
    for measure,col in [('net revenue','net_revenue'),('delivery fees','delivery_fee'),('refund amount','refund_amount')]:
        for denom,unit in [('active buyer','distinct customer_id'),('delivered order','*')]:
            queries.append(f'{measure} per {denom} in Mumbai in week 11')
            expected.append(con.execute(f"""SELECT sum({col})/count({unit}) FROM fct_orders
                WHERE city='Mumbai' AND week_no=11""").fetchone()[0])
    assert [r['value'] for r in shared_query.batch(queries)]==pytest.approx(expected)


def test_time_offsets_and_shopper_counts(con):
    base='Show the net GMV per active buyer in Hyderabad in week 9'
    for edit,week in [('same for Gurugram two weeks later',11),('Gurugram 4 weeks earlier',5)]:
        actual=shared_query.follow_up(base,edit)
        expected=con.execute("""SELECT sum(gmv-refund_amount)/count(distinct customer_id)
            FROM fct_orders WHERE city='Gurugram' AND week_no=?""",[week]).fetchone()[0]
        assert actual['value']==pytest.approx(expected)
    assert not shared_query.follow_up(base,'same nine weeks later')['ok']
    prompts=['How many distinct shoppers bought overnight in Hyderabad twice or more in week 15?',
             'How many shoppers in Bengaluru ordered at night twice or more in week 11?']
    for r,city,week in zip(shared_query.batch(prompts),['Hyderabad','Bengaluru'],[15,11],strict=True):
        expected=con.execute("""SELECT count(*) FROM (SELECT customer_id FROM fct_orders
            WHERE is_night AND city=? AND week_no=? GROUP BY 1 HAVING count(*)>=2)""",[city,week]).fetchone()[0]
        assert r['value']==expected


def test_experiment_scope_and_unknown_fields():
    q='Did free shipping still move the needle on order frequency in the last fortnight'
    result=shared_query.query(q+'?')
    assert 'Inconclusive' in result['text'] and result['value']==pytest.approx(3.665,abs=.001)
    for reply in shared_query.batch([q+' in Mumbai?', 'What was the average tip per delivery?',
                                    'How many orders contained fresh fruit?']):
        assert not reply['ok']
