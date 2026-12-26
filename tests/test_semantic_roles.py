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
