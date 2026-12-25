"""Blinded probes promoted to fixed regressions. SQL reads only warehouse facts."""
import random
from pathlib import Path
import pandas as pd
import pytest
import ask
import language
import browser_db
import metrics as m
from zippto.forecast import replay_selection


def test_hybrid_matrix(con,monkeypatch):
    cases = {}
    def add(q,sql,kind="share"):
        row = con.execute(sql).fetchone()
        cases[q] = f"**{row[0]:,}**" if kind=="count" else f"{row[0]:,} / {row[1]:,}"

    rng=random.Random(673813)
    for c in m.CITIES:
        for p,b in [('day','not is_night'),('night','is_night')]:
            w=rng.randrange(10,16)
            src=f"from fct_orders where is_post_launch and {b}"
            loc=f"city='{c}' and week_no={w}"
            for phrase,cond in [('missed the delivery promise','not is_on_time'),('met their promised deadline','is_on_time'),('received a price cut','discount>0'),('got their money back','refund_amount>0')]:
                add(f"Of all {p} orders that {phrase}, what proportion came from {c} in week {w}?",f"select countif({loc}),count(*) {src} and {cond}")
            add(f"How many {p} orders received a discount in {c} during week {w}?",f"select countif(discount>0) {src} and {loc}","count")
            add(f"How many {p} orders did we deliver outside {c} in week {w}?",f"select count(*) {src} and week_no={w} and city<>'{c}'","count")
            add(f"How many {p} orders in {c} were not refunded in week {w}?",f"select countif(refund_amount=0) {src} and {loc}","count")
            add(f"How many customers in {c} shopped on two distinct nights in week {w}?",f"select count(*) from (select customer_id from fct_orders where is_night and {loc} group by 1 having count(distinct order_date)>=2)","count")
            add(f"How many {p} orders in {c} were both discounted and refunded during week {w}?",f"select countif(discount>0 and refund_amount>0) {src} and {loc}","count")
            add(f"How many buyers in {c} ordered during the day in week {w} and at night in week {w+1}?",f"select count(*) from (select customer_id from fct_orders where city='{c}' group by 1 having bool_or(week_no={w} and not is_night) and bool_or(week_no={w+1} and is_night))","count")
    assert len(cases)==78
    rng=random.Random(638135)
    for c in m.CITIES:
        for p,b in [('night','is_night'),('day','not is_night')]:
            w=rng.randrange(10,16)
            source_sql=f"from fct_orders where {b} and week_no={w}"
            area=f"city='{c}'"
            for wording,cond in [('arrived past the agreed deadline','not is_on_time'),('met the agreed deadline','is_on_time'),('had a reduced price','discount>0'),('received reimbursement','refund_amount>0')]:
                add(f"What percentage of all {p} orders that {wording} in week {w} came from {c}?",f"select countif({area}),count(*) {source_sql} and {cond}")
            add(f"In week {w} how many {p} orders were delivered after fifteen minutes in {c}?",f"select countif(delivered_minutes>15) {source_sql} and {area}","count")
            add(f"In {c} how many {p} orders had their money returned during week {w}?",f"select countif(refund_amount>0) {source_sql} and {area}","count")
            add(f"What share of all {p} orders in week {w} were not discounted in {c}?",f"select countif(discount=0 and {area}),count(*) {source_sql}")
    assert len(cases)==134
    with m.connect() as db:
        for web,conn in [(False,db),(True,browser_db.Connection())]:
            monkeypatch.setattr(m,"BROWSER",web)
            learned = 0
            for q,expected in cases.items():
                reply = ask.answer(conn,q)
                assert reply.understood and expected in reply.text,(q,expected,reply.text)
                learned += bool(reply.interpretations)
            assert learned>=80


@pytest.mark.parametrize("question,expected", [
    ("What fraction of all night orders that were late came from the treatment group in week 11?", "401 / 5,777"),
    ("What share of all day orders that were discounted came from Hyderabad in week 10?", "566 / 25,832"),
    ("Of all assigned customers who ordered at night, what fraction were in Mumbai?", "2,736 / 8,968"),
    ("What fraction of GMV from all day orders was refunded in Bengaluru in week 16?", "57,119.17 / 83,063,651.18"),
    ("How many buyers ordered on at least two different nights in week 12?", "439"),
    ("How many customers ordered during the day in week 11 and at night in week 13?", "931"),
    ("How many users made their first purchase at night in week 14?", "89"),
    ("What percentage of all orders in week 16 came from buyers who had never ordered at night before that week?", "14,385 / 21,474"),
    ("What percentage of orders were refunded in Hyderabad between 12 AM and 2 AM?", "141 / 3,609"),
    ("How many distinct night buyers in the free delivery group ordered in both weeks 12 and 15 in Mumbai?", "**157**"),
    ("What was the on-time percentage of refunded night orders in Hyderabad?", "169 / 210"),
    ("How many daytime orders did Mumbai have during weeks eleven through fifteen combined?", "27,779"),
    ("What was night margin per order after refunds in the last week in Mumbai?", "-₹10.81"),
    ("Which city had the most orders that were late in week twelve?", "Bengaluru: 2,373"),
    ("What was the night repeat rate in Mumbai over the first four weeks after launch?", "58.78%"),
    ("How many orders were both refunded and discounted in week 15?", "125"),
    ("How many orders were not discounted in Mumbai in week 15?", "5,557"),
    ("What was the profit per transaction in Mumbai at night in week thirteen?", "-₹11.28"),
])
def test_audit(question,expected,monkeypatch):
    with m.connect() as db:
        answer = ask.answer(db,question)
        assert answer.understood and expected in answer.text
        if "between" in question:
            assert "141 / 30,642" in answer.text
        if "after refunds" in question:
            assert db.execute(answer.sql).df().iloc[0].margin_per_order == pytest.approx(-10.81,abs=.005)
    monkeypatch.setattr(m,"BROWSER",True)
    assert ask.answer(browser_db.Connection(),question).text==answer.text


def test_no_lookahead():
    frame = pd.read_csv(Path(ask.TABLES)/"forecast_weekly.csv")
    reference = replay_selection(frame)
    for cutoff in frame.training.unique():
        changed = frame.copy()
        changed.loc[changed.training>=cutoff,"absolute_error"] = 99999.
        assert replay_selection(changed).query("training<=@cutoff").selected.tolist()==reference.query("training<=@cutoff").selected.tolist()


def test_model_fails_closed(monkeypatch,tmp_path):
    for phrase in ("not discounted","late and refunded","average revenue per buyer","without refunds","total margin per order"):
        assert language.predict_slot(phrase,True) is None
        assert language.predict_slot(phrase,False) is None
    with monkeypatch.context() as patch:
        patch.setattr(language,"MODEL",tmp_path/"missing.bin")
        language.load_model.cache_clear()
        language.classify.cache_clear()
        assert language.classify("met the delivery deadline")[0]=="unknown"
        with m.connect() as db:
            assert "29,343" in ask.answer(db,"How many night orders since launch?").text
            assert not ask.answer(db,"How many orders met the delivery deadline?").understood
    language.classify.cache_clear()
    language.load_model.cache_clear()
