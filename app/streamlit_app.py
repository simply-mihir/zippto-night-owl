"""Zippto Night Owl dashboard: streamlit run app/streamlit_app.py"""
import sys
import importlib
import json
import threading
from subprocess import SubprocessError
from pathlib import Path
from dataclasses import replace

import pandas as pd
import streamlit as st

if sys.platform == "emscripten":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import charts
import metrics as m

if not m.BROWSER:
    import ask
    import interpret
    import language
    import conditions



@st.cache_resource
def reload_lock() -> threading.Lock:
    return threading.Lock()


def refresh_modules() -> None:
    """After an update the live server can pair a new page with old helper modules still in memory. Reload any whose file changed."""
    with reload_lock():
        for module in (m, conditions, interpret, language, charts, ask):  # metrics first, because the other two use it
            stamp = Path(module.__file__).stat().st_mtime_ns
            if getattr(module, "loaded_stamp", None) != stamp:
                importlib.reload(module)
                module.loaded_stamp = stamp


REPORT = Path(__file__).resolve().parents[1] / "report"
TABLES = REPORT / "tables"

st.set_page_config(page_title="Zippto Night Owl", page_icon=":material/dark_mode:", layout="wide")
if not m.BROWSER:
    refresh_modules()


def version(*paths: Path) -> tuple:
    """Changes when a file changes. The live server keeps its cache across updates, so every cache is keyed on this."""
    return tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in paths)


def data_version() -> tuple:
    return version(*sorted(m.DATA.glob("*.bin" if m.BROWSER else "*.parquet")), m.DATA / "settings.json", Path(m.__file__))


@st.cache_resource(max_entries=1)
def _connection(key: tuple):
    return m.connect()


def connection():
    return _connection(data_version())


@st.cache_data
def _saved(name: str, key: tuple) -> pd.DataFrame:
    return pd.read_csv(TABLES / f"{name}.csv")


def saved(name: str) -> pd.DataFrame:
    return _saved(name, version(TABLES / f"{name}.csv"))


@st.cache_data
def _scalars(key: tuple) -> dict:
    return json.loads((TABLES / "scalars.json").read_text())


def scalars() -> dict:
    return _scalars(version(TABLES / "scalars.json"))


@st.cache_data
def _run(filters: m.Filters, by: str | None, key: tuple):
    result = m.query(connection(), filters, by)
    return result.data, result.store_cost_included


def run(filters: m.Filters, by: str | None = None):
    return _run(filters, by, data_version())


def plot(figure, key: str) -> None:
    st.vega_lite_chart(spec=figure, width="stretch", theme=None, key=key)


def metric_table(data: pd.DataFrame, label: str) -> None:
    columns = ["orders", "gmv", "aov", "margin_per_order", "repeat_rate", "on_time"]
    table = data[["dim", *columns]].round({"gmv": 0}).rename(columns={"dim": label, **m.METRICS})
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "Orders": st.column_config.NumberColumn(format="localized"), "GMV": st.column_config.NumberColumn("GMV (₹)", format="localized", step=1),
        "Average order value": st.column_config.NumberColumn(format="₹%.2f"), "Margin per order": st.column_config.NumberColumn(format="₹%.2f"),
        "Repeat rate": st.column_config.NumberColumn(format="%.2f%%"), "On-time": st.column_config.NumberColumn(format="%.2f%%")})


def reset_filters():
    st.session_state.update(weeks=(m.LAUNCH_WEEK, m.LAST_WEEK), cities=[], bands=[], group=None,
                            drill_city=None, drill_store=None, pinned_store=None, metric="margin_per_order", split="period")


def margin_columns(weekly):
    """Draw signed weekly values against a common zero baseline."""
    values = weekly.margin_per_order
    high, low = max(0, values.max()), min(0, values.min())
    span = high - low or 1
    zero = 8 + 84 * high / span
    bars = []
    for item in weekly.itertuples():
        value = item.margin_per_order
        height = 84 * abs(value) / span
        top = zero - height if value > 0 else zero
        color = "#ff9987" if value < 0 else "#bbf767"
        label = f"W{int(item.dim)}"
        bars.append(f'<div class="z-week" title="{label} · {value:+.2f} INR per order">'
                    f'<div class="z-plot" style="--zero:{zero}%"><i style="top:{top}%;height:{height}%;background:{color}"></i></div>'
                    f'{label}<b>{value:+.1f}</b></div>')
    return "".join(bars)


