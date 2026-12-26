"""Replay audited failures against order grain. The corpus is now development data."""
from pathlib import Path
import re
import pandas as pd
import pytest

import ask
import browser_db
import metrics as m


def test_order_questions(con,monkeypatch):
    # The predicates are source-controlled SQL fixtures, never user input.
    con.execute("""CREATE OR REPLACE TEMP VIEW audit_orders AS
        SELECT customer_id, created_ist t, is_night n, week_no w, gmv g, discount disc,
          city='Gurugram' gu,city='Bengaluru' be, city='Mumbai' mu,city='Hyderabad' hy,
          experiment_group='control' ctrl, delivery_fee fee, refund_amount ref,
          refund_amount=gmv fullr, refund_amount>0 AND refund_amount<gmv part,
          delivered_minutes mins,promised_minutes promise,not is_on_time late,
          delivered_minutes<promised_minutes early,margin_before_store cm
        FROM fct_orders WHERE is_post_launch""")
    cases=Path(__file__).with_name("fixtures").joinpath("order_questions.psv").read_text().splitlines()
    web=browser_db.Connection()
    with m.connect() as db:
        for row in cases:
            question,base,dest,agg=(row+"|||").split("|")[:4]
            measure=agg or (f"countif({dest}),count(*)" if dest else "count(*)")
            sql=f"SELECT {measure} FROM audit_orders WHERE {base}"
            if agg=="repeat":
                sql=f"SELECT 100*avg((k>=2)::int) FROM (SELECT customer_id,count(*) k FROM audit_orders WHERE {base} GROUP BY 1)"
            expected=con.execute(sql).fetchone()
            target=" / ".join(f"{v:,}" if type(v)==int else f"{v:,.2f}" for v in expected)
            for browser,connection in [(False,db),(True,web)]:
                monkeypatch.setattr(m,"BROWSER",browser)
                reply=ask.answer(connection,question)
                assert reply.understood and re.search(r"(?<![\d,])"+re.escape(target)+r"(?![\d,])",reply.text if dest else reply.text.splitlines()[0]), (question,target,reply.text)
                if dest:
                    assert f"{expected[0]/expected[1]:.2%}" in reply.text


@pytest.mark.parametrize("verb",["made","placed","delivered","completed","recorded","fulfilled","booked","logged"])
def test_order_verbs_are_not_service_outcomes(verb):
    with m.connect() as db:
        answer=ask.answer(db,f"How many deliveries were {verb} in Mumbai during the day in week 15?")
        assert answer.understood and "5,519" in answer.text
        assert not any(label=="on-time" for _,label,_ in answer.interpretations)


def test_guard_ambiguous_logic():
    with m.connect() as db:
        for phrase in ["not late or discounted","(refunded and late","late and refunded or early"]:
            assert not ask.answer(db,f"How many orders were {phrase}?").understood
        assert "137,942" in ask.answer(db,"How many orders had no refund or discount?").text


def test_transfer_arithmetic():
    projection=pd.read_csv(ask.TABLES/"forecast_plan.csv").set_index("city")
    scenarios=pd.read_csv(ask.TABLES/"forecast_transfer.csv")
    for row in scenarios.itertuples():
        original=projection.loc[row.city]
        assert row.orders+row.lost==pytest.approx(original.orders)
        rate=(row.stores+(4-row.stores)*row.transfer_pct/100)/4
        assert row.orders==pytest.approx(rate*original.orders)
        cost=row.stores*28*2300
        assert row.margin==pytest.approx(rate*(original.margin+cost)-cost)


def test_startup_reproduces_release_data():
    import json
    import numpy as np
    from zippto.release import ROOT,summary_tables
    page=(ROOT/".github/fixtures/browser.html").read_text()
    assert summary_tables() in page
    assert json.loads(re.search(r"const quickData=(.*?); // embedded cube",page)[1])==json.loads((m.DATA/"quick.json").read_text())
    conn=browser_db.Connection()
    df=pd.read_parquet(m.DATA/"buyers.parquet")
    # Check all rows including store-specific repeat counts against the native file.
    position=pd.MultiIndex.from_tuples(list(map(tuple,conn.keys))).get_indexer(
        pd.MultiIndex.from_frame(df[["city","experiment_group","store_id"]]))
    assert position.min()>=0
    actual=conn.counts[df.first_week,df.last_week,df["mask"],position]
    np.testing.assert_array_equal(actual,df[["customers","repeat_customers"]].to_numpy())
    assert conn.counts.sum()==actual.sum()
