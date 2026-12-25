"""Replay both external question sets after development. They are now regression tests.

The raw order and assignment queries here do not use the dashboard aggregate
tables. Seeds reproduce the original wording, week, outcome and arm choices.
"""
import random

import ask
import browser_db
import metrics as m


def test_question_sets(con, monkeypatch):
    cases = []

    def add(question, sql, kind="ratio"):
        values = con.execute(sql).fetchone()
        if kind == "ratio":
            n, d = values
            expected = [f"{n/d:.2%}", f"{n:,} / {d:,}"]
        elif kind == "money":
            expected = [f"{values[0]:,.2f}"]
        else:
            expected = [f"**{values[0]:,}**"]
        cases.append((question, expected))

    rand = random.Random(172213)
    for city in ['Mumbai','Gurugram','Bengaluru','Hyderabad']:
        for period in ['night','day']:
            wk=rand.randrange(9,17)
            arm=rand.choice(['free_delivery','control'])
            label=arm.replace('_',' ')
            other='day' if period=='night' else 'night'
            scope="is_night" if period=="night" else "NOT is_night"
            pred=f"city='{city}' AND experiment_group='{arm}'"
            base=f"from fct_orders where is_post_launch and {scope}"
            event,expr=rand.choice([("late","NOT is_on_time"),("on time","is_on_time"),("refunded","refund_amount>0"),("discounted","discount>0")])
            add(f"What proportion of all {period} orders since launch were {event} in {city} during week {wk}?",f"select countif(city='{city}' and week_no={wk} and {expr}),count(*) {base}")
            add(f"For {city} what fraction of {period} orders in week {wk} were {event}?",f"select countif({expr}),count(*) {base} and week_no={wk} and city='{city}'")
            add(f"What percentage of {period} orders with a refund came from {city} in week {wk}?",f"select countif(city='{city}' and week_no={wk}),count(*) {base} and refund_amount>0")
            add(f"Show {period} AOV for {other} buyers in {city} in week {wk}",f"select avg(gmv) {base} and city='{city}' and week_no={wk} and customer_id in (select customer_id from fct_orders where is_post_launch and not ({scope}))","money")
            add(f"How many {period} orders did the {label} group place in {city} in week {wk}?",f"select count(*) {base} and {pred} and week_no={wk}","count")
            add(f"What fraction of {period} orders in {city} came from {other} buyers during week {wk}?",f"select countif(customer_id in (select customer_id from fct_orders where is_post_launch and not ({scope}))),count(*) {base} and city='{city}' and week_no={wk}")
            add(f"How many {period} orders in {city} were delivered in less than ten minutes during week {wk}?",f"select count(*) {base} and city='{city}' and week_no={wk} and delivered_minutes<10","count")
            add(f"How many {period} orders came from buyers who never placed a {other} order in {city}?",f"select count(*) {base} and city='{city}' and customer_id not in (select customer_id from fct_orders where is_post_launch and not ({scope}))","count")
        for arm in ['control','free_delivery']:
            label=arm.replace('_',' ')
            base=f"from dim_experiment join dim_customer using(customer_id) where city='{city}' and experiment_group='{arm}'"
            night="customer_id in (select customer_id from fct_orders where is_post_launch and is_night)"
            add(f"In {city} what was the night conversion rate for the {label} group?",f"select countif({night}),count(*) {base}")
            add(f"How many users in {city} in the {label} arm never ordered at night?",f"select count(*) {base} and not {night}","count")

    rand = random.Random(729413)
    for city in ['Hyderabad','Mumbai','Gurugram','Bengaluru']:
        for period in ['day','night']:
            w=rand.randint(9,16)
            label=rand.choice(['treatment','control'])
            arm='free_delivery' if label=='treatment' else label
            b='not is_night' if period=='day' else 'is_night'
            base=f'from fct_orders where is_post_launch and {b}'
            loc=f"city='{city}'"
            scope=f"{loc} and week_no={w}"
            armq=f"experiment_group='{arm}'"
            add(f"In week {w}, what proportion of {period} orders in {city} were placed by {label} users?",f"select countif({armq}),count(*) {base} and {scope}")
            add(f"What fraction of all {period} orders since launch were delivered in under ten minutes in {city}?",f"select countif({loc} and delivered_minutes<10),count(*) {base}")
            add(f"What share of discounted {period} orders in week {w} came from {city}?",f"select countif({loc}),count(*) {base} and discount>0 and week_no={w}")
            add(f"How many {period} orders were on time in {city} during week {w} excluding the {label} group?",f"select count(*) {base} and is_on_time and {scope} and not {armq}",'count')
            add(f"What percent of {period} orders that had a refund were in {city} during week {w}?",f"select countif({scope}),count(*) {base} and refund_amount>0")
            add(f"What was the average basket size during the {period} in {city} for the {label} arm in week {w}?",f"select avg(gmv) {base} and {scope} and {armq}",'money')
            add(f"What was the {period} AOV for night buyers in the {label} group in {city}?",f"select avg(gmv) {base} and {loc} and {armq} and customer_id in (select customer_id from fct_orders where is_post_launch and is_night)",'money')
            add(f"How many orders did buyers who shopped only at {period} place in {city}?",f"select count(*) {base} and {loc} and customer_id not in (select customer_id from fct_orders where is_post_launch and not ({b}))",'count')

    assert len(set(q for q, _ in cases)) == 144
    # The opening page and Streamlit UI share this module. Keep testing
    # the extended Python fallback separately below.
    import shared_query
    expected_by_question = dict(cases)
    responses = shared_query.batch(list(expected_by_question))
    def comparable(s):
        return s.replace("*","").replace(" ","").replace(",","").replace(":","·").lower()
    for (question, expected), response in zip(expected_by_question.items(), responses, strict=True):
        assert response['ok'], (question, response)
        for target in ([expected] if isinstance(expected, str) else expected):
            assert comparable(target) in comparable(response['text']), (question, target, response)
    with m.connect() as native:
        for web, engine in [(True, browser_db.Connection()), (False, native)]:
            monkeypatch.setattr(m, "BROWSER", web)
            for q, expected in cases:
                reply = ask.answer(engine, q)
                assert reply.understood and all(x in reply.text for x in expected), (q, expected, reply.text)
