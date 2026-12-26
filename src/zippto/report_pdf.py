"""Build report/cfo_memo.pdf and report/zippto_report.pdf from the saved results: python -m zippto.report_pdf"""
import io
import json
import textwrap
from pathlib import Path

import duckdb
import matplotlib
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

from zippto.analyse import TABLES
from zippto.pipeline import REPORT, SQL, answer, build, summary
from zippto.stores import PLAN, plan_value

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DASHBOARD = "https://zippto-night-owl-mihir.streamlit.app/"
LIVE, REPO = "https://simply-mihir.github.io/zippto-night-owl/", "https://github.com/simply-mihir/zippto-night-owl"
INK, MUTED, GRID, BLUE, ORANGE = "#142D40", "#465E6D", "#D6E2E5", "#006D69", "#B04924"
WIDTH = A4[0] - 36 * mm - 12  # the page frame pads 6 points on each side
plt.rcParams.update({"font.family": ["Helvetica", "Arial", "DejaVu Sans"], "font.size": 9, "text.color": INK, "axes.edgecolor": GRID,
                     "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True})

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=13.1, textColor=INK, spaceAfter=5)
STYLES = {"title": ParagraphStyle("title", parent=BODY, fontName="Helvetica-Bold", fontSize=23, leading=27, spaceAfter=9),
          "h1": ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=16, leading=20, spaceBefore=8, spaceAfter=6, keepWithNext=True),
          "h2": ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=7, spaceAfter=4, textColor=BLUE, keepWithNext=True),
          "small": ParagraphStyle("small", parent=BODY, fontSize=8, leading=11, textColor=MUTED),
          "bullet": ParagraphStyle("bullet", parent=BODY, leftIndent=11, bulletIndent=1, spaceAfter=3),
          "cell": ParagraphStyle("cell", parent=BODY, fontSize=8, leading=10.2, spaceAfter=0),
          "head": ParagraphStyle("head", parent=BODY, fontName="Helvetica-Bold", fontSize=8, leading=10.2, spaceAfter=0, textColor="#FFFFFF"),
          "code": ParagraphStyle("code", fontName="Courier", fontSize=10, leading=12.8, textColor=INK, spaceAfter=7, backColor="#F1F6F6", borderPadding=4, leftIndent=5)}
for _name in ("cell", "head"):
    STYLES[_name + "_r"] = ParagraphStyle(_name + "_r", parent=STYLES[_name], alignment=TA_RIGHT)


def p(text, style=None):
    return Paragraph(text, STYLES[style] if style else BODY)


def bullets(*items):
    return [Paragraph(item, STYLES["bullet"], bulletText="\u2022") for item in items]


def rs(value: float, sign: bool = False) -> str:
    size = abs(value)
    text = f"Rs {size / 1e5:.2f} lakh" if size >= 1e5 else f"Rs {size:,.0f}" if size >= 1000 else f"Rs {size:.2f}"
    return ("-" if value < 0 else "+" if sign else "") + text.replace(" ", "\u00a0")


def grid(header, rows, widths, left=1):
    """`left` columns are left-aligned text, the rest are right-aligned numbers."""
    side = lambda i, name: STYLES[name if i < left else name + "_r"]
    data = [[Paragraph(str(h), side(i, "head")) for i, h in enumerate(header)]]
    data += [[Paragraph(str(c), side(i, "cell")) for i, c in enumerate(row)] for row in rows]
    table = Table(data, colWidths=[w * WIDTH for w in widths], repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(INK)),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#EFF5F5"), colors.white]),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor(INK)),
                               ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor(GRID)), ("TOPPADDING", (0, 0), (-1, -1), 2.6),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]))
    return [table, Spacer(1, 6)]


def figure(fig):
    buffer = io.BytesIO()
    fig.savefig(buffer, dpi=200, bbox_inches="tight")
    ratio = fig.get_size_inches()[1] / fig.get_size_inches()[0]
    plt.close(fig)
    buffer.seek(0)
    image = Image(buffer)
    image.drawWidth, image.drawHeight = WIDTH, WIDTH * image.imageHeight / image.imageWidth if image.imageWidth else WIDTH * ratio
    return image


class Data:
    """Everything the documents quote, read from the files the analyses wrote."""
    def __init__(self, con):
        self.s = json.loads((TABLES / "scalars.json").read_text())
        self.t = {f.stem: pd.read_csv(f) for f in TABLES.glob("*.csv")}
        self.answers = {n: answer(con, n)[1] for n in range(1, 13)}
        self.dq = {name: con.execute(f"SELECT * FROM {name}").fetchall() for name in ("dq_waterfall", "dq_issues", "dq_impact", "dq_checks")}
        self.boundaries = con.execute("SELECT * FROM dq_boundaries").fetchone()
        self.no_transfer = self.t["stores_sensitivity"].query("stores == 10 and transfer_pct == 0 and extra_rider == 0").margin.iloc[0]
        self.both = self.s["experiment_novelty"]["both_late"]
        self.assigned = int(self.t["experiment_randomisation"].iloc[0][["free", "control"]].sum())
        self.service = self.t["economics_service"].set_index("period")
        self.primary = self.t["experiment_primary"].set_index("metric")
        self.orders = self.primary.loc["Night orders per user"]
        self.options = self.t["stores_options"].set_index("option")
        self.today, self.plan = self.t["stores_options"].iloc[0], self.t["stores_options"].iloc[-1]
        self.start = self.options.loc["Bengaluru and Mumbai only, 3 stores each"]
        gap = self.t["economics_gap"].set_index("step")["inr_per_order"]
        self.gap, self.store_cost = gap, -gap["Night store cost"]
        self.before_store = gap["Night margin per order"] + self.store_cost
        base = self.t["stores_city_base"].set_index("city")
        self.city_plan = [(c, n, float(plan_value(base.loc[c, "margin_after_refunds"], 4, 1)), float(plan_value(base.loc[c, "margin_after_refunds"], n, 0.5)),
                           float(plan_value(base.loc[c, "margin_after_refunds"], n, 1))) for c, n in PLAN.items()]
        self.kept = self.t["stores_plans"].set_index(["city", "stores"])["kept_to_break_even_after_refunds"]


