"""Run every analysis and write report/*.md and report/tables/*.csv: python -m zippto.analyse"""
import json

import duckdb
import pandas as pd
from scipy.stats import poisson

from zippto import day_orders, economics, experiment, forecast, habit, stores
from zippto.pipeline import REPORT, build, markdown_table
from zippto.users import user_table

HEADER = "[Operating review](https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf) · [CFO memo](https://simply-mihir.github.io/zippto-night-owl/report/cfo_memo.pdf) · [Results and SQL](https://github.com/simply-mihir/zippto-night-owl/blob/main/report/answer_table.md) · [Source tables](https://github.com/simply-mihir/zippto-night-owl/tree/main/report/tables/)\n\n**Scope**  28 September–22 November 2026 · Four cities · IST · INR unless indicated.\n"
TABLES = REPORT / "tables"


def show(value) -> str:
    if isinstance(value, float):
        if pd.isna(value):
            return "-"
        return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.2f}" if abs(value) >= 1 or value == 0 else f"{value:.4f}"
    return f"{value:,}" if isinstance(value, int) else str(value)


def table(df: pd.DataFrame, columns: dict[str, str]) -> str:
    return markdown_table(list(columns.values()), [[show(v) for v in row] for row in df[list(columns)].itertuples(index=False)])


def p_text(p: float) -> str:
    return "<0.001" if p < 0.001 else f"{p:.2f}"


EFFECT = {"metric": "Metric", "treatment": "Free", "control": "Control", "diff": "Difference", "lo": "95% low", "hi": "95% high", "p": "p"}


def economics_report(r, promo) -> str:
    s = r["scenarios"]
    paid = s[s["scenario"].eq(forecast.FEE_PAID)].set_index("city")
    b, m = paid.loc["Bengaluru"], paid.loc["Mumbai"]
    return f"""# Contribution by city and time of day

{HEADER}
**Overnight delivery loses ₹21.52 per order.** All four cities generate positive contribution before the nightly store charge. The tables below isolate the cost of keeping each location open.

## Contribution bridge per delivered order

{table(r["gap"].assign(inr_per_order=r["gap"]["inr_per_order"].map("{:+.2f}".format)), {"step": "Step", "inr_per_order": "INR per order"})}

## Store-nights that covered their own cost

{table(r["store_nights"].assign(profitable_pct=r["store_nights"]["profitable_pct"].map("{:.1f}".format)), {"city": "City", "store_nights": "Store-nights", "avg_orders": "Average orders", "profitable_nights": "Profitable", "profitable_pct": "Profitable %", "total_margin": "8-week margin"})}

## If one fee policy applied to everyone

{table(s, {"scenario": "Scenario", "city": "City", "orders_per_store_night": "Orders per store-night", "break_even_orders": "Break-even", "margin_per_order": "Margin per order", "lo": "95% low", "hi": "95% high", "after_refunds": "After refunds", "after_refunds_lo": "95% low ", "after_refunds_hi": "95% high "})}

- Bengaluru is profitable at the paid fee: {b.margin_per_order:+.2f} per order ({b.lo:.2f} to {b.hi:.2f}), and still {b.after_refunds:+.2f} after refunds.
- Mumbai is too close to call: {m.margin_per_order:+.2f} ({m.lo:.2f} to {m.hi:.2f}). It leans to a loss after refunds ({m.after_refunds:+.2f}).
- Gurugram and Hyderabad lose money under either policy.
- Assumption: users who had free delivery would behave like the control group once charged.

## NIGHT15 discount sensitivity

- {promo["share_of_orders"]:.0%} of paid night orders use it. Their baskets are no bigger: Rs {promo["basket_with"]:.0f} against Rs {promo["basket_without"]:.0f} (95% range of the difference {promo["basket_diff_lo"]:.0f} to {promo["basket_diff_hi"]:.0f}).
- Ending it would save up to Rs {promo["saving_if_no_orders_lost"]:,.0f} over 8 weeks if everyone pays the fee and no orders are lost. The saving is gone if {promo["promo_order_loss_that_cancels_saving"]:.0%} of promo orders disappear.
- Promo use was not random, so test it before ending it. It is not counted in the plan's value.

Test whether fewer stores can cover demand in each city. See [the decision](decision.md).

### Service performance at a common ten-minute threshold

The promise allows 15 minutes at night and 10 by day. Q5 uses those promises. The common target below compares speed directly. Refund incidence counts affected orders once, while Q9 weights by GMV.

{table(r["service"], {"period":"Period","orders":"Orders","on_time":"Met promise","within_ten":"Within 10 min","ten_pct":"Within 10 min %","refunded":"Refunded orders","incidence":"Affected %"})}

## Full build-up by city and hour band

Every figure is INR per order. Net revenue = 22% x (GMV - discount) + delivery fee. Margin = net revenue - rider - packaging - store.

{table(r["build_up"], {"hour_band": "Hour band", "city": "City", "orders": "Orders", "gmv": "GMV", "discount": "Discount", "delivery_fee": "Fee", "net_revenue": "Net revenue", "rider_cost": "Rider", "packaging_cost": "Packaging", "store_cost": "Store", "contribution_margin": "Margin", "refund_margin_leak": "Refund leakage"})}

Every day band is profitable in every city. Every city loses money at night. No orders fall between 04:00 and 06:00.
"""