def dashboard() -> None:
    if m.BROWSER:
        # Keep a separate copy because Streamlit drops unrendered widget keys.
        state = st.session_state
        handoff = Path(__file__).with_name("selection.json")
        if "saved_selection" not in state:
            state.saved_selection = m.quick_filters(["All", "0", "All", "Night"])
        if not state.get("imported") and handoff.exists():
            selection = json.loads(handoff.read_text())
            state.saved_selection = m.quick_filters(selection[:4])
            if len(selection)==5 and selection[0] in m.CITIES:
                state.drill_city = selection[0]
                if selection[4] in m.stores(connection(), selection[0]):
                    state.pinned_store = selection[4]
            state.update(state.saved_selection)
            state.imported = True
        for key, value in state.saved_selection.items():
            state.setdefault(key, value)
        if not state.get("imported"):
            st.button("Apply quick filters", key="quick_import")
    def night_only():
        st.session_state.bands = [m.NIGHT_BAND]
    with st.container(horizontal=True, vertical_alignment="center"):
        controls = st.popover("Filters", icon=":material/tune:")
        st.button("Night only", type="primary", on_click=night_only, key="night_only")
        st.button("Reset filters", on_click=reset_filters, key="reset")
    controls.caption("Dashboard only · Choose one city to filter by store.")
    a = b = c = d = controls
    weeks = a.select_slider("Weeks", list(range(m.FIRST_WEEK, m.LAST_WEEK + 1)), (m.LAUNCH_WEEK, m.LAST_WEEK),
                            format_func=charts.week_label, key="weeks", help="Night delivery launched in week 9, on 28 September 2026.")
    cities = b.multiselect("City", m.CITIES, placeholder="All cities", key="cities")
    bands = c.multiselect("Hour band (IST)", m.BANDS, placeholder="All hours", key="bands")
    group = d.selectbox("Experiment group", [None, *m.GROUPS], format_func=lambda g: m.GROUPS.get(g, "Both groups"), key="group")
    if m.BROWSER:
        st.session_state.saved_selection = dict(weeks=tuple(weeks), cities=list(cities), bands=list(bands), group=group)
    filters = m.Filters(tuple(cities) or m.CITIES, tuple(bands) or m.BANDS, tuple(weeks), group)

    if len(cities)==1:
        options = [None, *m.stores(connection(), cities[0])]
        if st.session_state.get("pinned_store") not in options:
            st.session_state.pinned_store = None
        store = controls.selectbox("Store filter", options, format_func=lambda s:s or "All stores", key="pinned_store")
        if store:
            filters = replace(filters,store=store)
            st.caption(f"{cities[0]} · {store} applies to every chart and the weekly export. Choose All stores to return to the city.")
    else:
        st.session_state.pinned_store = None
    total, cost_included = run(filters)
    if total.empty:
        st.info("No delivered orders match these filters. Night delivery only began in week 9.")
        return
    row = total.iloc[0]
    margin_name = "Margin per order" if cost_included else "Margin per order, before store cost"
    periods = run(filters, "period")[0].set_index("dim")
    scope = " · ".join([", ".join(cities) or "All cities", ", ".join(bands) or "All hours",
                        f"Weeks {weeks[0]}–{weeks[1]}", m.GROUPS.get(group,"Both groups")])
    if filters.store:
        scope += " · " + filters.store
    focus = "Night" if "Night" in periods.index else "Day"
    value = periods.loc[focus, "margin_per_order"]
    bands_in_focus = tuple(b for b in filters.bands if (b == m.NIGHT_BAND) == (focus == "Night"))
    selected = replace(filters, bands=bands_in_focus)
    series = run(selected, "week")[0].sort_values("dim")
    basis = "after store costs" if cost_included else "before shared store costs"
    context = f"{int(periods.loc[focus,'orders']):,} deliveries in this selection."
    if len(periods) == 2:
        context = (f"Day margin was <strong>{m.rupees(periods.loc['Day','margin_per_order'])}</strong> per order. "
                   f"Night accounted for {periods.loc['Night','orders']/row.orders:.1%} of deliveries.")
    if focus == "Night" and cost_included:
        variable = run(replace(selected, before_store=True))[0].iloc[0].margin_per_order
        context = (f"{m.rupees(variable)} before store costs, less {m.rupees(variable-value)} per order "
                   "to keep stores open." + ("<br>" + context if len(periods) == 2 else ""))
    color = "#ff9987" if value < 0 else "#bbf767"
    chart = margin_columns(series)
    st.html(f"""<section class="z-panel"><div>
        <div class="z-label">{focus} contribution per order · {basis}</div>
        <div class="z-money" style="color:{color}">{m.rupees(value)}</div>
        <p>{context}</p></div><div><div class="z-label">{focus} margin by week · ₹ per order</div>
        <div class="z-bars">{chart}</div></div></section>""")
    start = pd.Timestamp("2026-08-03") + pd.Timedelta(weeks=int(weeks[0])-1)
    end = pd.Timestamp("2026-08-03") + pd.Timedelta(weeks=int(weeks[1])) - pd.Timedelta(days=1)
    st.caption(f"{scope} · {start:%d %b} – {end:%d %b %Y} · IST")
    if len(periods) == 2:
        share = 100 * periods.loc["Night","orders"] / row.orders
        st.html(f"""<div class="mix"><div><strong>Night · {share:.1f}%</strong><b>Day · {100-share:.1f}%</b></div>
            <div class="track"><i style="width:{share:.4f}%"></i></div></div>""")
    details = {
        "orders": f"{row.customers:,.0f} buyers",
        "gmv": f"{m.rupees(row.net_gmv)} net",
        "aov": f"{row.refund_rate:.2f}% of GMV refunded",
        "margin_per_order": f"{m.rupees(row.margin_total)} total",
        "repeat_rate": f"{row.repeat_customers:,.0f} repeat buyers",
        "on_time": f"{row.ten_rate:.2f}% within 10 min",
    }
    if row.margin_per_order < 0:
        st.html('<style>.st-key-kpi_margin_per_order [data-testid="stMetricValue"] {color:#ac1f40}</style>')
    with st.container(horizontal=True, key="summary"):
        for metric in ("orders", "gmv", "aov", "margin_per_order", "repeat_rate", "on_time"):
            with st.container(key="kpi_"+metric):
                st.metric(margin_name if metric == "margin_per_order" else m.METRICS[metric], m.show(metric, row[metric]))
                comparison = ""
                for period in ("Night", "Day"):
                    if period in periods.index:
                        amount = periods.loc[period, metric]
                        tone = ("owl-loss" if amount < 0 else "owl-gain") if metric == "margin_per_order" else ""
                        comparison += f'<div><span>{period}</span><b class="{tone}">{m.show(metric, amount)}</b></div>'
                st.html(f'<div class="owl-detail">{comparison}</div>' if len(periods)==2 else
                        f'<div class="owl-detail">{details[metric]}</div>')
    if not cost_included:
        st.caption("Group margins exclude shared store costs. Compare both groups together for fully allocated margin.")
    if len(periods) == 2:
        night, day = periods.loc["Night"], periods.loc["Day"]
        st.markdown(f"**Delivery speed at the same 10-minute target** &nbsp; Night **{night.ten_rate:.2f}%** · Day **{day.ten_rate:.2f}%**. "
                    "The on-time KPI above allows 15 minutes at night and 10 by day.")
    if focus == "Night" and not filters.store:
        locations = run(selected, "city")[0].sort_values("margin_per_order", ascending=False)
        if len(locations) > 1:
            st.subheader("Where does night delivery cover its costs?" if cost_included else "Night contribution before shared store costs")
            st.caption("Contribution per delivery · ranked by margin · zero marks break-even" if cost_included else "Contribution per delivery · excludes shared store costs")
            scale = max(1, locations.margin_per_order.abs().max())
            rows = []
            for loc in locations.itertuples():
                v = loc.margin_per_order
                w = abs(v) * 50 / scale
                pos = 50-w if v < 0 else 50
                tone = "loss" if v < 0 else "gain"
                rows.append(f'<div class="z-row"><strong>{loc.dim}</strong><span>{loc.orders:,.0f} orders</span>'
                            f'<div class="z-track"><i class="z-{tone}" style="left:{pos}%;width:{w}%"></i></div>'
                            f'<b class="owl-{tone}">{m.rupees(v)}</b></div>')
            st.html('<div class="z-cities">' + "".join(rows) + '</div>')
    with st.expander("Service, refunds and margin definitions", icon=":material/info:"):
        st.write("Night covers midnight to just before 04:00 IST. Repeat buyers placed at least two orders in the selection. The promise is 15 minutes at night and 10 by day.")
        st.write(f"{row.repeat_customers:,.0f} repeat buyers among {row.customers:,.0f} buyers · "
                 f"{row.on_time_count:,.0f} met the promise · {row.ten_rate:.2f}% within 10 minutes · "
                 f"{row.refund_incidence:.2f}% of orders refunded · {row.refund_rate:.2f}% of GMV refunded")
        st.write("Contribution equals 22% of discounted GMV plus fees, less rider and packaging costs. "
                 "The combined view also deducts ₹2,300 per scheduled store-night. Refunds are reported separately.")
    if group and m.NIGHT_BAND in filters.bands:
        both = run(filters.without_group())[0].iloc[0]
        variable = run(filters.without_group(), "group")[0].margin_total.sum()
        charge = (variable - both.margin_total) / 2
        st.caption(f"Illustrative equal division of the shared bill charges this arm {m.rupees(charge)}, "
                   f"leaving {m.rupees((row.margin_total-charge)/row.orders)} per selected order. "
                   "Use margin per assigned user for the experiment.")
    names = {k:m.METRICS[k] for k in ("orders","gmv","aov","margin_per_order","repeat_rate","on_time",
                                      "early_rate","promise_rate","full_rate","partial_rate","gmv_per_buyer","ten_rate","refund_rate","refund_incidence","net_gmv","margin_total","margin_pct")}
    st.subheader(":material/monitoring: Weekly trends")
    with st.container(key="trend_panel"):
        left, right = st.columns(2)
        metric = left.selectbox("Metric", names, format_func=names.get, key="metric", index=3)
        split = right.selectbox("Split the trend by", [None, "city", "period", "group"],
                                index=2,
                                format_func=lambda s: {"period": "Night and day"}.get(s, m.DIMENSIONS[s][0]) if s else "No split", key="split")
        st.markdown(f"**{names[metric]} by week**")
        if split == "group" and metric.startswith("margin"):
            st.caption("Shown before night store cost, because that cost cannot be split between groups.")
        plot(charts.trend(trend_data(filters, split), metric), "trend")

    left, right = st.columns(2)
    with left.container(key="plotpanel_left"):
        st.markdown(f":material/location_city: **{names[metric]} by city**")
        st.caption(scope)
        plot(charts.bars(run(filters, "city")[0].sort_values(metric, ascending=False), metric), "by_city")
    with right.container(key="plotpanel_right"):
        st.markdown(f":material/schedule: **{names[metric]} by hour band**")
        st.caption(scope)
        plot(charts.bars(run(filters, "hour_band")[0], metric), "by_band")
    with st.expander("Download selected results", icon=":material/download:"):
        export = run(filters, "week")[0].rename(columns={"dim":"Week", **m.METRICS})
        export["Store costs included"] = cost_included
        export["Cities"] = ", ".join(filters.cities)
        export["Hour bands"] = ", ".join(filters.bands)
        export["Store"] = filters.store or "All"
        export["Arm"] = group or "Both"
        payload = export.to_csv(index=False).encode("utf-8-sig")
        if m.BROWSER:
            # No server download endpoint exists in a static deployment.
            import base64
            encoded = base64.b64encode(payload).decode("ascii")
            st.html(f'<button type="button" data-weekly-csv="{encoded}">Download weekly CSV</button>')
        else:
            st.download_button("Weekly CSV",payload,file_name="zippto-weekly.csv",mime="text/csv")
    drill_down(filters)


def trend_data(filters: m.Filters, split: str | None) -> pd.DataFrame:
    if split is None:
        return run(filters, "week")[0]
    if split == "city":
        options = {c: replace(filters,cities=(c,)) for c in filters.cities}
    elif split == "period":
        day = tuple(b for b in filters.bands if b != m.NIGHT_BAND)
        night = tuple(b for b in filters.bands if b == m.NIGHT_BAND)
        options = {n: replace(filters,bands=b) for n, b in (("Night", night), ("Day", day)) if b}
    else:
        options = {m.GROUPS[g]: replace(filters,group=g) for g in m.GROUPS if filters.group in (None, g)}
    return pd.concat([run(f, "week")[0].assign(series=name) for name, f in options.items()], ignore_index=True)


def drill_down(filters: m.Filters) -> None:
    st.subheader(":material/storefront: Store drill-down")
    if filters.store:
        st.caption(f"{filters.store} · selected weeks and hour bands")
        metric_table(run(filters,"week")[0],"Week")
        metric_table(run(filters,"hour_band")[0],"Hour band")
        return
    left, right, _ = st.columns([2, 2, 4])
    city = left.selectbox("City", [None, *filters.cities], format_func=lambda c: c or "All cities", key="drill_city")
    if city is None:
        st.caption("Pick a city to see its stores.")
        metric_table(run(filters, "city")[0], "City")
        return
    in_city = m.Filters((city,), filters.bands, filters.weeks, filters.group)
    store = right.selectbox("Store", [None, *m.stores(connection(), city)], format_func=lambda s: s or "All stores", key="drill_store")
    if store is None:
        st.caption("Pick a store to compare weeks and hour bands.")
        metric_table(run(in_city, "store")[0], "Store")
        return
    in_store = m.Filters((city,), filters.bands, filters.weeks, filters.group, store)
    weekly = run(in_store, "week")[0]
    if weekly.empty:
        st.info("This store has no orders in the selected filters. Three stores in each city do not open at night.")
        return
    metric_table(weekly.assign(dim=weekly["dim"].map(charts.week_label)), "Week")
    st.caption("Selected store by hour band · aggregated across the selected weeks")
    metric_table(run(in_store, "hour_band")[0], "Hour band")