# ---------------------------------------------------------------- charts
def chart_options(d):
    t = d.t["stores_options"].iloc[::-1].reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(7.2, 2.8))
    for i, r in t.iterrows():
        half = r["after_refunds_half_kept"]
        if pd.notna(half):
            ax.plot([half, r["after_refunds"]], [i, i], color=BLUE, lw=2, zorder=2)
            ax.plot(half, i, "o", ms=6, mfc="white", mec=BLUE, mew=1.6, zorder=3)
        ax.plot(r["after_refunds"], i, "o", ms=7, color=BLUE, zorder=3)
        ax.annotate(rs(r["after_refunds"]), (r["after_refunds"], i), xytext=(8, 0), textcoords="offset points", va="center", fontsize=8.5)
    ax.axvline(0, color=MUTED, lw=0.9)
    labels = {10: "10 stores, four cities", 6: "6 stores, two cities", 8: "8 stores, two cities", 16: "16 stores, all paid"}
    ax.set_yticks(range(len(t)), ["16 stores, current offer" if r.option == d.today.option else labels[r.night_stores]
                                   for r in t.itertuples()], color=INK)
    ax.set_xlim(-800000, 480000)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x / 1e5:.0f}")
    ax.set_xlabel("Eight-week contribution after the refund adjustment (Rs lakh)")
    ax.grid(axis="y", visible=False)
    return figure(fig)


def chart_gap(d):
    steps, total = list(d.gap.items()), 0.0
    fig, ax = plt.subplots(figsize=(7.2, 1.95))
    for i, (name, value) in enumerate(steps):
        ends = i in (0, len(steps) - 1)
        low, high = (min(0, value), max(0, value)) if ends else (min(total, total + value), max(total, total + value))
        ax.bar(i, high - low, bottom=low, width=0.58, color=BLUE if ends or value > 0 else ORANGE)
        ax.annotate(f"{value:.2f}" if ends else f"{value:+.2f}", (i, high), xytext=(0, 4), textcoords="offset points", ha="center", fontsize=8.5)
        total = value if ends else total + value
    ax.axhline(0, color=MUTED, lw=0.9)
    ax.set_xticks(range(len(steps)), [textwrap.fill(n, 13) for n, _ in steps], color=INK, fontsize=8)
    ax.set_ylabel("Rs per order")
    ax.set_ylim(-35, 125)
    ax.grid(axis="x", visible=False)
    return figure(fig)


def chart_experiment(d):
    w, r = d.t["experiment_weekly"], d.t["habit_return_rates"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.15), gridspec_kw={"wspace": 0.28})
    lift = 100 * w["lift"]
    a.errorbar(w["week"], lift, yerr=[lift - 100 * w["lift_lo"], 100 * w["lift_hi"] - lift], color=BLUE, lw=1.8, marker="o", ms=5, elinewidth=1.4)
    need = 100 * d.s["experiment_economics"]["lift_needed_to_pay_back"]
    a.axhline(need, color=MUTED, ls="--", lw=1)
    a.annotate(f"Needed to pay back: {need:.0f}%", (8, need), xytext=(0, 4), textcoords="offset points", ha="right", fontsize=8)
    a.axhline(0, color=MUTED, lw=0.9)
    a.set(ylim=(-12, 78), xlabel="Week since launch")
    a.set_title("Lift in night orders per user, 95% CI", loc="left", fontsize=9, fontweight="bold")
    for group, colour, name in (("Free", BLUE, "Free delivery"), ("Control", ORANGE, "Control")):
        part = r[r["group"].eq(group)]
        b.plot(part["weeks_later"], 100 * part["return_rate"], color=colour, marker="o", ms=5, lw=1.8, label=name)
    b.set(ylim=(0, 50), xlabel="Weeks later")
    b.set_title("Night buyers who ordered again", loc="left", fontsize=9, fontweight="bold")
    b.legend(frameon=False, fontsize=8, loc="lower right")
    for ax in (a, b):
        ax.yaxis.set_major_formatter(lambda x, _: f"{x:.0f}%")
        ax.grid(axis="x", visible=False)
    return figure(fig)


def chart_forecast(d, con):
    f = d.t["forecast_forecast_nightly"]
    f = f[f["scenario"].eq("Everyone pays Rs 25")].assign(date=lambda x: pd.to_datetime(x["date"]))
    past = con.execute("SELECT city, order_date AS date, count(*) AS orders FROM fct_orders WHERE is_night GROUP BY ALL ORDER BY date").df()
    low, high = (next(c for c in f.columns if c.startswith(k)) for k in ("lo", "hi"))
    fig, axes = plt.subplots(1, 4, figsize=(7.2, 1.9), sharey=True)
    for ax, city in zip(axes, PLAN):
        a, b = past[past["city"].eq(city)], f[f["city"].eq(city)]
        ax.plot(a["date"], a["orders"], color=MUTED, lw=0.9)
        ax.fill_between(b["date"], b[low], b[high], color=BLUE, alpha=0.2, lw=0)
        ax.plot(b["date"], b["orders"], color=BLUE, lw=1.6)
        ax.set_title(city, loc="left", fontsize=9, fontweight="bold")
        ax.set_xticks(pd.to_datetime(["2026-10-01", "2026-12-01"]), ["Oct", "Dec"])
        ax.set_ylim(0, None)
    axes[0].set_ylabel("Night orders")
    return figure(fig)