def pct(value: float) -> str:
    return "-" if pd.isna(value) else "none" if value <= 0 else "not possible" if value > 1 else f"{value:.0%}"


def decision_report(r) -> str:
    o, p = r["options"].set_index("option"), r["plans"]
    best, today = o.loc["Recommended: 3 + 3 stores, trial 2 + 2"], o.iloc[0]
    at = {(x.city, x.stores): x for x in p.itertuples()}
    shut, busy, fee = r["closed_store_users"], r["busy_effect"], r["fee_test"]
    shown = p.assign(**{c: p[c].map(pct) for c in ("kept_to_break_even", "kept_to_break_even_after_refunds", "kept_to_beat_four_stores")})
    return f"""# Overnight store coverage and pilot design

{HEADER}
**Restore the ₹25 fee and authorize a four-week coverage trial.** Test three stores each in Bengaluru and Mumbai and two each in Hyderabad and Gurugram. Judge each city on its own contribution and service levels.

**Expansion threshold.** Transfer measures the share of orders from closed stores that remaining locations fulfil. Ten stores outperform six only above {r["crossover"]["0"]:.1%} common transfer at current rider cost, or {r["crossover"]["5"]:.1%} with Rs 5 extra per delivery. This compares the two trial cities together. Require each to cover its own cost. The thresholds assume all closed-store costs can be saved.

The eight-week scenarios deduct 22% of refunded GMV as a sensitivity. These are run rates, distinct from the four-week trial. The current 16 stores lose {-today.after_refunds:,.0f}. Ten stores project {best.after_refunds_half_kept:,.0f} if half the closed stores' orders move to the open ones, and {best.after_refunds:,.0f} if all do. Before refunds, the measure used in question 6, the range is {best.value_half_kept:,.0f} to {best.value:,.0f}.

## Four-week pilot exposure

Each city has 14 nights at four stores and 14 with reduced coverage. The baseline charges Rs 25 and keeps four stores in every city for 28 nights. Extra rider spend applies only on reduced nights. All figures include the refund sensitivity. A relative improvement can still leave a loss.

{table(r["pilot"], {"transfer_pct":"Transfer %","extra_rider":"Extra rider Rs","baseline":"Baseline Rs","contribution":"Pilot Rs","incremental":"Change Rs"})}

## Eight-week contribution by operating model

{table(r["options"], {"option": "Option", "night_stores": "Night stores", "value": "Margin", "lo": "95% low", "hi": "95% high", "value_half_kept": "If half the closed stores' orders are lost", "after_refunds": "After refunds", "after_refunds_half_kept": "After refunds, half lost"})}

Only the first row is what happened. The others assume everyone behaves like the control group, which paid Rs 25. The ranges cover sampling error, not that assumption.

## Sensitivity to rider cost and demand transfer

At 50% transfer, Bengaluru and Mumbai alone outperform the ten-store plan. Treat Hyderabad and Gurugram as time-limited tests. The six-store case assumes nights stop in those two cities and all night store costs there are avoidable. Zero stores everywhere gives zero direct night contribution if every cost is avoidable. The impact on daytime loyalty is unknown.

{table(r["sensitivity"].query("extra_rider <= 5"), {"stores": "Stores", "transfer_pct": "Transfer %", "extra_rider": "Extra rider cost per order", "margin": "After refunds", "lo": "95% low", "hi": "95% high"})}

Ranges resample paid users within cities 2,000 times at fixed transfer and cost assumptions. Refund sensitivity subtracts 22% of refunded GMV. The cost sheet does not specify inventory recovery.

## Evidence for testing consolidation

{table(r["loyalty"], {"city": "City", "repeat_orders": "Repeat night orders", "same_store_share": "From the same store as last time", "expected_by_chance": "Expected by chance"})}

- **Store switching.** Customers return to the same night store about a quarter of the time, which is what chance gives with 4 stores.
- **Indirect evidence.** Users whose usual pre-launch daytime store is shut at night placed {shut["treatment"]:.3f} night orders each, against {shut["control"]:.3f} for users whose store is open (difference {shut["lift"]:.1%}, 95% range {shut["lift_lo"]:.1%} to {shut["lift_hi"]:.1%}). This compares users, not a real closure, so the first weeks of the change are the real test.
- **Capacity risk.** Store fixed effects with uncertainty clustered by night capture association only. Each 10 extra orders in a store-night goes with a {100 * busy["per_10_orders"]:.1f} point change in on-time share ({100 * busy["lo"]:.2f} to {100 * busy["hi"]:.2f}). Bengaluru at 3 stores would average {at[("Bengaluru", 3)].orders_per_store_night:.0f}, and about {poisson.sf(busy["busiest_store_night"], at[("Bengaluru", 3)].orders_per_store_night):.0%} of its store-nights would pass the current record of {busy["busiest_store_night"]}.

## Coverage options by city

{table(shown, {"city": "City", "stores": "Night stores", "orders_per_store_night": "Orders per store-night", "value_all_kept": "Margin if all orders move", "lo": "95% low", "hi": "95% high", "value_half_kept": "If half move", "value_none_kept": "If none move", "after_refunds_all_kept": "After refunds, all move", "kept_to_break_even": "Must move to break even", "kept_to_break_even_after_refunds": "Same, after refunds", "kept_to_beat_four_stores": "Must move to beat 4 stores"})}

- Mumbai: 3 stores beat 4 even if none of the closed store's orders move.
- Bengaluru: 3 stores beat 4 if {pct(at[("Bengaluru", 3)].kept_to_beat_four_stores)} of them move.
- Hyderabad and Gurugram: {pct(at[("Hyderabad", 2)].kept_to_break_even)} and {pct(at[("Gurugram", 2)].kept_to_break_even)} must move just to break even, so these are trials.
- Even fewer stores look better on paper, but would average more orders than the busiest store-night on record ({busy["busiest_store_night"]}). The data cannot say whether a store could cope.

## Trial and stop rule

For four weeks, randomize city nights between current and reduced coverage within weekday pairs, holding the fee fixed. Compare total city contribution per night, on-time share, cancellations and rider spend. Analyse paired nights, since stores share demand. Treat 14 pairs per city as a pilot. Go back, or close the city at night, if orders per open store fall below the after-refund break-even: about {fee["stop_hyderabad"]:.0f} a night in Hyderabad and {fee["stop_gurugram"]:.0f} in Gurugram. In Bengaluru and Mumbai, watch on-time as well.

Track transfer against paid four-store nights on the same weekday. Estimate displaced volume from historical store shares. Restore coverage if late delivery or cancellation rates rise by over 2 percentage points versus paired nights for two consecutive weekly reviews. Reprice rider spend weekly and stop a trial city if its reduced nights fall below cost at the four-week review. This proposed tolerance needs an operations check. Recompute thresholds with observed rider spend.

## Next experiment and minimum basket sensitivity

{table(r["baskets"], {"basket": "Basket (INR, paid fee)", "orders": "Orders", "share_pct": "Share %", "margin_before_store": "Margin before store cost"})}

Only the lowest band averages a loss. At Rs 25 delivery, variable contribution breaks even at Rs 181.82 after discounts, from (58 + 7 − 25) / 0.22. Of {r["baskets"].orders.sum():,} paid night orders, {r["thresholds"].losses.iloc[-1]} lost money individually and {r["thresholds"].losses.iloc[-1]-r["thresholds"].losses.iloc[0]} of those had GMV of at least Rs 150. Even perfect targeting would recover only Rs {r["thresholds"].loss_avoided.iloc[-1]:,.2f} before store costs and refunds.

If all baskets below a gross GMV floor disappear without substitution, the effect on observed control contribution over eight weeks is as follows. The last row totals all paid orders.

{table(r["thresholds"], {"floor_inr":"Floor Rs","excluded":"Orders","losses":"Loss makers","loss_avoided":"Loss avoided","gain_forgone":"Positive margin lost","net_change":"Net change"})}

- Test Rs 25 against Rs 35 in Bengaluru and Mumbai, with {fee["users_per_arm"]:,} users in each group for 8 weeks.
- If no orders are lost, margin rises by Rs {fee["gain_per_user_if_no_orders_lost"]:.2f} per user. The test can reliably detect a change of Rs {fee["smallest_detectable_margin_change_per_user"]:.2f}.
- The higher fee loses if it cuts orders by more than {fee["order_loss_that_cancels_gain"]:.0%}.

If the team also needs a price response curve, randomize Rs 25, 30 and 35 within city and former assignment after the coverage pilot. With about {fee["three_arm_n"]:,} users per arm, 80% power and two Bonferroni-adjusted two-sided comparisons at family alpha 5%, the minimum detectable eight-week margin change is Rs {fee["three_arm_mde"]:.2f} per assigned user, assuming historical paid-arm variance. Prefer two arms for smaller effects. Hold coverage fixed and monitor conversion, late delivery and cancellations. Follow everyone for four weeks back at Rs 25 to test persistence.

## Assumptions and downside risks

- Delivery distance is not in the data. Fewer stores may mean longer trips, higher rider cost and later deliveries.
- Rider cost per order is held at Rs 58. A busier store could need more riders.
- Users who had free delivery may react badly to a new fee, unlike the control group, who never had it free.
- The no-loyalty pattern comes from how orders were assigned to stores. Confirm with operations that any store can serve any customer in its city.
"""


