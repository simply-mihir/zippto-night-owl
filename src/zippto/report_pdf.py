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

LIVE, REPO = "https://simply-mihir.github.io/zippto-night-owl/", "https://github.com/simply-mihir/zippto-night-owl"
INK, MUTED, GRID, BLUE, ORANGE = "#191919", "#666666", "#e6e6e6", "#257de0", "#f47230"
WIDTH = A4[0] - 36 * mm - 12  # the page frame pads 6 points on each side
plt.rcParams.update({"font.family": ["Helvetica", "Arial", "DejaVu Sans"], "font.size": 9, "text.color": INK, "axes.edgecolor": GRID,
                     "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True})

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK, spaceAfter=5)
STYLES = {"title": ParagraphStyle("title", parent=BODY, fontName="Helvetica-Bold", fontSize=20, leading=25, spaceAfter=6),
          "h1": ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=14.5, leading=19, spaceBefore=12, spaceAfter=5),
          "h2": ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=10.5, leading=14, spaceBefore=7, spaceAfter=3),
          "small": ParagraphStyle("small", parent=BODY, fontSize=8, leading=11, textColor=MUTED),
          "bullet": ParagraphStyle("bullet", parent=BODY, leftIndent=11, bulletIndent=1, spaceAfter=3),
          "cell": ParagraphStyle("cell", parent=BODY, fontSize=8, leading=10.2, spaceAfter=0),
          "head": ParagraphStyle("head", parent=BODY, fontName="Helvetica-Bold", fontSize=8, leading=10.2, spaceAfter=0),
          "code": ParagraphStyle("code", fontName="Courier", fontSize=10.5, leading=14, textColor=INK, spaceAfter=7)}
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
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor(INK)),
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
    fig, ax = plt.subplots(figsize=(7.2, 2.5))
    for i, r in t.iterrows():
        half = r["after_refunds_half_kept"]
        if pd.notna(half):
            ax.plot([half, r["after_refunds"]], [i, i], color=BLUE, lw=2, zorder=2)
            ax.plot(half, i, "o", ms=6, mfc="white", mec=BLUE, mew=1.6, zorder=3)
        ax.plot(r["after_refunds"], i, "o", ms=7, color=BLUE, zorder=3)
        ax.annotate(rs(r["after_refunds"]), (r["after_refunds"], i), xytext=(8, 0), textcoords="offset points", va="center", fontsize=8.5)
    ax.axvline(0, color=MUTED, lw=0.9)
    ax.set_yticks(range(len(t)), t["option"], color=INK)
    ax.set_xlim(-800000, 480000)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x / 1e5:.0f}")
    ax.set_xlabel("8-week night margin after refunds, Rs lakh. Filled: all closed stores' orders move. Hollow: half move.")
    ax.grid(axis="y", visible=False)
    return figure(fig)


def chart_gap(d):
    steps, total = list(d.gap.items()), 0.0
    fig, ax = plt.subplots(figsize=(7.2, 2.5))
    for i, (name, value) in enumerate(steps):
        ends = i in (0, len(steps) - 1)
        low, high = (min(0, value), max(0, value)) if ends else (min(total, total + value), max(total, total + value))
        ax.bar(i, high - low, bottom=low, width=0.58, color=BLUE if ends or value > 0 else ORANGE)
        ax.annotate(f"{value:.2f}" if ends else f"{value:+.2f}", (i, high), xytext=(0, 4), textcoords="offset points", ha="center", fontsize=8.5)
        total = value if ends else total + value
    ax.axhline(0, color=MUTED, lw=0.9)
    ax.set_xticks(range(len(steps)), [textwrap.fill(n, 13) for n, _ in steps], color=INK, fontsize=8)
    ax.set_ylabel("Rs per order")
    ax.set_ylim(-35, 112)
    ax.grid(axis="x", visible=False)
    return figure(fig)