# ---------------------------------------------------------------- content
def memo(d) -> list:
    """Decision request and comparable four-week exposures, in whole INR."""
    fee = d.s["stores_fee_test"]
    cases = d.t["stores_pilot"].set_index(["transfer_pct", "extra_rider"])
    base = cases.loc[50, 0]
    effect = d.s["experiment_economics"]
    def amount(value):
        return f"({-value:,.0f})" if value < 0 else f"{value:,.0f}"

    def section(label):
        return Paragraph(label, ParagraphStyle("section", parent=STYLES["h2"],
                         fontSize=12, leading=16, spaceBefore=12, spaceAfter=6))

    def para(text):
        return Paragraph(text, ParagraphStyle("memo", parent=BODY, fontSize=10.2,
                         leading=14.6, spaceAfter=6))

    scenarios = [(0, 0, "No displaced orders retained"), (50, 0, "Base case at 50% transfer"),
                 (100, 0, "All displaced orders retained"), (50, 5, "50% transfer, INR 5 more per delivery")]
    rows = [(label, amount(cases.loc[t, r].contribution), amount(cases.loc[t, r].incremental))
            for t, r, label in scenarios]
    return [
        p("Overnight delivery pricing and coverage", "title"),
        para("<b>Decision memorandum for the CFO</b> &nbsp;&nbsp; / &nbsp;&nbsp; Four-week operating trial"),
        Spacer(1, 5),
        para("<b>Decision.</b> Reinstate the INR 25 delivery fee from midnight to 04:00 and authorize a four-week trial of reduced store coverage. Test a ten-store plan against the current 16 stores. Each city runs 14 nights at full coverage and 14 at reduced coverage."),
        para(f"With the fee restored, the projected four-week loss is "
             f"<b>INR {-base.baseline:,.0f}</b> at full coverage. If open stores retain half the displaced orders, the trial loss falls to <b>INR {-base.contribution:,.0f}</b>. "
             f"The trial saves <b>INR {base.incremental:,.0f}</b> at current rider costs. Even full retention leaves a loss."),
        section("Basis for the decision"),
        para(f"<b>1. Free delivery reduced contribution.</b> Across {d.assigned:,} assigned users, the waiver raised night orders per user by {d.orders.lift:.2%} but reduced contribution by INR {-effect['net_per_user']:.2f} per user before shared store costs. "
             f"Only {d.both['treatment']:.2%} of the free group and {d.both['control']:.2%} of controls ordered in both final weeks."),
        para(f"<b>2. The store cost exceeds contribution per order.</b> A night order contributed INR {d.before_store:.2f} before fixed costs. The nightly store charge averaged INR {d.store_cost:.2f} per order, leaving a loss of INR {-d.gap['Night margin per order']:.2f}."),
        para(f"<b>3. Fewer stores reduce exposure to fixed costs.</b> Even with no transfer of displaced orders, the projected saving is INR {cases.loc[0,0].incremental:,.0f} over four weeks. This assumes the full INR 2,300 cost of each closed store-night is avoidable."),
        section("Four-week contribution scenarios"),
        *grid(["Operating scenario", "Contribution (INR)", "Saving vs. 16 stores (INR)"],
              [("Full coverage throughout (16 stores)", amount(base.baseline), "—"), *rows], [.46, .23, .31]),
        p("Parentheses indicate losses. Both options charge INR 25. Estimates deduct 22% of refunded GMV. Transfer is the share of displaced orders fulfilled by remaining stores. Extra rider cost applies only on reduced nights.", "small"),
        section("Risks and approval conditions"),
        para(f"<b>Cost check before launch.</b> Verify which staffing and operating costs can be avoided. At 50% transfer, the trial improves on full coverage only if savings exceed approximately INR {2300 - base.incremental / (6 * 14):,.0f} per closed store-night at current rider rates."),
        para("<b>Trial design.</b> Match nights by weekday and randomly assign one night in each pair to reduced coverage. On those nights, operate three stores each in Bengaluru and Mumbai and two each in Hyderabad and Gurugram."),
        para("<b>Weekly service review.</b> Restore coverage if the late delivery or cancellation rate exceeds the paired full-coverage rate by more than two percentage points at two consecutive reviews."),
        para(f"<b>Week four decision.</b> Recalculate contribution using actual rider costs. Require each city to cover its costs on reduced nights. At current rates, Hyderabad needs {fee['stop_hyderabad']:.0f} orders per open store per night and Gurugram needs {fee['stop_gurugram']:.0f}. Pause overnight service in Hyderabad or Gurugram if it falls short."),
        Spacer(1, 5),
        p(f'<a href="{REPO}/blob/main/report/decision.md" color="{BLUE}">City economics and pilot assumptions</a> &nbsp;&nbsp; / &nbsp;&nbsp; <a href="{REPO}/blob/main/report/experiment.md" color="{BLUE}">Experiment results</a>', "small"),
    ]


