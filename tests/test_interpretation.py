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
        assert r.score80 == pytest.approx(r.high-r.low+10*r.miss)
        assert r.blend == pytest.approx((r.seasonal+r.policy)/2)


@pytest.mark.parametrize("question,expected", [
    ("How many orders did Hyderabad receive during week 13 at night?", "614"),
    ("Show the night AOV for Gurgaon in the last 3 weeks", "469.57"),
    ("What fraction of day orders in Bengaluru were on time in week 11?", "66.80%"),
    ("Which city had the smallest average basket size during the day in week 14?", "Bengaluru: ₹571.52"),
    ("What was the total contribution margin at night in Mumbai in weeks 10 to 13?", "-₹46,932"),
    ("How many day orders received a refund in Hyderabad in week 15?", "100"),
    ("How many shoppers were randomized to the treatment group in Gurugram?", "3,729"),
    ("How many active buyers were in the control arm in Bengaluru?", "6,339"),
    ("What percentage of assigned users in Mumbai were in the treatment group?", "6,387 / 12,641"),
    ("How many customers in the control group never ordered at night?", "16,476"),
    ("What was the night conversion rate for free delivery users in Hyderabad?", "773 / 3,727"),
    ("How many people were allocated to control across all four cities?", "20,902"),
    ("How much GMV did day buyers generate at night in Mumbai?", "3,681,140.80"),
    ("What was the day AOV for night buyers in Hyderabad?", "570.43"),
    ("How many orders did customers who shopped at night place in Bengaluru?", "20,597"),
    ("What percent of day orders came from night buyers in Gurugram?", "5,236 / 25,770"),
    ("How many orders did customers who ordered only at night place?", "4,013"),
    ("How many night orders did buyers who ordered during the day place in week 14?", "3,145"),
    ("What percentage of all night orders since launch were placed in Hyderabad during week 12?", "608 / 29,343"),
    ("What percentage of night orders in Hyderabad were placed in week 12?", "608 / 5,061"),
    ("What percentage of night orders in week 12 were placed in Hyderabad?", "608 / 3,560"),
    ("In week 12 what percentage of Hyderabad orders were placed at night?", "608 / 3,822"),
    ("What percent of all orders since launch were refunded in week 10?", "719 / 173,726"),
    ("What percent of all day orders since launch were late in week 13?", "5,945 / 144,383"),
    ("What share of all night orders since launch were refunded in Mumbai?", "440 / 29,343"),
    ("What fraction of all orders since launch were on time in Bengaluru?", "40,432 / 173,726"),
    ("What share of all orders since launch came from day buyers at night?", "25,330 / 173,726"),
    ("What percentage of night orders came from control users in Bengaluru?", "4,731 / 10,070"),
    ("What share of all refunded orders since launch were placed during week 15 at night?", "165 / 5,677"),
    ("What share of GMV since launch came from the free delivery group in week 14?", "6,151,685.07 / 97,003,805.44"),
    ("Which week had the smallest share of day orders refunded?", "Week 16: 2.82%"),
    ("Which city had the highest share of its orders delivered late?", "Gurugram: 31.48%"),
    ("What percentage of customers with a night order placed another night order?", "85.72%"),
    ("How many night orders were delivered in under 10 minutes?", "5,769"),
    ("What is the average order value of buyers who never placed a night order?", "575.46"),
    ("How many orders were placed in week 11 excluding the control group?", "11,162"),
    ("What fraction of all day orders since launch were delivered late in Hyderabad?", "8,490 / 144,383"),
    ("What fraction of all night orders since launch were on time in Gurugram?", "4,187 / 29,343"),
    ("What percentage of all night orders since launch were discounted in Mumbai?", "1,613 / 29,343"),
    ("What share of all orders since launch were placed by night buyers in Bengaluru?", "20,597 / 173,726"),
    ("What share of night orders were delivered within 10 minutes in the control group?", "28.60%"),
    ("How many customers in the free delivery group placed at least one day order?", "18,265"),
    ("What percent of orders with a refund were night orders?", "1,357 / 5,677"),
    ("What percentage of night orders did buyers with at least two night orders place?", "95.63%"),
    ("How many buyers made both a day order and a night order in Mumbai?", "2,370"),
    ("How many buyers were in the treatment group in week 15?", "7,884"),
    ("Which city had the worst percentage of late orders?", "Gurugram: 31.48%"),
    ("What fraction of night orders came from night buyers?", "29,343 / 29,343"),
])
def test_previous_audit(engines,monkeypatch,question,expected):
    for web, db in enumerate(engines):
        monkeypatch.setattr(m,"BROWSER",bool(web))
        result = ask.answer(db,question)
        assert result.understood and expected in result.text, result.text


