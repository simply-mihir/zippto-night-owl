"""The dashboard and chat must show the same numbers as the answer table."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import ask
import metrics as m
from zippto.pipeline import answer

APP = str(Path(__file__).parents[1] / "app" / "streamlit_app.py")
NIGHT, DAY = (m.NIGHT_BAND,), tuple(b for b in m.BANDS if b != m.NIGHT_BAND)


@pytest.fixture(scope="session")
def app_con():
    return m.connect()


def by(app_con, dimension, **filters):
    return m.query(app_con, m.Filters(**filters), dimension).data.set_index("dim")


def test_metrics_match_the_answer_table(con, app_con):
    period = by(app_con, "period")
    for number, metric in ((4, "aov"), (5, "on_time"), (6, "margin_per_order"), (9, "refund_rate")):
        for name, value in answer(con, number)[1]:
            assert period.loc[name.capitalize(), metric] == pytest.approx(value, abs=0.006)
    assert m.query(app_con, m.Filters(weeks=(1, 16))).data["orders"].iloc[0] == answer(con, 1)[1][0][0]
    cities = by(app_con, "city")
    for _, city, value in answer(con, 2)[1]:
        assert cities.loc[city, "net_gmv"] == pytest.approx(float(value), abs=0.01)
    night = by(app_con, "city", bands=NIGHT)
    for city, value in answer(con, 7)[1]:
        assert night.loc[city, "margin_per_order"] == pytest.approx(value, abs=0.006)
    assert period.loc["Night", "repeat_rate"] == pytest.approx(answer(con, 8)[1][0][0], abs=0.006)


@pytest.mark.parametrize("dimension", ["city", "store", "week", "hour_band", "period"])
def test_every_breakdown_adds_up_to_the_total(app_con, dimension):
    total = m.query(app_con, m.Filters()).data.iloc[0]
    parts = by(app_con, dimension)
    for metric in ("orders", "gmv", "margin_total"):
        assert parts[metric].sum() == pytest.approx(total[metric])


def test_group_view_leaves_out_store_cost_and_says_so(con, app_con):
    result = m.query(app_con, m.Filters(bands=NIGHT, group="control"))
    assert not result.store_cost_included
    expected = con.execute("SELECT avg(margin_before_store) FROM fct_orders WHERE is_night AND experiment_group = 'control'").fetchone()[0]
    assert result.data["margin_per_order"].iloc[0] == pytest.approx(expected, abs=1e-3)


def test_store_cost_follows_the_filters(app_con):
    one_week = m.query(app_con, m.Filters(cities=("Mumbai",), bands=NIGHT, weeks=(9, 9)))
    before = app_con.execute("SELECT sum(margin_before_store) FROM orders WHERE is_night AND city = 'Mumbai' AND week_no = 9").fetchone()[0]
    assert one_week.data["margin_total"].iloc[0] == pytest.approx(before - 4 * 7 * 2300)
    day = m.query(app_con, m.Filters(bands=DAY)).data["margin_per_order"].iloc[0]
    assert day == pytest.approx(97.17, abs=0.006)


@pytest.mark.parametrize("question,expected", [
    ("Which city has the worst night margin per order?", "Hyderabad: -₹52.14"),
    ("Which city loses the most money at night?", "Gurugram: -₹2.65 lakh"),
    ("Repeat rate for night orders", "85.72%"),
    ("how many customers ordered at night", "8,968"),
    ("GMV before launch", "₹8.26 cr"),
    ("night margin for the control group", "₹61.99"),
    ("best week for GMV", "Week 9"),
    ("Did free delivery work?", "14.9%"),
    ("What percent of orders are at night?", "16.89%"),
    ("What percent of orders are at night in Mumbai?", "16.83%"),
    ("What percent of night orders are in Mumbai?", "30.58%"),
    ("What % of customers come back at night?", "85.72%"),
    ("What percent of GMV is refunded at night?", "2.72%"),
    ("What are the total refunds in Mumbai?", "₹5.86 lakh"),
    ("How many repeat customers at night?", "7,687"),
    ("Is Bengaluru more profitable than Mumbai at night?", "by city"),
    ("Is AOV higher at night?", "by period"),
    ("Orders by experiment group", "by experiment group"),
    ("What is the average delivery time at night?", "12.5 minutes"),
    ("Which city should we close?", "fewer night stores"),
    ("Do night users order more in the day?", "No sign of it"),
])
def test_chat_answers(app_con, question, expected):
    reply = ask.answer(app_con, question)
    assert reply.understood and expected in reply.text


@pytest.mark.parametrize("question", [
    "AOV in Delhi", "why is margin low", "orders in week 20", "orders in week 0", "weather forecast", "drop table orders", "", "???",
    "GMV and AOV by city", "orders and GMV by city", "night orders by city by week", "forecast for Pune",
    "margin excluding Mumbai", "orders not in Mumbai", "AOV under 500", "GMV in October",
    "average orders by city", "total AOV", "GMV per customer", "orders per night in Mumbai", "how many refunds were there", "median order value in December",
    "is AOV higher", "percent of customers in Mumbai", "orders from new customers",
])
def test_chat_refuses_what_it_cannot_answer(app_con, question):
    assert not ask.answer(app_con, question).understood


def test_chat_examples_all_work(app_con):
    assert all(ask.answer(app_con, q).understood for q in ask.EXAMPLES)


def values(at):
    return {x.label: x.value for x in at.metric}


def test_app_runs_and_filters_change_the_numbers():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert values(at)["Orders"] == "173,726"
    at.multiselect(key="bands").set_value([m.NIGHT_BAND]).run()
    assert not at.exception
    assert (values(at)["Orders"], values(at)["Margin per order"]) == ("29,343", "-₹21.52")
    at.selectbox(key="group").set_value("control").run()
    assert values(at)["Margin per order, before store cost"] == "₹61.99"
    for split in ("city", "period", "group"):
        at.selectbox(key="split").set_value(split).run()
        assert not at.exception
    at.button(key="reset").click().run()
    assert not at.exception
    assert values(at)["Orders"] == "173,726"
    assert at.selectbox(key="group").value is None


def test_drill_down_and_empty_selection():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.selectbox(key="drill_city").set_value("Mumbai").run()
    at.selectbox(key="drill_store").set_value("SMUM06").run()
    assert not at.exception
    at.multiselect(key="bands").set_value([m.NIGHT_BAND]).run()
    assert not at.exception and any("do not open at night" in i.value for i in at.info)
    at.select_slider(key="weeks").set_value((1, 3)).run()
    assert not at.exception and any("No delivered orders" in i.value for i in at.info)


def test_chat_box_in_the_app():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.chat_input(key="question").set_value("AOV by city at night").run()
    assert not at.exception and any("Average order value" in x.value for x in at.markdown)
    assert [(msg.name, msg.avatar) for msg in at.chat_message] == [("user", ":material/person:"), ("assistant", "🦉")]
    assert len([panel for panel in at.expander if panel.label.startswith("Q")]) == 12


def test_store_planner_matches_the_analysis():
    import pandas as pd
    from zippto.stores import PLAN
    tables = Path(APP).parents[1] / "report" / "tables"
    base, options, plans = (pd.read_csv(tables / f"stores_{n}.csv") for n in ("city_base", "options", "plans"))
    best = options.iloc[-1]
    assert m.store_plan(base, PLAN, 1.0)["value"].sum() == pytest.approx(best["value"], abs=1)
    assert m.store_plan(base, PLAN, 0.5)["value"].sum() == pytest.approx(best["value_half_kept"], abs=1)
    assert m.store_plan(base, PLAN, 0.5)["value_after_refunds"].sum() == pytest.approx(best["after_refunds_half_kept"], abs=1)
    assert m.store_plan(base, dict.fromkeys(PLAN, 0), 1.0)["value"].sum() == 0
    two = m.store_plan(base, dict.fromkeys(PLAN, 2), 0.0).set_index("city")["value"]
    expected = plans[plans["stores"].eq(2)].set_index("city")["value_none_kept"]
    assert (two - expected).abs().max() < 1


def test_planner_in_the_app():
    at = AppTest.from_file(APP, default_timeout=60).run()
    before = values(at)["8-week night margin"]
    at.slider(key="plan_kept").set_value(50).run()
    assert not at.exception and values(at)["8-week night margin"] != before
    at.slider(key="plan_Bengaluru").set_value(1).run()
    assert not at.exception and at.warning


def test_app_picks_up_new_result_files_without_a_restart(tmp_path):
    """The live server keeps its cache when an update arrives, so old results must not outlive their file."""
    import json, shutil
    root = Path(APP).parents[1]
    for folder in ("app", "report"):
        shutil.copytree(root / folder, tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__"))
    scalars = tmp_path / "report" / "tables" / "scalars.json"
    new = json.loads(scalars.read_text())
    old = {k: v for k, v in new.items() if not k.startswith("stores_")}
    scalars.write_text(json.dumps(old))
    at = AppTest.from_file(str(tmp_path / "app" / "streamlit_app.py"), default_timeout=60).run()
    assert at.exception  # the old file really is missing what the new page needs
    scalars.write_text(json.dumps(new))
    at.run()
    assert not at.exception


def test_app_reloads_helper_modules_left_over_from_an_older_version(monkeypatch):
    """Simulates the live server holding an old charts module that lacks a function the new page calls."""
    import charts
    monkeypatch.delattr(charts, "return_rates")
    monkeypatch.setattr(charts, "loaded_stamp", 0, raising=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception


def test_chat_preserves_denominator_and_ranking(app_con):
    for question, expected in [
        ("Percent of orders at night by city", "16.83%"),
        ("Percent of night orders by city", "30.58%"),
    ]:
        result = ask.answer(app_con, question)
        assert result.table.set_index("City").loc["Mumbai"].iloc[0] == expected
        assert f"{dict(app_con.execute(result.sql).fetchall())['Mumbai']:.2f}%" == expected
    assert len(ask.answer(app_con, "top 2 cities by orders").table) == 2
    assert "16.89%" in ask.answer(app_con, "night share of orders").text
    assert "-₹21.52" in ask.answer(app_con, "margin per night order").text
    assert "0.7467" in ask.answer(app_con, "night orders per assigned user").text


def test_chat_net_revenue_matches_cost_sheet(con, app_con):
    expected = dict(con.execute("SELECT city, sum(net_revenue) FROM fct_orders WHERE is_post_launch GROUP BY city").fetchall())
    reply = ask.answer(app_con, "Net revenue by city")
    assert reply.table.set_index("City")["Net revenue"].to_dict() == pytest.approx(expected)
    assert not ask.answer(app_con, "Do night users spend more during the day?").understood


def test_public_aggregates_match_distinct_buyers(con, app_con):
    for bands in (NIGHT, DAY, m.BANDS[::2], m.BANDS):
        for store in (None, "SMUM00"):
            f = m.Filters(bands=bands, weeks=(5, 14), store=store)
            for by in [None, *m.DIMENSIONS]:
                actual = m.query(app_con, f, by).data
                dim = m.DIMENSIONS[by][1] if by else "'All'"
                ref = con.execute(f"""WITH u AS (
                    SELECT {dim} AS dim, customer_id, count(*) n FROM fct_orders
                    WHERE week_no BETWEEN 5 AND 14 AND list_contains(?, hour_band)
                    AND (? IS NULL OR store_id = ?) GROUP BY ALL)
                    SELECT dim, count(*), countif(n>=2) FROM u GROUP BY 1""", [list(bands), store, store]).fetchall()
                assert {m.GROUPS.get(k,k): (n,r) for k,n,r in ref} == {
                    row.dim:(row.customers,row.repeat_customers) for row in actual.itertuples()}


def test_public_files_contain_only_aggregates(app_con):
    for name in ("orders", "store_nights", "history", "buyers"):
        fields = {r[0] for r in app_con.execute(f"DESCRIBE {name}").fetchall()}
        assert not fields.intersection({"customer_id","order_id","created_ist","rider_id","promo_code"})
    assert app_con.execute("SELECT min(n) FROM orders").fetchone()[0] >= 5


def test_browser_matches_server(app_con, monkeypatch):
    import browser_db
    import pandas as pd
    browser = browser_db.Connection()
    for filters in (m.Filters(), m.Filters(bands=NIGHT), m.Filters(cities=("Mumbai",), weeks=(4,11), group="control")):
        for by in (None, *m.DIMENSIONS):
            server = m.query(app_con, filters, by).data
            with monkeypatch.context() as patch:
                patch.setattr(m, "BROWSER", True)
                web = m.query(browser, filters, by).data
            pd.testing.assert_frame_equal(server, web[server.columns], check_dtype=False, atol=1e-5)


def test_store_headline_matches_quick_view():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.multiselect(key="cities").set_value(["Mumbai"])
    at.multiselect(key="bands").set_value([m.NIGHT_BAND])
    at.select_slider(key="weeks").set_value((16, 16)).run()
    at.selectbox(key="pinned_store").set_value("SMUM00").run()
    assert not at.exception and values(at)["Orders"]=="296"
    at.selectbox(key="pinned_store").set_value(None).run()
    assert not at.exception and values(at)["Orders"]=="1,111"
    at.button(key="reset").click().run()
    assert not at.exception and values(at)["Orders"]=="173,726"


def test_public_streamlit_entry_and_night_shortcut():
    from pathlib import Path
    root = Path(APP).resolve().parents[1]
    url = "https://zippto-night-owl-mihir.streamlit.app/"
    assert url in (root / "README.md").read_text()
    assert f'content="0; url={url}"' in (root / "index.html").read_text()
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.button(key="night_only").click().run()
    assert not at.exception
    assert values(at)["Orders"] == "29,343"
    assert values(at)["Margin per order"] == "-₹21.52"
    at.text_area[0].set_value("Q12\nHow many night orders?").run()
    next(button for button in at.button if button.label == "Run questions").click().run()
    assert not at.exception
    assert "29,343" in at.session_state["batch_results"][1]["Answer"]


def test_decision_sensitivity_and_question_search():
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.select_slider(key="pilot_transfer").set_value(0)
    app.radio(key="pilot_extra").set_value(5)
    app.text_input(key="sql_search").set_value("Q1").run()
    assert not app.exception
    assert any("₹34,137 saved" in item.proto.body for item in app.get("html"))
    assert [x.label.split(".")[0] for x in app.expander if x.label.startswith("Q")] == ["Q1"]
    app.text_input(key="sql_search").set_value("refund").run()
    assert [x.label.split(".")[0] for x in app.expander if x.label.startswith("Q")] == ["Q9"]