def front(d) -> list:
    o = d.orders
    return [
        p("Night delivery in four Indian cities", "title"),
        p("OPERATING REVIEW     /     Finance and Growth     /     Bengaluru, Mumbai, Hyderabad and Gurugram", "small"),
        Spacer(1, 10),
        p("Restore the Rs 25 fee and test a smaller overnight network", "h1"),
        p(f"Each overnight order lost {rs(-d.gap['Night margin per order'])}. Removing the fee increased orders per assigned user by {o.lift:.2%}, yet reduced contribution before shared store costs by {rs(-d.s['experiment_economics']['net_per_user'])} per user. Both groups could order at night, so the trial cannot establish whether access itself created a habit."),
        Spacer(1, 6),
        *grid(["Operating measure", "Night", "Day"], [
            ("Delivered orders", *[f"{d.service.loc[k].orders:,.0f}" for k in ("Night", "Day")]),
            ("Average order value", rs(d.answers[4][0][1]), rs(d.answers[4][1][1])),
            ("Contribution per order", rs(d.gap["Night margin per order"]), rs(d.gap["Day margin per order"], True)),
            ("On time (15 minutes at night, 10 by day)", *[f"{100*d.service.loc[k].on_time/d.service.loc[k].orders:.2f}%" for k in ("Night", "Day")]),
            ("Delivered within ten minutes", f"{d.service.loc['Night'].ten_pct:.2f}%", f"{d.service.loc['Day'].ten_pct:.2f}%")], [.50,.25,.25]),
        Spacer(1, 10), p("How much demand will the remaining stores retain?", "h2"),
        p(f"If open stores retain half the displaced orders, six stores in Bengaluru and Mumbai would contribute {rs(d.start.after_refunds_half_kept)} over eight weeks. Adding four stores across Hyderabad and Gurugram lowers contribution to {rs(d.plan.after_refunds_half_kept)}. The larger network becomes preferable above {d.s['stores_crossover']['0']:.1%} transfer."),
        p("Test ten stores first to measure demand retention in all four cities. The four-week trial alternates coverage. The eight-week scenarios below assume the same network every night."),
        chart_options(d),
        p("Open circles assume half of displaced orders transfer. Solid circles assume full transfer where stores close. Paid scenarios charge Rs 25. The chart deducts 22% of refunded GMV, while the operating table above uses the base margin definition.", "small"),
        Spacer(1, 10), p("Reading guide", "h2"),
        *grid(["Pages", "Analysis", "Supporting material"], [
            ("02–04", "CFO memo, cleaning and unit economics", f'<a href="{LIVE}report/cfo_memo.pdf" color="{BLUE}">One-page decision memo</a>'),
            ("05–06", "Business results and fee experiment", f'<a href="{REPO}/blob/main/report/experiment.md" color="{BLUE}">Statistical analysis</a>'),
            ("07–08", "Dashboard, AI review and demand forecast", f'<a href="{DASHBOARD}" color="{BLUE}">Interactive dashboard</a>'),
            ("09–10", "SQL for all 12 questions", f'<a href="{REPO}/blob/main/report/answer_table.md" color="{BLUE}">Queries and results</a>')], [.13,.53,.34], left=3),
        p(f'Night covers 00:00 to 03:59 IST. One lakh equals 100,000 rupees. Confidence intervals are 95% unless specified. <a href="{REPO}" color="{BLUE}">Source repository</a>', "small"),
        PageBreak(),
    ]


def quality(d) -> list:
    n = lambda v: f"{v:,.0f}" if float(v).is_integer() else f"{v}"
    return [
        p("1. Data quality", "h1"),
        p(f"The 16-week extract (3 August to 22 November 2026) contains {d.dq['dq_waterfall'][0][-1]:,} rows. Cleaning leaves {d.answers[1][0][0]:,} delivered orders, and every step reconciles."),
        KeepTogether(grid(["Step", "Rows removed", "Rows left"], [(a, n(b), n(c)) for _, a, b, c in d.dq["dq_waterfall"]], [0.5, 0.25, 0.25])),
        p("Exceptions and treatment", "h2"),
        *grid(["Issue", "Fix", "Raw rows affected", "Left after cleaning"], [(a, fix, n(b), n(c)) for a, b, c, fix in d.dq["dq_issues"]], [0.24, 0.42, 0.17, 0.17], left=2),
        p("A row can have several issues, so these counts overlap. Exact copies account for only some duplicates. The same order can appear in two "
          "systems, with a different time format or city spelling."),
        p("Impact of alternative cleaning rules", "h2"),
        *grid(["Alternative rule", "Measure", "Alternative result", "Reported result"], [(a, b, n(c), n(e)) for a, b, c, e in d.dq["dq_impact"]], [0.36, 0.32, 0.17, 0.15], left=2),
        p(f"Ignoring UTC conversion misses {d.boundaries[0]:,} night orders and adds {d.boundaries[1]:,} false nights. Refunds arrive six hours later, including {d.boundaries[2]:,} after the study cutoff. We count each "
          "under the original order's time."),
        p(f"{sum(n==0 for _,n in d.dq['dq_checks'])} of {len(d.dq['dq_checks'])} checks passed. Controls covered refund links and amounts, discounts, delivery times, customer and store geography, sign-up dates, launch eligibility, fees, assignment integrity, riders and cost data.", "small"),
        p(f'<a href="{REPO}/blob/main/report/data_quality.md" color="{BLUE}">Detailed validation results and reconciliation</a>', "small"),
    ]