def strip(label, headline, explanation, cells):
    """One observation plus its supporting quantities. Inputs come from fixed dataset labels."""
    from html import escape
    blocks = "".join(f'<div><span>{escape(str(k))}</span><strong>{escape(str(v))}</strong></div>' for k,v in cells)
    st.html(f"""<section class="shift"><div><small>{escape(label)}</small>
        <div class="shift-title">{escape(headline)}</div><p>{escape(explanation)}</p></div>
        <div class="shift-values">{blocks}</div></section>""")


def receipt():
    city = st.segmented_control("Night economics by city", m.CITIES, default=m.CITIES[0], key="receipt_city") or m.CITIES[0]
    r = saved("economics_build_up").query("city == @city and hour_band == '00-04 Night'").iloc[0]
    costs = [("Rider", r.rider_cost), ("Packaging", r.packaging_cost), ("Store", r.store_cost)]
    outlay = sum(v for _,v in costs)
    extent = max(outlay, r.net_revenue)
    segments = "".join(f'<i style="width:{v/extent:.3%}" title="{k} · ₹{v:.2f}"></i>' for k,v in costs)
    legend = "".join(f'<span>{k} ₹{v:.2f}</span>' for k,v in costs)
    st.html(f"""<section class="bill"><div class="ticket"><small>{city} · Night receipt</small>
        <div>Average basket <b>₹{r.gmv:.2f}</b></div><div>Discount <b>−₹{r.discount:.2f}</b></div>
        <div>22% of discounted value <b>₹{r.net_revenue-r.delivery_fee:.2f}</b></div>
        <div>Delivery fee <b>+₹{r.delivery_fee:.2f}</b></div><div>Net revenue <b>₹{r.net_revenue:.2f}</b></div></div>
        <div class="outlay"><small>Per delivery · before refunds</small>
        <div class="shift-title">{m.rupees(r.contribution_margin)} contribution</div>
        Net revenue · ₹{r.net_revenue:.2f}<div class="track"><i style="width:{r.net_revenue/extent:.3%}"></i></div>
        Fulfilment · ₹{outlay:.2f}<div class="track costs">{segments}</div>
        <div class="legend">{legend}</div></div></section>""")


def staffing():
    data = saved("forecast_staffing")
    cols = list(data.columns[1:5])
    high = data[cols].max().max()
    cells = '<b>Market</b>' + ''.join(f'<b>{pd.Timestamp(c):%d %b}</b>' for c in cols) + '<b>Total</b>'
    for _, r in data.sort_values("total",ascending=False).iterrows():
        cells += f'<b>{r.city}</b>' + ''.join(f'<span style="background:rgba(36,197,156,{.08+.48*r[c]/high:.2f})">{r[c]:,.0f}</span>' for c in cols) + f'<b>{r.total:,.0f}</b>'
    st.html(f'<div class="schedule"><div>{cells}</div></div>')


def margin() -> None:
    st.subheader("Every city earns a positive contribution by day and loses money at night")
    receipt()
    st.markdown("**Contribution margin per order by city and hour band, weeks 9 to 16**")
    st.caption("After store cost and before refunds. No orders fall between 04:00 and 06:00.")
    build_up = saved("economics_build_up")
    plot(charts.margin_heatmap(build_up), "margin_heatmap")
    st.markdown("**All markets · contribution by time of day (₹ per order)**")
    st.caption("Net revenue = 22% × (GMV − discount) + delivery fee. Margin = net revenue − rider − packaging − store cost.")
    names = {"hour_band": "Hour band", "city": "City", "orders": "Orders", "gmv": "GMV", "discount": "Discount", "delivery_fee": "Fee",
             "net_revenue": "Net revenue", "rider_cost": "Rider", "packaging_cost": "Packaging", "store_cost": "Store cost",
             "contribution_margin": "Margin", "refund_margin_leak": "Refund leakage"}
    st.dataframe(build_up[list(names)].rename(columns=names), hide_index=True, width="stretch", height=460, column_config={
        n: st.column_config.NumberColumn(format="localized" if n == "Orders" else "%.2f") for n in list(names.values())[2:]})
    promo = scalars()["habit_promo"]
    st.markdown(f"**NIGHT15 promo** · Average basket value with and without the promotion (₹{promo['basket_with']:.0f} against ₹{promo['basket_without']:.0f}). "
                f"Ending it could save up to {m.rupees(promo['saving_if_no_orders_lost'])} over 8 weeks if no orders are lost, so test it first.")
    with st.expander("Common delivery target and paid basket losses"):
        st.dataframe(saved("economics_service").round(2), hide_index=True)
        st.caption("Within ten minutes uses the same clock for both periods. Incidence counts orders with a refund.")
        st.dataframe(saved("stores_thresholds"), hide_index=True)
        st.caption("If buyers below each gross basket floor leave, net change equals losses avoided less positive margin forgone. The final row covers all paid night orders.")
    st.markdown("**Why a night order earns less than a day order**")
    plot(charts.waterfall(saved("economics_gap")), "gap")


def store_planner() -> None:
    st.subheader(":material/tune: Night store planner")
    st.caption("Choose how many of the 4 night stores stay open in each city. Values cover 8 weeks and assume every user pays the fee.")
    plan = m.SETTINGS["plan"]
    stores = {city: column.slider(city, 0, 4, plan[city], key=f"plan_{city}") for city, column in zip(plan, st.columns(4))}
    left, right = st.columns(2)
    kept = left.slider("Closed stores' orders that move to open ones", 0, 100, 100, 5, format="%d%%", key="plan_kept") / 100
    fee = right.slider("Delivery fee", 15, 45, 25, 5, format="₹%d", key="plan_fee", help="Assumes no orders are lost at a higher fee. A test should check that.")
    extra = st.slider("Extra rider cost per served order", 0, 20, 0, key="extra_rider", format="₹%d")
    result = m.store_plan(saved("stores_city_base"), stores, kept, fee, extra)
    st.caption("Assumes equal store shares and avoidable opening costs. Refund sensitivity subtracts 22% of refunded GMV. Changing the fee holds demand fixed.")
    tiles = st.container(horizontal=True, gap="medium")
    tiles.metric("8-week night margin", m.rupees(result["value"].sum()), width="content")
    tiles.metric("After refunds", m.rupees(result["value_after_refunds"].sum()), width="content")
    tiles.metric("Orders per week", f"{result['orders'].sum() / 8:,.0f}", width="content")
    st.dataframe(result.rename(columns={"city": "City", "stores": "Night stores", "orders": "Orders", "orders_per_store_night": "Orders per store-night",
                                        "value": "Margin (₹)", "value_after_refunds": "After refunds (₹)"}).round(0), hide_index=True, width="stretch",
                 column_config={n: st.column_config.NumberColumn(format="localized") for n in ("Orders", "Orders per store-night", "Margin (₹)", "After refunds (₹)")})
    if result["orders_per_store_night"].max() > 66:
        st.warning("At least one city would average more orders per store-night than any store has handled so far (66). The data cannot say whether a store could cope.")