def chart_experiment(d):
    w, r = d.t["experiment_weekly"], d.t["habit_return_rates"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.6), gridspec_kw={"wspace": 0.28})
    lift = 100 * w["lift"]
    a.errorbar(w["week"], lift, yerr=[lift - 100 * w["lift_lo"], 100 * w["lift_hi"] - lift], color=BLUE, lw=1.8, marker="o", ms=5, elinewidth=1.4)
    need = 100 * d.s["experiment_economics"]["lift_needed_to_pay_back"]
    a.axhline(need, color=MUTED, ls="--", lw=1)
    a.annotate(f"Needed to pay back: {need:.0f}%", (8, need), xytext=(0, 4), textcoords="offset points", ha="right", fontsize=8)
    a.axhline(0, color=MUTED, lw=0.9)
    a.set(ylim=(-12, 78), xlabel="Week since launch")
    a.set_title("Lift in night orders per user, 95% range", loc="left", fontsize=9, fontweight="bold")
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
    o, late, money = d.orders, d.s["experiment_novelty"]["weeks_7_8"], d.s["experiment_economics"]
    fee = d.s["stores_fee_test"]
    pilot = d.t["stores_pilot"].query("transfer_pct == 50 and extra_rider == 0").iloc[0]
    stress = d.t["stores_sensitivity"].query("transfer_pct == 50 and extra_rider == 5").set_index("stores")
    return [
        p("Midnight delivery: keep it, charge for it, and run fewer stores", "title"),
        p("To: CFO, Zippto. Covers 28 September to 22 November 2026 (8 weeks of night delivery).", "small"),
        p("<b>Decision.</b> Restore the Rs 25 fee. Pilot 3 night stores each in Bengaluru and Mumbai. Trial 2 instead of 4 in Hyderabad "
          "and in Gurugram for 4 weeks, and close nights there if the trial misses its target."),
        p(f"<b>Eight-week scenarios.</b> With the refund adjustment and 50% transfer, six stores earn {rs(d.start.after_refunds_half_kept)}. Ten earn "
          f"{rs(d.plan.after_refunds_half_kept)}. Ten overtake six above {d.s['stores_crossover']['0']:.1%} transfer at current rider costs, assuming closed-store costs disappear."),
        p(f"<b>Four-week pilot exposure.</b> Pair 14 reduced nights with 14 full nights in each city. At 50% transfer and current rider cost, budget a loss of {rs(-pilot.contribution)}, an improvement of {rs(pilot.incremental)} over keeping 16 stores at Rs 25. Both scenarios include the refund adjustment."),
        p("Three pieces of evidence", "h2"),
        p(f"<b>1. Free delivery does not pay.</b> In a test on {d.assigned:,} users it raised night orders by {o.lift:.1%} (95% range {o.lift_lo:.1%} to {o.lift_hi:.1%}) "
          f"but cut night margin by {rs(-money['net_per_user'])} per user, about {rs(money['cost_over_8_weeks'])} in total. It needed a {money['lift_needed_to_pay_back']:.0%} lift "
          f"to break even. By weeks 7 and 8 the lift was {late['lift']:.1%} ({late['lift_lo']:.1%} to {late['lift_hi']:.1%})."),
        p(f"<b>2. The store cost absorbs the order margin.</b> A night order earns {rs(d.before_store)} before store cost. Spreading Rs 2,300 per store per night "
          f"over too few orders costs {rs(d.store_cost)} an order, so each one loses {rs(-d.gap['Night margin per order'])}. A day order makes {rs(d.gap['Day margin per order'])}."),
        p(f"<b>3. Fewer stores limit the downside.</b> At 50% transfer, an extra Rs 5 per delivery leaves Bengaluru and Mumbai alone earning {rs(stress.loc[6,'margin'])}. "
          f"Keeping the two trial cities turns that into a loss of {rs(-stress.loc[10,'margin'])}. Store switching is common, but the data cannot establish transfer rates."),
        *grid(["City", "Night stores", "Keep 4 stores", "Plan, if half the orders move", "Plan, if all move"],
              [(c, f"4 to {n}{'' if n == 3 else ' (trial)'}", rs(a), rs(b, True), rs(e, True)) for c, n, a, b, e in d.city_plan], [0.18, 0.19, 0.25, 0.2, 0.18], left=2),
        p("Eight weeks at Rs 25 with current rider costs. Refund sensitivity deducts 22% of refunded GMV.", "small"),
        p(f"<b>Habit remains unproven.</b> Of all assigned users, {d.both['treatment']:.2%} with free delivery and {d.both['control']:.2%} with paid delivery ordered in both final weeks. Both groups had night access."),
        p("Risks", "h2"),
        *bullets(
            f"<b>Orders may not move.</b> Hyderabad needs {d.kept[('Hyderabad', 2)]:.0%} and Gurugram {d.kept[('Gurugram', 2)]:.0%} of the closed stores' orders to move to break even "
            f"after refunds. At current costs target {fee['stop_hyderabad']:.0f} and {fee['stop_gurugram']:.0f} per open store a night. "
            f"Bengaluru and Mumbai alone still earn {rs(d.start.after_refunds_half_kept)} if only half move.",
            "<b>Deliveries may get slower.</b> The data has no distances. Check rider spend weekly. Restore coverage if late or cancellation rates rise by over two percentage points versus paired nights for two consecutive weekly reviews. At week four, stop trial cities whose reduced nights miss cost coverage.",
            "<b>Users who lose free delivery may order less</b> than those who always paid. The projection assumes they behave the same.",
            "<b>Eight weeks is short.</b> It cannot show seasonal swings or slow habit building."),
        p("<b>Next.</b> Approve the 4-week trial. Then test a Rs 35 fee against Rs 25 in Bengaluru and Mumbai."),
    ]


