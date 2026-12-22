"""Zippto Night Owl dashboard: streamlit run app/streamlit_app.py"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

import ask
import charts
import metrics as m

REPORT = Path(__file__).resolve().parents[1] / "report"
TABLES = REPORT / "tables"

st.set_page_config(page_title="Zippto Night Owl", page_icon=":material/dark_mode:", layout="wide")


@st.cache_resource
def connection():
    return m.connect()


@st.cache_data
def saved(name: str) -> pd.DataFrame:
    return pd.read_csv(TABLES / f"{name}.csv")


@st.cache_data
def scalars() -> dict:
    return json.loads((TABLES / "scalars.json").read_text())


@st.cache_data
def run(filters: m.Filters, by: str | None = None):
    result = m.query(connection(), filters, by)
    return result.data, result.store_cost_included


def plot(figure, key: str) -> None:
    st.plotly_chart(figure, width="stretch", theme=None, key=key, config={"displayModeBar": False})


def metric_table(data: pd.DataFrame, label: str) -> None:
    columns = ["orders", "gmv", "aov", "margin_per_order", "repeat_rate", "on_time"]
    table = data[["dim", *columns]].round({"gmv": 0}).rename(columns={"dim": label, **m.METRICS})
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "Orders": st.column_config.NumberColumn(format="localized"), "GMV": st.column_config.NumberColumn("GMV (₹)", format="localized", step=1),
        "Average order value": st.column_config.NumberColumn(format="₹%.2f"), "Margin per order": st.column_config.NumberColumn(format="₹%.2f"),
        "Repeat rate": st.column_config.NumberColumn(format="%.2f%%"), "On-time": st.column_config.NumberColumn(format="%.2f%%")})


def dashboard() -> None:
    a, b, c, d = st.columns([3, 2, 2, 2])
    weeks = a.select_slider("Weeks", list(range(m.FIRST_WEEK, m.LAST_WEEK + 1)), (m.LAUNCH_WEEK, m.LAST_WEEK),
                            format_func=charts.week_label, key="weeks", help="Night delivery launched in week 9, on 28 September 2026.")
    cities = b.multiselect("City", m.CITIES, placeholder="All cities", key="cities")
    bands = c.multiselect("Hour band (IST)", m.BANDS, placeholder="All hours", key="bands")
    group = d.selectbox("Experiment group", [None, *m.GROUPS], format_func=lambda g: m.GROUPS.get(g, "Both groups"), key="group")
    filters = m.Filters(tuple(cities) or m.CITIES, tuple(bands) or m.BANDS, tuple(weeks), group)

    total, cost_included = run(filters)
    if total.empty:
        st.info("No delivered orders match these filters. Night delivery only began in week 9.")
        return
    row = total.iloc[0]
    margin_name = "Margin per order" if cost_included else "Margin per order, before store cost"
    with st.container(horizontal=True, gap="medium"):  # wraps on narrow screens instead of cutting numbers off
        for metric in ("orders", "gmv", "aov", "margin_per_order", "repeat_rate", "on_time"):
            st.metric(margin_name if metric == "margin_per_order" else m.METRICS[metric], m.show(metric, row[metric]), width="content")
    st.caption("Repeat rate is the share of customers in this selection with 2 or more orders. "
               + ("Margin is after night store cost and before refunds." if cost_included else
                  "Night store cost cannot be split between experiment groups, so margin is shown before it."))

    names = {k: v for k, v in m.METRICS.items() if k in ("orders", "gmv", "aov", "margin_per_order", "repeat_rate", "on_time")}
    left, right, _ = st.columns([2, 2, 4])
    metric = left.selectbox("Metric", names, format_func=names.get, key="metric", index=3)
    split = right.selectbox("Split the trend by", [None, "city", "period", "group"],
                            index=2,
                            format_func=lambda s: {"period": "Night and day"}.get(s, m.DIMENSIONS[s][0]) if s else "No split", key="split")
    st.markdown(f"**{names[metric]} by week**")
    if split == "group" and metric == "margin_per_order":
        st.caption("Shown before night store cost, because that cost cannot be split between groups.")
    plot(charts.trend(trend_data(filters, split), metric), "trend")

    left, right = st.columns(2)
    with left:
        st.markdown(f"**{names[metric]} by city**")
        plot(charts.bars(run(filters, "city")[0].sort_values(metric, ascending=False), metric), "by_city")
    with right:
        st.markdown(f"**{names[metric]} by hour band**")
        plot(charts.bars(run(filters, "hour_band")[0], metric), "by_band")
    drill_down(filters)


def trend_data(filters: m.Filters, split: str | None) -> pd.DataFrame:
    if split is None:
        return run(filters, "week")[0]
    if split == "city":
        options = {c: m.Filters((c,), filters.bands, filters.weeks, filters.group) for c in filters.cities}
    elif split == "period":
        day = tuple(b for b in filters.bands if b != m.NIGHT_BAND)
        night = tuple(b for b in filters.bands if b == m.NIGHT_BAND)
        options = {n: m.Filters(filters.cities, b, filters.weeks, filters.group) for n, b in (("Night", night), ("Day", day)) if b}
    else:
        options = {m.GROUPS[g]: m.Filters(filters.cities, filters.bands, filters.weeks, g) for g in m.GROUPS if filters.group in (None, g)}
    return pd.concat([run(f, "week")[0].assign(series=name) for name, f in options.items()], ignore_index=True)


def drill_down(filters: m.Filters) -> None:
    st.subheader("Drill down")
    left, right, _ = st.columns([2, 2, 4])
    city = left.selectbox("City", [None, *filters.cities], format_func=lambda c: c or "All cities", key="drill_city")
    if city is None:
        st.caption("Pick a city to see its stores.")
        metric_table(run(filters, "city")[0], "City")
        return
    in_city = m.Filters((city,), filters.bands, filters.weeks, filters.group)
    store = right.selectbox("Store", [None, *m.stores(connection(), city)], format_func=lambda s: s or "All stores", key="drill_store")
    if store is None:
        st.caption("Pick a store to see its weeks and orders.")
        metric_table(run(in_city, "store")[0], "Store")
        return
    in_store = m.Filters((city,), filters.bands, filters.weeks, filters.group, store)
    weekly = run(in_store, "week")[0]
    if weekly.empty:
        st.info("This store has no orders in the selected filters. Three stores in each city do not open at night.")
        return
    metric_table(weekly.assign(dim=weekly["dim"].map(charts.week_label)), "Week")
    orders = m.orders_for_store(connection(), in_store)
    st.caption(f"Latest {len(orders):,} orders. Margin here is before night store cost.")
    st.dataframe(orders, hide_index=True, width="stretch", height=300)


def decision() -> None:
    st.markdown("#### End free night delivery. Keep nights in Bengaluru, trial Mumbai at the paid fee, and pause Gurugram and Hyderabad.")
    st.markdown("**Margin per night order if one fee policy applied to everyone**")
    st.caption("Lines show 95% ranges. Assumes users who had free delivery would behave like the control group once charged.")
    table = saved("economics_scenarios")
    plot(charts.scenarios(table), "scenarios")
    paid = table[table["scenario"].str.contains("pays")]
    st.dataframe(paid[["city", "orders_per_store_night", "break_even_orders", "margin_per_order", "after_refunds"]].round(2).rename(columns={
        "city": "City", "orders_per_store_night": "Orders per store-night", "break_even_orders": "Break-even orders",
        "margin_per_order": "Margin per order (₹)", "after_refunds": "After refunds (₹)"}), hide_index=True, width="stretch",
        column_config={name: st.column_config.NumberColumn(format="%.2f") for name in
                       ("Orders per store-night", "Break-even orders", "Margin per order (₹)", "After refunds (₹)")})
    st.markdown("**Why a night order earns less than a day order**")
    plot(charts.waterfall(saved("economics_gap")), "gap")

    st.subheader("4-week night forecast")
    left, right, _ = st.columns([2, 2, 4])
    projection = saved("forecast_forecast_nightly")
    scenario = left.selectbox("Fee policy", list(dict.fromkeys(projection["scenario"])), format_func=lambda s: s.replace("Rs ", "₹"), key="fc_scenario")
    city = right.selectbox("City", m.CITIES, key="fc_city")
    history = connection().cursor().execute("""SELECT created_ist::DATE AS date, count(*) AS orders FROM orders
        WHERE is_night AND city = ? GROUP BY 1 ORDER BY 1""", [city]).df()
    future = projection[projection["scenario"].eq(scenario) & projection["city"].eq(city)]
    plot(charts.forecast(history, future), "forecast")
    line = saved("forecast_forecast").query("scenario == @scenario and city == @city").iloc[0]
    st.markdown(f"**{line.orders:,.0f} night orders** expected from 23 November to 20 December (80% range {line.lo80:,.0f} to {line.hi80:,.0f}), "
                f"with a margin of **{m.rupees(line.margin)}** after store cost and before refunds.")


def experiment() -> None:
    s = scalars()
    money, late = s["experiment_economics"], s["experiment_novelty"]["weeks_7_8"]
    main = saved("experiment_primary").set_index("metric")
    orders, conversion = main.loc["Night orders per user"], main.loc["Night conversion (share of users)"]
    st.markdown("#### Free delivery brought more night orders, but lost money, and the effect faded.")
    tiles = st.container(horizontal=True, gap="medium")
    tiles.metric("Lift in night orders per user", f"{orders.lift:+.1%}", width="content", help=f"95% range {orders.lift_lo:.1%} to {orders.lift_hi:.1%}")
    tiles.metric("Change in night margin per user", width="content", value=m.rupees(money["net_per_user"]))
    tiles.metric("Lift in weeks 7 and 8", f"{late['lift']:+.1%}", width="content", help=f"95% range {late['lift_lo']:.1%} to {late['lift_hi']:.1%}")
    tiles.metric("Change in night conversion", f"{100 * conversion['diff']:+.2f} pts", width="content", help=f"Not significant, p = {conversion.p:.2f}")
    st.markdown("**Weekly lift in night orders per assigned user, free delivery versus control**")
    st.caption("Lines show 95% ranges. All 42,000 assigned users are counted, including those who never ordered at night.")
    plot(charts.lift(saved("experiment_weekly"), money["lift_needed_to_pay_back"]), "lift")
    st.markdown("**Main effects**")
    effects = main.reset_index().assign(p_holm=lambda d: d["p_holm"].map(lambda p: "<0.001" if p < 0.001 else f"{p:.2f}"))
    st.dataframe(effects[["metric", "treatment", "control", "diff", "lo", "hi", "p_holm"]].rename(columns={
        "metric": "Metric", "treatment": "Free delivery", "control": "Control", "diff": "Difference", "lo": "95% low", "hi": "95% high",
        "p_holm": "p, corrected"}), hide_index=True, width="stretch",
        column_config={name: st.column_config.NumberColumn(format="%.4f") for name in
                       ("Free delivery", "Control", "Difference", "95% low", "95% high")})
    with st.expander("Full readout: fairness of the split, side effects, robustness and limits"):
        st.markdown((REPORT / "experiment.md").read_text().split("\n", 1)[1])


def show_answer(reply: ask.Answer, key: str) -> None:
    st.markdown(reply.text)
    if reply.table is not None:
        table = reply.table
        if reply.by:
            name = m.METRICS[reply.metric]
            if reply.by == "week":
                plot(charts.trend(table.rename(columns={"Week": "dim", name: reply.metric}).sort_values("dim"), reply.metric), key)
            table = table.assign(**{name: [m.show(reply.metric, v) for v in table[name]]})
        st.dataframe(table, hide_index=True, width="stretch")
    if reply.sql:
        with st.expander("Show the SQL"):
            st.code(reply.sql, language="sql")


def chat() -> None:
    st.markdown("Ask about orders, GMV, AOV, margin, repeat rate, on-time or refunds. "
                "Answers use the same definitions as the dashboard, and cover the weeks since launch unless you say otherwise.")
    history = st.session_state.setdefault("chat", [])
    picked = st.pills("Examples", ask.EXAMPLES, key="example", label_visibility="collapsed")
    typed = st.chat_input("Which city has the lowest AOV at night?", key="question", max_chars=300)
    if picked == st.session_state.get("last_example"):
        picked = None
    elif picked:
        st.session_state["last_example"] = picked
    if question := typed or picked:
        history.append((question, ask.answer(connection(), question)))
        del history[:-10]
    for i, (question, reply) in reversed(list(enumerate(history))):
        st.chat_message("user").markdown(question.replace("[", "(").replace("]", ")"))
        with st.chat_message("assistant"):
            show_answer(reply, f"chat_{i}_{hash(question)}")


st.title("Zippto Night Owl")
st.caption("Midnight-to-4 AM delivery: 316,981 delivered orders, 3 August to 22 November 2026. Night delivery launched on 28 September.")
pages = (("Dashboard", dashboard), ("Decision", decision), ("Experiment", experiment), ("Ask the data", chat),
         ("12 answers", lambda: st.markdown((REPORT / "answer_table.md").read_text().split("\n", 1)[1])))
for tab, (_, render) in zip(st.tabs([name for name, _ in pages]), pages):
    with tab:
        render()