def decision() -> None:
    options = saved("stores_options")
    today, best = options.iloc[0], options.iloc[-1]
    st.subheader("Restore the ₹25 fee and test a ten-store network")
    st.write("For four weeks, give each city 14 nights at full coverage and 14 at reduced coverage. On reduced nights, open three stores each in Bengaluru and Mumbai and two each in Hyderabad and Gurugram.")
    pilot = saved("stores_pilot")
    left, right = st.columns(2)
    transfer_pct = left.select_slider("Displaced orders retained", [0, 50, 100], value=50, format_func=lambda v: f"{v}%", key="pilot_transfer")
    extra_cost = right.radio("Extra rider cost on reduced nights", [0, 5], horizontal=True, format_func=lambda v: f"₹{v} per delivery", key="pilot_extra")
    base = pilot.query("transfer_pct == @transfer_pct and extra_rider == @extra_cost").iloc[0]
    strip("Four-week trial · ₹25 fee", f"₹{base.incremental:,.0f} saved",
          "The trial still runs at a loss. Both estimates include the refund adjustment and assume closed store costs are avoidable.",
          [("16 stores", f"−₹{-base.baseline:,.0f}"), ("Trial", f"−₹{-base.contribution:,.0f}"), ("Loss reduction", f"{base.incremental/-base.baseline:.1%}")])
    with st.expander("Trial costs and stop rules", icon=":material/policy:"):
        st.dataframe(pilot.round(0), hide_index=True)
        st.write("Review rider spend weekly. Restore coverage if late or cancellation rates rise by over two percentage points versus paired nights at two consecutive weekly reviews. Stop a trial city at week four if reduced nights miss cost coverage.")
    st.subheader(":material/calendar_month: Eight weeks at a fixed store count")
    st.write(f"At ten stores every night, projected contribution after refunds is **{m.rupees(best.after_refunds_half_kept)}** at half transfer and **{m.rupees(best.after_refunds)}** at full transfer. The observed network lost {m.rupees(-today.after_refunds)} after the same adjustment.")
    st.markdown("**Eight-week contribution before refunds (₹)**")
    st.caption("Before refunds, with all closed stores' orders kept. Lines show 95% ranges. Only \"Today\" is what happened. The others assume everyone behaves like the control group, who paid ₹25.")
    plot(charts.options(options), "options")
    st.markdown("**How much demand must transfer?**")
    stress_all = saved("stores_sensitivity")
    cross = scalars()["stores_crossover"]
    st.markdown(f"**Six core stores outperform ten below {cross['0']:.1%} transfer.** "
                f"With ₹5 extra rider cost, ten need {cross['5']:.1%}. These eight-week scenarios assume avoidable costs "
                "and deduct 22% of refunded GMV. Compare the four-week pilot with paired four-store nights.")
    curve = stress_all.query("extra_rider == 0").pivot(index="transfer_pct", columns="stores", values="margin")
    curve.columns = [f"{k} stores" for k in curve.columns]
    plot(charts.transfer(curve, cross["0"]), "transfer")
    stress = saved("stores_sensitivity").query("transfer_pct == 50 and extra_rider <= 5")
    st.caption("At 50% transfer, six stores in Bengaluru and Mumbai outperform ten across four cities. The other two cities need a pilot. Ranges hold transfer and rider costs fixed.")
    st.dataframe(stress[["stores","extra_rider","margin","lo","hi"]].rename(columns={
        "stores":"Night stores","extra_rider":"Extra rider ₹/order","margin":"After refunds ₹","lo":"95% low","hi":"95% high"}).round(0),
        hide_index=True, width="stretch")
    s = scalars()
    shut, busy = s["stores_closed_store_users"], s["stores_busy_effect"]
    st.markdown(f"""- Customers return to the same night store about 25% of the time, which is what chance gives with 4 stores.
- Users whose usual pre-launch daytime store is shut at night order almost as often at night ({shut['treatment']:.2f} against {shut['control']:.2f} orders each).
- Ten extra orders in a store-night go with only a {-100 * busy['per_10_orders']:.1f} point drop in on-time.
- Delivery distance is not in the data, so run this for 4 weeks and watch on-time and orders per store before making it permanent.""")
    store_planner()
    with st.expander("All 4 stores open: margin per night order under each fee policy"):
        plot(charts.scenarios(saved("economics_scenarios")), "scenarios")
    with st.expander("Full reasoning: every store count, stop rules, next experiment and risks"):
        st.markdown((REPORT / "decision.md").read_text().split("\n", 1)[1])

def forecast_view():
    st.subheader("Night demand · 23 November – 20 December 2026")
    left, right, _ = st.columns([2, 2, 4])
    projection = saved("forecast_forecast_nightly")
    scenario = left.selectbox("Fee policy", list(dict.fromkeys(projection["scenario"])), format_func=lambda s: s.replace("Rs ", "₹"), key="fc_scenario")
    city = right.selectbox("City", m.CITIES, key="fc_city")
    network = saved("forecast_network").query("scenario == @scenario")
    overall = network.iloc[0]
    strip("Network forecast · 28 nights", f"{overall.orders:,.0f} orders",
          "The interval reflects uncertainty under the selected fee policy. The city selector changes the chart below.",
          [("80% lower", f"{overall.lo80:,.0f}"), ("80% upper", f"{overall.hi80:,.0f}"), ("Per night", f"{overall.orders/28:,.0f}")])
    st.markdown(f"**{city} · nightly demand**")
    if m.BROWSER:
        daily = connection().history
        history = daily.loc[daily.city.eq(city), ["date", "orders"]].copy()
    else:
        history = connection().cursor().execute("""SELECT date, orders FROM history
        WHERE city = ? ORDER BY 1""", [city]).df()
    history["date"] = pd.to_datetime(history["date"])
    future = projection[projection["scenario"].eq(scenario) & projection["city"].eq(city)]
    plot(charts.forecast(history, future), "forecast")
    line = saved("forecast_forecast").query("scenario == @scenario and city == @city").iloc[0]
    st.markdown(f"**{line.orders:,.0f} night orders** expected from 23 November to 20 December (80% range {line.lo80:,.0f} to {line.hi80:,.0f}), "
                f"with a margin of **{m.rupees(line.margin)}** after store cost and before refunds, "
                "with all 4 night stores in the city open.")
    st.subheader(f"Staffing plan · {int(saved('forecast_staffing').total.sum()):,} orders at unchanged fees")
    st.caption("Expected deliveries by week starting Monday. Darker cells indicate more orders. This plan blends the fee model with seasonal demand and stays fixed when the policy changes.")
    staffing()
    st.download_button("Download staffing plan", saved("forecast_staffing").to_csv(index=False), "staffing.csv", icon=":material/download:")
    st.subheader(":material/analytics: Forecast reliability")
    check = scalars()["forecast_check"]
    st.caption(f"One-week 80% intervals covered {check['weekly_covered']} of {check['weeks_tested']} separate target weeks. "
               "Forecast validation uses the historical fee mix.")
    st.caption(f"Staffing benchmark at unchanged fees · {check['seasonal']:,} orders repeating the last week. "
               f"The policy interval covered {check['covered']} of {check['origins']} overlapping four-week windows. The primary holdout exceeded the model range ({check['actual']:,} vs {check['high']:,.0f} upper bound).")
    st.info(f"Unchanged fees · plan for {check['ensemble']:,.0f} orders using an equal blend. "
               f"Stress range {check['stress_low']:,.0f}–{check['stress_high']:,.0f} if the worst weekly miss repeats four times. "
               f"Mean absolute error across {check['weeks_tested']} separate target weeks was {check['weekly_mae']:.0f} orders. "
               "The stress range has no assigned probability.")
    st.caption(f"Staffing blend · network P10–P90 scenarios {check['staff_low']:,.0f}–{check['staff_high']:,.0f} orders. "
               f"All {check['staff_paths']:,} combinations of four independent draws from six weekly errors. "
               f"The largest four-week miss was {check['staff_max_miss']:,.0f} orders. Serial dependence could widen the range. Coverage is unverified.")
    st.caption(f"Blend calculation · ({check['seasonal']:,} seasonal + {check['decay_point']:,.2f} fitted decay) ÷ 2. "
               "The separate policy forecast averages 2,000 simulated paths. Its interval applies only to that model.")
    st.caption(f"Unchanged fees · the weekday trend projects {check['trend_orders']:,} orders. "
               "Compare errors below before using a short trend for staffing.")
    st.caption(f"Choosing a model from past errors missed by {check['selection_mae']:.1f} orders per week. "
               f"The fixed blend missed by {check['weekly_mae']:.1f}. Compare future four-week totals before changing the staffing rule.")
    with st.expander("Where did the demand interval miss?"):
        for horizon, table in [("Seven nights", "forecast_intervals"), ("28 nights", "forecast_rolling")]:
            sample = saved(table)
            above = (sample.actual - sample.high).clip(lower=0)
            below = (sample.low - sample.actual).clip(lower=0)
            st.write(f"{horizon} · {len(sample)} checks · {int((above>0).sum())} above, "
                     f"{int((below>0).sum())} below · largest shortfall in capacity "
                     f"{above.max():.0f} orders above the upper bound.")
        st.caption("The four-week targets overlap. Keep spare capacity for upside misses. "
                   "Six disjoint weeks give little evidence about the tails of a 28-night forecast.")
    with st.expander("Next independent forecast check"):
        st.write("Actuals pending for 23 November to 20 December. Keep the forecast fixed before the next refit. Compare all 112 city-nights under the original assignment and 16-store footprint.")
        st.caption("Compare absolute misses for the blend, last week repeated and fee model. Score interval coverage for the fee model only. A different store plan changes the target.")
        st.link_button("Validation method and input format", "https://github.com/simply-mihir/zippto-night-owl#prospective-forecast-check")
    with st.expander("Forecast errors by planning horizon"):
        st.dataframe(saved("forecast_horizons").round(2), hide_index=True)
        st.caption("Network orders. Selection uses completed earlier weeks only. Intervals belong to the fee model. Longer windows overlap. Lower scores are better.")
        st.dataframe(saved("forecast_nested").round(2),hide_index=True)
    with st.expander("Weekly network demand and forecast validation"):
        st.dataframe(pd.DataFrame(list(check["weekly_errors"].items()), columns=["Benchmark","Weekly MAE (orders)"]).sort_values("Weekly MAE (orders)").round(1),hide_index=True)
        windows = saved("forecast_rolling").copy()
        st.caption("Four-week checks at unchanged fees. Training is in nights. Targets overlap, so these three tests share observations. Low and high are policy model limits.")
        st.dataframe(windows[["training","actual","seasonal","policy","blend","blend_error","low","high"]].round(1),hide_index=True)
        st.caption("Next four weeks under the selected fee scenario")
        st.dataframe(network.iloc[1:][["period", "orders", "lo80", "hi80"]].round(0), hide_index=True)
        st.markdown((REPORT / "bonus.md").read_text().split("### Backtest")[-1].replace("tables/forecast_validation.csv", "https://github.com/simply-mihir/zippto-night-owl/blob/main/report/tables/forecast_validation.csv"))
    with st.expander("If stores close, how much demand transfers?"):
        st.write("Separate scenario at ₹25 for all 28 nights, with three stores each in Bengaluru and Mumbai and two each in Hyderabad and Gurugram. All stores start with an equal share of city volume.")
        transfer = st.select_slider("Displaced orders retained (%)", [0,25,50,75,100], value=50)
        plan = saved("forecast_transfer").query("transfer_pct == @transfer")
        st.markdown(f"**{plan.orders.sum():,.0f} orders served** · {plan.lost.sum():,.0f} lost · {m.rupees(plan.margin.sum())} contribution")
        st.dataframe(plan[["city","stores","orders","lost","margin"]].rename(columns={"margin":"Contribution (₹)"}).round(0),hide_index=True)
        st.caption("Estimates include full store costs and exclude refunds and incremental rider costs. Transfer is an assumption to test in the pilot.")