def economics(d) -> list:
    b, promo = d.t["economics_build_up"], d.s["habit_promo"]
    nights, s = b[b["hour_band"].str.startswith("00")], d.t["economics_scenarios"]
    paid = s[s["scenario"].str.contains("pays")]
    f = "{:.2f}".format
    rows = lambda x: [(r.city, f"{r.orders:,}", f(r.gmv), f(r.discount), f(r.delivery_fee), f(r.net_revenue), f(r.rider_cost), f(r.packaging_cost), f(r.store_cost), f"<b>{r.contribution_margin:.2f}</b>")
                      for r in x.itertuples()]
    pivot = b.pivot(index="city", columns="hour_band", values="contribution_margin")
    return [
        p("2. Unit economics", "h1"),
        p(f"<b>Fixed costs push night contribution below zero.</b> Each night order contributed {rs(d.before_store)} before store costs and lost {rs(-d.gap['Night margin per order'])} after allocation."),
        p("Net revenue = 22% x (GMV - discount) + delivery fee. Margin = net revenue - rider - packaging - night store cost. Store cost is 16 stores x 56 nights x Rs 2,300 = Rs 20.61 lakh, "
          "including nights with no orders. All 896 store-nights had orders. No deliveries fell between 04:00 and 06:00 IST. The refund scenario deducts 22% of refunded GMV."),
        KeepTogether([p("From day margin to night margin (Rs per order)", "h2"), chart_gap(d)]),
        KeepTogether([p("Margin per order by city and hour band (Rs)", "h2"),
                      *grid(["City", *pivot.columns], [(c, *map(f, row)) for c, row in zip(pivot.index, pivot.to_numpy())], [0.2] + [0.16] * 5)]),
        KeepTogether([p("Night build-up by city (Rs per order)", "h2"),
                      *grid(["City", "Orders", "GMV", "Discount", "Fee", "Net revenue", "Rider", "Pack", "Store", "Margin"], rows(nights), [0.14, 0.09, 0.1, 0.1, 0.08, 0.12, 0.09, 0.08, 0.1, 0.1])]),
        KeepTogether([p("If every user paid the Rs 25 fee, with all 4 stores open", "h2"),
                      *grid(["City", "Orders per store-night", "Break-even", "Margin per order", "95% CI", "After refunds"],
                            [(r.city, f"{r.orders_per_store_night:.1f}", f"{r.break_even_orders:.1f}", f(r.margin_per_order), f"{r.lo:.2f} to {r.hi:.2f}", f(r.after_refunds)) for r in paid.itertuples()],
                            [0.18, 0.18, 0.13, 0.16, 0.2, 0.15])]),
        p("Only Bengaluru has a clearly positive estimate under universal paid delivery. Mumbai remains close to break-even. Hyderabad and Gurugram have about 21 orders per store-night and need 36 to 38, which is why the recommendation is fewer stores."),
        p(f"<b>Promotion sensitivity.</b> Average basket value with NIGHT15 was Rs {promo['basket_with']:.0f} versus Rs {promo['basket_without']:.0f} without it. Ending the promotion could save up to "
          f"{rs(promo['saving_if_no_orders_lost'])} over 8 weeks if no orders are lost. This is not counted in the plan."),
        p(f"Before fixed costs, {d.t['stores_thresholds'].losses.iloc[-1]} paid orders lost money, including {d.t['stores_thresholds'].losses.iloc[-1]-d.t['stores_thresholds'].losses.iloc[0]} at or above Rs 150. Break-even is Rs 181.82 after discounts.", "small"),
    ]


def questions(d) -> list:
    return [
        PageBreak(), p("3. The 12 questions and results", "h1"),
        *grid(["#", "Question", "Answer"], summary(d.answers), [0.05, 0.36, 0.59], left=3),
        p("Python reproduced all 12 results. Q1 covers 16 weeks. Q10–11 use raw rows. See SQL on pages 9–10."),
        *bullets("<b>Q9.</b> Dating refunds by posting time would produce 3.71% at night and 1.66% by day. We use order time.",
                 "<b>Q6.</b> Deducting 22% of refunded GMV lowers contribution to -Rs 24.36 at night and Rs 94.88 by day.",
                 f"<b>Q5.</b> At a common 10 minutes, {d.t['economics_service'].ten_pct.iloc[1]:.2f}% qualify at night versus {d.t['economics_service'].ten_pct.iloc[0]:.2f}% by day. The night promise allows 15 minutes."),
    ]


