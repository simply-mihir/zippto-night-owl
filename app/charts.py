"""Chart builders. Colours follow the entity, so filtering never repaints a series."""
import pandas as pd
import plotly.graph_objects as go

import metrics as m

INK, MUTED, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
COLOURS = {"Bengaluru": BLUE, "Mumbai": ORANGE, "Gurugram": AQUA, "Hyderabad": YELLOW,
           "Free delivery": BLUE, "Control": ORANGE, "Night": BLUE, "Day": ORANGE}
MONEY = {"fee_total", "discount_per_order", "discount_total", "net_revenue", "gmv", "net_gmv", "aov", "margin_per_order", "margin_total", "refund_amount"}
PERCENT = {"no_refund_rate","full_price_rate","refund_discount_rate","over15_rate","over10_rate","joint_rate", "exact_rate", "late_rate", "discounted_rate", "strict15_rate", "fifteen_rate", "repeat_share", "subsequent_share", "ten_rate", "under_rate", "refund_incidence", "margin_pct", "repeat_rate", "on_time", "refund_rate", "discount_rate"}


def week_start(week: int) -> pd.Timestamp:
    return pd.Timestamp("2026-08-03") + pd.Timedelta(weeks=int(week) - 1)


def week_label(week: int) -> str:
    start = week_start(week)
    return f"Week {week} ({start.day} {start:%b})"


def _style(fig: go.Figure, height: int = 320, legend: bool = False) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=8, r=24, t=8, b=8), paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
                      font=dict(color=INK, size=13, family="Source Sans, Source Sans Pro, sans-serif"), showlegend=legend, bargap=0.4, barcornerradius=4,
                      legend=dict(orientation="h", y=1.12, x=0, title=None), hoverlabel=dict(bgcolor=SURFACE, font_color=INK))
    fig.update_xaxes(gridcolor=GRID, linecolor=GRID, zeroline=False, tickfont_color=MUTED, automargin=True)
    fig.update_yaxes(gridcolor=GRID, linecolor=GRID, zeroline=False, tickfont_color=MUTED, automargin=True)
    return fig


def _axis(metric: str, lowest: float = 0) -> dict:
    # Plotly would print a negative as "₹−20", so the prefix is dropped when the axis goes below zero.
    return dict(tickprefix="₹" if metric in MONEY and lowest >= 0 else "", ticksuffix="%" if metric in PERCENT else "", separatethousands=True)


def trend(data: pd.DataFrame, metric: str) -> go.Figure:
    """data: week, metric value, and optionally `series`."""
    fig = go.Figure()
    names = list(dict.fromkeys(data["series"])) if "series" in data else [m.METRICS[metric]]
    for name in names:
        part = data[data["series"].eq(name)] if "series" in data else data
        fig.add_scatter(x=[week_start(w) for w in part["dim"]], y=part[metric], name=name, mode="lines+markers",
                        line=dict(width=2, color=COLOURS.get(name, BLUE)), marker=dict(size=8, line=dict(width=2, color=SURFACE)),
                        customdata=[m.show(metric, v) for v in part[metric]], hovertemplate="<b>%{customdata}</b> " + name + "<extra></extra>")
    _style(fig, legend=len(names) > 1)
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(showgrid=False, tickformat="%-d %b", tickvals=[week_start(w) for w in sorted(set(data["dim"]))])
    # Keep at least 10% of the value in view, so small noise does not look like a swing.
    low, high = data[metric].min(), data[metric].max()
    span = max(high - low, 0.1 * max(abs(low), abs(high)), 1e-9)
    middle = (low + high) / 2
    fig.update_yaxes(range=[middle - 0.62 * span, middle + 0.62 * span], **_axis(metric, low))
    return fig


def bars(data: pd.DataFrame, metric: str) -> go.Figure:
    ordered = data.iloc[::-1]
    values = ordered[metric]
    fig = go.Figure(go.Bar(x=values, y=ordered["dim"], orientation="h", width=0.5, marker_color=BLUE,
                           text=[m.show(metric, v) for v in values], textposition="outside", cliponaxis=False, textfont_color=INK,
                           hovertemplate="%{y}: <b>%{text}</b><extra></extra>"))
    _style(fig, height=max(170, 48 * len(data) + 40))
    low, high = min(0, values.min()), max(0, values.max())
    pad = 0.22 * ((high - low) or 1)
    fig.update_xaxes(range=[low - (pad if low < 0 else 0), high + pad], **_axis(metric, low))
    fig.update_yaxes(showgrid=False)
    fig.add_vline(x=0, line_width=1, line_color=MUTED)
    return fig