def experiment() -> None:
    s = scalars()
    money, late = s["experiment_economics"], s["experiment_novelty"]["weeks_7_8"]
    main = saved("experiment_primary").set_index("metric")
    orders, conversion = main.loc["Night orders per user"], main.loc["Night conversion (share of users)"]
    strip("Randomised fee experiment", "More orders, lower contribution",
          "Additional purchases replaced only part of the delivery fees waived. The lift weakened over the eight weeks.",
          [("Free · orders/user", f"{orders.treatment:.4f}"), ("Paid · orders/user", f"{orders.control:.4f}"), ("Break-even lift", f"{money['lift_needed_to_pay_back']:.1%}")])
    st.caption("42,000 assigned users · 28 September – 22 November 2026 · Includes users who placed no orders")
    tiles = st.container(horizontal=True, gap="medium", key="effects")
    tiles.metric("Lift in night orders per user", f"{orders.lift:+.2%}", width="content", help=f"95% range {orders.lift_lo:.1%} to {orders.lift_hi:.1%}")
    tiles.metric("Change in night margin per user", width="content", value=m.rupees(money["net_per_user"]))
    tiles.metric("Lift in weeks 7 and 8", f"{late['lift']:+.1%}", width="content", help=f"95% range {late['lift_lo']:.1%} to {late['lift_hi']:.1%}")
    tiles.metric("Change in night conversion", f"{100 * conversion['diff']:+.2f} pts", width="content", help=f"Not significant, p = {conversion.p:.2f}")
    volume, contribution = st.columns(2)
    with volume.container(key="plotpanel_volume"):
        st.markdown("**Order lift by launch week**")
        st.caption(f"Lines show 95% ranges. All {saved('day_orders_cohorts').assigned.sum():,} assigned users are counted, including those who never ordered at night.")
        plot(charts.lift(saved("experiment_weekly"), money["lift_needed_to_pay_back"]), "lift")
    with contribution.container(key="plotpanel_contribution"):
        st.markdown("**Contribution change per assigned user**")
        st.caption("The offer lost money every week, and the loss grew as the extra orders faded.")
        plot(charts.weekly_margin(saved("experiment_weekly_margin")), "weekly_margin")
    buyers = saved("experiment_night_buyers").iloc[0]
    st.markdown(f"Among people who ordered at night, free delivery users placed **{buyers.treatment:.2f}** orders each and control users **{buyers.control:.2f}**.")
    st.markdown("**Did nights build a habit? Share of night buyers who ordered again, by weeks later**")
    ba, early = s["habit_before_after"], s["habit_early_buyers"]
    both = s["experiment_novelty"]["both_late"]
    st.markdown(f"Of all assigned users, **{both['treatment']:.2%} free vs {both['control']:.2%} control** ordered in both final weeks "
                f"(difference {100*both['diff']:+.3f} percentage points, 95% CI {100*both['lo']:.3f} to {100*both['hi']:.3f}).")
    st.caption("The chart counts eligible active user-weeks at each exact lag. Longer lags include fewer cohorts. Both groups had night access.")
    plot(charts.return_rates(saved("habit_return_rates")), "return_rates")
    st.markdown(f"There is no clear sign that free delivery created more regulars: early buyers placed {early['treatment']:.2f} orders each in weeks 7 and 8 with it and {early['control']:.2f} without. "
                f"The launch had no holdout. Day orders held at about {ba['day_orders_per_week_after']:,.0f} a week, against {ba['day_orders_per_week_before']:,.0f} before launch.")
    with st.expander("Random assignment and shared capacity", icon=":material/balance:"):
        st.dataframe(saved("experiment_randomization_check"), hide_index=True)
        st.dataframe(saved("experiment_congestion").round(3), hide_index=True)
        st.caption("The permutation test holds arm sizes fixed. Store load is measured after assignment. Shared delays could affect both arms.")
    st.markdown("**Main effects**")
    effects = main.reset_index().assign(p_holm=lambda d: d["p_holm"].map(lambda p: "<0.001" if p < 0.001 else f"{p:.2f}"))
    st.dataframe(effects[["metric", "treatment", "control", "diff", "lo", "hi", "p_holm"]].rename(columns={
        "metric": "Metric", "treatment": "Free delivery", "control": "Control", "diff": "Difference", "lo": "95% low", "hi": "95% high",
        "p_holm": "p, corrected"}), hide_index=True, width="stretch",
        column_config={name: st.column_config.NumberColumn(format="%.4f") for name in
                       ("Free delivery", "Control", "Difference", "95% low", "95% high")})
    with st.expander("Baseline balance and exploratory outcomes"):
        st.caption("Free minus control in pooled standard deviations. Account age differs most.")
        plot(charts.balance(saved("experiment_balance")), "balance")
        st.dataframe(saved("experiment_secondary")[["metric","diff","lo","hi","p","p_holm"]].round(4), hide_index=True)
        st.caption("Holm correction across seven secondary tests leaves the combined day and night margin effect inconclusive.")
    with st.expander("Full readout: fairness of the split, side effects, robustness and limits"):
        st.markdown((REPORT / "experiment.md").read_text().split("\n", 1)[1])


def daytime():
    st.subheader("Do night buyers order more during the day?")
    st.caption("Compare daytime orders per assigned user over the eight launch weeks. Night buying is self-selected, so these differences are descriptive.")
    city = st.segmented_control("Market", ["All cities", *m.CITIES], default="All cities", key="daytime_city") or "All cities"
    cohorts = saved("day_orders_cohorts")
    if city != "All cities":
        cohorts = cohorts.loc[cohorts.city == city]
    groups = cohorts.groupby("night_buyer")[["day_orders", "assigned"]].sum()
    rates = groups.day_orders / groups.assigned
    strip(f"{city} · day orders per user", f"{rates.loc[True]-rates.loc[False]:+.3f} orders",
          f"{groups.loc[True,'assigned']:,} night buyers compared with {groups.loc[False,'assigned']:,} users who never ordered at night.",
          [("Night buyers", f"{rates.loc[True]:.3f}"), ("No night orders", f"{rates.loc[False]:.3f}")])
    by_city = saved("day_orders_cohorts").groupby(["city","night_buyer"])[["day_orders","assigned"]].sum()
    compare = (by_city.day_orders/by_city.assigned).unstack()
    st.caption("Difference in day orders per user · night buyers minus other users")
    for market, row in compare.iterrows():
        delta = row[True] - row[False]
        w = 49 * abs(delta) / max(.001, (compare[True]-compare[False]).abs().max())
        st.html(f'<div class="z-row"><strong>{market}</strong><span>{row[True]:.3f} vs {row[False]:.3f}</span><div class="z-track"><i class="z-{"loss" if delta<0 else "gain"}" style="left:{50-w if delta<0 else 50}%;width:{w}%"></i></div><b>{delta:+.3f}</b></div>')
    st.subheader("All cities · before and after launch")
    st.markdown((REPORT / "bonus.md").read_text().split("## Do night")[1].split("\n",1)[1].split("## 4-week")[0])


def show_answer(reply: "ask.Answer", key: str) -> None:
    import ask
    if reply.plan:
        st.caption("Interpreted as " + m.METRICS[reply.plan.metric] + " · " + ask.conditions.describe(reply.plan.numerator.filters))
    st.markdown(reply.text)
    if reply.interpretations:
        st.caption("Local BERT interpretation · " + " · ".join(f"“{phrase}” → {label}" for phrase,label,_ in reply.interpretations))
        with st.expander("How this phrase was interpreted"):
            for phrase,label,score in reply.interpretations:
                st.text(f"{phrase} → {label} · model score {score:.3f}")
            st.caption("Classifier scores describe the wording only. Check the population and counts above. Scores are uncalibrated.")
    if reply.table is not None:
        table = reply.table
        if reply.by:
            name = m.METRICS[reply.metric]
            if reply.by == "week":
                plot(charts.trend(table.rename(columns={"Week": "dim", name: reply.metric}).sort_values("dim"), reply.metric), key)
            # Retain paise in ranked totals so Q2 can be reconciled directly.
            values = [f"₹{v:,.2f}" if reply.metric in ("net_gmv","gmv") else m.show(reply.metric,v)
                      for v in table[name]]
            table = table.assign(**{name: values})
        st.dataframe(table, hide_index=True, width="stretch")
    if reply.sql:
        with st.expander("Equivalent DuckDB SQL" if m.BROWSER else "Show the SQL"):
            st.code(reply.sql, language="sql")


