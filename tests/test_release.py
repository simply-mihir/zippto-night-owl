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


@pytest.mark.parametrize("question, expected", [
    ("What percentage of refunded orders were at night?", "1,357 / 5,677"),
    ("What percentage of night orders were refunded?", "1,357 / 29,343"),
    ("How many night orders did free delivery users place?", "15,754"),
    ("How many night orders did control users place?", "13,589"),
    ("How many night orders did control users place in Mumbai?", "4,067"),
    ("How many day orders did night customers place?", "30,842"),
    ("Day orders by night buyers in Mumbai", "9,826"),
    ("How many customers ordered both day and night?", "7,740"),
    ("How many orders were delivered within 10 minutes at night?", "8,319"),
    ("How many people ordered at night?", "8,968"),
    ("What percentage of all customers ordered at night?", "21.35%"),
    ("What percentage of all customers ordered at night in Mumbai?", "21.64%"),
    ("What percentage of on-time orders were at night?", "19.69%"),
    ("What percentage of orders in the control group were at night?", "15.97%"),
    ("What is the total discount at night?", "₹3.18 lakh"),
])
def test_audited_questions(db, question, expected):
    result = ask.answer(db, question)
    assert result.understood and expected in result.text, result.text


@pytest.mark.parametrize("question", [
    "Day orders by night buyers in week 4", "How many customers were refunded at night?",
    "How many day orders did night users place in Delhi?", "GMV and customers by city",
    "What percentage of refunded orders were delivered?",
])
def test_unavailable_populations(db, question):
    assert not ask.answer(db,question).understood


def test_refinement(db):
    q = "Night orders in Mumbai"
    for term, goal in [("week 12","week 12"),("control","control group"),("AOV","Average order value"),
                       ("what about Bengaluru?", "Bengaluru"),("week 14","week 14")]:
        q = ask.follow_up(term,q)
        assert goal in ask.answer(db,q).text
    assert "Mumbai" not in q and "week 12" not in q


def test_quick_filters(db):
    cube = json.loads((ROOT/"app/data/quick.json").read_text())
    assert len(cube) == 5*9*3*7
    for key in ["All|0|All|Night","Bengaluru|11|control|All","Gurugram|16|All|Day",
                "Mumbai|0|free_delivery|06-11 Morning","Hyderabad|10|All|Night","All|0|All|All"]:
        city,week,arm,band = key.split("|")
        selected = {"Night":m.BANDS[:1],"All":m.BANDS,"Day":m.BANDS[1:]}.get(band,(band,))
        filters = m.Filters(m.CITIES if city=="All" else (city,), selected,
                            (9,16) if week=="0" else (int(week),)*2, None if arm=="All" else arm)
        row = m.query(db,filters).data.iloc[0]
        assert cube[key] == pytest.approx([row.orders,row.gmv,row.aov,row.margin_per_order,row.repeat_rate,row.on_time],abs=.0051)


def test_new_sensitivities():
    pilot = pd.read_csv(TABLES/"stores_pilot.csv")
    assert (pilot.contribution-pilot.baseline).to_numpy() == pytest.approx(pilot.incremental.to_numpy())
    assert pilot.query("transfer_pct==50 and extra_rider==0").contribution.iloc[0] == pytest.approx(-98031,abs=1)
    permutations = pd.read_csv(TABLES/"experiment_randomization_check.csv")
    assert (permutations.p_random.between(1/(permutations.shuffles+1),.001)).all()
    loads = pd.read_csv(TABLES/"experiment_congestion.csv")
    assert loads.orders.sum() == 29343
    check = pd.read_csv(TABLES/"forecast_block.csv")
    assert check.actual.isna().sum()==1 and (check.low < check.high).all()
    assert check.iloc[0].actual > check.iloc[0].high
    assert check.iloc[-1].training == 56
    data = pd.read_csv(TABLES/"forecast_validation.csv").query("city=='Network' and horizon==28").set_index("model")
    assert data.loc["Equal seasonal and decay","predicted"] == pytest.approx(
        data.loc[["Same night last week","Control rate + decaying lift"],"predicted"].mean())


def test_cohort_counts_match_warehouse(con):
    expected = con.execute("""WITH users AS (
        SELECT customer_id, countif(not is_night) AS n FROM fct_orders WHERE is_post_launch
        GROUP BY 1 HAVING bool_or(is_night))
        SELECT count(*),sum(n),countif(n>0) FROM users""").fetchone()
    saved = pd.read_csv(TABLES/"day_orders_cohorts.csv").query("night_buyer")
    assert expected == (saved.assigned.sum(),saved.day_orders.sum(),saved.both.sum())