def experiment_report(r, h) -> str:
    e, n, f = r["economics"], r["novelty"], r["primary"].set_index("metric")
    orders, last = f.loc["Night orders per user"], n["weeks_7_8"]
    rand = r["randomisation"].assign(p=lambda d: d["p"].map(p_text), p_holm=lambda d: d["p_holm"].map(p_text))
    effects = {name: r[name].assign(p=r[name]["p"].map(lambda p: p_text(float(p)))) for name in ("primary", "secondary")}
    buyers = r["night_buyers"].assign(p=r["night_buyers"]["p"].map(lambda p: p_text(float(p))))
    margin = r["weekly_margin"]
    returns = h["return_rates"].pivot(index="weeks_later", columns="group", values="return_rate").map("{:.1%}".format).reset_index()
    ctl = h["return_rates"].query("group == 'Control'")["return_rate"]
    early, ba = h["early_buyers"], h["before_after"]
    checks = r["robustness"].replace({"metric": {"night_orders": "Night orders per user", "night_margin": "Night margin per user (Rs)"}})
    effects["primary"]["p_holm"] = effects["primary"]["p_holm"].map(p_text)
    return f"""# Effect of waiving the overnight delivery fee

{HEADER}
**The waiver increased volume at a cost.** It raised night orders per assigned user by {orders.lift:.1%} ({orders.lift_lo:.1%} to {orders.lift_hi:.1%}), but lowered contribution before shared store costs by ₹{-e["net_per_user"]:.2f} per user. The final two weeks provide little evidence of a sustained lift.

All 42,000 assigned users are analysed in the group they were assigned to, including those who never ordered at night.

## Randomization and baseline balance

{table(rand, {"check": "Check", "free": "Free", "control": "Control", "p": "p", "p_holm": "p, corrected"})}

Account age differs by about 3 days and stays just significant after correction. Orders and GMV before launch match, and adjusting for account age does not change the result (see Robustness).

Free minus control in pooled standard deviations, including city indicators. Small differences can be statistically visible in a large sample.

{table(r["balance"], {"feature":"Baseline variable","smd":"Standardized difference"})}

## Main effects

Free minus control. We compare user means with unequal variances and use the user-level delta method for ratios of totals such as AOV. Intervals are pointwise 95% normal intervals, with log ratios for lifts. Two-sided p-values use Holm correction separately for the four primary outcomes and five balance checks. Other tests are exploratory. The Rs 2,060,800 opening cost is shared. Allocating it equally per assigned user subtracts Rs 49.07 from both arms and leaves the difference unchanged.

{table(effects["primary"], EFFECT | {"p_holm": "p, corrected"})}

The offer did not significantly change how many users order at night. Those who did order at night ordered more often. AOV compares orders placed after assignment, so read it as descriptive.

## Frequency among people who order at night

{table(buyers, EFFECT)}

This compares only users who ordered at night. The offer could affect who they are, so treat it as descriptive.

## Fee revenue forgone and incremental contribution

| Per assigned user, 8 weeks | INR |
|---|---|
| Fee given up on orders that would have come anyway | {e["fee_given_up_per_user"]:.2f} |
| Margin from extra orders | {e["margin_from_extra_orders_per_user"]:+.2f} |
| Mix | {e["mix_per_user"]:+.2f} |
| **Net** | **{e["net_per_user"]:.2f}** |

To pay back, the offer needs a {e["lift_needed_to_pay_back"]:.0%} lift. Its best week reached {r["weekly"]["lift"].max():.0%}. Over 8 weeks it cost about {e["cost_over_8_weeks"]:,.0f}.

## Side effects

{table(effects["secondary"], EFFECT | {"p_holm":"Holm across seven"})}

## Weekly treatment effects

{table(r["weekly"], {"week": "Week", "treatment": "Free", "control": "Control", "diff": "Difference", "lo": "95% low", "hi": "95% high", "lift": "Lift", "lift_lo": "Lift low", "lift_hi": "Lift high"})}

- The gap shrank by {-n["slope_difference"]["diff"]:.4f} orders per user each week (p {p_text(n["slope_difference"]["p"])}).
- The control trend is statistically inconclusive (p = {n["own_trend"]["control"]["p"]:.2f}).
- Weeks 7 and 8 together: {last["lift"]:.1%} lift ({last["lift_lo"]:.1%} to {last["lift_hi"]:.1%}). The upper bound falls well below the estimated break-even lift.

### Weekly margin effect

{table(margin, {"week": "Week", "treatment": "Free", "control": "Control", "diff": "Margin difference per user", "lo": "95% low", "hi": "95% high"})}

The offer lost money in every week. The loss per user grew from {-margin["diff"].iloc[0]:.2f} in week 1 to {-margin["diff"].iloc[-1]:.2f} in week 8, because the extra orders faded and the fee was still being given up.

## Repeat purchase and persistence

**No clear increase in sustained use.** Among all assigned users, {n["both_late"]["treatment"]:.2%} of free and {n["both_late"]["control"]:.2%} of control ordered at night in both weeks 7 and 8. Difference {100*n["both_late"]["diff"]:+.3f} percentage points (95% CI {100*n["both_late"]["lo"]:.3f} to {100*n["both_late"]["hi"]:.3f}, p = {n["both_late"]["p"]:.3f}). This exploratory test retains nonbuyers. Both groups had night access and the offer was still running. Neither the launch effect nor persistence after withdrawal is identified.

{table(returns, {"weeks_later": "Weeks later", "Control": "Control: ordered again", "Free": "Free: ordered again"})}

- Across lags, {ctl.min():.0%} to {ctl.max():.0%} of eligible active control user-weeks had another order at that exact lag. Users can enter repeatedly and fewer cohorts qualify at longer lags.
- Users who started in weeks 1 or 2 placed {early["treatment"]:.2f} orders each in weeks 7 and 8 with free delivery and {early["control"]:.2f} without (difference {early["diff"]:+.3f}, {early["lo"]:.3f} to {early["hi"]:.3f}). This compares users who chose to order, so it supports the weekly result above but does not prove it alone.
- Night orders look like extra business. Day orders ran at {ba["day_orders_per_week_before"]:,.0f} a week before launch and {ba["day_orders_per_week_after"]:,.0f} after, with {ba["night_orders_per_week"]:,.0f} night orders on top. This is before against after with no comparison group, so it is not proof.

## By city

{table(r["by_city"], {"city": "City", "treatment": "Free", "control": "Control", "diff": "Difference", "lo": "95% low", "hi": "95% high", "lift": "Lift"})}

The cities do not differ significantly from each other (p = {r["city_heterogeneity_p"]:.2f}), so do not read the ranking as real.

## Robustness

{table(checks, {"metric": "Metric", "method": "Method", "diff": "Difference", "lo": "95% low", "hi": "95% high"})}

The smallest lift this test could reliably detect (80% power) is {r["minimum_detectable_lift"]:.1%} over the 8 weeks.

### Assignment and congestion checks

Shuffle the assignment labels of all users 4,999 times, preserving arm sizes. These two-sided Monte Carlo p-values include the observed assignment. The sharp null assumes no assignment changes any outcome. This sensitivity check complements the primary Holm tests.

{table(r["randomization_check"], {"outcome":"Night outcome","effect":"Free minus control","shuffles":"Permutations","p_random":"Randomization p"})}

Classify each delivery by its store’s order-weighted median nightly volume. These order-level comparisons condition on demand and purchase after assignment. Common delays could affect both arms equally. A city-night randomized saturation test would be needed to isolate interference.

{table(r["congestion"], {"congestion":"Store load","experiment_group":"Arm","orders":"Orders","on_time":"On time %","minutes":"Mean minutes","margin":"Before fixed cost Rs/order"})}

## Limits on causal interpretation

- **Spillover.** Both groups share stores and riders. On-time rates match, which is reassuring but not proof.
- **Fee level.** The test compares Rs 0 with Rs 25. It says nothing about Rs 10 or a minimum basket.
- **Time.** Eight weeks cannot show seasonal effects or slow habit building.
- **Day orders.** The effect is uncertain. The combined estimate is Rs {r["secondary"]["diff"].iloc[-1]:+.2f} per user. Its raw p-value is {r["secondary"].p.iloc[-1]:.3f}, rising to {r["secondary"].p_holm.iloc[-1]:.3f} across seven exploratory outcomes. Treat this as inconclusive.
"""