@pytest.mark.parametrize("city",m.CITIES)
@pytest.mark.parametrize("period",["day","night"])
@pytest.mark.parametrize("outcome,condition",[
    ("refunded","refund_amount>0"), ("delivered late","NOT is_on_time"),
    ("on time","is_on_time"), ("discounted","discount>0"),
    ("delivered in under 10 minutes","delivered_minutes<10"),
    ("delivered within 10 minutes","delivered_minutes<=10"),
])
def test_local_and_network_base(con,engines,monkeypatch,city,period,outcome,condition):
    affected,local,network = con.execute(f"""SELECT countif(city=? AND {condition}),
        countif(city=?),count(*) FROM fct_orders WHERE is_post_launch AND is_night=?""",
        [city,city,period=="night"]).fetchone()
    for web, db in enumerate(engines):
        monkeypatch.setattr(m,"BROWSER",bool(web))
        for question,den in [
            (f"What share of all {period} orders were {outcome} in {city}?",network),
            (f"What share of {period} orders in {city} were {outcome}?",local),
        ]:
            reply = ask.answer(db,question)
            assert reply.understood and f"{affected:,} / {den:,}" in reply.text, reply.text
            assert f"{affected/den:.2%}" in reply.text


def test_trailing_week_shows_both_readings(engines):
    r = ask.answer(engines[0],"What percentage of day orders with a refund came from Bengaluru in week 10?")
    assert "187 / 4,320" in r.text and "187 / 537" in r.text
    r = ask.answer(engines[0],"What percentage of day orders with a refund in week 10 came from Bengaluru?")
    assert "187 / 537" in r.text and "187 / 4,320" not in r.text


