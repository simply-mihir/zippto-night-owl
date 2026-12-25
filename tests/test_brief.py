"""Check the live brief and archive wording against both aggregate engines."""
import re
import pytest

import ask
import browser_db
import metrics as m
from zippto.pipeline import RAW


PORTAL = """
How many delivered orders are there after cleaning (all 16 weeks)?
Net GMV (GMV minus refunds) by city since launch, ranked.
Share of orders since launch that are night orders (%).
Average order value (GMV) of night and of day orders since launch.
On-time % (delivered within the promised minutes) for night and day orders since launch.
Contribution margin per order for night and day orders since launch (net revenue after discounts, minus rider, packaging and night store cost, including store-nights with no orders).
Which city has the most negative contribution margin per night order?
Night repeat rate: of customers with a night order since launch, what % placed 2 or more?
Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
How many duplicate order rows did you remove?
How many raw rows have timestamps in UTC?
Experiment: night orders per assigned user in the free-delivery and control groups since launch, and the % lift.
""".strip().splitlines()


@pytest.fixture(scope="module")
def engines():
    with m.connect() as db:
        yield db, browser_db.Connection()


def check_brief(db, questions):
    assert len(questions)==12
    for i, question in enumerate(questions,1):
        reply = ask.answer(db,question)
        assert reply.understood, (question,reply.text)
        if i==2:
            assert reply.table.City.tolist()==["Bengaluru","Mumbai","Gurugram","Hyderabad"]
            assert reply.table["Net GMV"].round(2).tolist()==[32123771.74,29164027.49,17017372.66,16815852.52]
        elif i in (4,5,6,9):
            day, night = {4:(575.30,475.08),5:(66.58,80.31),6:(97.17,-21.52),9:(1.81,2.72)}[i]
            assert reply.table.set_index("Period").iloc[:,0].round(2).to_dict()=={"Day":day,"Night":night}
        else:
            expected = {1:["316,981"],3:["16.89%","29,343 / 173,726"],7:["Hyderabad","-₹52.14"],
                        8:["85.72%","7,687 / 8,968"],10:["3,702"],11:["102,224"],12:["0.7467","0.6501","+14.85%"]}
            assert all(v in reply.text for v in expected[i]),reply.text
        source = ask.answer(db,f"Q{i}")
        assert source.sql and source.sql.startswith(("SELECT","WITH"))


@pytest.mark.parametrize("web",[False,True])
def test_live_brief(engines,monkeypatch,web):
    monkeypatch.setattr(m,"BROWSER",web)
    check_brief(engines[web],PORTAL)


@pytest.mark.parametrize("web",[False,True])
def test_archive_brief(con,engines,monkeypatch,web):
    monkeypatch.setattr(m,"BROWSER",web)
    check_brief(engines[web],[s for s in (RAW/"questions.md").read_text().splitlines() if re.match(r"^\d+\.",s)])


@pytest.mark.parametrize("web",[False,True])
def test_extended_scope(con,engines,monkeypatch,web):
    monkeypatch.setattr(m,"BROWSER",web)
    for city in m.CITIES:
        for period,band in [("night","is_night"),("day","not is_night")]:
            for phrase,condition in [
                    ("arrived earlier than promised","delivered_minutes<promised_minutes"),
                    ("came exactly at the deadline","delivered_minutes=promised_minutes"),
                    ("arrived after their ETA","delivered_minutes>promised_minutes"),
                    ("had a markdown applied","discount>0"),
                    ("were fully refunded","refund_amount=gmv"),
                    ("were partially refunded","refund_amount>0 and refund_amount<gmv")]:
                expected = con.execute(f"""select countif(city=?), count(*) from fct_orders
                    where is_post_launch and {band} and {condition}""",[city]).fetchone()
                q=f"How many {period} orders {phrase} in {city}?"
                r=ask.answer(engines[web],q)
                assert r.understood and f"**{expected[0]:,}**" in r.text,(q,r.text)
                q=f"What share of all {period} orders that {phrase} came from {city}?"
                r=ask.answer(engines[web],q)
                assert r.understood and f"{expected[0]:,} / {expected[1]:,}" in r.text,(q,r.text)
            value=con.execute(f"""select sum(gmv)/count(distinct customer_id) from fct_orders
                where is_post_launch and {band} and city=?""",[city]).fetchone()[0]
            r=ask.answer(engines[web],f"GMV per active buyer in {city} at {period}")
            assert f"₹{value:,.2f}" in r.text,r.text


@pytest.mark.parametrize("q,expected",[
    ("What proportion of all early orders were at night?", "21,027 / 101,340"),
    ("What percentage of all fully refunded orders came from Mumbai?", "12 / 36"),
    ("What percentage of all partially refunded night orders were in week 12?", "171 / 1,342"),
    ("What percentage of refunded orders were fully refunded?", "36 / 5,677"),
    ("What percentage of all refunded night orders were partially refunded?", "1,342 / 1,357"),
    ("How many night orders arrived no later than promised?", "23,566"),
    ("How many orders had no discount?", "142,577"),
    ("How many orders got no money back?", "168,049"),
    ("How many orders arrived exactly at the promised minute?", "18,362"),
    ("What fraction of orders in Mumbai arrived late?", "30.84%"),
    ("What was the gross profit per order?", None),
    ("How many orders got a refund after their delivery?",None),
    ("Q4 excluding Mumbai",None),
    ("Average order value (excluding discounts) for night and day orders",None),
])
def test_semantic_boundaries(engines,q,expected,monkeypatch):
    for web,db in enumerate(engines):
        monkeypatch.setattr(m,"BROWSER",bool(web))
        r=ask.answer(db,q)
        if expected:
            assert r.understood and expected in r.text,r.text
        else:
            assert not r.understood,r.text