def audit_view() -> None:
    st.subheader(":material/fact_check: Data quality and AI checks")
    audit_source = (REPORT / "data_quality.md").read_text().split("## Row waterfall",1)[1].split("## Issues")[0]
    steps = [[v.strip() for v in l.split("|")[1:-1]] for l in audit_source.splitlines() if l.startswith("|") and l.split("|")[1].strip().isdigit()]
    raw, final = [int(r[-1].replace(",","")) for r in (steps[0], steps[-1])]
    strip("Order reconciliation · 16 weeks", f"{final:,} delivered orders", "Each exclusion applies to the rows remaining from the preceding step.",
          [("Raw records",f"{raw:,}"), ("Removed",f"{raw-final:,}"), ("Retained", f"{final/raw:.1%}")])
    for _, name, removed, remaining in steps[1:]:
        st.progress(int(remaining.replace(",",""))/raw, text=f"{name} · −{removed} rows · {remaining} remaining")
    st.markdown("**Where AI helped**  Claude Code and Codex drafted SQL, tests and the dashboard. A local BERT model interprets phrases. SQL and public aggregates supply the numbers.")
    st.markdown("**What went wrong**  A previous parser returned a count for a share. It also rejected nine questions copied from the data brief. Tests now check the wording, numeric answers and denominators in both engines.")
    st.markdown("**How to check**  Compare Q3 with the night order count divided by all launch orders. The independent [raw-file check](https://github.com/simply-mihir/zippto-night-owl/blob/main/tests/verify_answers.py) recomputes all 12 answers. See the [AI log](https://github.com/simply-mihir/zippto-night-owl/blob/main/docs/AI_LOG.md) for failures and corrections.")
    audit = (REPORT / "data_quality.md").read_text().split("## Row waterfall",1)[1]
    sections = audit.split("\n## ")
    st.subheader("Order reconciliation")
    st.markdown(sections[0])
    for section in sections[1:]:
        title, body = section.split("\n",1)
        with st.expander(title, icon=":material/checklist:"):
            st.markdown(body)


def chat() -> None:
    import ask
    import language
    st.html('<div class="chat-intro"><div class="owl-mark" aria-hidden="true">🦉</div><div><h2>Ask Night Owl</h2><p>Explore deliveries, margins and the fee experiment. Include your own filters or start with the eight launch weeks.</p></div></div>')
    if not language.MODEL.exists() or not language.MODEL.stat().st_size:
        st.warning("Language model unavailable. Use direct metric names such as AOV, on-time or refunded orders.")
    history = st.session_state.setdefault("chat", [])
    typed = st.chat_input("Ask about your data, or enter Q1–Q12 for the SQL…", key="question", max_chars=300)
    topics = {"Performance":["Night margin by city","Night repeat rate","Night AOV by city"], "Experiment":["Q12","Night orders per assigned user"], "Service":["Q5","Q9","Night on-time rate by city"]}
    topic = st.segmented_control("Explore a topic", list(topics), default="Performance",key="chat_topic") or "Performance"
    picked = st.pills("Examples", topics[topic], key="example", label_visibility="collapsed")
    previous = st.session_state.get("last_example")
    st.session_state["last_example"] = picked
    if picked == previous:
        picked = None
    if question := typed or picked or st.session_state.pop("startup_question",None):
        context = next((item for item in reversed(history) if item[1].understood), None)
        if typed and context:
            try:
                turn = ask.shared_query.follow_up(context[0], question)
            except (OSError, ValueError, RuntimeError, SubprocessError):
                turn = None
            if turn:
                if turn.get("question") != question and turn.get("ok"):
                    question = turn["question"]
                elif turn.get("detail") == "No filters changed.":
                    history.append((question, ask.Answer(turn["text"], understood=False)))
                    question = None
                else:
                    question = ask.follow_up(question, context[0], context[1])
            else:
                question = ask.follow_up(question, context[0], context[1])
        if question:
            with st.spinner("Checking the selected data…"):
                history.append((question, ask.dashboard_answer(connection(), question)))
        del history[:-10]
    for i, (question, reply) in reversed(list(enumerate(history))):
        with st.container(key=f"turn_{i}"):
            with st.container(key=f"outgoing_{i}"):
                with st.chat_message("user", avatar=":material/person:"):
                    st.markdown("**You**")
                    st.text(question)
            with st.container(key=f"incoming_{i}"):
                with st.chat_message("assistant", avatar="🦉"):
                    st.markdown("**Night Owl**" if reply.understood else "**Night Owl · Clarification needed**")
                    show_answer(reply, f"chat_{i}_{hash(question)}")
    if history:
        st.caption("Newest exchange first · Change the city, week or group in a follow-up.")
    else:
        st.caption("Try an example above. Follow up with “What about Mumbai?” to change the city.")

    if not m.BROWSER:
        st.button("Clear conversation", icon=":material/restart_alt:", on_click=lambda: st.session_state.update(chat=[], example=None, last_example=None, batch_results=[]))
        with st.expander("Ask a list of questions", icon=":material/playlist_add:"):
            lines = st.text_area("One independent question per line, up to 200", max_chars=60200)
            if st.button("Run questions"):
                prompts = [q.strip() for q in lines.splitlines() if q.strip()]
                st.session_state.batch_results = []
                if not 1 <= len(prompts) <= 200 or any(len(q)>300 for q in prompts):
                    st.warning("Enter 1–200 questions of up to 300 characters each.")
                else:
                    try:
                        results = ask.shared_query.batch(prompts)
                    except (OSError, ValueError, RuntimeError, SubprocessError):
                        results = [None]*len(prompts)
                    for q, r in zip(prompts, results):
                        reply = ask.resolve_result(connection(), q, r)
                        st.session_state.batch_results.append({"Question":q,"Answer":reply.text + ("\n" + reply.table.to_string(index=False) if reply.table is not None else "")})
            if st.session_state.get("batch_results"):
                st.dataframe(pd.DataFrame(st.session_state.batch_results), hide_index=True)
    st.subheader(":material/menu_book: Query guide")
    st.caption("Type Q1 through Q12 for a published answer with SQL, or write a full question for a custom calculation. Try ‘How many night orders arrived early?’ or ‘GMV per active buyer by city’.")
    with st.expander("Basket values and delivery filters"):
        st.caption("Combine weekday or weekend order counts and one whole-rupee cutoff with late, on-time or refunded status. First-time buyers use the first observed purchase in the entire dataset.")
        st.caption("Try median basket value, P90 order value, a whole-rupee cutoff, or two different city and week selections using versus. Percentiles use 20+ orders in one week or a full pre-launch, post-launch or 16-week window.")
    with st.expander("How the chat interprets your question", icon=":material/psychology:"):
        st.markdown("""
- **Plain English** Try “What share of all night orders that missed their promised time came from Mumbai?” The classifier suggests a metric or service outcome. Rules validate it and bind each city, period and group. If the wording is unclear, use the displayed metric name.
- **Timing** Two separate nights use distinct IST dates. “First night purchase” counts the first night transaction since launch. “First purchase at night” checks whether the first transaction since launch occurred at night.
- **Experiment group size** includes everyone assigned. Ask for *active buyers* to count purchasers.
- **Night buyers** ordered at night at least once in weeks 9–16. AOV for those buyers includes day orders too. Ask for *night AOV* to restrict purchases to night.
- **Shares** use the population after “of”. Compare “What share of all night orders were refunded in Mumbai?” with “What share of night orders in Mumbai were refunded?” The first uses the network total and the second uses Mumbai.
- **Delivery speed** distinguishes *under 10 minutes* from *within 10 minutes*. Only the latter includes deliveries at exactly 10 minutes. The same rule applies at 15 minutes.
- **Clock times** support whole-hour order counts and shares with AM or PM at both ends. Median delivery time is available for one launch week or all eight together.
- **Rankings** compare each city’s own rate. For a distribution ask “What share of all refunded orders came from each city?”.
- **Buyers** can qualify in one period only, in both, or across all assigned users. Ask for *active* users to exclude non-buyers.
- **Buyer history** supports first purchases since launch and two specific launch weeks. Try “How many night buyers placed orders in both weeks 9 and 16?” Use “all assigned users” for the full experiment denominator.
- **Time windows** depend on wording. Compare “What share of all orders since launch came from Mumbai in week 16?” with “What share of orders in week 16 came from Mumbai?”
- **Scope** comes from your question. Ask for a breakdown by week, city or group. Use “combined” to pool cities. You can also exclude multiple cities.
- **Frequency and basket ranges** count active buyers within launch weeks or orders within whole-rupee ranges. Try “How many night customers made exactly three purchases?”
""")
    st.caption("Dashboard filters are separate. Follow up with a city, week or group to change the scope.")
    with st.expander("Compound filters and reference groups"):
        st.write("Use AND for both outcomes, OR for either including both, and NOT to exclude. Say “but not both” for exclusive OR. Group conditions with parentheses, as in “How many orders were (late or refunded) and discounted?” Try ‘What share of discounted night orders were late?’ or ‘How many orders in week 12 had no discount and no refund?’")
        st.write("Conditional basket amounts cover network weeks only. Fee waived means ₹0 collected. For a new topic, start with a full question. Metric follow-ups reuse the previous simple selection.")


