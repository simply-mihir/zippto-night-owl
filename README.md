# Zippto Night Owl

**Overnight delivery economics and the free-delivery experiment**

Bengaluru, Mumbai, Hyderabad and Gurugram · 28 September–22 November 2026

[Operating review (PDF)](report/zippto_report.pdf) · [CFO memo (PDF)](report/cfo_memo.pdf) · [Public Streamlit dashboard and chat](https://zippto-night-owl-mihir.streamlit.app/) · [12 answers and SQL](report/answer_table.md)

## Decision

**Restore the ₹25 night delivery fee and test a smaller store network for four weeks.** Free delivery increased the number of orders, but the additional contribution covered only part of the lost fees. Even with the fee restored, low order volume leaves several stores short of their nightly operating cost.

| Business question | Finding | Implication |
|---|---|---|
| Do night orders cover costs? | Night contribution was **−₹21.52** per order, compared with **+₹97.17** by day. | Test a reduction in operating locations. |
| Did the waiver increase demand? | Orders per assigned user rose **14.85%** (95% CI 10.09% to 19.83%). Contribution fell **₹12.48 per assigned user** before shared store costs. | End the broad waiver. |
| Did customers form a habit? | **85.72%** of night buyers placed at least two night orders. Only 2.19% of all users offered free delivery and 2.20% of controls ordered in both final weeks. | Repeat use is common among buyers. The experiment provides little evidence that the waiver created lasting use. |

Both experiment groups had overnight access. The experiment estimates the effect of the fee waiver. Estimating the impact of launching overnight service would require a separate comparison.

## Proposed operating trial

Pair nights by city and weekday. Randomly assign one night in each pair to reduced coverage. Keep the ₹25 fee on both nights. Test three stores each in Bengaluru and Mumbai and two each in Hyderabad and Gurugram, against four per city.

At 50% transfer of displaced orders, the **four-week trial** is projected to lose ₹98,031. That would improve contribution by ₹124,980 relative to keeping 16 stores open at the paid fee. The estimates assume the full cost of a closed store-night can be saved.

| Eight-week operating scenario | Contribution after refund adjustment |
|---|---:|
| Current offer, 16 stores | −₹714,893 |
| All users pay, 16 stores | −₹446,021 |
| All users pay, 6 stores in Bengaluru and Mumbai, 50% transfer | +₹142,896 |
| All users pay, 10 stores across four cities, 50% transfer | +₹53,898 |

The ten-store option overtakes six at **81.3% transfer** under current rider costs. The trial measures whether that assumption is realistic. See the [city thresholds and stop rules](report/decision.md#trial-and-stop-rule).

## Using the dashboard

[Open Streamlit](https://zippto-night-owl-mihir.streamlit.app/) without signing in. If the free app is asleep, select the wake button and allow it to restart.

The dashboard opens on all 173,726 post-launch deliveries. Select **Night only** to see 29,343 orders. Open **Filters** to change the weeks, city, hour band or experiment group to update the six measures and charts. Select one city to filter by store or use **Drill down** for a store-by-week comparison. **Ask the data** uses the scope in your question.

## Evidence and methods

| Topic | Supporting material |
|---|---|
| Data quality | [Row reconciliation, exception counts and time boundaries](report/data_quality.md) |
| Contribution | [Cost assumptions and break-even analysis](report/unit_economics.md) · [City and hour-band detail](report/unit_economics.csv) |
| Business results | [Answer table](report/answer_table.md) · [Executable SQL](sql/answers/) |
| Randomized experiment | [Balance, effects, uncertainty and weekly trends](report/experiment.md) |
| Daytime demand and forecast | [Cohorts, scenarios and backtests](report/bonus.md) · [Weekly staffing plan](report/tables/forecast_staffing.csv) |
| Interactive analysis | [Dashboard guide](docs/WALKTHROUGH.md) · [Runtime and deployment](docs/runtime.md) |
| AI use and verification | [AI review record](docs/AI_LOG.md) · [Language evaluation](docs/validation/README.md) |
| Reproducibility | [Build and verification instructions](docs/PLAN.md) · [Continuous integration](.github/workflows/tests.yml) |

## Scope and definitions

The 16-week extract contains 316,981 cleaned deliveries. The eight post-launch weeks include 29,343 night orders, or 16.89% of deliveries. Night starts at 00:00 IST and ends before 04:00. Refunds follow the original order.

The base contribution calculation uses 22% of discounted GMV plus delivery fees, less rider, packaging and overnight store costs. The operating scenarios also deduct 22% of refunded GMV. All figures are in Indian rupees.

The current dashboard uses aggregates. Some cells contain very few orders. Earlier commits contain an order-level dashboard extract. The repository history should be treated accordingly.