def front(d) -> list:
    o = d.orders
    return [
        p("Zippto Night Owl", "title"),
        p("Does midnight-to-4 AM delivery burn cash or build a habit? India AI Open, Round 2, Data Analyst (Build).", "small"),
        p(f"<b>Both sides are partly right.</b> Nights lose money: {rs(d.gap['Night margin per order'])} per order, against {rs(d.gap['Day margin per order'], True)} by day. "
          "Repeat demand is strong, but the experiment tests the fee only. Free delivery raised orders, lost money and faded."),
        p(f"<b>Recommendation:</b> restore the Rs 25 fee. Pilot six core stores and test four more. With a refund adjustment, ten stores move from the current eight-week loss of {rs(-d.today.after_refunds)} into a projected gain of "
          f"{rs(d.plan.after_refunds_half_kept)} to {rs(d.plan.after_refunds)}, at 50% to 100% transfer. At zero transfer ten lose {rs(-d.no_transfer)}. Six outperform ten below {d.s['stores_crossover']['0']:.1%} transfer."),
        chart_options(d), Spacer(1, 6),
        *grid(["Requirement", "Where to find it"], [
            ("M1 Data quality", "Section 1"), ("M2 Unit economics", "Section 2"), ("M3 The 12 questions", "Section 3, with every query in the appendix"),
            ("M4 Experiment readout", "Section 4"), ("M5 Dashboard", f'Section 5 and <a href="{LIVE}" color="{BLUE}">{LIVE}</a>'),
            ("M6 CFO memo", "Next page, and report/cfo_memo.pdf"), ("M7 AI judgment", "Section 6"), ("Bonus", "Section 7: day orders, forecast and chat"),
            ("Code and SQL", f'<a href="{REPO}" color="{BLUE}">{REPO}</a>')], [0.28, 0.72], left=2),
        p("Money is in Indian rupees. 1 lakh is 100,000. Night is 00:00 to 04:00 IST. \"Since launch\" is from 28 September 2026. "
          "Ranges are 95% confidence intervals unless stated.", "small"),
        PageBreak(),
    ]