def experiment(d) -> list:
    e, h, late = d.primary, d.s, d.s["experiment_novelty"]["weeks_7_8"]
    money, buyers = h["experiment_economics"], d.t["experiment_night_buyers"].iloc[0]
    loaded = d.t["experiment_congestion"].query("congestion == 'Above median'").set_index("experiment_group")
    weekly = d.t["experiment_weekly"]
    rand = d.t["experiment_randomisation"]
    pv = lambda v: "<0.001".replace("<", "&lt;") if v < 0.001 else f"{v:.2f}"
    digits = {"Night AOV (Rs per order)": 2, "Night margin per user, before store cost (Rs)": 2}
    effects = [(m, *(f"{r[k]:.{digits.get(m, 4)}f}" for k in ("treatment", "control", "diff")), f"{r['lo']:.{digits.get(m, 4)}f} to {r['hi']:.{digits.get(m, 4)}f}", pv(r["p_holm"])) for m, r in e.iterrows()]
    side = d.t["experiment_secondary"].set_index("metric").loc["Day + night margin per user, before store cost (Rs)"]
    ba, early = h["habit_before_after"], h["habit_early_buyers"]
    blank = lambda v: "-" if pd.isna(v) else f"{v:,.2f}" if v < 1000 else f"{v:,.0f}"
    return [
        p("4. Experiment readout | Free versus paid delivery", "h1"),
        p(f"<b>Free delivery increased orders and reduced margin.</b> All {d.assigned:,} assigned users count."),
        KeepTogether([p("Assignment and baseline balance", "h2"),
                      *grid(["Check", "Free", "Control", "p", "Holm p"], [(r.check, blank(r.free), blank(r.control), pv(r.p), pv(r.p_holm)) for r in rand.itertuples()], [0.36, 0.16, 0.16, 0.16, 0.16])]),
        p("Account age differs by three days (0.026 SD). Adjusting for age, city and past orders barely changes results."),
        KeepTogether([p("Treatment effects per assigned user and per order", "h2"), *grid(["Metric", "Free", "Control", "Difference", "95% CI", "Holm p"], effects, [0.33, 0.11, 0.11, 0.12, 0.2, 0.13])]),
        *bullets(f"<b>Conversion</b> showed no clear change. Night buyers averaged {buyers.treatment:.2f} orders with the offer and {buyers.control:.2f} without.",
                 "Buyer frequency is descriptive. The AOV interval includes zero. Both arms share the fixed store bill.",
                 f"<b>Margin</b> fell. Per user, the offer gave up Rs {-money['fee_given_up_per_user']:.2f} in fees on orders that would have come anyway, and earned Rs {money['margin_from_extra_orders_per_user']:.2f} from extra orders.",
                 f"Combined day and night contribution changed by Rs {side['diff']:.2f} ({side['lo']:.2f} to {side['hi']:.2f}). Exploratory Holm p = {side.p_holm:.3f} over seven outcomes."),
        PageBreak(), KeepTogether([p("Persistence of the fee effect", "h1"), chart_experiment(d)]),
        *bullets(f"<b>Order lift.</b> The effect fell from {weekly.lift.iloc[0]:.0%} in week 1 to {weekly.lift.iloc[-1]:.2%} in week 8. Weeks 7 and 8 together show {late['lift']:.1%} ({late['lift_lo']:.1%} to {late['lift_hi']:.1%}). The slope gap is {h['experiment_novelty']['slope_difference']['diff']:.4f} orders per user per week (p {pv(h['experiment_novelty']['slope_difference']['p'])}).",
                 f"<b>Repeat use.</b> {d.both['treatment']:.2%} of free and {d.both['control']:.2%} of control users ordered in both final weeks (gap {100*d.both['diff']:+.3f} percentage points, 95% CI {100*d.both['lo']:+.3f} to {100*d.both['hi']:+.3f}). Early buyers placed {early['treatment']:.2f} orders in weeks 7 and 8 with the offer and {early['control']:.2f} without.",
                 f"<b>Daytime demand.</b> Orders averaged {ba['day_orders_per_week_after']:,.0f} a week after launch, against {ba['day_orders_per_week_before']:,.0f} before, a descriptive comparison that cannot rule out substitution."),
        p("Store coverage sensitivity", "h2"),
        p("Eight-week contribution after the refund adjustment, assuming everyone pays Rs 25. Six stores cover Bengaluru and Mumbai. Ten add two each in Hyderabad and Gurugram. Intervals resample users within cities while holding costs and transfer fixed."),
        *grid(["Stores", "Transfer", "Extra rider / order", "Margin", "95% low", "95% high"],
              [(r.stores, f"{r.transfer_pct:.0f}%", rs(r.extra_rider), rs(r.margin), rs(r.lo), rs(r.hi))
               for r in d.t["stores_sensitivity"].query("transfer_pct != 75 and extra_rider == 0 or transfer_pct == 50 and extra_rider == 5").itertuples()],
              [0.10, 0.13, 0.19, 0.19, 0.19, 0.20]),
        p("Pilot for four weeks. Pair nights by city and weekday, randomly assigning reduced coverage to one night per pair. Compare city contribution, on-time delivery and cancellations. Fourteen pairs per city give an initial feasibility check."),
        p("Inference and limitations", "h2"),
        *bullets("<b>Method.</b> We used unequal-variance tests for user means and user-clustered delta intervals for ratios. Intervals are pointwise. Holm adjusts p-values within each table. Secondary results are exploratory.",
                 f"<b>Sensitivity.</b> The minimum detectable lift was {h['experiment_minimum_detectable_lift']:.1%}, so smaller effects could be missed.",
                 f"Across {d.t['experiment_randomization_check'].shuffles.iloc[0]:,} shuffles, volume p = {d.t['experiment_randomization_check'].p_random.iloc[0]:.4f} and margin p = {d.t['experiment_randomization_check'].p_random.iloc[1]:.4f}.",
                 f"<b>Spillover.</b> Above each store's order-weighted median volume, {loaded.loc['free_delivery','on_time']:.2f}% of free and {loaded.loc['control','on_time']:.2f}% of paid orders met the promise. Post-assignment load cannot isolate shared delays.",
                 "<b>Limits.</b> The experiment compared only Rs 0 and Rs 25 over eight weeks. City differences are not significant, so no city ranking should be read from it."),
    ]