def answer_library():
    text = (REPORT / "answer_table.md").read_text()
    sections = text.split("\n## Q")
    st.subheader(":material/database: Business results and SQL")
    st.caption("Select a question to inspect the result and the query that produced it.")
    query = st.text_input("Search by question number or topic", placeholder="Try Q6, refunds or delivery", key="sql_search").strip().lower()
    if not query:
        st.markdown(sections[0].split("## Summary")[-1].replace("| # |", "| S.No. |", 1))
    matches = 0
    for section in sections[1:]:
        title, body = section.split("\n", 1)
        number = query.removeprefix("q")
        if number.isdigit() and title.split(".",1)[0] != number:
            continue
        if not number.isdigit() and query and query not in ("Q"+title).lower():
            continue
        matches += 1
        with st.expander("Q"+title, expanded=bool(query), icon=":material/code:"):
            st.markdown(body)
    if not matches:
        st.info("No matching question. Try a number from Q1 to Q12 or clear the search.")


st.html("""
<style>
[data-testid="stMainBlockContainer"]{max-width:1480px;padding:4rem 4vw 5rem}
.z-head,.z-links,.z-brand{display:flex;align-items:center;flex-wrap:wrap;gap:1rem}
.z-head{justify-content:space-between}
.z-brand{font-size:1.32rem;letter-spacing:-.03em;font-weight:600}
.z-brand b{font-size:1.8rem;font-style:italic;letter-spacing:-.065em;color:#00665c}
.z-brand span{border-left:1px solid #a6bfbb;padding-left:1rem}
.z-links a{font-weight:600;color:#00665c;text-decoration:none}
.z-links a:hover{text-decoration:underline}
[role="tablist"]{gap:1.35rem}
[role="tab"] p,[data-testid="stWidgetLabel"] p{font-size:1rem;font-weight:600}
[role="tab"][aria-selected="true"] p{font-weight:800}
[data-testid="stCaptionContainer"]{opacity:1!important}
[data-testid="stCaptionContainer"] p{font-size:1rem;color:#354f55!important;line-height:1.5}
.owl-label,.z-label{font-size:.84rem;letter-spacing:.09em;font-weight:750;text-transform:uppercase}
.owl-label{color:#00665c}
.z-panel{display:grid;grid-template-columns:1fr 1fr;gap:2rem;align-items:center;background:#082f32;color:white;padding:1.6rem 2rem;border-radius:14px;font-variant-numeric:tabular-nums}
.z-label{color:#b7e3d8}
.z-money{font-size:clamp(2.9rem,4vw,4.1rem);font-weight:720;letter-spacing:-.045em;line-height:1.15;margin:.35rem 0}
.z-panel p{font-size:1.05rem;color:white;margin:0;line-height:1.5}
.z-panel > div{min-width:0}.z-bars{overflow-x:auto;display:flex;justify-content:space-around;gap:4px;margin-top:.7rem}
.z-week{text-align:center;flex:1;min-width:40px;font-size:.9rem;color:#d5f0ea}
.z-plot{position:relative;height:92px;background:linear-gradient(transparent calc(var(--zero) - .5px),#91b9b7 calc(var(--zero) - .5px),#91b9b7 calc(var(--zero) + .5px),transparent calc(var(--zero) + .5px));margin-bottom:.35rem}
.z-plot i{position:absolute;left:20%;width:60%;max-width:48px;border-radius:3px}
.z-week b{display:block;color:white;font-size:.92rem}
.st-key-summary.stHorizontalBlock{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:0;border-bottom:2px solid #ccdedb;padding-bottom:1rem}
.st-key-summary > div{min-width:0;width:100%;padding:0 1rem;border-left:1px solid #c5d9d6}
.st-key-summary > div:first-child{border:0;padding-left:0}
[data-testid="stMetricValue"]{font-variant-numeric:tabular-nums;font-weight:700;font-size:clamp(1.5rem,2vw,2rem);letter-spacing:-.035em;white-space:normal;overflow:visible}
[data-testid="stMetricLabel"] p{font-weight:600;font-size:1rem}
.owl-detail{font-size:.96rem;font-variant-numeric:tabular-nums;color:#344f53}
.owl-detail div{display:flex;justify-content:space-between;flex-wrap:wrap;line-height:1.65}
.owl-loss{color:#b22e26}.owl-gain{color:#00695d}
[data-testid="stMain"] h3{font-size:1.55rem;letter-spacing:-.02em}
[data-testid="stMain"] h4{font-size:1.7rem;line-height:1.25}
@media(max-width:1200px){.st-key-summary.stHorizontalBlock{grid-template-columns:repeat(3,minmax(0,1fr));row-gap:1.5rem}
.st-key-summary > div:nth-child(4){padding-left:0;border:0}}
@media(max-width:900px){.z-panel{grid-template-columns:1fr;gap:1rem;padding:1.2rem}.z-head{gap:.35rem}}
@media(max-width:680px){.st-key-summary.stHorizontalBlock{grid-template-columns:repeat(2,minmax(0,1fr))}
.st-key-summary > div:nth-child(n){padding:0 .45rem;border-left:1px solid #c5d9d6}
.st-key-summary > div:nth-child(odd){border:0;padding-left:0}
.z-week b{font-size:.77rem}.z-week{font-size:.79rem;min-width:35px}.z-links{font-size:.94rem}
.z-panel{padding:1rem}.z-bars{gap:2px}}
.z-cities{border-block:1px solid #cddfdd;font-variant-numeric:tabular-nums}
.z-row{display:grid;grid-template-columns:8rem 8rem 1fr 6rem;align-items:center;padding:.65rem 0;gap:.8rem}
.z-row+.z-row{border-top:1px solid #e0ebe9}
.z-row span{font-size:.94rem;color:#354f55}
.z-row b{text-align:right}
.z-track{height:24px;background:linear-gradient(90deg,#f2f6f5 49.8%,#4d6665 49.8% 50.2%,#f2f6f5 50.2%);position:relative}
.z-track i{position:absolute;height:14px;top:5px}
.z-loss{background:#d54a36}.z-gain{background:#00816e}
@media(max-width:650px){.z-row{grid-template-columns:1fr auto;gap:.15rem}.z-track{grid-row:2;grid-column:1/-1}.z-row span{grid-row:3}.z-row b{grid-row:1;grid-column:2}}

[data-testid="stMain"] h3 {margin-top:.75rem}
[data-testid="stMain"] h3 [data-testid="stIconMaterial"],[data-testid="stExpander"] summary [data-testid="stIconMaterial"] {color:#007368}
[data-testid="stExpander"] details {border-radius:10px;background:#f8fbfa}
[data-testid="stExpander"] summary:hover {background:#e4f3ee}
[data-testid="stMain"] [data-testid="stVerticalBlockBorderWrapper"] {border-radius:12px}
.st-key-trend_panel {padding:.3rem}
.st-key-effects.stHorizontalBlock {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.st-key-effects > div {min-width:0;width:100%;padding:1rem;border-radius:12px;background:#e5f6ef}
.st-key-effects > div:nth-child(2) {background:#ffebe5;color:#902b1d}
.st-key-effects > div:nth-child(n+3) {background:#eef3f6}
.st-key-effects [data-testid="stMetricLabel"] p {white-space:normal}
.chat-intro {display:flex;align-items:center;gap:1rem;padding:1.35rem 1.6rem;border-radius:16px;background:#082f32;color:#fff}
.chat-intro .owl-mark {font-size:2rem;background:#d8f8aa;border-radius:50%;line-height:1;display:grid;place-items:center;min-width:60px;height:60px}
.chat-intro h2 {font-size:1.65rem!important;color:#fff!important;padding:0!important;letter-spacing:-.03em}
.chat-intro p {color:#d6efeb;margin:.2rem 0 0;line-height:1.45}
[data-testid="stChatInput"] {border:1px solid #75ada3;border-radius:16px;background:#f4fbfa}
[class*="st-key-outgoing_"] [data-testid="stChatMessage"] {margin-left:auto;max-width:85%;width:fit-content;flex-direction:row-reverse;background:#ddf5eb;border-radius:18px 18px 3px 18px;padding:.95rem 1.1rem}
[class*="st-key-incoming_"] [data-testid="stChatMessage"] {width:94%;background:#fff;border:1px solid #d2e1e0;border-radius:3px 18px 18px 18px;padding:1.2rem}
[class*="st-key-outgoing_"] [data-testid="stText"] {font:inherit;white-space:pre-wrap;overflow-wrap:anywhere}
[class*="st-key-turn_"] [data-testid="stChatMessageContent"] > div {gap:.45rem}
[class*="st-key-turn_"] [data-testid="stChatMessage"] {animation:arrive .22s ease-out}
[class*="st-key-incoming_"] [data-testid="stChatMessageAvatarCustom"] {background:#d8f8aa;border-radius:50%}
[data-testid="stChatMessage"] p {line-height:1.6}
@keyframes arrive {from {opacity:.2;transform:translateY(4px)} to {opacity:1;transform:none}}
.z-row {transition:background .16s ease}
.z-row:hover {background:#f0f8f6}
.z-plot i {transform-origin:top;animation:reveal .4s ease-out}
@keyframes reveal {from {opacity:.35} to {opacity:1}}
@media(max-width:1050px){.st-key-effects.stHorizontalBlock{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:650px){.chat-intro{padding:1rem;align-items:flex-start}.chat-intro .owl-mark{min-width:42px;height:42px;font-size:1.4rem}
[class*="st-key-incoming_"] [data-testid="stChatMessage"] {width:100%;padding:.75rem}
.st-key-effects > div {padding:.6rem}}
@media(prefers-reduced-motion:reduce){[class*="st-key-turn_"] [data-testid="stChatMessage"],.z-plot i {animation:none}}
.shift,.bill{display:grid;grid-template-columns:1fr 1.2fr;align-items:center;gap:2rem;border-radius:16px;padding:1.6rem 1.8rem;font-variant-numeric:tabular-nums}
.shift{background:#0a3437;color:#fff}
.shift small,.bill small{font-size:.82rem;font-weight:750;letter-spacing:.095em;text-transform:uppercase}
.shift small{color:#c3f884}
.shift-title{font-size:clamp(1.65rem,2.5vw,2.45rem);font-weight:750;line-height:1.12;letter-spacing:-.035em;margin:.4rem 0 .65rem}
.shift p{color:#d8f2ec;margin:0;line-height:1.45}
.shift-values{display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:1rem}
.shift-values>div{border-left:2px solid #4a7876;padding-left:1rem;display:flex;flex-direction:column;justify-content:space-between}
.shift-values span{font-size:.97rem;color:#d9f1ee}
.shift-values strong{font-size:clamp(1.25rem,1.9vw,1.85rem);color:#fff;letter-spacing:-.025em}
.bill{background:#e0efeb;grid-template-columns: .85fr 1.4fr}
.ticket{padding:1.35rem;background:white;box-shadow:0 5px 12px #1745370a;border-bottom:4px dotted #a9c6bd}
.ticket div{display:flex;justify-content:space-between;gap:.5rem;margin-top:.55rem}
.ticket div:last-child{border-top:1px dashed #91aca3;padding-top:.5rem}
.track{display:flex;height:20px;margin:5px 0 16px;border-radius:5px;overflow:hidden;background:#d9e7e3}
.mix>div:first-child{display:flex;justify-content:space-between;color:#153e42}.mix .track{height:9px;background:#94dacf;margin-bottom:0}.mix .track i{background:#082f32}
.track i{background:#007567;transform-origin:left;animation:extend .42s ease-out}
@keyframes extend{from{transform:scaleX(.2)}to{transform:scaleX(1)}}
.legend{display:flex;flex-wrap:wrap;gap:1rem;font-size:.94rem}
.legend span:before{content:"";display:inline-block;width:10px;height:10px;margin-right:.35rem}
.costs i:first-child,.legend span:first-child:before{background:#307896}
.costs i:nth-child(2),.legend span:nth-child(2):before{background:#df9a1f}
.costs i:last-child,.legend span:last-child:before{background:#d6533a}
.schedule{overflow:auto}
.schedule>div{display:grid;grid-template-columns:1.2fr repeat(5,1fr);gap:5px;min-width:550px;text-align:center;font-variant-numeric:tabular-nums}
.schedule span,.schedule b{padding:.8rem .4rem;border-radius:6px;color:#123b39}
.schedule b:nth-child(6n+1){text-align:left}
.schedule span:hover{outline:2px solid #00695d;outline-offset:-2px}
.z-brand b:before{content:"";display:inline-block;width:1.4rem;height:1.4rem;border-radius:50%;box-shadow:-7px 5px 0 #007567;transform:rotate(-22deg);margin-right:.65rem;vertical-align:5px}
[role=tab]{transition:color .16s ease}
[role=tab]:hover{color:#007567}
[data-testid="stMain"] [data-testid="stVegaLiteChart"]{padding-top:.5rem}
.chat-intro h2{margin:0!important}
@media(max-width:900px){.shift,.bill{grid-template-columns:1fr;gap:1.1rem;padding:1.15rem}.shift-values>div{padding-left:.7rem}}
@media(prefers-reduced-motion:reduce){.track i{animation:none}}

/* Keep the canvas tint outside the data marks and the moon behind the text. */
[data-testid="stMain"]{
 background:linear-gradient(180deg,#e3f2ee 0,#f2f7f6 25rem);
}
.z-head{padding-block:.2rem}
.z-panel,.shift,.chat-intro{
 background-color:#072f32;
 background-image:radial-gradient(circle at 91% -40px,transparent 126px,#98e9cb21 127px,transparent 129px,transparent 155px,#98e9cb17 156px,transparent 158px),
 radial-gradient(ellipse at right top,#115454 0%,transparent 63%);
 box-shadow:0 5px 15px #09332d0e;
}
.chat-intro{
 background-image:radial-gradient(circle at calc(100% - 61px) 28px,#104c4c 27px,transparent 28px),
 radial-gradient(circle at calc(100% - 71px) 34px,#bcec9f 27px,transparent 28px),
 linear-gradient(105deg,#082f32,#104c4c 85%);
 padding-right:7rem;
}
.st-key-summary.stHorizontalBlock,.z-cities,.schedule,.st-key-trend_panel,
[data-testid="stMain"] [data-testid="stVegaLiteChart"]{
 background:#fff;border:1px solid #d6e5e2;border-radius:14px;
}
.st-key-summary.stHorizontalBlock{padding:1.15rem .8rem 1rem 1.1rem}
.z-cities,.schedule{padding:.5rem 1rem}
.st-key-trend_panel,[class*="st-key-plotpanel_"]{padding:1rem;background:white;border:1px solid #d6e5e2;border-radius:14px}
[data-testid="stMain"] [data-testid="stVegaLiteChart"]{padding:1rem .65rem .5rem}
[data-testid="stMain"] :is(.st-key-trend_panel,[class*="st-key-plotpanel_"]) [data-testid="stVegaLiteChart"]{border:0;padding-inline:0}
[data-testid="stExpander"] details{background:#fff;border-color:#d2e1df}
[role="tab"][aria-selected="true"]{color:#00574e}
.z-links a:focus-visible,[role="tab"]:focus-visible{outline:2px solid #007567;outline-offset:2px}
@media(max-width:680px){
 .st-key-summary.stHorizontalBlock{padding:.85rem .35rem .85rem .65rem}
 .z-cities,.schedule,.st-key-trend_panel,[class*="st-key-plotpanel_"]{padding:.5rem}
 .chat-intro{padding-right:1rem;background-image:none}
 [data-testid="stMain"] [data-testid="stVegaLiteChart"]{padding:.5rem .2rem}
}
</style>
<header class="z-head"><div class="z-brand"><b>Zippto</b><span>Night Owl</span></div>
<nav class="z-links"><a href="https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf" target="_blank">Operating review ↗</a>
<a href="https://simply-mihir.github.io/zippto-night-owl/report/cfo_memo.pdf" target="_blank">CFO memo ↗</a>
<a href="https://github.com/simply-mihir/zippto-night-owl" target="_blank">SQL &amp; source ↗</a></nav></header>
""")
pages = (("Dashboard", dashboard), ("Margin", margin), ("Decision", decision), ("Experiment", experiment),
         ("Daytime", daytime), ("Forecast", forecast_view), ("Ask the data", chat),
         ("Audit", audit_view), ("12 answers", answer_library))

if m.BROWSER:
    # Render one view at a time in Pyodide. Native Streamlit tests exercise every view.
    def open_chat():
        path=Path(__file__).with_name("question.json")
        if path.exists():
            st.session_state.startup_question=json.loads(path.read_text())[:300]
            st.session_state.page="Ask the data"
    st.button("Open local question",key="quick_chat",on_click=open_chat)
    selected = st.radio("View", list(dict(pages)), horizontal=True, label_visibility="collapsed", key="page")
    dict(pages)[selected]()
else:
    for tab, (view_name, render) in zip(st.tabs([name for name, _ in pages]), pages):
        with tab:
            if render not in (dashboard, chat):
                st.html(f'<div class="owl-label">Zippto Night Owl &nbsp; / &nbsp; {view_name}</div>')
            render()