def quality(d) -> list:
    n = lambda v: f"{v:,.0f}" if float(v).is_integer() else f"{v}"
    return [
        p("1. Data quality", "h1"),
        p(f"The raw file has {d.dq['dq_waterfall'][0][-1]:,} rows. Cleaning leaves {d.answers[1][0][0]:,} delivered orders, and every step reconciles."),
        KeepTogether(grid(["Step", "Rows removed", "Rows left"], [(a, n(b), n(c)) for _, a, b, c in d.dq["dq_waterfall"]], [0.5, 0.25, 0.25])),
        p("Issues and fixes", "h2"),
        *grid(["Issue", "Fix", "Raw rows affected", "Left after cleaning"], [(a, fix, n(b), n(c)) for a, b, c, fix in d.dq["dq_issues"]], [0.24, 0.42, 0.17, 0.17], left=2),
        p("A row can have several issues, so these counts overlap. Exact copies account for only some duplicates. The same order can appear in two "
          "systems, with a different time format or city spelling."),
        p("What each mistake would have done", "h2"),
        *grid(["Mistake", "Number affected", "With the mistake", "Correct"], [(a, b, n(c), n(e)) for a, b, c, e in d.dq["dq_impact"]], [0.36, 0.32, 0.17, 0.15], left=2),
        p(f"Ignoring UTC conversion misses {d.boundaries[0]:,} night orders and adds {d.boundaries[1]:,} false nights. Refunds arrive six hours later, including {d.boundaries[2]:,} after the study cutoff. We count each "
          "under the original order's time."),
        p(f"{sum(n==0 for _,n in d.dq['dq_checks'])} of {len(d.dq['dq_checks'])} checks passed. We tested for " + ", ".join(name[0].lower() + name[1:] for name, _ in d.dq["dq_checks"]) + ".", "small"),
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
        p(f"<b>Night orders are not margin-positive.</b> They lose {rs(-d.gap['Night margin per order'])} each. Before store cost, each one earns {rs(d.before_store)}."),
        p("Net revenue = 22% x (GMV - discount) + delivery fee. Margin = net revenue - rider - packaging - night store cost. Store cost is 16 stores x 56 nights x Rs 2,300 = Rs 20.61 lakh, "
          "charged even if empty (0 empty here). Refund sensitivity separately deducts 22% of refunded GMV."),
        KeepTogether([p("From day margin to night margin (Rs per order)", "h2"), chart_gap(d)]),
        KeepTogether([p("Margin per order by city and hour band (Rs)", "h2"),
                      *grid(["City", *pivot.columns], [(c, *map(f, row)) for c, row in zip(pivot.index, pivot.to_numpy())], [0.2] + [0.16] * 5)]),
        KeepTogether([p("Night build-up by city (Rs per order)", "h2"),
                      *grid(["City", "Orders", "GMV", "Discount", "Fee", "Net revenue", "Rider", "Pack", "Store", "Margin"], rows(nights), [0.14, 0.09, 0.1, 0.1, 0.08, 0.12, 0.09, 0.08, 0.1, 0.1])]),
        KeepTogether([p("If every user paid the Rs 25 fee, with all 4 stores open", "h2"),
                      *grid(["City", "Orders per store-night", "Break-even", "Margin per order", "95% range", "After refunds"],
                            [(r.city, f"{r.orders_per_store_night:.1f}", f"{r.break_even_orders:.1f}", f(r.margin_per_order), f"{r.lo:.2f} to {r.hi:.2f}", f(r.after_refunds)) for r in paid.itertuples()],
                            [0.18, 0.18, 0.13, 0.16, 0.2, 0.15])]),
        p("Charging everyone fixes Bengaluru only. Mumbai is too close to call. Hyderabad and Gurugram have about 21 orders per store-night and need 36 to 38, which is why the recommendation is fewer stores."),
        p(f"<b>One more saving to test:</b> the NIGHT15 promo. Baskets are no bigger with it (Rs {promo['basket_with']:.0f} against Rs {promo['basket_without']:.0f}). Ending it could save up to "
          f"{rs(promo['saving_if_no_orders_lost'])} over 8 weeks if no orders are lost. This is not counted in the plan."),
        p(f"Before fixed costs, {d.t['stores_thresholds'].losses.iloc[-1]} paid orders lost money, including {d.t['stores_thresholds'].losses.iloc[-1]-d.t['stores_thresholds'].losses.iloc[0]} at or above Rs 150. Break-even is Rs 181.82 after discounts.", "small"),
    ]


