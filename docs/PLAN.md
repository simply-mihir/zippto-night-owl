# Zippto Night Owl: solution plan

Status: Days 1 and 2 are done (pipeline, 12 answers, unit economics, experiment, daytime ordering, forecast). The dashboard, chat, report and memo are not built yet. Final figures are in `report/`; the numbers below are the early estimates.

## 1. What the data says so far

**Working recommendation: end free delivery, keep nights in Bengaluru, give Mumbai a time-boxed trial at the paid fee, and pause Gurugram and Hyderabad unless their store cost can be roughly halved.**

- Night orders lose money: **-₹21.52 per order**, against **+₹97.17** for day orders. Total night loss over 8 weeks is about ₹6.3 lakh.
- The loss is fixed cost. A night order earns ₹48.71 before the ₹2,300 store-night cost, so volume decides the outcome.
- Free delivery raised night orders per user by 14.9%, but cut night contribution per user by ₹12.48 (31%), before store cost.
- The lift fades from +37% in week 1 to 0% in week 8. That is a novelty effect, not a habit.

What would happen if every user paid the ₹25 fee (control behaviour scaled to all users):

| City | Orders per store-night | Break-even | Margin per order | After refund leakage |
|---|---|---|---|---|
| Bengaluru | 42.6 | 37.2 | +₹7.90 | +₹4.88 |
| Mumbai | 36.7 | 37.1 | -₹0.74 | -₹3.71 |
| Hyderabad | 21.5 | 36.3 | -₹43.85 | -₹46.02 |
| Gurugram | 21.1 | 37.7 | -₹47.92 | -₹50.94 |

This is a projection. It assumes control users' behaviour holds for everyone once the free offer ends. Confidence intervals are still to be added.

## 2. Draft answers

| # | Question | Draft answer |
|---|---|---|
| 1 | Delivered orders after cleaning | 316,981 |
| 2 | Net GMV since launch | Bengaluru ₹32,123,771.74; Mumbai ₹29,164,027.49; Gurugram ₹17,017,372.66; Hyderabad ₹16,815,852.52 |
| 3 | Night share of orders | 16.89% |
| 4 | AOV, night / day | ₹475.08 / ₹575.30 |
| 5 | On-time, night / day | 80.31% / 66.58% |
| 6 | Contribution per order, night / day | -₹21.52 / +₹97.17 |
| 7 | Most negative city | Hyderabad (-₹52.14); Gurugram is close at -₹50.65 |
| 8 | Night repeat rate | 85.72% |
| 9 | Refund rate, night / day | 2.72% / 1.81% |
| 10 | Duplicate rows removed | 3,702 |
| 11 | Raw rows in UTC | 102,224 |
| 12 | Night orders per assigned user | Free 0.7467, control 0.6501, lift +14.9% |

## 3. Data issues and the cleaning rule

| Issue | Rows | Fix | Trap |
|---|---|---|---|
| UTC timestamps | 102,224, all `legacy_pos` | Add 5h30m to rows ending in `Z` | Skipping this moves orders in and out of the night window |
| Duplicates | 3,702 | One row per `order_id` | Exact-row dedup finds only 1,133; the rest differ in source, time format or city spelling |
| City spellings | 13 raw values, 4 cities | Take city from `stores.csv` | Includes trailing spaces and aliases such as BLR and Bombay |
| Test orders | 917 raw rows | Drop `is_test` | All ₹1 orders from `C_TEST_QA` |
| Refund rows | 10,128 raw, 10,005 unique | Strip `-R`, join to the parent order | Refunds are stamped 6 hours after the order, so grouping by refund time puts them in the wrong day/night band |
| Cancelled orders | 8,793 raw rows | Exclude from delivered metrics | Not an error, but must be excluded |

Rows overlap across issues, so the report will show a step-by-step waterfall that reconciles from 340,249 raw rows to 316,981 delivered orders.

## 4. Decisions to defend in the walkthrough

1. **Margin** = 22% x (GMV - discount) + delivery fee - rider - packaging - night store cost. Store cost is 16 stores x 56 nights x ₹2,300 = ₹2,060,800, charged whether or not orders arrive.
2. **Refunds stay out of the headline margin**, because the question's formula leaves them out. The refund-adjusted figure (-₹24.36 at night) is shown beside it.
3. **Refunds follow the parent order's hour**, not the refund's own timestamp.
4. **Experiment analysis covers every assigned user**, including the 79% who never ordered at night. Comparing only night buyers would bias the result.
5. **On-time is not like for like**: the promise is 15 minutes at night and 10 by day. Within 10 minutes, night manages only 28%.
6. **The 85.7% repeat rate is not proof of habit.** Only about 21% of users ever ordered at night, and those who did order often in both groups.