def dashboard(d) -> list:
    n, day = d.service.loc["Night"], d.service.loc["Day"]
    pilot = d.t["stores_pilot"].query("transfer_pct == 50 and extra_rider == 0").iloc[0]
    pvalues = d.t["experiment_randomization_check"].p_random
    return [PageBreak(), KeepTogether([
        p("5. Dashboard", "h1"),
        p(f'<a href="{DASHBOARD}" color="{BLUE}">Open the live dashboard and query the data</a>'),
        p("Select a city, week, experiment group and hour band. Select a store to update the six measures. Group margins exclude shared store costs. Chat uses the filters in the question. Use Reset filters to restore all launch weeks."),
        *grid(["View", "Try this", "Expected result"], [
            ("Dashboard","Night only, launch weeks",f"{n.orders:,.0f} orders and {rs(d.gap['Night margin per order'])} each"),
            ("Margin","Compare one ten-minute target",f"{n.ten_pct:.2f}% night vs {day.ten_pct:.2f}% day"),
            ("Decision","Half transfer, baseline rider cost",f"Four-week trial loss of {rs(-pilot.contribution)}"),
            ("Experiment","Check the assignment shuffles",f"Volume p {pvalues.iloc[0]:.4f}, margin p {pvalues.iloc[1]:.4f}"),
            ("Daytime","Freeze early buyers, compare later weeks",f"{d.s['day_orders_forward']['diff']:+.3f} day orders per user"),
            ("Forecast","Fee model and staffing blend",f"{d.t['forecast_network'].orders.iloc[0]:,.0f} vs {d.s['forecast_check']['ensemble']:,.0f} orders"),
            ("Ask the data","What share of refunded orders were at night?",f"{n.refunded:,.0f} of {d.service.refunded.sum():,} or {n.refunded/d.service.refunded.sum():.2%}"),
            ("Audit","Check the UTC correction","See missed and false nights separately"),
            ("12 answers","Find Q12 and its SQL",f"{d.orders.lift:.2%} lift per assigned user")
        ],[.19,.43,.38],left=3), Spacer(1, 6)])]


def ai(d) -> list:
    night = d.service.loc["Night"]
    refunds = d.service.refunded.sum()
    return [
        p("6. AI judgment and quality controls", "h1"),
        p("Claude Code assisted with SQL, statistical analysis, dashboard implementation and drafting. Codex reviewed cost allocation, tested the public release and helped train the BERT intent classifier. The operating decision depends on the assumed cost savings and the share of displaced demand retained."),
        p("Independent checks", "h2"),
        p(f"A separate Python implementation reads the original files and recomputes all 12 answers. The experiment checks include {d.t['experiment_randomization_check'].shuffles.iloc[0]:,} assignment reshuffles. Forecast tests compare predictions with held-out observations. Browser checks compare filtered results with direct database queries."),
        p("Errors that changed the recommendation or interpretation", "h2"),
        *grid(["Area", "Issue identified", "Correction"], [
            ("Coverage", "The initial recommendation fixed every city at four stores. It overlooked the value of consolidating coverage.", "Evaluate one to four stores per city. Compare transfer assumptions and rider cost before choosing a footprint."),
            ("Forecast", "A Boolean column selection applied the free-arm margin to paid orders. Bengaluru appeared to lose Rs 77,000 over four weeks.", "Select the fee arm by name and reconcile with unit economics. The corrected estimate was a gain of approximately Rs 33,000."),
            ("Chat", "The native model interpreted average checkout spend as an order count. The proposed query was valid but used the wrong unit.", "Check the proposed measure against the original question. The calculator retains the filters and computes the result.")], [.15,.43,.42], left=3),
        p("How to interpret model output", "h2"),
        p(f"Check the denominator before using a percentage. The {night.refunded:,.0f} refunded night orders represent {night.incidence:.2f}% of night deliveries and {night.refunded/refunds:.2%} of all refunded orders."),
        p(f'Streamlit uses a shared calculator and Python analysis with a BERT classifier. The earlier browser model was evaluated separately. <a href="{REPO}/blob/main/docs/AI_LOG.md" color="{BLUE}">AI review and validation record</a>'),

    ]