@pytest.mark.parametrize("question,expected", [
    ("What proportion of all day orders since launch were refunded in Gurugram in week 15?", "87 / 144,383"),
    ("Of the night orders in Hyderabad, how many were late in week 14?", "105"),
    ("What fraction of night orders were refunded during the last two weeks in Mumbai?", "4.82%"),
    ("What share of day orders in Mumbai during week 13 were discounted?", "985 / 5,472"),
    ("How many day orders were delivered in fewer than 10 minutes in Bengaluru in week 9?", "3,326"),
    ("In Hyderabad what share of all orders were placed at night in week 12?", "608 / 30,642"),
    ("What percentage of orders that received a refund were day orders in week 11?", "529 / 5,677"),
    ("What fraction of all orders since launch came from Mumbai customers at night in week 14?", "1,137 / 173,726"),
    ("Which city had the lowest percentage of on-time day orders in week 15?", "Mumbai: 65.88%"),
    ("Which city had the largest percentage of refunded orders at night in week 16?", "Hyderabad: 5.13%"),
    ("What share of all night orders placed in week 12 were refunded in Bengaluru?", "56 / 3,560"),
    ("What was the percentage of late night orders in Gurugram in week 14?", "139 / 654"),
    ("How many buyers placed at least one night order but no day orders?", "1,228"),
    ("How many buyers in Hyderabad made a night order and a day order?", "1,342"),
    ("How many day orders did customers with a night order place in week 15 in Bengaluru?", "1,327"),
    ("What share of all day GMV since launch came from night buyers in Mumbai?", "5,642,476.62 / 83,063,651.18"),
    ("How many orders were placed by customers who never ordered at night in Mumbai?", "34,527"),
    ("How many active customers in Gurugram never ordered at night?", "5,193"),
    ("How many night orders in week 10 came from buyers who placed at least two orders that week?", "2,010"),
    ("How many control users in Hyderabad placed a night order?", "787"),
    ("What fraction of active customers in the treatment arm ordered at night in Gurugram?", "803 / 3,352"),
    ("What share of all assigned users were in the control group in Hyderabad?", "3,731 / 42,000"),
    ("What percentage of assigned users in the control arm placed a night order in Mumbai?", "1,318 / 6,254"),
    ("What percentage of all users assigned to control were in Bengaluru?", "7,119 / 20,902"),
    ("How many night buyers in the control arm ordered again at night?", "3,685"),
    ("What was the night conversion rate in the control group?", "4,426 / 20,902"),
    ("How much did free delivery change night conversion in Mumbai?", "+1.13 percentage points"),
    ("How many orders per active customer were placed in Mumbai in week 9?", "1.40"),
    ("What was the net GMV of night orders after refunds in Hyderabad in week 16?", "₹2.71 lakh"),
    ("What is the GMV per night order in the control group in Gurugram?", "₹470.52"),
    ("How much margin did we make per day order during week 13 in Mumbai?", "₹96.49"),
    ("How much contribution margin did Hyderabad lose on night orders in week 10?", "-₹31,246"),
    ("What was the total delivery fee collected at night in Bengaluru?", "₹1.18 lakh"),
    ("What percentage of GMV was refunded on day orders in week 15 in Mumbai?", "1.61%"),
    ("What fraction of all night GMV since launch was refunded in Mumbai?", "119,528.61 / 13,940,154.26"),
    ("What share of all orders were delivered on time by the control group in week 14?", "7,408 / 173,726"),
    ("What percentage of night orders in Bengaluru were both late and refunded?", "0.80%"),
    ("How many day orders were delivered in exactly ten minutes in Hyderabad?", "2,732"),
    ("What share of Mumbai orders were placed between 1 AM and 2 AM?", "2,706 / 53,326"),
    ("What was the median night delivery time for the control arm in Mumbai?", "13 minutes"),
    ("How many night orders did Bengaluru have in weeks 10 through 12 combined?", "3,839"),
    ("What was the average order value for daytime deliveries in Bombay in week fourteen?", "572.15"),
    ("Which city had the lowest late delivery rate for night orders across weeks 9 to 11?", "Gurugram: 19.21%"),
    ("How many orders did we deliver in Gurugram during the first week of night delivery?", "3,875"),
    ("How many orders were placed before 2 AM in Mumbai since launch?", "6,513"),
    ("What percentage of Hyderabad orders were placed between 11 PM and 1 AM in week 15?", "372 / 3,778"),
    ("What percentage of all orders since launch came from Mumbai between 1 AM and 3 AM?", "4,303 / 173,726"),
    ("What percentage of all orders since launch were placed between 1 AM and 3 AM in week 15?", "1,746 / 173,726"),
    ("What was the median delivery time for control buyers at night in Gurugram?", "13 minutes"),
    ("How many night orders were delivered in at most ten minutes in Hyderabad?", "1,423"),
    ("What percent of night orders in the free delivery group in Mumbai were refunded in week 13?", "34 / 571"),
    ("Of all late night orders, what percentage came from Bengaluru?", "1,988 / 5,777"),
    ("What percentage of all night orders in week 14 came from customers assigned to control in Gurugram?", "314 / 3,637"),
    ("What share of all orders in the last four weeks were placed at night in Bengaluru?", "4,844 / 86,238"),
    ("Which city accounted for the largest share of all refunded night orders in week 14?", "Mumbai: 30.65%"),
    ("Which city had the highest refund rate by GMV for day orders in week 9?", "Bengaluru: 2.04%"),
    ("How many people in the control group in Mumbai never placed any orders since launch?", "665"),
    ("How many assigned users in the treatment arm in Bengaluru did not place a night order?", "5,707"),
    ("How many customers in Hyderabad ordered at night in both week 9 and week 16?", "183"),
    ("How many unique buyers ordered in both periods in Mumbai since launch?", "2,370"),
    ("Of the night buyers in Bengaluru, how many also placed at least one day order?", "2,664"),
    ("What proportion of all assigned users placed a night order in Bengaluru?", "3,089 / 42,000"),
    ("How many customers in the control arm made their first night purchase in week 12?", "474"),
    ("How many night orders came from buyers in Gurugram who never ordered during the day?", "733"),
    ("What fraction of night GMV in week 14 came from day buyers in Bengaluru?", "28.33%"),
    ("What was the average number of day orders per buyer in Mumbai in week 16?", "1.34"),
    ("How many orders did Hyderabad have in the morning in the last two weeks?", "991"),
    ("What was the contribution margin per order before store costs for Mumbai at night?", "₹48.01"),
    ("What was the total refund amount on daytime orders in week 15 in Hyderabad?", "35,837"),
    ("What percentage of all orders in Bengaluru were delivered late between 1 AM and 3 AM?", "964 / 58,749"),
    ("What share of all day orders were delivered in less than 15 minutes in week 10?", "17,075 / 144,383"),
    ("How much GMV did Mumbai generate from night orders in the last week?", "5.28 lakh"),
    ("How many customers ordered at night in both weeks 15 and 16?", "923"),
    ("How many distinct customers in Bangalore ordered at night in both week eleven and week sixteen?", "343"),
    ("In Bengaluru what percent of assigned users placed at least one night order?", "3,089 / 14,374"),
    ("What fraction of all assigned users across all four cities placed a night order in Bengaluru?", "3,089 / 42,000"),
])
def test_rate_and_scope_review(engines, monkeypatch, question, expected):
    for web, engine in enumerate(engines):
        monkeypatch.setattr(m, "BROWSER", bool(web))
        result = ask.answer(engine, question)
        assert result.understood and expected in result.text, result.text