def questions(d) -> list:
    return [
        PageBreak(), p("3. The 12 questions", "h1"),
        *grid(["#", "Question", "Answer"], summary(d.answers), [0.05, 0.36, 0.59], left=3),
        p("Each answer was computed in SQL, then recomputed in Python from the raw files. All agree."),
        *bullets("<b>Q9:</b> refunds are counted under the original order's time, because the brief links them by order_id. Using the refund's own time would give night 3.71% and day 1.66%.",
                 "<b>Q6:</b> refunds are not in the question's formula. Taking them out as well gives night -Rs 24.36 and day Rs 94.88. Hyderabad is still the answer to Q7.",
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
        p("4. Experiment readout: free delivery against control", "h1"),
        p(f"<b>Free delivery increased orders and reduced margin.</b> All {d.assigned:,} assigned users count."),
        KeepTogether([p("Was the split fair?", "h2"),
                      *grid(["Check", "Free", "Control", "p", "p, corrected"], [(r.check, blank(r.free), blank(r.control), pv(r.p), pv(r.p_holm)) for r in rand.itertuples()], [0.36, 0.16, 0.16, 0.16, 0.16])]),
        p("Age differs by three days (0.026 SD). Adjusting for age, city and past orders barely changes results."),
        KeepTogether([p("Effects", "h2"), *grid(["Metric", "Free", "Control", "Difference", "95% range", "p, corrected"], effects, [0.33, 0.11, 0.11, 0.12, 0.2, 0.13])]),
        *bullets(f"<b>Conversion</b> did not clearly change. <b>Frequency</b> did: people who ordered at night placed {buyers.treatment:.2f} orders with the offer and {buyers.control:.2f} without.",
                 "Buyer frequency is descriptive. The AOV interval includes zero. Both arms share the fixed store bill.",
                 f"<b>Margin</b> fell. Per user, the offer gave up Rs {-money['fee_given_up_per_user']:.2f} in fees on orders that would have come anyway, and earned Rs {money['margin_from_extra_orders_per_user']:.2f} from extra orders.",
                 f"Day plus night estimate per user is Rs {side['diff']:.2f} ({side['lo']:.2f} to {side['hi']:.2f}). Exploratory Holm p = {side.p_holm:.3f} over seven outcomes."),
        KeepTogether([p("Did the effect last, and did nights build a habit?", "h2"), chart_experiment(d)]),
        *bullets(f"<b>Novelty:</b> the lift fell from {weekly.lift.iloc[0]:.0%} in week 1 to {weekly.lift.iloc[-1]:.1%} in week 8. Weeks 7 and 8 together show {late['lift']:.1%} ({late['lift_lo']:.1%} to {late['lift_hi']:.1%}). The slope gap is {h['experiment_novelty']['slope_difference']['diff']:.4f} orders per user per week (p {pv(h['experiment_novelty']['slope_difference']['p'])}).",
                 f"<b>Habit:</b> {d.both['treatment']:.2%} of free and {d.both['control']:.2%} of control users ordered in both final weeks (gap {100*d.both['diff']:+.3f} percentage points, 95% CI {100*d.both['lo']:+.3f} to {100*d.both['hi']:+.3f}). Early buyers placed {early['treatment']:.2f} orders in weeks 7 and 8 with the offer and {early['control']:.2f} without.",
                 f"<b>Extra business:</b> day orders held at {ba['day_orders_per_week_after']:,.0f} a week after launch, against {ba['day_orders_per_week_before']:,.0f} before, so nights do not seem to take orders from the day. This is a before-and-after comparison, not proof."),
        p("What would change the store decision?", "h2"),
        p("Eight-week contribution after the refund adjustment, assuming everyone pays Rs 25. Six stores cover Bengaluru and Mumbai. Ten add two each in Hyderabad and Gurugram. Intervals resample users within cities while holding costs and transfer fixed."),
        *grid(["Stores", "Transfer", "Extra rider / order", "Margin", "95% low", "95% high"],
              [(r.stores, f"{r.transfer_pct:.0f}%", rs(r.extra_rider), rs(r.margin), rs(r.lo), rs(r.hi))
               for r in d.t["stores_sensitivity"].query("transfer_pct != 75 and extra_rider == 0 or transfer_pct == 50 and extra_rider == 5").itertuples()],
              [0.10, 0.13, 0.19, 0.19, 0.19, 0.20]),
        p("Pilot for four weeks. Pair nights by city and weekday, randomly assigning reduced coverage to one night per pair. Compare city contribution, on-time delivery and cancellations. Fourteen pairs per city give an initial feasibility check."),
        p("Could the result be wrong?", "h2"),
        *bullets("<b>The method:</b> unequal-variance user means and user-clustered delta intervals for ratios. Intervals are pointwise. Holm adjusts p-values within each table. Secondary results are exploratory.",
                 f"<b>Sensitivity:</b> the smallest lift it could reliably detect is {h['experiment_minimum_detectable_lift']:.1%}, so smaller effects could be missed.",
                 f"Across {d.t['experiment_randomization_check'].shuffles.iloc[0]:,} shuffles, volume p = {d.t['experiment_randomization_check'].p_random.iloc[0]:.4f} and margin p = {d.t['experiment_randomization_check'].p_random.iloc[1]:.4f}.",
                 f"<b>Spillover.</b> Above each store's order-weighted median volume, {loaded.loc['free_delivery','on_time']:.2f}% of free and {loaded.loc['control','on_time']:.2f}% of paid orders met the promise. Post-assignment load cannot isolate shared delays.",
                 "<b>Limits:</b> it tests Rs 0 against Rs 25 only, over 8 weeks. City differences are not significant, so no city ranking should be read from it."),
    ]


def dashboard(d) -> list:
    n, day = d.service.loc["Night"], d.service.loc["Day"]
    pilot = d.t["stores_pilot"].query("transfer_pct == 50 and extra_rider == 0").iloc[0]
    pvalues = d.t["experiment_randomization_check"].p_random
    return [KeepTogether([
        p("5. Dashboard", "h1"),
        p(f'<a href="{LIVE}" color="{BLUE}">{LIVE}</a>'),
        p("The opening page calculates answers and all six KPIs in the browser. Open Streamlit for charts, custom ranges and follow-ups. It downloads Python on demand. Each question has its own scope."),
        *grid(["View", "Try this", "Expected result"], [
            ("Dashboard","Night only, launch weeks",f"{n.orders:,.0f} orders and {rs(d.gap['Night margin per order'])} each"),
            ("Margin","Compare one ten-minute target",f"{n.ten_pct:.2f}% night vs {day.ten_pct:.2f}% day"),
            ("Decision","Half transfer, baseline rider cost",f"Four-week trial loss of {rs(-pilot.contribution)}"),
            ("Experiment","Check the assignment shuffles",f"Volume p {pvalues.iloc[0]:.4f}, margin p {pvalues.iloc[1]:.4f}"),
            ("Daytime","Freeze early buyers, compare later weeks",f"{d.s['day_orders_forward']['diff']:+.3f} day orders per user"),
            ("Forecast","Compare unchanged fees and staffing",f"{d.t['forecast_network'].orders.iloc[0]:,.0f} vs {d.s['forecast_check']['seasonal']:,} orders"),
            ("Ask the data","What share of refunded orders were at night?",f"{n.refunded:,.0f} of {d.service.refunded.sum():,} or {n.refunded/d.service.refunded.sum():.2%}"),
            ("Audit","Check the UTC correction","See missed and false nights separately"),
            ("12 answers","Find Q12 and its SQL",f"{d.orders.lift:.2%} lift per assigned user")
        ],[.19,.43,.38],left=3), Spacer(1, 6)])]


def ai(d) -> list:
    night = d.service.loc["Night"]
    refunds = d.service.refunded.sum()
    return [
        p("6. AI judgment", "h1"),
        p(f"The same {night.refunded:,.0f} refunded orders represent {night.incidence:.2f}% of night orders and {night.refunded/refunds:.2%} of refunded orders. The chat confused those bases. Tests now check both."),
        p("<b>Where AI helped.</b> Claude Code drafted the analysis, SQL, dashboard, tests and report. Codex audited costs and fine-tuned BERT on 3,012 synthetic examples for Streamlit. The opening page uses a separate browser calculator with published aggregates."),
        p("How it was checked", "h2"),
        *bullets("The 12 answers were recomputed in plain Python from the raw files, with none of the project's code (tests/verify_answers.py). Every figure matched.",
                 "The row counts must reconcile at every cleaning step, or the tests fail.",
                 "The experiment method was run on 1,000 random reshuffles, and the forecast model on simulated data with a known answer.",
                 "GitHub tests the public files on push. Local tests also check raw orders and rebuild both PDFs. Browser checks exercise the public app separately."),
        p("Where it was wrong", "h2"),
        p("<b>Store coverage.</b> AI initially assumed four night stores per city and recommended pausing Hyderabad and Gurugram. This projected about Rs 69,000 over eight weeks before refunds. The user challenged the choice set. Comparing one to four stores per city "
          f"gave the current plan, worth {rs(d.plan.value_half_kept)} to {rs(d.plan.value)} on the same basis."),
        p("<b>Chat validation.</b> The browser calculator first answered 163 of 200 new prompts correctly, declined 34 and counted buyers instead of orders three times. After separating the measure from the experiment filter, a second set of 200 generated prompts returned 188 correct answers and 12 declines. Both sets now pass on replay. New phrasing may still fail."),
        *bullets("<b>A silent forecast bug:</b> a data-selection slip gave every fee scenario the free-delivery margin, so Bengaluru showed a loss of Rs 77,000 when it should have shown a gain of Rs 33,000. It raised no error. It was caught because it contradicted the margin analysis.",
                 "<b>Chat answers:</b> of 40 new questions, at least 3 were answered wrongly. \"What percent of orders are at night?\" returned 29,343. Those questions are now tests."),
        p("<b>What remains uncertain.</b> Independent implementations can still share a mistaken interpretation. That is why section 3 states the alternative readings.", None),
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
        p("7. Bonus", "h1"),
        p("Do night users order more during the day too?", "h2"),
        p(f"<b>No sign of it.</b> Night users placed {g.day_orders_after:.2f} day orders each after launch, almost the same as everyone else ({d.s['day_orders_never_night_users']['after']:.2f}). Compared with users who never ordered at night, "
          f"their day orders changed by {g.did_vs_never:+.3f} each ({g.lo:.3f} to {g.hi:.3f}). The random offer gives a second test: it changed day orders by {offer['diff']:+.3f} per user ({offer['lo']:.3f} to {offer['hi']:.3f}), which is not significant."),
        p(f"Selecting night buyers in launch weeks 1-4 and comparing day orders in launch weeks 5-8 with the last four pre-launch weeks gives a relative change of {forward['diff']:+.3f} ({forward['lo']:.3f} to {forward['hi']:.3f}). Selection remains observational."),
        p(f"At the current fee mix, the network forecast is <b>{network.orders:,.0f} orders</b> over four weeks (80% prediction interval {network.lo80:,.0f} to {network.hi80:,.0f}). For staffing use the equal blend of {check['ensemble']:,.0f} orders. The interval applies only to the policy model."),
        KeepTogether([p("4-week night forecast, 23 November to 20 December 2026", "h2"),
                      p("Nightly orders if everyone pays Rs 25. Grey is history, blue is the forecast with its 80% range.", "small"), chart_forecast(d, con), Spacer(1, 4),
                      *grid(["City", "Night stores", "Orders", "80% range", "Margin if all orders move", "80% range"],
                            [(r.city, r.night_stores, f"{r.orders:,.0f}", f"{r.lo80:,.0f} to {r.hi80:,.0f}", rs(r.margin), f"{r.margin_lo80:,.0f} to {r.margin_hi80:,.0f}")
                             for r in sorted(plan.itertuples(), key=lambda r: order[r.city])], [0.18, 0.13, 0.12, 0.19, 0.2, 0.18])]),
        p(f"At ten stores for 28 nights, retaining half the displaced orders gives {transfer.loc[50,'orders']:,.0f} deliveries and {rs(transfer.loc[50,'margin'])} contribution. With no transfer, contribution falls to {rs(transfer.loc[0,'margin'])}. These scenarios assume equal initial store volumes and no extra rider cost."),
        p(f"In a backtest, the three best methods were off by {best.min():.1f}% to {best.max():.1f}% on city totals. The chosen one is not the most accurate, but it is the only one explicitly modelling fee decay. "
          f"Nightly coverage was {d.s['forecast_coverage_of_80pct_interval']:.0%}. The 80% range covered {check['covered']} of {check['origins']} overlapping 28-night windows. The primary holdout had {d.s['forecast_check']['actual']:,} orders, above the 80% upper bound of {d.s['forecast_check']['high']:,.0f}. Network total error was {errors['Control rate + decaying lift']:.2f}% versus {errors['Same night last week']:.2f}% repeating the last week. Margins exclude refunds."),
        p(f"The staffing blend averages {check['seasonal']:,} seasonal orders and the fitted decay estimate of {check['decay_point']:,.2f}. The policy estimate averages simulated paths. Resampling network residuals in seven-night blocks gives {d.t['forecast_block'].low.iloc[-1]:,.0f} to {d.t['forecast_block'].high.iloc[-1]:,.0f} at unchanged fees. This sensitivity omits parameter uncertainty. Only eight historical blocks are available."),
        p(f"Across six disjoint weeks, mean absolute misses were {check['weekly_mae']:.0f} orders for the blend and {check['weekly_errors']['Weekday plus linear trend']:.0f} for a weekday trend. Repeating the blend’s worst miss four times gives a staffing stress range of {check['stress_low']:,.0f} to {check['stress_high']:,.0f} orders. This has no probability guarantee. The four-week interval score averaged {check['score80']:.1f} orders. Picking models using prior errors missed by {check['selection_mae']:.0f} orders per week. Weekly 80% intervals covered {check['weekly_covered']} of {check['weeks_tested']} target weeks."),
        p("Ask the data", "h2"),
        p(f"Four-week forecasts selected using earlier weekly errors missed by {d.t['forecast_horizons'].selected_mae.iloc[-1]:.0f} orders on average. The fixed blend missed by {d.t['forecast_horizons'].blend_mae.iloc[-1]:.0f}. All three targets overlap."),
        p(f"Check the scope and denominator. Mumbai had {affected:,} refunded night orders, {affected/network_n:.2%} of all night orders and {affected/local:.2%} of Mumbai night orders. Use Streamlit for SQL and follow-ups."),
    ]


def appendix() -> list:
    out = [PageBreak(), p("Appendix: the 12 queries", "h1"),
           p("The tables are built by sql/01_staging.sql, 02_clean.sql and 03_marts.sql. fct_orders has one row per delivered order. fct_store_nights has one row per night store and night.", "small")]
    for n in range(1, 13):
        if n==7:
            out += [PageBreak(), p("Appendix · queries 7 to 12", "h1")]
        title, query = (SQL / "answers" / f"q{n:02d}.sql").read_text().strip().split("\n", 1)
        lines = [part for line in query.split("\n") for part in (textwrap.wrap(line, 75, subsequent_indent="      ", drop_whitespace=False) or [""])]
        out.append(KeepTogether([p(title.removeprefix("-- "), "h2"), Preformatted("\n".join(lines), STYLES["code"])]))
    return out


def write(path: Path, title: str, story: list, margin: float) -> None:
    def footer(canvas, doc):
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(18 * mm, 9 * mm, title)
        canvas.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Page {doc.page}")
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=margin, bottomMargin=margin, title=title,
                      author="Zippto Night Owl", invariant=1).build(story, onFirstPage=footer, onLaterPages=footer)


def main(folder: Path = REPORT) -> None:
    with duckdb.connect() as con:
        build(con)
        d = Data(con)
        write(folder / "cfo_memo.pdf", "CFO memo: Zippto night delivery", memo(d), 15 * mm)
        story = [*front(d), *memo(d), PageBreak(), *quality(d), PageBreak(), *economics(d), *questions(d), *experiment(d), *dashboard(d), *ai(d), PageBreak(), *bonus(d, con), *appendix()]
        write(folder / "zippto_report.pdf", "Zippto Night Owl: report", story, 15 * mm)
    print(f"Wrote cfo_memo.pdf and zippto_report.pdf to {folder}")


if __name__ == "__main__":
    main()
