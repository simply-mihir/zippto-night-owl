# Effect of waiving the overnight delivery fee

[Operating review](https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf) · [CFO memo](https://simply-mihir.github.io/zippto-night-owl/report/cfo_memo.pdf) · [Results and SQL](https://github.com/simply-mihir/zippto-night-owl/blob/main/report/answer_table.md) · [Source tables](https://github.com/simply-mihir/zippto-night-owl/tree/main/report/tables/)

**Scope**  28 September–22 November 2026 · Four cities · IST · INR unless indicated.

**The waiver increased volume at a cost.** It raised night orders per assigned user by 14.9% (10.1% to 19.8%), but lowered contribution before shared store costs by ₹12.48 per user. The final two weeks provide little evidence of a sustained lift.

All 42,000 assigned users are analysed in the group they were assigned to, including those who never ordered at night.

## Randomization and baseline balance

| Check | Free | Control | p | p, corrected |
| --- | --- | --- | --- | --- |
| Group sizes, 50/50 split | 21,098 | 20,902 | 0.34 | 1.00 |
| City mix | - | - | 0.49 | 1.00 |
| Orders before launch | 3.41 | 3.41 | 0.83 | 1.00 |
| GMV before launch | 1,962 | 1,973 | 0.53 | 1.00 |
| Account age, days | 253.62 | 256.57 | 0.01 | 0.04 |

Account age differs by about 3 days and stays just significant after correction. Orders and GMV before launch match, and adjusting for account age does not change the result (see Robustness).

Free minus control in pooled standard deviations, including city indicators. Small differences can be statistically visible in a large sample.

| Baseline variable | Standardized difference |
| --- | --- |
| pre_orders | -0.0021 |
| pre_gmv | -0.0061 |
| tenure_days | -0.0255 |
| Bengaluru | 0.0069 |
| Gurugram | -0.0129 |
| Hyderabad | -0.0048 |
| Mumbai | 0.0077 |

## Main effects

Free minus control. We compare user means with unequal variances and use the user-level delta method for ratios of totals such as AOV. Intervals are pointwise 95% normal intervals, with log ratios for lifts. Two-sided p-values use Holm correction separately for the four primary outcomes and five balance checks. Other tests are exploratory. The Rs 2,060,800 opening cost is shared. Allocating it equally per assigned user subtracts Rs 49.07 from both arms and leaves the difference unchanged.

| Metric | Free | Control | Difference | 95% low | 95% high | p | p, corrected |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Night conversion (share of users) | 0.2153 | 0.2118 | 0.0035 | -0.0043 | 0.0114 | 0.38 | 0.75 |
| Night orders per user | 0.7467 | 0.6501 | 0.0966 | 0.0670 | 0.1262 | <0.001 | <0.001 |
| Night AOV (Rs per order) | 475.54 | 474.54 | 0.9932 | -4.21 | 6.19 | 0.71 | 0.75 |
| Night margin per user, before store cost (Rs) | 27.82 | 40.30 | -12.48 | -14.16 | -10.80 | <0.001 | <0.001 |

The offer did not significantly change how many users order at night. Those who did order at night ordered more often. AOV compares orders placed after assignment, so read it as descriptive.

## Frequency among people who order at night

| Metric | Free | Control | Difference | 95% low | 95% high | p |
| --- | --- | --- | --- | --- | --- | --- |
| Night orders per night buyer | 3.47 | 3.07 | 0.3982 | 0.3291 | 0.4673 | <0.001 |
| Share of night buyers with 2 or more | 0.8811 | 0.8326 | 0.0485 | 0.0341 | 0.0630 | <0.001 |

This compares only users who ordered at night. The offer could affect who they are, so treat it as descriptive.

## Fee revenue forgone and incremental contribution

| Per assigned user, 8 weeks | INR |
|---|---|
| Fee given up on orders that would have come anyway | -16.25 |
| Margin from extra orders | +3.60 |
| Mix | +0.18 |
| **Net** | **-12.48** |

To pay back, the offer needs a 66% lift. Its best week reached 37%. Over 8 weeks it cost about 263,248.

## Side effects

| Metric | Free | Control | Difference | 95% low | 95% high | p | Holm across seven |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Night margin per order, before store cost (Rs) | 37.26 | 61.99 | -24.73 | -25.87 | -23.59 | <0.001 | 0.00 |
| Night margin per user after refunds (Rs) | 25.71 | 38.44 | -12.73 | -14.35 | -11.12 | <0.001 | 0.0000 |
| Night on-time share | 0.8036 | 0.8026 | 0.0010 | -0.0081 | 0.0102 | 0.82 | 1.00 |
| Night refund rate | 0.0270 | 0.0273 | -0.0003 | -0.0038 | 0.0032 | 0.87 | 1.00 |
| Day orders per user | 3.45 | 3.42 | 0.0326 | -0.0260 | 0.0912 | 0.28 | 0.8255 |
| Day margin per user (Rs) | 336.55 | 331.54 | 5.01 | -1.07 | 11.09 | 0.11 | 0.4248 |
| Day + night margin per user, before store cost (Rs) | 364.37 | 371.84 | -7.47 | -13.77 | -1.16 | 0.02 | 0.1017 |

## Weekly treatment effects

| Week | Free | Control | Difference | 95% low | 95% high | Lift | Lift low | Lift high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0.1084 | 0.0794 | 0.0290 | 0.0222 | 0.0358 | 0.3657 | 0.2697 | 0.4691 |
| 2 | 0.1003 | 0.0789 | 0.0214 | 0.0149 | 0.0280 | 0.2719 | 0.1822 | 0.3684 |
| 3 | 0.0954 | 0.0851 | 0.0103 | 0.0037 | 0.0169 | 0.1205 | 0.0414 | 0.2055 |
| 4 | 0.0904 | 0.0790 | 0.0114 | 0.0051 | 0.0177 | 0.1442 | 0.0623 | 0.2324 |
| 5 | 0.0883 | 0.0801 | 0.0082 | 0.0019 | 0.0145 | 0.1019 | 0.0223 | 0.1877 |
| 6 | 0.0917 | 0.0815 | 0.0102 | 0.0038 | 0.0166 | 0.1251 | 0.0451 | 0.2112 |
| 7 | 0.0880 | 0.0819 | 0.0061 | -0.0003 | 0.0125 | 0.0747 | -0.0036 | 0.1591 |
| 8 | 0.0842 | 0.0843 | -0.0000 | -0.0063 | 0.0063 | -0.0003 | -0.0722 | 0.0772 |

- The gap shrank by 0.0034 orders per user each week (p <0.001).
- The control trend is statistically inconclusive (p = 0.12).
- Weeks 7 and 8 together: 3.7% lift (-2.2% to 9.9%). The upper bound falls well below the estimated break-even lift.

### Weekly margin effect

| Week | Free | Control | Margin difference per user | 95% low | 95% high |
| --- | --- | --- | --- | --- | --- |
| 1 | 3.97 | 4.74 | -0.7677 | -1.20 | -0.3317 |
| 2 | 3.84 | 5.01 | -1.18 | -1.61 | -0.7396 |
| 3 | 3.51 | 5.26 | -1.76 | -2.19 | -1.33 |
| 4 | 3.37 | 4.87 | -1.50 | -1.92 | -1.08 |
| 5 | 3.31 | 4.96 | -1.65 | -2.08 | -1.22 |
| 6 | 3.47 | 5.10 | -1.63 | -2.06 | -1.20 |
| 7 | 3.22 | 5.05 | -1.83 | -2.25 | -1.41 |
| 8 | 3.14 | 5.31 | -2.17 | -2.59 | -1.74 |

The offer lost money in every week. The loss per user grew from 0.77 in week 1 to 2.17 in week 8, because the extra orders faded and the fee was still being given up.

## Repeat purchase and persistence

**No clear increase in sustained use.** Among all assigned users, 2.19% of free and 2.20% of control ordered at night in both weeks 7 and 8. Difference -0.006 percentage points (95% CI -0.287 to 0.274, p = 0.965). This exploratory test retains nonbuyers. Both groups had night access and the offer was still running. Neither the launch effect nor persistence after withdrawal is identified.

| Weeks later | Control: ordered again | Free: ordered again |
| --- | --- | --- |
| 1 | 30.9% | 33.4% |
| 2 | 30.6% | 33.3% |
| 3 | 30.6% | 32.7% |
| 4 | 30.8% | 32.1% |
| 5 | 31.4% | 32.0% |
| 6 | 31.7% | 31.7% |
| 7 | 33.5% | 30.5% |

- Across lags, 31% to 34% of eligible active control user-weeks had another order at that exact lag. Users can enter repeatedly and fewer cohorts qualify at longer lags.
- Users who started in weeks 1 or 2 placed 0.77 orders each in weeks 7 and 8 with free delivery and 0.76 without (difference +0.006, -0.042 to 0.053). This compares users who chose to order, so it supports the weekly result above but does not prove it alone.
- Night orders look like extra business. Day orders ran at 17,907 a week before launch and 18,048 after, with 3,668 night orders on top. This is before against after with no comparison group, so it is not proof.

## By city

| City | Free | Control | Difference | 95% low | 95% high | Lift |
| --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | 0.7359 | 0.6646 | 0.0713 | 0.0208 | 0.1219 | 0.1074 |
| Gurugram | 0.7654 | 0.6280 | 0.1374 | 0.0665 | 0.2083 | 0.2188 |
| Hyderabad | 0.7124 | 0.6449 | 0.0675 | -0.0017 | 0.1367 | 0.1047 |
| Mumbai | 0.7681 | 0.6503 | 0.1178 | 0.0636 | 0.1720 | 0.1812 |

The cities do not differ significantly from each other (p = 0.32), so do not read the ranking as real.

## Robustness

| Metric | Method | Difference | 95% low | 95% high |
| --- | --- | --- | --- | --- |
| Night orders per user | Difference in means | 0.0966 | 0.0670 | 0.1262 |
| Night orders per user | User bootstrap | 0.0962 | 0.0673 | 0.1267 |
| Night orders per user | Covariate adjusted | 0.0968 | 0.0672 | 0.1264 |
| Night margin per user (Rs) | Difference in means | -12.48 | -14.16 | -10.80 |
| Night margin per user (Rs) | User bootstrap | -12.50 | -14.20 | -10.82 |
| Night margin per user (Rs) | Covariate adjusted | -12.48 | -14.16 | -10.80 |

The smallest lift this test could reliably detect (80% power) is 6.5% over the 8 weeks.

### Assignment and congestion checks

Shuffle the assignment labels of all users 4,999 times, preserving arm sizes. These two-sided Monte Carlo p-values include the observed assignment. The sharp null assumes no assignment changes any outcome. This sensitivity check complements the primary Holm tests.

| Night outcome | Free minus control | Permutations | Randomization p |
| --- | --- | --- | --- |
| Orders per user | 0.0966 | 4,999 | 0.0002 |
| Margin per user | -12.48 | 4,999 | 0.0002 |

Classify each delivery by its store’s order-weighted median nightly volume. These order-level comparisons condition on demand and purchase after assignment. Common delays could affect both arms equally. A city-night randomized saturation test would be needed to isolate interference.

| Store load | Arm | Orders | On time % | Mean minutes | Before fixed cost Rs/order |
| --- | --- | --- | --- | --- | --- |
| Above median | control | 6,250 | 79.63 | 12.54 | 61.59 |
| Above median | free_delivery | 7,314 | 80.31 | 12.55 | 37.29 |
| At or below median | control | 7,339 | 80.79 | 12.49 | 62.32 |
| At or below median | free_delivery | 8,440 | 80.40 | 12.49 | 37.23 |

## Limits on causal interpretation

- **Spillover.** Both groups share stores and riders. On-time rates match, which is reassuring but not proof.
- **Fee level.** The test compares Rs 0 with Rs 25. It says nothing about Rs 10 or a minimum basket.
- **Time.** Eight weeks cannot show seasonal effects or slow habit building.
- **Day orders.** The effect is uncertain. The combined estimate is Rs -7.47 per user. Its raw p-value is 0.020, rising to 0.102 across seven exploratory outcomes. Treat this as inconclusive.
