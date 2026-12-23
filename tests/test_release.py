"""Regression checks for rate denominators, policy scenarios and distribution files."""
from pathlib import Path
import json

import pandas as pd
import pytest

import ask
import metrics as m

ROOT = Path(__file__).parents[1]
TABLES = ROOT / 'report' / 'tables'


@pytest.fixture(scope="module")
def db():
    with m.connect() as con:
        yield con


@pytest.mark.parametrize("prefix", ["What percent", "What percentage", "What share", "What proportion", "What fraction"])
@pytest.mark.parametrize("question, expected", [
    ("of night orders were refunded", "4.62%"),
    ("of night orders had a refund", "4.62%"),
    ("of night orders received a refund", "4.62%"),
    ("of day orders were refunded", "2.99%"),
    ("of night orders were on time", "80.31%"),
    ("of night orders were within 10 minutes", "28.35%"),
    ("of day orders were on time", "66.58%"),
    ("of GMV was refunded at night", "2.72%"),
    ("of orders are at night in Mumbai", "16.83%"),
    ("of orders at night are in Mumbai", "30.58%"),
    ("of night orders are in Mumbai", "30.58%"),
    ("of night orders came from Mumbai", "30.58%"),
    ("of orders are at night", "16.89%"),
    ("of customers made a night order", "21.35%"),
    ("of users placed a night order", "23.86%"),
    ("of buyers made a night order", "23.86%"),
    ("of customers repeat at night", "85.72%"),
    ("of orders were on time at night", "80.31%"),
    ("of night orders are from Mumbai", "30.58%"),
    ("of orders were refunded at night", "4.62%"),
])
def test_question_variants(db, prefix, question, expected):
    result = ask.answer(db, f"{prefix} {question}?")
    assert result.understood and expected in result.text, result.text


@pytest.mark.parametrize("q, expected", [
    ("How many orders were on time at night?", "23,566"),
    ("How many orders were on time?", "119,702"),
    ("How many orders were on time by day?", "96,136"),
    ("How many night orders were refunded?", "1,357"),
    ("Orders in last 16 weeks", "316,981"),
    ("Night margin percentage", "-4.53%"),
    ("Total night margin by city", "Total margin by city"),
])
def test_count_unit(db, q, expected):
    reply = ask.answer(db, q)
    assert expected in reply.text, reply.text


def test_weekly_denominator(db):
    r = ask.answer(db, "What percent of night orders came from Bengaluru by week?")
    assert r.table.iloc[0,1] == "35.15%"
    assert db.execute(r.sql).fetchone()[1] == pytest.approx(35.15, abs=.005)
    assert not ask.answer(db, "GMV and customers by city").understood
    refined = ask.follow_up("what about Mumbai?", "Night orders in Bengaluru")
    assert "8,973" in ask.answer(db, refined).text


def test_published_files():
    manifest = json.loads((ROOT/"browser-files.json").read_text())
    assert all((ROOT/name).is_file() for name in manifest)
    assert all(str(f.relative_to(ROOT)) in manifest for f in TABLES.glob("*.csv"))
    for file in (ROOT/"app/data").glob("*.parquet"):
        csv = pd.read_csv(file.with_suffix(".csv.bin"), compression="gzip")
        if "date" in csv:
            csv.date = pd.to_datetime(csv.date)
        pd.testing.assert_frame_equal(pd.read_parquet(file), csv, check_dtype=False, atol=1e-6)
    data = json.loads((TABLES/"scalars.json").read_text())
    assert data["stores_crossover"]["0"] == pytest.approx(.8132274)
    assert data["forecast_check"]["actual"] > data["forecast_check"]["high"]
    assert pd.read_csv(TABLES/"experiment_secondary.csv").p_holm.iloc[-1] == pytest.approx(.1017389)
    assert pd.read_csv(TABLES/"stores_thresholds.csv").losses.iloc[-1] == 447
    assert pd.read_csv(TABLES/"day_orders_event.csv").users.nunique() == 1