def bonus_report(day, fc) -> str:
    any_night, iv = day["groups"].iloc[0], day["day_orders_per_extra_night_order"]
    base, offer, d = day["never_night_users"], day["offer_effect_on_day_orders"], fc["decay"]
    future = day["forward"]
    return f"""# Daytime demand and overnight staffing

{HEADER}
## Do night buyers increase their daytime orders?

**The analysis finds no clear increase in daytime orders.** After launch, night buyers placed {any_night.day_orders_after:.3f} day orders each, against {base["after"]:.3f} for users who never ordered at night.

{table(day["groups"], {"group": "Group", "users": "Users", "day_orders_before": "Day orders before", "day_orders_after": "Day orders after", "did_vs_never": "Change vs never-night users", "lo": "95% low", "hi": "95% high", "p": "p"})}

- Freeze membership after four launch weeks. For {future["early_buyers"]:,} early night buyers versus {future["others"]:,} others, compare daytime demand in weeks 13–16 against weeks 5–8. The difference in changes is {future["diff"]:+.3f} orders per user (95% CI {future["lo"]:.3f} to {future["hi"]:.3f}, p = {future["p"]:.2f}). This avoids defining buyers with future orders.
- The pre-launch placebo finds no differential change (p = {day["placebo_before_launch"]["p"]:.2f}). Night users chose themselves, so it is still not proof of cause.
- The random offer gives a causal test. It changed day orders by {offer["diff"]:+.3f} per user ({offer["lo"]:.3f} to {offer["hi"]:.3f}), which is not significant.
- That works out to {iv["estimate"]:.2f} day orders per extra night order ({iv["lo"]:.2f} to {iv["hi"]:.2f}). This ratio of offer effects is descriptive. Causal interpretation would require the offer to affect daytime demand only through extra night orders, which is unverified.

### Day orders around the first night purchase

Week zero marks adoption. Use the same buyers throughout, limited to first purchases in weeks 9–13 so all have three weeks of follow-up. Weight never-buyers by the same calendar-week mix. This descriptive comparison cannot remove self-selection.

{table(day["event"], {"relative_week":"Relative week","users":"Adopters","adopters":"Day orders per adopter","never":"Per never-buyer","gap":"Gap"})}

## 4-week demand forecast, 23 November to 20 December 2026

All four cities combined. Each range uses the 10th and 90th percentiles of summed orders within 2,000 simulated paths, with 200 refits of the Poisson demand model. Weeks start Monday.

{table(fc["network"], {"scenario":"Scenario", "period":"Week starting", "orders":"Orders", "lo80":"80% low", "hi80":"80% high"})}

### By city

{table(fc["forecast"], {"scenario": "Scenario", "city": "City", "orders": "Orders", "lo80": "80% low", "hi80": "80% high", "orders_per_store_night": "Orders per store-night", "margin": "Margin", "margin_lo80": "Margin 80% low", "margin_hi80": "Margin 80% high"})}

Margin is after store cost and before refunds, with all 16 night stores open.

### With the recommended store plan

{table(fc["plan"], {"city": "City", "night_stores": "Night stores", "orders": "Orders", "lo80": "80% low", "hi80": "80% high", "orders_per_store_night": "Orders per store-night", "margin": "Margin", "margin_lo80": "Margin 80% low", "margin_hi80": "Margin 80% high"})}

The table assumes everyone pays Rs 25 and all displaced orders transfer. The next table varies only that transfer rate. Each city starts with four equal-volume stores. Demand at retained stores stays fixed. Lost orders remove their variable margin. The ten retained stores still cost Rs 2,300 each per night. Margins exclude refunds and additional rider costs. These scenarios describe 28 nights of reduced coverage, separate from the alternating pilot.

{table(fc["transfer"].groupby("transfer_pct",as_index=False)[["orders","lost","margin"]].sum(), {"transfer_pct":"Displaced orders retained (%)","orders":"Orders served","lost":"Lost orders","margin":"Network margin (Rs)"})}

### Weekly staffing at the current fee mix

Use the fixed 50:50 blend of seasonal repeat and fitted fee decay for unchanged operations. The blend had lower absolute error than weekly model selection at all four tested horizons. This retrospective comparison uses overlapping windows. Keep the rule fixed for the next 28 nights, then compare against actuals. The fee model remains the basis for changes in pricing.

{table(fc["staffing"], {k:k for k in fc["staffing"].columns})}

Monday dates mark week starts. Largest-remainder rounding preserves the network total of {fc["check"]["ensemble"]:,.0f} orders. Use the stress range below to plan spare capacity.

### Uncertainty for the staffing blend

At unchanged fees the network P10–P90 scenario range is **{fc["check"]["staff_low"]:,.0f}–{fc["check"]["staff_high"]:,.0f} orders**. Start from the unrounded blend and add four weekly errors (actual minus predicted). Enumerate the {fc["check"]["staff_paths"]:,} equally weighted sequences from six disjoint weekly targets, with replacement. Drawing network errors preserves same-week co-movement across cities. Errors may persist across weeks, and one-week errors may understate errors at longer horizons.

The largest absolute blend miss across three overlapping 28-day targets was {fc["check"]["staff_max_miss"]:,.0f} orders. Use the wider stress range below when capacity is hard to change. Neither range has verified future coverage. The simulated fee-model interval answers a separate policy question.

### Forecast accuracy by planning horizon

At each weekly cutoff, select the model with the smallest mean absolute error on completed seven-night targets inside the training period. With fewer than two targets, repeat the last week. Freeze that choice and forecast each available horizon. Compare against an unchanged equal blend. No future target is used to choose its own model. This tests a weekly selection rule at longer horizons. The dataset is too short to tune on separate four-week windows.

{table(fc["horizons"], {"horizon":"Nights ahead","windows":"Windows","covered":"Inside 80% range","interval_score":"Interval score","selected_mae":"Selected MAE","blend_mae":"Fixed blend MAE"})}

MAE is in network orders per window. The 80% ranges come from 2,000 new simulated fee-model paths per cutoff, summed along each path before taking quantiles. Lower interval scores reward narrow ranges and penalize missed targets. Simulations use a separate seed from the primary holdout. Windows longer than a week overlap. Neither these few windows nor the historical choice of model family supports a calibration guarantee. [Inspect all outer forecasts](tables/forecast_nested.csv).

### Backtest

A separate benchmark fits seven weekday levels and one linear time slope per city using only earlier nights. Negative counts are clipped to zero. Its unchanged-policy projection is **{fc["check"]["trend_orders"]:,} orders**. Extrapolation can amplify a short-lived launch trend. Keep this as a sensitivity check and compare the models on fresh, disjoint targets before switching.

**Planning check.** Repeating the latest week gives {fc["check"]["seasonal"]:,} orders over four weeks at unchanged terms. Use it as a staffing benchmark. Use the decay model for fee scenarios. The primary 28-night holdout had {fc["check"]["actual"]:,} orders, outside the model’s simulated 80% range of {fc["check"]["low"]:,.0f}–{fc["check"]["high"]:,.0f}. Allow spare capacity. Neither method has enough independent validation to establish a winner.

{table(fc["validation"].query("city == 'Network' and horizon == 28"), {"model":"Full holdout","actual":"Actual","predicted":"Projected","bias":"Forecast minus actual","mae":"Nightly MAE","wape":"Nightly WAPE %","total_error_pct":"Total error %"})}

[City and horizon diagnostics](tables/forecast_validation.csv) include signed total bias, nightly mean absolute error and weighted absolute percentage error.

The equal-weight seasonal and decay benchmark projects {fc["check"]["ensemble"]:,.0f} orders at unchanged fees. It averages the direct fitted decay prediction ({fc["check"]["decay_point"]:,.2f}) and the seasonal repeat ({fc["check"]["seasonal"]:,}). The separate policy forecast ({fc["network"].orders.iloc[0]:,.2f}) averages simulated paths with refitting and demand noise. Its interval applies only to that policy model. All model comparisons are retrospective. Use the blend as a working volume estimate under unchanged fees and retain headroom for higher demand.

### Next independent four-week check

The file ends on 22 November. At the original assignment and four open night stores per city, freeze the current forecasts for 23 November through 20 December 2026. Score these 28 nights once, before any refit. The prospective check requires all 112 city-nights including zeros. It reports signed and absolute errors for the staffing blend, seasonal baseline and fee model, plus the inside indicator and interval score for each of the fee and staffing ranges. A changed policy or footprint requires a different forecast. No actuals for this target are available.

### Four-week sensitivity to the training cutoff

Each row predicts the next 28 nights using only prior orders. The last row is the primary holdout. The earlier windows overlap it and each other. The simulated 80% policy range covered {fc["check"]["covered"]} of {fc["check"]["origins"]} windows. This cannot establish calibration. Miss counts orders beyond the nearer interval endpoint, with zero inside. The mean 80% interval score was **{fc["check"]["score80"]:.1f} orders**. Each score adds the interval width to ten times the miss. Lower is better, so widening an interval has a cost.

Log the forecast, fee mix and store footprint before each weekly refit. After 28 nights compare signed error, absolute error and interval score against the archived predictions. Review disjoint windows separately and flag policy changes before updating staffing assumptions.

{table(fc["rolling"], {"training":"Training nights", "actual":"Actual", "seasonal":"Seasonal", "policy":"Policy", "blend":"Blend", "blend_error":"Blend minus actual", "low":"Policy low","high":"Policy high","miss":"Miss","score80":"Score"})}

### Weekly capacity check

Refitting through each cutoff from 14 to 49 nights gives {fc["check"]["weeks_tested"]} non-overlapping target weeks. The blend missed by {fc["check"]["weekly_mae"]:.0f} orders per week on average in absolute terms. If its largest absolute weekly miss repeated in the same direction for four weeks, demand would span **{fc["check"]["stress_low"]:,.0f}–{fc["check"]["stress_high"]:,.0f} orders**. This is a staffing stress test. The endpoints carry no probability guarantee. These weeks reuse observations from the longer backtest.

{table(fc["weekly"].groupby("model", as_index=False)[["error","absolute_error"]].mean(), {"model":"Model","error":"Mean signed weekly error","absolute_error":"Weekly MAE"})}

### Weekly model selection using prior observations

Repeat the last week for the first two forecasts. After that, choose the lowest mean absolute error on completed weeks only, breaking ties alphabetically. The replay missed by **{fc["check"]["selection_mae"]:.1f} orders per week** versus **{fc["check"]["weekly_mae"]:.1f}** for the fixed blend. This is retrospective. Model design used the eight weeks and only six weekly targets are available.

{table(fc["selection"], {"week":"Week","training":"Prior nights","selected":"Chosen before target","forecast":"Prediction","actual":"Actual","absolute_error":"Absolute error"})}

For the next unchanged-fee cycle, freeze the equal blend for staffing and retain the decay model for fee scenarios. Log both alongside the seasonal baseline. Compare absolute errors on four new non-overlapping 28-night totals before switching the staffing rule. Report mean interval score and misses separately. A fee or footprint change starts a separate comparison. This future evaluation has no observed results yet.

### One-week interval check

Using only the nights available at each cutoff, the fee model covered **{fc["check"]["weekly_covered"]} of {fc["check"]["weeks_tested"]}** disjoint target weeks. The mean 80% interval score was {fc["check"]["weekly_score"]:.1f} orders. These checks concern the next seven nights. They cannot establish four-week coverage. The training periods overlap.

{table(fc["intervals"], {"week":"Week","actual":"Actual","low":"Low","high":"High","miss":"Miss","score80":"Score"})}

### Residual sensitivity

Pearson dispersion compares squared errors with Poisson variance across city, arm and night. Lag one measures consecutive network residual correlation. Resample 2,000 paths of centered seven-night residual blocks jointly for the network around the current-mix decay forecast. This preserves within-week dependence and common shocks. The conditional 10th–90th percentiles omit parameter uncertainty and have only four to eight historical blocks. A dash marks the future. Keep the parametric intervals for policy scenarios.

{table(fc["block"], {"training":"Training nights","horizon":"Horizon","dispersion":"Dispersion","lag1":"Lag one","low":"Block low","high":"Block high","actual":"Actual"})}

Train on 28, 35, 42 and 49 nights, then forecast the remaining 28, 21, 14 and 7 nights. Only the first split in this series tests the full horizon. Errors are sums of absolute errors divided by summed actual demand, at city-night and city-window level. Nightly coverage cannot validate the 28-night intervals.

{table(fc["backtest"], {"model": "Model", "nightly_error_pct": "Nightly error %", "city_total_error_pct": "City total error %"})}

- The seasonal baseline has the lowest city-level error. Only the decaying-lift model explicitly represents the diminishing effect of free delivery, so it supports the fee scenarios.
- Its 80% intervals contained {fc["coverage_of_80pct_interval"]:.0%} of nights in the backtest.
- The free-delivery lift is estimated to start at {d["starting_lift"]:.0%} and halve every {d["half_life_days"]:.0f} days.
- The eight observed weeks provide overlapping validation windows. Projections hold margin per order constant and exclude holiday and campaign effects. Choosing the model form after observing all eight weeks can make retrospective accuracy optimistic.
"""


