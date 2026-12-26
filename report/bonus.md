# Daytime demand and overnight staffing

[Operating review](https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf) · [CFO memo](https://simply-mihir.github.io/zippto-night-owl/report/cfo_memo.pdf) · [Results and SQL](https://github.com/simply-mihir/zippto-night-owl/blob/main/report/answer_table.md) · [Source tables](https://github.com/simply-mihir/zippto-night-owl/tree/main/report/tables/)

**Scope**  28 September–22 November 2026 · Four cities · IST · INR unless indicated.

## Do night buyers increase their daytime orders?

**The analysis finds no clear increase in daytime orders.** After launch, night buyers placed 3.439 day orders each, against 3.437 for users who never ordered at night.

| Group | Users | Day orders before | Day orders after | Change vs never-night users | 95% low | 95% high | p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Any night order | 8,968 | 3.45 | 3.44 | -0.0530 | -0.1141 | 0.0081 | 0.0889 |
| 1 to 3 night orders | 5,397 | 3.45 | 3.44 | -0.0417 | -0.1168 | 0.0334 | 0.2766 |
| 4 or more night orders | 3,571 | 3.47 | 3.43 | -0.0701 | -0.1608 | 0.0206 | 0.1297 |

- Freeze membership after four launch weeks. For 7,496 early night buyers versus 34,504 others, compare daytime demand in weeks 13–16 against weeks 5–8. The difference in changes is -0.005 orders per user (95% CI -0.051 to 0.042, p = 0.84). This avoids defining buyers with future orders.
- The pre-launch placebo finds no differential change (p = 0.79). Night users chose themselves, so it is still not proof of cause.
- The random offer gives a causal test. It changed day orders by +0.033 per user (-0.026 to 0.091), which is not significant.
- That works out to 0.34 day orders per extra night order (-0.26 to 1.03). This ratio of offer effects is descriptive. Causal interpretation would require the offer to affect daytime demand only through extra night orders, which is unverified.

### Day orders around the first night purchase

Week zero marks adoption. Use the same buyers throughout, limited to first purchases in weeks 9–13 so all have three weeks of follow-up. Weight never-buyers by the same calendar-week mix. This descriptive comparison cannot remove self-selection.

| Relative week | Adopters | Day orders per adopter | Per never-buyer | Gap |
| --- | --- | --- | --- | --- |
| -3 | 7,138 | 0.4267 | 0.4251 | 0.0016 |
| -2 | 7,138 | 0.4245 | 0.4270 | -0.0025 |
| -1 | 7,138 | 0.4293 | 0.4307 | -0.0014 |
| 0 | 7,138 | 0.4346 | 0.4308 | 0.0038 |
| 1 | 7,138 | 0.4325 | 0.4315 | 0.0010 |
| 2 | 7,138 | 0.4207 | 0.4304 | -0.0097 |
| 3 | 7,138 | 0.4287 | 0.4288 | -0.0001 |

## 4-week demand forecast, 23 November to 20 December 2026

All four cities combined. Each range uses the 10th and 90th percentiles of summed orders within 2,000 simulated paths, with 200 refits of the Poisson demand model. Weeks start Monday.

| Scenario | Week starting | Orders | 80% low | 80% high |
| --- | --- | --- | --- | --- |
| Offer stays as is (half free) | All 28 nights | 13,847 | 13,650 | 14,046 |
| Offer stays as is (half free) | 2026-11-23 | 3,481 | 3,397 | 3,565 |
| Offer stays as is (half free) | 2026-11-30 | 3,466 | 3,385 | 3,547 |
| Offer stays as is (half free) | 2026-12-07 | 3,455 | 3,372 | 3,539 |
| Offer stays as is (half free) | 2026-12-14 | 3,446 | 3,362 | 3,527 |
| Everyone pays Rs 25 | All 28 nights | 13,684 | 13,477 | 13,896 |
| Everyone pays Rs 25 | 2026-11-23 | 3,420 | 3,341 | 3,503 |
| Everyone pays Rs 25 | 2026-11-30 | 3,421 | 3,335 | 3,506 |
| Everyone pays Rs 25 | 2026-12-07 | 3,422 | 3,340 | 3,504 |
| Everyone pays Rs 25 | 2026-12-14 | 3,420 | 3,337 | 3,506 |
| Everyone gets free delivery | All 28 nights | 14,017 | 13,815 | 14,225 |
| Everyone gets free delivery | 2026-11-23 | 3,539 | 3,458 | 3,625 |
| Everyone gets free delivery | 2026-11-30 | 3,512 | 3,430 | 3,594 |
| Everyone gets free delivery | 2026-12-07 | 3,491 | 3,412 | 3,572 |
| Everyone gets free delivery | 2026-12-14 | 3,475 | 3,391 | 3,559 |

### By city

| Scenario | City | Orders | 80% low | 80% high | Orders per store-night | Margin | Margin 80% low | Margin 80% high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Offer stays as is (half free) | Bengaluru | 4,756 | 4,652 | 4,861 | 42.46 | -20,567 | -25,915 | -15,282 |
| Offer stays as is (half free) | Gurugram | 2,474 | 2,396 | 2,551 | 22.09 | -136,974 | -140,901 | -133,087 |
| Offer stays as is (half free) | Hyderabad | 2,388 | 2,314 | 2,462 | 21.32 | -137,906 | -141,789 | -134,149 |
| Offer stays as is (half free) | Mumbai | 4,230 | 4,129 | 4,330 | 37.77 | -50,704 | -55,879 | -45,625 |
| Everyone pays Rs 25 | Bengaluru | 4,698 | 4,591 | 4,812 | 41.95 | 32,895 | 26,265 | 39,929 |
| Everyone pays Rs 25 | Gurugram | 2,445 | 2,364 | 2,523 | 21.83 | -108,264 | -113,211 | -103,493 |
| Everyone pays Rs 25 | Hyderabad | 2,359 | 2,280 | 2,436 | 21.06 | -108,316 | -113,327 | -103,456 |
| Everyone pays Rs 25 | Mumbai | 4,182 | 4,079 | 4,286 | 37.34 | 1,397 | -4,978 | 7,842 |
| Everyone gets free delivery | Bengaluru | 4,814 | 4,707 | 4,923 | 42.98 | -72,888 | -76,991 | -68,695 |
| Everyone gets free delivery | Gurugram | 2,504 | 2,426 | 2,584 | 22.36 | -166,221 | -169,071 | -163,301 |
| Everyone gets free delivery | Hyderabad | 2,418 | 2,341 | 2,496 | 21.59 | -167,382 | -170,261 | -164,475 |
| Everyone gets free delivery | Mumbai | 4,281 | 4,176 | 4,384 | 38.22 | -101,486 | -105,324 | -97,735 |

Margin is after store cost and before refunds, with all 16 night stores open.

### With the recommended store plan

| City | Night stores | Orders | 80% low | 80% high | Orders per store-night | Margin | Margin 80% low | Margin 80% high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | 3 | 4,698 | 4,591 | 4,812 | 55.93 | 97,295 | 90,665 | 104,329 |
| Gurugram | 2 | 2,445 | 2,364 | 2,523 | 43.66 | 20,536 | 15,589 | 25,307 |
| Hyderabad | 2 | 2,359 | 2,280 | 2,436 | 42.13 | 20,484 | 15,473 | 25,344 |
| Mumbai | 3 | 4,182 | 4,079 | 4,286 | 49.78 | 65,797 | 59,422 | 72,242 |

The table assumes everyone pays Rs 25 and all displaced orders transfer. The next table varies only that transfer rate. Each city starts with four equal-volume stores. Demand at retained stores stays fixed. Lost orders remove their variable margin. The ten retained stores still cost Rs 2,300 each per night. Margins exclude refunds and additional rider costs. These scenarios describe 28 nights of reduced coverage, separate from the alternating pilot.

| Displaced orders retained (%) | Orders served | Lost orders | Network margin (Rs) |
| --- | --- | --- | --- |
| 0 | 9,062 | 4,622 | -82,571 |
| 25 | 10,218 | 3,467 | -10,901 |
| 50 | 11,373 | 2,311 | 60,770 |
| 75 | 12,529 | 1,156 | 132,441 |
| 100 | 13,684 | 0.00 | 204,111 |

### Weekly staffing at the current fee mix

Use the fixed 50:50 blend of seasonal repeat and fitted fee decay for unchanged operations. The blend had lower absolute error than weekly model selection at all four tested horizons. This retrospective comparison uses overlapping windows. Keep the rule fixed for the next 28 nights, then compare against actuals. The fee model remains the basis for changes in pricing.

| city | 2026-11-23 | 2026-11-30 | 2026-12-07 | 2026-12-14 | total |
| --- | --- | --- | --- | --- | --- |
| Bengaluru | 1,208 | 1,206 | 1,204 | 1,202 | 4,820 |
| Gurugram | 620 | 619 | 618 | 617 | 2,474 |
| Hyderabad | 593 | 591 | 590 | 590 | 2,364 |
| Mumbai | 1,087 | 1,085 | 1,083 | 1,082 | 4,337 |

Monday dates mark week starts. Largest-remainder rounding preserves the network total of 13,995 orders. Use the stress range below to plan spare capacity.

### Uncertainty for the staffing blend

At unchanged fees the network P10–P90 scenario range is **13,809–14,227 orders**. Start from the unrounded blend and add four weekly errors (actual minus predicted). Enumerate the 1,296 equally weighted sequences from six disjoint weekly targets, with replacement. Drawing network errors preserves same-week co-movement across cities. Errors may persist across weeks, and one-week errors may understate errors at longer horizons.

The largest absolute blend miss across three overlapping 28-day targets was 393 orders. Use the wider stress range below when capacity is hard to change. Neither range has verified future coverage. The simulated fee-model interval answers a separate policy question.

### Forecast accuracy by planning horizon

At each weekly cutoff, select the model with the smallest mean absolute error on completed seven-night targets inside the training period. With fewer than two targets, repeat the last week. Freeze that choice and forecast each available horizon. Compare against an unchanged equal blend. No future target is used to choose its own model. This tests a weekly selection rule at longer horizons. The dataset is too short to tune on separate four-week windows.

| Nights ahead | Windows | Inside 80% range | Interval score | Selected MAE | Fixed blend MAE |
| --- | --- | --- | --- | --- | --- |
| 7 | 6 | 5 | 274.05 | 78.96 | 61.46 |
| 14 | 5 | 4 | 525.86 | 231.71 | 126.66 |
| 21 | 4 | 2 | 883.57 | 402.04 | 209.82 |
| 28 | 3 | 2 | 844.73 | 573.85 | 234.37 |

MAE is in network orders per window. The 80% ranges come from 2,000 new simulated fee-model paths per cutoff, summed along each path before taking quantiles. Lower interval scores reward narrow ranges and penalize missed targets. Simulations use a separate seed from the primary holdout. Windows longer than a week overlap. Neither these few windows nor the historical choice of model family supports a calibration guarantee. [Inspect all outer forecasts](tables/forecast_nested.csv).

### Backtest

A separate benchmark fits seven weekday levels and one linear time slope per city using only earlier nights. Negative counts are clipped to zero. Its unchanged-policy projection is **13,433 orders**. Extrapolation can amplify a short-lived launch trend. Keep this as a sensitivity check and compare the models on fresh, disjoint targets before switching.

**Planning check.** Repeating the latest week gives 14,152 orders over four weeks at unchanged terms. Use it as a staffing benchmark. Use the decay model for fee scenarios. The primary 28-night holdout had 14,280 orders, outside the model’s simulated 80% range of 13,688–14,208. Allow spare capacity. Neither method has enough independent validation to establish a winner.

| Full holdout | Actual | Projected | Forecast minus actual | Nightly MAE | Nightly WAPE % | Total error % |
| --- | --- | --- | --- | --- | --- | --- |
| Same night last week | 14,280 | 14,240 | -40.00 | 20.86 | 4.09 | 0.2801 |
| Average of last 14 nights | 14,280 | 14,702 | 422.00 | 18.48 | 3.62 | 2.96 |
| Average of all nights | 14,280 | 15,063 | 783.00 | 29.26 | 5.74 | 5.48 |
| Control rate + decaying lift | 14,280 | 13,958 | -321.54 | 20.14 | 3.95 | 2.25 |
| Equal seasonal and decay | 14,280 | 14,099 | -180.77 | 17.91 | 3.51 | 1.27 |
| Weekday plus linear trend | 14,280 | 13,250 | -1,030 | 39.00 | 7.65 | 7.21 |

[City and horizon diagnostics](tables/forecast_validation.csv) include signed total bias, nightly mean absolute error and weighted absolute percentage error.

The equal-weight seasonal and decay benchmark projects 13,995 orders at unchanged fees. It averages the direct fitted decay prediction (13,838.51) and the seasonal repeat (14,152). The separate policy forecast (13,847.47) averages simulated paths with refitting and demand noise. Its interval applies only to that policy model. All model comparisons are retrospective. Use the blend as a working volume estimate under unchanged fees and retain headroom for higher demand.

### Next independent four-week check

The file ends on 22 November. At the original assignment and four open night stores per city, freeze the current forecasts for 23 November through 20 December 2026. Score these 28 nights once, before any refit. The prospective check requires all 112 city-nights including zeros. It reports signed and absolute errors for the staffing blend, seasonal baseline and fee model, plus the inside indicator and interval score for each of the fee and staffing ranges. A changed policy or footprint requires a different forecast. No actuals for this target are available.

### Four-week sensitivity to the training cutoff

Each row predicts the next 28 nights using only prior orders. The last row is the primary holdout. The earlier windows overlap it and each other. The simulated 80% policy range covered 2 of 3 windows. This cannot establish calibration. Miss counts orders beyond the nearer interval endpoint, with zero inside. The mean 80% interval score was **908.5 orders**. Each score adds the interval width to ten times the miss. Lower is better, so widening an interval has a cost.

Log the forecast, fee mix and store footprint before each weekly refit. After 28 nights compare signed error, absolute error and interval score against the archived predictions. Review disjoint windows separately and flag policy changes before updating staffing assumptions.

| Training nights | Actual | Seasonal | Policy | Blend | Blend minus actual | Policy low | Policy high | Miss | Score |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 14 | 14,526 | 15,064 | 14,248 | 14,656 | 129.84 | 13,825 | 14,720 | 0.00 | 895.30 |
| 21 | 14,302 | 15,164 | 14,225 | 14,695 | 392.51 | 13,951 | 14,542 | 0.00 | 591.10 |
| 28 | 14,280 | 14,240 | 13,958 | 14,099 | -180.77 | 13,688 | 14,208 | 71.90 | 1,239 |

### Weekly capacity check

Refitting through each cutoff from 14 to 49 nights gives 6 non-overlapping target weeks. The blend missed by 61 orders per week on average in absolute terms. If its largest absolute weekly miss repeated in the same direction for four weeks, demand would span **13,392–14,598 orders**. This is a staffing stress test. The endpoints carry no probability guarantee. These weeks reuse observations from the longer backtest.

| Model | Mean signed weekly error | Weekly MAE |
| --- | --- | --- |
| Average of all nights | 156.34 | 156.34 |
| Average of last 14 nights | 69.58 | 98.92 |
| Control rate + decaying lift | -49.06 | 74.67 |
| Equal seasonal and decay | -5.53 | 61.46 |
| Same night last week | 38.00 | 79.33 |
| Weekday plus linear trend | -93.04 | 132.82 |

### Weekly model selection using prior observations

Repeat the last week for the first two forecasts. After that, choose the lowest mean absolute error on completed weeks only, breaking ties alphabetically. The replay missed by **79.0 orders per week** versus **61.5** for the fixed blend. This is retrospective. Model design used the eight weeks and only six weekly targets are available.

| Week | Prior nights | Chosen before target | Prediction | Actual | Absolute error |
| --- | --- | --- | --- | --- | --- |
| 11 | 14 | Same night last week | 3,766 | 3,791 | 25.00 |
| 12 | 21 | Same night last week | 3,791 | 3,560 | 231.00 |
| 13 | 28 | Control rate + decaying lift | 3,544 | 3,538 | 6.39 |
| 14 | 35 | Control rate + decaying lift | 3,499 | 3,637 | 137.82 |
| 15 | 42 | Control rate + decaying lift | 3,503 | 3,567 | 64.25 |
| 16 | 49 | Equal seasonal and decay | 3,529 | 3,538 | 9.29 |

For the next unchanged-fee cycle, freeze the equal blend for staffing and retain the decay model for fee scenarios. Log both alongside the seasonal baseline. Compare absolute errors on four new non-overlapping 28-night totals before switching the staffing rule. Report mean interval score and misses separately. A fee or footprint change starts a separate comparison. This future evaluation has no observed results yet.

### One-week interval check

Using only the nights available at each cutoff, the fee model covered **5 of 6** disjoint target weeks. The mean 80% interval score was 268.8 orders. These checks concern the next seven nights. They cannot establish four-week coverage. The training periods overlap.

| Week | Actual | Low | High | Miss | Score |
| --- | --- | --- | --- | --- | --- |
| 11 | 3,791 | 3,560 | 3,800 | 0.00 | 240.20 |
| 12 | 3,560 | 3,540 | 3,738 | 0.00 | 198.00 |
| 13 | 3,538 | 3,462 | 3,645 | 0.00 | 183.10 |
| 14 | 3,637 | 3,414 | 3,590 | 47.00 | 646.00 |
| 15 | 3,567 | 3,418 | 3,588 | 0.00 | 170.10 |
| 16 | 3,538 | 3,407 | 3,582 | 0.00 | 175.10 |

### Residual sensitivity

Pearson dispersion compares squared errors with Poisson variance across city, arm and night. Lag one measures consecutive network residual correlation. Resample 2,000 paths of centered seven-night residual blocks jointly for the network around the current-mix decay forecast. This preserves within-week dependence and common shocks. The conditional 10th–90th percentiles omit parameter uncertainty and have only four to eight historical blocks. A dash marks the future. Keep the parametric intervals for policy scenarios.

| Training nights | Horizon | Dispersion | Lag one | Block low | Block high | Actual |
| --- | --- | --- | --- | --- | --- | --- |
| 28 | 28 | 1.12 | -0.1713 | 13,811 | 14,106 | 14,280 |
| 35 | 21 | 1.07 | -0.2483 | 10,312 | 10,502 | 10,742 |
| 42 | 14 | 1.01 | -0.1802 | 6,857 | 7,129 | 7,105 |
| 49 | 7 | 1.02 | -0.1720 | 3,399 | 3,577 | 3,538 |
| 56 | 28 | 1.03 | -0.2175 | 13,669 | 13,994 | - |

Train on 28, 35, 42 and 49 nights, then forecast the remaining 28, 21, 14 and 7 nights. Only the first split in this series tests the full horizon. Errors are sums of absolute errors divided by summed actual demand, at city-night and city-window level. Nightly coverage cannot validate the 28-night intervals.

| Model | Nightly error % | City total error % |
| --- | --- | --- |
| Same night last week | 9.36 | 2.34 |
| Average of last 14 nights | 7.43 | 2.46 |
| Control rate + decaying lift | 7.64 | 2.54 |
| Average of all nights | 8.04 | 4.65 |

- The seasonal baseline has the lowest city-level error. Only the decaying-lift model explicitly represents the diminishing effect of free delivery, so it supports the fee scenarios.
- Its 80% intervals contained 81% of nights in the backtest.
- The free-delivery lift is estimated to start at 35% and halve every 18 days.
- The eight observed weeks provide overlapping validation windows. Projections hold margin per order constant and exclude holiday and campaign effects. Choosing the model form after observing all eight weeks can make retrospective accuracy optimistic.
