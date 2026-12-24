# Zippto Night Owl: solution plan

The [repository](https://github.com/simply-mihir/zippto-night-owl) and [Streamlit dashboard](https://simply-mihir.github.io/zippto-night-owl/) are public.

## 1. Results

Final figures live in the generated files, so they are not repeated here: [decision](../report/decision.md), [answer table](../report/answer_table.md), [unit economics](../report/unit_economics.md), [experiment](../report/experiment.md), [bonus](../report/bonus.md).

**Recommendation: end free night delivery and run fewer night stores. Pilot 3 each in Bengaluru and Mumbai, and a trial of 2 each in Hyderabad and Gurugram with a stop rule.**

An earlier version kept 4 stores per city and paused two cities. The [AI log](AI_LOG.md) explains why that changed.

## 2. What the analysis had to settle

- Are nights losing money because of each order, or because of the fixed store cost? The fixed cost.
- Does free delivery pay for itself, and does its effect last? No to both.
- Can the fixed cost be cut without losing the orders? Unknown. Ten stores beat six above 81.3% transfer at baseline rider cost. Test coverage for four weeks.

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

Done: group-size and balance checks, conversion, frequency (all users and night buyers), AOV, margin, weekly lift and weekly margin, correction for multiple metrics, pre-period adjustment, city effects, smallest detectable effect and limits. See [the readout](../report/experiment.md).

## 6. Build

| Layer | Choice | Reason |
|---|---|---|
| Pipeline | DuckDB with numbered SQL files | Reviewers can read and rerun every query; one command rebuilds everything |
| Statistics | Python (statsmodels, scipy) | Standard, checkable methods |
| Tests | pytest plus reconciliation checks | Fails if a count or an answer drifts |
| Dashboard | Streamlit via stlite on GitHub Pages | Browser execution with aggregate files and a rule-based chat |
| Report and memo | PDF in the repo | Meets the public-link rule |

```
sql/        01_staging, 02_clean, 03_marts, answers/q01..q12
src/        pipeline, unit economics, experiment, day orders, forecast, stores
app/        Streamlit dashboard and chat
tests/      data, answers, margin, statistics
report/     report PDF, one-page CFO memo, answer table
docs/       plan, AI log
```

The dashboard reads small pre-aggregated files. The local pipeline counts distinct and repeat buyers for each filter combination. The dashboard shows group margin before fixed cost with an illustrative equal split separately.

## 7. Rubric map

| Area | Points | What earns them |
|---|---|---|
| Data quality | 12 | Reconciling waterfall, before/after counts, proof for each fix |
| Unit economics | 18 | Margin waterfall by hour band and city, break-even volume, sensitivity to refunds |
| 12 questions | 20 | One SQL file per answer, recomputed by a second implementation |
| Experiment | 20 | Section 5, including honest limits |
| Dashboard | 12 | All six required metrics, all four filters, city-to-store drill-down with week and hour-band summaries, totals tested against the answer table |
| CFO memo | 10 | One page: decision, 3 pieces of evidence, risks, and what would change our mind |
| AI judgment | 8 | A log kept during the build, with real errors only |
| Bonus | up to 30 | All three items below |

**Bonus**
- *Do night users order more by day?* No sign of it, using difference-in-differences. Night users chose themselves, so this is not causal proof.
- *4-week night forecast* by city, backtested against simple baselines, with intervals. Three overlapping four-week checks include one primary holdout with four weeks of training. Its demand exceeded the upper bound. Scenarios with and without free delivery.
- *Ask the data chat* over a fixed set of defined metrics, showing equivalent DuckDB SQL for metric queries. Works without an API key.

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