## 5. Experiment readout

| Check (per assigned user) | Free | Control | Difference (95% CI) | p |
|---|---|---|---|---|
| Group sizes | 21,098 | 20,902 | balanced | 0.34 |
| Orders before launch | 3.408 | 3.414 | -0.007 (-0.065 to 0.052) | 0.83 |
| Night conversion | 21.53% | 21.18% | +0.35 pp (-0.43 to 1.14) | 0.38 |
| Night orders | 0.747 | 0.650 | +0.097 (0.067 to 0.126) | <0.001 |
| Night contribution before store cost | ₹27.82 | ₹40.30 | -₹12.48 (-14.16 to -10.80) | <0.001 |
| Day orders | 3.454 | 3.421 | +0.033 (-0.026 to 0.091) | 0.28 |

Still to do: bootstrap intervals, pre-period variance reduction (CUPED), AOV with user-clustered errors, a formal test of the weekly decline, correction for multiple metrics, city-level effects, and minimum detectable effect. The readout will also state what could make it wrong: spillover between users, only 8 weeks of data, and a week-8 estimate that is less precise than the overall one.

## 6. Build

| Layer | Choice | Reason |
|---|---|---|
| Pipeline | DuckDB with numbered SQL files | Reviewers can read and rerun every query; one command rebuilds everything |
| Statistics | Python (statsmodels, scipy) | Standard, checkable methods |
| Tests | pytest plus reconciliation checks | Fails if a count or an answer drifts |
| Dashboard | Streamlit Community Cloud | On the accepted list, gives a public link, and can host the chat |
| Report and memo | PDF in the repo | Meets the public-link rule |

```
sql/        01_staging, 02_clean, 03_marts, answers/q01..q12
src/        pipeline, experiment, forecast, ask_data
app/        Streamlit dashboard
tests/      data, answers, margin, statistics
report/     report PDF, one-page CFO memo, answer table
docs/       plan, AI log
```

The dashboard reads small pre-aggregated files. Repeat rate needs customer-level data, because it cannot be summed across filters. Fixed store cost cannot be split cleanly by experiment group, so that view will show margin before store cost and label it.

## 7. Rubric map

| Area | Points | What earns them |
|---|---|---|
| Data quality | 12 | Reconciling waterfall, before/after counts, proof for each fix |
| Unit economics | 18 | Margin waterfall by hour band and city, break-even volume, sensitivity to refunds |
| 12 questions | 20 | One SQL file per answer, recomputed by a second implementation |
| Experiment | 20 | Section 5, including honest limits |
| Dashboard | 12 | All 7 metrics, all 4 filters, drill-down from city to store to orders, totals tested against the answer table |
| CFO memo | 10 | One page: decision, 3 pieces of evidence, risks, and what would change our mind |
| AI judgment | 8 | A log kept during the build, with real errors only |
| Bonus | up to 30 | All three items below |

**Bonus**
- *Do night users order more by day?* First look says no: their day orders went from 3.454 to 3.439 per user, while other users went from 3.399 to 3.437. To be tested with difference-in-differences; night users chose themselves, so this is not causal proof.
- *4-week night forecast* by city, backtested against simple baselines, with intervals. Eight weeks of history is short, so intervals will be wide. Scenarios with and without free delivery.
- *Ask the data chat* over a fixed set of defined metrics, showing the SQL it ran. Works without an API key; an LLM can be added as an optional layer with read-only access.

## 8. Schedule

| Day | Work | Done when |
|---|---|---|
| 1 | Pipeline, cleaning, 12 answers, tests | One command rebuilds all answers and tests pass |
| 2 | Unit economics, experiment, bonus analyses | Every figure in the report comes from code |
| 3 | Dashboard and chat, deployed | Public link works signed out; totals match the answer table |
| 4 | Report, memo, AI section, fresh-clone test, walkthrough practice | All links open in a private window |

## 9. Repo rules

- Separate repo in this folder. The home folder is itself a git repo with a different remote, so nothing is committed from there.
- Small commits, pushed at each milestone, with no co-author lines.
- Raw data stays out of git; a script downloads it and checks its SHA-256.
- AI use is disclosed in the report, as M7 requires.
