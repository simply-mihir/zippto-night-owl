"""Out-of-template population and denominator checks against independent order SQL."""
import pytest
import ask
import browser_db
import metrics as m


@pytest.fixture(scope="module")
def engines():
    with m.connect() as native:
        yield native, browser_db.Connection()


@pytest.mark.parametrize("question,answer", [
    ("How many buyers were in the control group?", "18,698"),
    ("How much GMV did night buyers generate?", "31,665,806.94"),
    ("How many night buyers also ordered during the day?", "7,740"),
    ("How many orders came from customers who have placed an order at night?", "60,185"),
    ("What percentage of late night orders were in Mumbai?", "1,729 / 5,777"),
    ("How many users were in the control group?", "20,902"),
    ("How many active users were in the control group?", "18,698"),
    ("How many customers were assigned to free delivery?", "21,098"),
    ("How many shoppers were in the treatment arm?", "21,098"),
    ("What share of assigned users were in the control group?", "20,902 / 42,000"),
    ("How many customers in the experiment?", "42,000"),
    ("How many orders did users that have ordered at night place?", "60,185"),
    ("What is the AOV for night buyers?", "526.14"),
    ("What share of GMV came from night buyers?", "32.64%"),
    ("What percentage of all orders did night buyers place?", "60,185 / 173,726"),
    ("How many orders did customers who made at least one night order place?", "60,185"),
    ("What share of orders since launch were placed at night in week 16?", "3,538 / 173,726"),
    ("What share of all orders since launch came from Mumbai in week 16?", "6,609 / 173,726"),
    ("What percent of all night orders were placed in week 16?", "3,538 / 29,343"),
    ("What percentage of orders in week 16 were at night?", "3,538 / 21,474"),
    ("What share of GMV since launch came from night buyers in week 16?", "3,879,032.17 / 97,003,805.44"),
    ("What share of late orders were at night?", "5,777 / 54,024"),
    ("Which city had the lowest share of orders at night?", "Hyderabad: 16.52%"),
    ("Which city had the highest share of orders at night?", "Bengaluru: 17.14%"),
    ("What percent of night GMV was refunded?", "2.72%"),
    ("How many orders were late?", "54,024"),
    ("What percentage of orders were late?", "31.10%"),
    ("What share of night orders were from Mumbai and Bengaluru combined?", "19,043 / 29,343"),
    ("What was the experiment lift in Mumbai?", "18.12%"),
    ("What percentage of night orders were repeat purchases?", "69.44%"),
    ("How much did we lose per night order?", "-₹21.52"),
    ("How many nights were there?", "56"),
    ("What was the margin per order before refunds?", "₹77.13"),
    ("How many orders were delivered within 15 minutes?", "163,311"),
    ("How much discount was given per night order?", "₹10.84"),
    ("What percent of night orders were discounted?", "5,317 / 29,343"),
])
def test_population_phrasing(engines,monkeypatch,question,answer):
    for web, db in enumerate(engines):
        monkeypatch.setattr(m,"BROWSER",bool(web))
        result = ask.answer(db,question)
        assert result.understood and answer in result.text, result.text


@pytest.mark.parametrize("city",m.CITIES)
@pytest.mark.parametrize("cohort",["night","day"])
def test_cohort_by_city_week(engines,con,city,cohort):
    native, _ = engines
    q = f"Average order value for {cohort} buyers in {city} by week"
    result = ask.answer(native,q)
    expected = con.execute("""WITH eligible AS (
        SELECT customer_id FROM fct_orders WHERE is_post_launch AND is_night=? GROUP BY 1)
        SELECT week_no, sum(gmv),count(*) FROM fct_orders JOIN eligible USING(customer_id)
        WHERE is_post_launch AND city=? GROUP BY 1 ORDER BY 1""", [cohort=="night",city]).fetchall()
    assert result.table.Week.tolist() == [w for w,_,_ in expected]
    assert result.table.Numerator.tolist() == pytest.approx([float(n) for _,n,_ in expected])
    assert result.table.Denominator.tolist() == [d for _,_,d in expected]


@pytest.mark.parametrize("week",range(9,17))
def test_order_windows(engines,con,week):
    native, _ = engines
    n, within, overall = con.execute("""SELECT countif(week_no=? AND is_night),countif(week_no=?),count(*)
        FROM fct_orders WHERE is_post_launch""",[week,week]).fetchone()
    for text,d in [(f"percentage of orders in week {week} placed at night",within),
                   (f"fraction of all orders that were placed at night in week {week}",overall)]:
        result = ask.answer(native,text)
        assert f"{n:,} / {d:,}" in result.text, result.text
        assert native.execute(result.sql).fetchone()[0] == pytest.approx(100*n/d)


def test_rolling_horizon(con):
    import pandas as pd
    from zippto.pipeline import REPORT
    rows = pd.read_csv(REPORT/"tables/forecast_rolling.csv")
    assert rows.training.tolist() == [14,21,28]
    for r in rows.itertuples():
        assert r.actual == con.execute("""SELECT count(*) FROM fct_orders WHERE is_night
            AND week_no BETWEEN ? AND ?""",[9+r.training//7,12+r.training//7]).fetchone()[0]
        assert r.miss == pytest.approx(max(r.low-r.actual,r.actual-r.high,0))
        assert r.blend == pytest.approx((r.seasonal+r.policy)/2)