def lift(weekly: pd.DataFrame, needed: float) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=weekly["week"], y=100 * weekly["lift"], mode="lines+markers", line=dict(width=2, color=BLUE), marker=dict(size=9),
        error_y=dict(type="data", symmetric=False, array=100 * (weekly["lift_hi"] - weekly["lift"]),
                     arrayminus=100 * (weekly["lift"] - weekly["lift_lo"]), color=BLUE, thickness=1.5, width=4),
        customdata=100 * weekly[["lift_lo", "lift_hi"]],
        hovertemplate="Week %{x}: <b>%{y:.1f}%</b><br>95% range %{customdata[0]:.1f}% to %{customdata[1]:.1f}%<extra></extra>"))
    _style(fig, 360)
    fig.add_hline(y=100 * needed, line=dict(color=MUTED, width=1.5, dash="6px,4px"),
                  annotation_text=f"Lift needed to pay for itself: {needed:.0%}", annotation_position="top right", annotation_font_color=MUTED)
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    fig.update_xaxes(title="Weeks since launch", dtick=1, showgrid=False)
    fig.update_yaxes(ticksuffix="%", range=[-12, 100 * needed + 10])
    return fig


def scenarios(table: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    order = ["Gurugram", "Hyderabad", "Mumbai", "Bengaluru"]
    for name, colour, offset in (("Everyone pays Rs 25", BLUE, 0.14), ("Everyone gets free delivery", ORANGE, -0.14)):
        part = table[table["scenario"].eq(name)].set_index("city").loc[order]
        fig.add_scatter(x=part["margin_per_order"], y=[i + offset for i in range(4)], mode="markers", name=name.replace("Rs ", "₹"),
                        marker=dict(size=11, color=colour),
                        error_x=dict(type="data", symmetric=False, array=part["hi"] - part["margin_per_order"],
                                     arrayminus=part["margin_per_order"] - part["lo"], thickness=2, width=0, color=colour),
                        customdata=[[city, *(m.rupees(v) for v in values)] for city, *values in
                                    part[["margin_per_order", "lo", "hi"]].itertuples()],
                        hovertemplate="%{customdata[0]}: <b>%{customdata[1]}</b><br>95% range %{customdata[2]} to %{customdata[3]}<extra></extra>")
    _style(fig, 330, legend=True)
    fig.add_vline(x=0, line=dict(color=MUTED, width=1.5, dash="6px,4px"))
    fig.add_annotation(x=0, y=3.6, text="Break-even: ₹0", showarrow=False, xanchor="right", xshift=-6, font_color=MUTED)
    fig.update_xaxes(title="Margin per night order (₹)")
    fig.update_yaxes(showgrid=False, tickvals=list(range(4)), ticktext=order, range=[-0.5, 3.8])
    return fig


def waterfall(gap: pd.DataFrame) -> go.Figure:
    values = gap["inr_per_order"].tolist()
    kinds = ["absolute"] + ["relative"] * (len(values) - 2) + ["total"]
    fig = go.Figure(go.Waterfall(x=gap["step"], y=values, measure=kinds, width=0.5, text=[m.rupees(v) for v in values],
                                 textposition="outside", cliponaxis=False, connector=dict(line=dict(color=GRID, width=1)),
                                 increasing_marker_color=BLUE, decreasing_marker_color=ORANGE, totals_marker_color=MUTED,
                                 hovertemplate="%{x}: <b>%{text}</b><extra></extra>"))
    _style(fig, 340)
    fig.update_layout(barcornerradius=0)
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    fig.update_yaxes(title="₹ per order", range=[-40, 118])
    fig.update_xaxes(showgrid=False)
    return fig


def forecast(history: pd.DataFrame, future: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_scatter(x=future["date"], y=future["hi80"], mode="lines", line_width=0, hoverinfo="skip", showlegend=False)
    fig.add_scatter(x=future["date"], y=future["lo80"], mode="lines", line_width=0, fill="tonexty", fillcolor="rgba(37,125,224,0.12)",
                    name="80% range", hovertemplate="80% low: %{y:.0f}<extra></extra>")
    fig.add_scatter(x=history["date"], y=history["orders"], mode="lines", line=dict(width=2, color=MUTED), name="Actual",
                    hovertemplate="<b>%{y:.0f}</b> actual<extra></extra>")
    fig.add_scatter(x=future["date"], y=future["orders"], mode="lines", line=dict(width=2, color=BLUE), name="Forecast",
                    hovertemplate="<b>%{y:.0f}</b> forecast<extra></extra>")
    _style(fig, legend=True)
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(showgrid=False, tickformat="%-d %b")
    fig.update_yaxes(rangemode="tozero", title="Orders per night")
    return fig


def margin_heatmap(build_up: pd.DataFrame) -> go.Figure:
    grid = build_up.pivot(index="city", columns="hour_band", values="contribution_margin").reindex(m.CITIES[::-1])
    limit = float(grid.abs().to_numpy().max())
    fig = go.Figure(go.Heatmap(z=grid.values, x=list(grid.columns), y=list(grid.index), zmin=-limit, zmax=limit, xgap=2, ygap=2, showscale=False,
                               colorscale=[[0, ORANGE], [0.5, "#f0f0f0"], [1, BLUE]],
                               text=[[m.rupees(v) for v in row] for row in grid.values], texttemplate="%{text}", textfont=dict(color=INK, size=14),
                               hovertemplate="<b>%{text}</b> per order<br>%{y}, %{x}<extra></extra>"))
    _style(fig, height=260)
    fig.update_xaxes(showgrid=False, side="top")
    fig.update_yaxes(showgrid=False)
    return fig


def return_rates(table: pd.DataFrame) -> go.Figure:
    names = {"Free": "Free delivery", "Control": "Control"}
    fig = go.Figure()
    for key, name in names.items():
        part = table[table["group"].eq(key)]
        fig.add_scatter(x=part["weeks_later"], y=100 * part["return_rate"], name=name, mode="lines+markers",
                        line=dict(width=2, color=COLOURS[name]), marker=dict(size=8, line=dict(width=2, color=SURFACE)),
                        hovertemplate="<b>%{y:.1f}%</b> " + name + "<extra></extra>")
    _style(fig, height=280, legend=True)
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(showgrid=False, dtick=1, title="Weeks later")
    fig.update_yaxes(range=[0, 50], ticksuffix="%")
    return fig


def options(table: pd.DataFrame) -> go.Figure:
    """8-week margin of each option, with 95% ranges."""
    t = table.iloc[::-1]
    fig = go.Figure(go.Scatter(x=t["value"], y=t["option"], mode="markers+text", marker=dict(size=11, color=BLUE),
                               error_x=dict(type="data", symmetric=False, array=t["hi"] - t["value"], arrayminus=t["value"] - t["lo"], color=BLUE, thickness=2, width=0),
                               text=[m.rupees(v) for v in t["value"]], textposition="top center", textfont_color=INK, cliponaxis=False,
                               customdata=[f"{m.rupees(a)} to {m.rupees(b)}" for a, b in zip(t["lo"], t["hi"])],
                               hovertemplate="<b>%{text}</b><br>95% range %{customdata}<extra></extra>"))
    _style(fig, height=340)
    fig.add_vline(x=0, line=dict(color=MUTED, width=1))
    low, high = t["lo"].min(), t["hi"].max()
    fig.update_xaxes(range=[low - 0.1 * (high - low), high + 0.1 * (high - low)], tickformat="~s", title=None)
    fig.update_yaxes(ticksuffix="  ")
    return fig


def weekly_margin(table: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Scatter(x=[f"Week {w}" for w in table["week"]], y=table["diff"], mode="lines+markers", line=dict(width=2, color=BLUE),
                               marker=dict(size=8), error_y=dict(type="data", symmetric=False, array=table["hi"] - table["diff"],
                                                                 arrayminus=table["diff"] - table["lo"], color=BLUE, thickness=2, width=0),
                               customdata=[m.rupees(v) for v in table["diff"]], hovertemplate="<b>%{customdata}</b> per user, %{x}<extra></extra>"))
    _style(fig, height=280)
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    fig.update_xaxes(showgrid=False)
    return fig


def transfer(curve, crossover):
    fig = go.Figure()
    for name, color in zip(curve, (BLUE, ORANGE)):
        fig.add_scatter(x=curve.index, y=curve[name], name=name, line_color=color,
                        hovertemplate="%{x}% transfer · ₹%{y:,.0f}")
    fig.add_vline(x=100*crossover, line_dash="dot", line_color=MUTED,
                  annotation_text=f"{crossover:.1%}", annotation_position="bottom left")
    fig.update_xaxes(title="Displaced orders retained", ticksuffix="%")
    fig.update_yaxes(title="Eight-week contribution (₹)", separatethousands=True)
    return _style(fig, 290, True)


def balance(frame):
    ordered = frame.sort_values("smd")
    fig = go.Figure(go.Bar(x=ordered.smd, y=ordered.feature, orientation="h",
                           marker_color=BLUE, hovertemplate="%{x:.4f} SD<extra></extra>"))
    fig.update_xaxes(title="Standardized difference", range=[-.03,.03])
    fig.add_vline(x=0, line_color=MUTED, line_width=1)
    return _style(fig, 250)
