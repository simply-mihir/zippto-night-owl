"""Exercise the same questions in the published and native execution paths."""
import pytest
import ask
import browser_db
import metrics as m
import pandas as pd
from zippto import forecast


@pytest.fixture(scope="module")
def native():
    with m.connect() as con:
        yield con


@pytest.fixture(scope="module")
def web():
    return browser_db.Connection()


@pytest.mark.parametrize("question,expected", [
    ("How many night orders were placed by repeat customers?", "28,062"),
    ("What share of night orders were from repeat customers?", "28,062 / 29,343"),
    ("How many customers placed two or more night orders?", "7,687"),
    ("How many repeat customers placed night orders?", "7,687"),
    ("What share of night orders did control customers place?", "13,589 / 29,343"),
    ("What percent of orders were at night for free delivery users?", "15,754 / 88,625"),
    ("How many night orders came from customers who ordered more than once?", "28,062"),
    ("How many repeat night buyers were there?", "7,687"),
    ("How many repeat night orders?", "20,375"),
    ("How many night orders after the first?", "20,375"),
    ("What percentage of orders that were refunded were at night?", "1,357 / 5,677"),
    ("Share of refunded orders at night", "1,357 / 5,677"),
    ("Share of on-time orders at night", "19.69%"),
    ("Percent of night orders refunded", "4.62%"),
    ("Percent of night orders that were refunded", "4.62%"),
    ("What fraction of orders which were refunded were at night?", "23.90%"),
    ("What percent of refund amount was at night?", "20.13%"),
    ("What share of all orders were refunded at night?", "1,357 / 173,726"),
    ("What percentage of all orders came from Mumbai at night?", "8,973 / 173,726"),
    ("What percentage of night orders were placed by free delivery users?", "15,754 / 29,343"),
    ("What share of orders were at night before launch?", "0 / 143,255"),
    ("What percent of night orders were refunded in Mumbai?", "4.90%"),
    ("What percent of night orders are in Mumbai?", "8,973 / 29,343"),
    ("What percent of orders are at night in Mumbai?", "8,973 / 53,326"),
    ("What share of all night orders were placed by control buyers in Mumbai?", "4,067 / 29,343"),
])
def test_reference_populations(question, expected, native, web, monkeypatch):
    answer = ask.answer(native, question)
    assert answer.understood and expected in answer.text
    computed = native.execute(answer.sql).df().iloc[0]
    if answer.metric:
        assert m.show(answer.metric, computed[answer.metric]) in answer.text
    else:
        assert f"{computed.share_pct:.2f}%" in answer.text
    monkeypatch.setattr(m, "BROWSER", True)
    assert ask.answer(web, question).text == answer.text


@pytest.mark.parametrize("question", [
    "What percent of customers were on time?",
    "What percentage of buyers with a refund were night buyers?",
    "What share of orders were placed by repeat night buyers?",
    "What percentage of repeat customers ordered at night?",
    "What percent of refunds were at night?",
    "What percent of night orders are day orders?",
    "How many customers ordered at night in all three weeks 14, 15 and 16?",
    "What share of refunded orders were on time at night?",
    "What share of all orders came from Mumbai and Hyderabad at night?",
    "What percent of orders came from Mumbai at night?",
    "How many orders before launch since launch?",
    "How many orders at night in the morning?",
])
def test_ambiguous_or_unavailable(native, question):
    assert not ask.answer(native, question).understood


@pytest.mark.parametrize("city", m.CITIES)
@pytest.mark.parametrize("period", ["night", "day"])
def test_by_week_denominators(native, city, period):
    for base, predicate in [("all orders", "true"), (period+" orders", f"is_night={period=='night'}")]:
        suffix = " at "+period if base == "all orders" else ""
        q = f"What share of {base} came from {city}{suffix} by week?"
        response = ask.answer(native, q)
        expected = native.execute(f"""SELECT week_no, sum(n) FILTER (WHERE city=? AND is_night=?), sum(n)
            FROM orders WHERE week_no>=9 AND {predicate} GROUP BY 1 ORDER BY 1""", [city, period=="night"]).fetchall()
        assert list(response.table[["Week","Numerator","Denominator"]].itertuples(index=False,name=None)) == expected
        assert native.execute(response.sql).df().share_pct.tolist() == pytest.approx([100*a/b for _,a,b in expected])


def test_repeat_volume_independent(native, con):
    for city in m.CITIES:
        expected = con.execute("""WITH buyer AS (SELECT customer_id, count(*) AS n FROM fct_orders
            WHERE is_post_launch AND is_night AND city=? GROUP BY 1)
            SELECT sum(n) FILTER (WHERE n>1),sum(n-1) FROM buyer""", [city]).fetchone()
        for question, value in zip(("night orders from repeat customers", "repeat night orders"), expected):
            assert f"**{value:,}**" in ask.answer(native, f"How many {question} in {city}?").text


@pytest.mark.parametrize("question", ["How many orders did night buyers place?", "How many orders were placed by night customers?"])
def test_total_orders_of_night_buyers(native, question):
    assert "60,185" in ask.answer(native, question).text


def test_quick_handoff():
    import json
    cube = json.loads((m.DATA/"quick.json").read_text())
    for key in cube:
        city, week, arm, band = key.split("|")
        state = m.quick_filters(key.split("|"))
        assert state["cities"] == ([] if city == "All" else [city])
        assert state["weeks"] == ((9,16) if week == "0" else (int(week),)*2)
        assert state["group"] == (None if arm == "All" else arm)
        assert state["bands"] == {"Night":[m.NIGHT_BAND], "Day":list(m.BANDS[1:]), "All":[]}.get(band,[band])
    with pytest.raises(ValueError):
        m.quick_filters(["All","17","control","Day"])


def test_weekly_out_of_sample():
    import numpy as np
    counts = np.random.default_rng(63).poisson(48, (4,2,56))
    size = np.full((4,2),5000)
    first = forecast.weekly_checks(counts,size)
    counts[:,:,42:] += 25
    second = forecast.weekly_checks(counts,size)
    assert list(first.training.unique()) == [14,21,28,35,42,49]
    pd.testing.assert_series_equal(first.query("training <= 42").predicted,second.query("training <= 42").predicted)
    assert (first.actual != second.actual).any()


def test_browser_release_stamp():
    from zippto.release import ROOT, version, bundle
    import subprocess
    # Integration has rebuilt the data, whose binary metadata can vary.
    # The static site serves the committed bytes.
    import os
    if os.getenv("GITHUB_ACTIONS") and (ROOT / ".git").exists():
        read = lambda path: subprocess.check_output(["git","show","HEAD:"+path],cwd=ROOT)
        token = version(read)
    else:
        read = lambda path: (ROOT/path).read_bytes()
        token = version(read)
    assert (ROOT/"browser-text.json").read_text() == bundle(read)
    page = (ROOT/".github/fixtures/browser.html").read_text()
    assert "??release" not in page
    assert page.count("?release="+token) == 2
    assert "url:asset(path)" in page
    assert "fetch(asset('browser-files.json'))" in page
    assert "fetch(asset('app/data/quick.json'))" in page