def bonus(d, con) -> list:
    affected, local, network_n = con.execute("""
        SELECT countif(city='Mumbai' AND refund_amount>0), countif(city='Mumbai'), count(*)
        FROM fct_orders WHERE is_post_launch AND is_night""").fetchone()
    g, plan, bt = d.t["day_orders_groups"].iloc[0], d.t["forecast_plan"], d.t["forecast_backtest"]
    offer = d.s["day_orders_offer_effect_on_day_orders"]
    best = bt["city_total_error_pct"].nsmallest(3)
    forward = d.s["day_orders_forward"]
    errors = d.t["forecast_validation"].query("city == 'Network' and horizon == 28").set_index("model").total_error_pct
    check = d.s["forecast_check"]
    network = d.t["forecast_network"].iloc[0]
    transfer = d.t["forecast_transfer"].groupby("transfer_pct")[["orders","margin"]].sum()
    order = {c: i for i, c in enumerate(PLAN)}
    return [
        p("7. Bonus analysis | Demand and staffing", "h1"),
        p("Daytime demand among night buyers", "h2"),
        p(f"Night buyers placed {g.day_orders_after:.2f} day orders each after launch, almost the same as everyone else ({d.s['day_orders_never_night_users']['after']:.2f}). Compared with users who never ordered at night, "
          f"their day orders changed by {g.did_vs_never:+.3f} each ({g.lo:.3f} to {g.hi:.3f}). The randomized waiver changed day orders by {offer['diff']:+.3f} per user ({offer['lo']:.3f} to {offer['hi']:.3f}), which is not significant."),
        p(f"Selecting night buyers in launch weeks 1-4 and comparing day orders in launch weeks 5-8 with the last four pre-launch weeks gives a relative change of {forward['diff']:+.3f} ({forward['lo']:.3f} to {forward['hi']:.3f}). Selection remains observational."),
        p(f"At the current fee mix, the network forecast is <b>{network.orders:,.0f} orders</b> over four weeks (80% prediction interval {network.lo80:,.0f} to {network.hi80:,.0f}). With unchanged fees, plan for {check['ensemble']:,.0f} orders, the average of the fee model and last week's seasonal pattern. The interval applies only to the fee model."),
        KeepTogether([p("4-week night forecast, 23 November to 20 December 2026", "h2"),
                      p("With a uniform Rs 25 fee and full transfer, the table shows four-week totals. Grey shows actuals. The band shows the 80% prediction interval.", "small"), chart_forecast(d, con), Spacer(1, 4),
                      *grid(["City", "Night stores", "Orders", "80% order range", "Contribution (Rs)", "80% range (Rs)"],
                            [(r.city, r.night_stores, f"{r.orders:,.0f}", f"{r.lo80:,.0f} to {r.hi80:,.0f}", rs(r.margin), f"{r.margin_lo80:,.0f} to {r.margin_hi80:,.0f}")
                             for r in sorted(plan.itertuples(), key=lambda r: order[r.city])], [0.18, 0.13, 0.12, 0.19, 0.2, 0.18])]),
        p(f"At ten stores for 28 nights, retaining half the displaced orders gives {transfer.loc[50,'orders']:,.0f} deliveries and {rs(transfer.loc[50,'margin'])} contribution. With no transfer, contribution falls to {rs(transfer.loc[0,'margin'])}. These scenarios assume equal initial store volumes and no extra rider cost."),
        p(f"Nightly coverage was {d.s['forecast_coverage_of_80pct_interval']:.0%}. The 80% fee interval covered {check['covered']} of {check['origins']} overlapping four-week targets. Actual holdout demand reached {check['actual']:,}, above the upper bound of {check['high']:,.0f}. Total error was {errors['Control rate + decaying lift']:.2f}% for fee decay and {errors['Same night last week']:.2f}% for the seasonal baseline. Margins exclude refunds."),
        p(f"Staffing P10–P90 scenarios span {check['staff_low']:,.0f}–{check['staff_high']:,.0f} orders using four independent draws from six weekly errors. Errors may persist. Coverage is unverified. Repeating its worst miss four times gives {check['stress_low']:,.0f}–{check['stress_high']:,.0f} orders, a stress test without a probability guarantee."),
        p(f"Four-week mean absolute errors were {d.t['forecast_horizons'].selected_mae.iloc[-1]:.0f} orders for model selection and {d.t['forecast_horizons'].blend_mae.iloc[-1]:.0f} for the fixed blend. The mean 80% interval score was {check['score80']:.1f}. Check the next 28 nights before refitting. Actuals are pending."),
        p("Ask the data", "h2"),
        p(f"Mumbai had {affected:,} refunded night orders, {affected/network_n:.2%} of all night orders and {affected/local:.2%} of Mumbai night orders. Check the denominator in the answer. List mode supports up to 200 questions. In a calculator test of 25 patterns with eight variants each, 184 answers matched SQL and 16 required clarification. This test did not measure native model accuracy."),
    ]


def appendix(d) -> list:
    out = [PageBreak(), p("Appendix | SQL for questions 1–6", "h1"),
           p("The tables are built by sql/01_staging.sql, 02_clean.sql and 03_marts.sql. fct_orders has one row per delivered order. fct_store_nights has one row per night store and night.", "small")]
    for n, _, result in summary(d.answers):
        if n==7:
            out += [PageBreak(), p("Appendix | SQL for questions 7–12", "h1")]
        title, query = (SQL / "answers" / f"q{n:02d}.sql").read_text().strip().split("\n", 1)
        lines = [part for line in query.split("\n") for part in (textwrap.wrap(line, 75, subsequent_indent="      ", drop_whitespace=False, break_long_words=False, break_on_hyphens=False) or [""])]
        out.append(KeepTogether([p(title.removeprefix("-- "), "h2"), p(f"<b>Result</b> &nbsp; {result}"), Preformatted("\n".join(lines), STYLES["code"])]))
    return out


def write(path: Path, title: str, story: list, margin: float) -> None:
    def footer(canvas, doc):
        x, right = 18 * mm + 6, A4[0] - 18 * mm - 6
        canvas.setFillColor(colors.HexColor(BLUE))
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawString(x, A4[1]-29, "ZIPPTO    /    NIGHT OWL")
        canvas.drawRightString(right, A4[1]-29, "POST-LAUNCH PERIOD     /     28 September – 22 November 2026")
        canvas.setStrokeColor(colors.HexColor(GRID))
        canvas.line(x,A4[1]-36,right,A4[1]-36)
        canvas.line(x,36,right,36)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(x, 24, title)
        canvas.drawRightString(right, 24, f"{doc.page:02d}")
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=margin, bottomMargin=margin, title=title,
                      author="Zippto Night Owl", invariant=1).build(story, onFirstPage=footer, onLaterPages=footer)


def main(folder: Path = REPORT) -> None:
    with duckdb.connect() as con:
        build(con)
        d = Data(con)
        write(folder / "cfo_memo.pdf", "Overnight delivery  /  CFO decision memo", memo(d), 15 * mm)
        story = [*front(d), *memo(d), PageBreak(), *quality(d), PageBreak(), *economics(d), *questions(d), *experiment(d), *dashboard(d), *ai(d), PageBreak(), *bonus(d, con), *appendix(d)]
        write(folder / "zippto_report.pdf", "Night delivery  /  Operating review", story, 15 * mm)
    print(f"Wrote cfo_memo.pdf and zippto_report.pdf to {folder}")


if __name__ == "__main__":
    main()