def run_all(con) -> dict:
    users = user_table(con)
    return {"economics": economics.run(con, users), "experiment": experiment.run(con, users),
            "day_orders": day_orders.run(con, users), "forecast": forecast.run(con, users),
            "stores": stores.run(con, users), "habit": habit.run(con, users)}


def write(results) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    for old in TABLES.glob("*.csv"):  # generated files only, so a renamed table leaves nothing stale behind
        old.unlink()
    scalars = {}
    for section, parts in results.items():
        for name, value in parts.items():
            if isinstance(value, pd.DataFrame):
                value.to_csv(TABLES / f"{section}_{name}.csv", index=False, float_format="%.12g")
            else:
                scalars[f"{section}_{name}"] = value
    text = json.dumps(scalars, indent=1)
    rounded = json.loads(text, parse_float=lambda x: float(f"{float(x):.9g}"))
    (TABLES / "scalars.json").write_text(json.dumps(rounded, indent=1) + "\n")
    (REPORT / "unit_economics.md").write_text(economics_report(results["economics"], results["habit"]["promo"]))
    (REPORT / "decision.md").write_text(decision_report(results["stores"]))
    (REPORT / "experiment.md").write_text(experiment_report(results["experiment"], results["habit"]))
    (REPORT / "bonus.md").write_text(bonus_report(results["day_orders"], results["forecast"]))


def main() -> None:
    with duckdb.connect() as con:
        build(con)
        write(run_all(con))
    print(f"Wrote reports to {REPORT}")


if __name__ == "__main__":
    main()
