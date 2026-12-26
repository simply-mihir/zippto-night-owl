"""Regression replay and independent checks of the new numeric operators."""
import json
from pathlib import Path

import pytest

import shared_query
from audit_queries import evaluate, FOLDER


@pytest.mark.parametrize("bank", ["audit","confirm","binding"])
def test_unseen_replay(con,bank):
    first = json.loads((FOLDER/f"{bank}-first.json").read_text())
    current = list(evaluate(con,bank=bank))
    assert len(current) == len(first) == 200
    for row,baseline in zip(current,first,strict=True):
        assert row["question"] == baseline["question"]
        assert row["expected"] == pytest.approx(baseline["expected"],abs=0.00501)
        assert row["verdict"] == "correct", row


def test_audited_live_cases():
    cases = {
        "For week 13 in Hyderabad, how many night deliveries had a basket worth at least Rs 613?": [140],
        "Show night orders in week 12 excluding Mumbai and Gurugram.": [1829],
        "Was the average night basket larger for control or free delivery in Bengaluru in week 11?": [475.15,480.99],
        "How many night orders in Mumbai cost less than ₹471 or more than ₹829?": [5939],
        "How many customers placed exactly three night orders since launch?": [2060],
        "What percentage of night buyers had exactly 3 orders?": [100*2060/8968],
    }
    for reply,expected in zip(shared_query.batch(list(cases)),cases.values(),strict=True):
        assert reply["ok"], reply
        assert [r["value"] for r in reply["rows"]] == pytest.approx(expected,abs=0.005)


def test_range_algebra(con):
    checks = [
        ("over ₹345 or at least ₹345","gmv>=345"),
        ("not above ₹344 and below ₹785","gmv<=344"),
        ("(above ₹502 and below ₹650) or exactly ₹771","(gmv>502 and gmv<650) or gmv=771"),
        ("under ₹225 or over ₹477","gmv<225 or gmv>477"),
        ("at least ₹471 and at most ₹471","gmv=471"),
        ("at least ₹700 or below ₹700","true"),
    ]
    for r,(_,predicate) in zip(shared_query.batch(["Count day orders in week 14 worth "+x for x,_ in checks]),checks,strict=True):
        expected = con.execute("select count(*) from fct_orders where week_no=14 and not is_night and ("+predicate+")").fetchone()[0]
        assert r["ok"] and r["value"] == expected, r


def test_no_partial_binding():
    for r in shared_query.batch([
        "Count night customers with exactly 3 orders in Pune",
        "How many buyers ordered exactly zero times at night?",
        "Count day orders between ₹900 and ₹300",
        "Count orders over ₹300 or below ₹100 and above ₹25",
        "Orders below ₹300 or above ₹500 that were late",
        "Customers making 3.5 purchases at night",
        "Customers who made exactly 2 night orders before launch",
        "Count orders over ₹400 or under ₹30.75",
    ]):
        assert not r["ok"], r
        assert "“lt”" not in r["text"] and "“gt”" not in r["text"]


def test_report_pagination():
    import pypdfium2
    with pypdfium2.PdfDocument(Path(__file__).resolve().parents[1]/'report/zippto_report.pdf') as doc:
        assert len(doc)==10
        assert "Ask the data" in doc[7].get_textpage().get_text_range()
        assert "Appendix" in doc[8].get_textpage().get_text_range()


def test_dashboard_before_python():
    import browser_db
    from zippto.release import ROOT, instant_sql
    sql = instant_sql()
    assert sql.count("<code>")==12 and sql in (ROOT/".github/fixtures/browser.html").read_text()
    db = browser_db.Connection()
    assert int(db.orders["n"].sum())==316981
    for table in ("amounts","audiences","history","outcomes"):
        assert table not in vars(db)
        assert len(getattr(db,table))>0
        assert table in vars(db)


def test_city_choices_and_frequency_denominators():
    choice, share, cross = shared_query.batch([
        "Did Mumbai or Gurugram have a bigger average night basket in week 11?",
        "What percentage of Mumbai night buyers made at least five purchases at night?",
        "What percentage of Mumbai night buyers made at least five day purchases?",
    ])
    assert {r['label']:r['value'] for r in choice['rows']} == pytest.approx(
        {"Mumbai":469.05,"Gurugram":476.41},abs=.005)
    assert share['detail'].startswith('Active buyer share')
    assert share['rows'][0]['ratio']==[605,2736]
    assert not cross['ok']
