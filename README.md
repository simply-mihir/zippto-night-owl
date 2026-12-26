<div align="center">

# Zippto Night Owl

**Should a 10-minute grocery service keep delivering after midnight?**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](src/zippto/)
[![DuckDB](https://img.shields.io/badge/DuckDB-SQL-FFF000?logo=duckdb&logoColor=black)](sql/)
[![pandas](https://img.shields.io/badge/pandas-150458?logo=pandas&logoColor=white)](src/zippto/public_data.py)
[![NumPy](https://img.shields.io/badge/NumPy-013243?logo=numpy&logoColor=white)](app/language.py)
[![SciPy](https://img.shields.io/badge/SciPy-2458A6?logo=scipy&logoColor=white)](src/zippto/experiment.py)

[![Streamlit](https://img.shields.io/badge/Streamlit-Live_app-FF4B4B?logo=streamlit&logoColor=white)](https://zippto-night-owl-mihir.streamlit.app/)
[![JavaScript](https://img.shields.io/badge/JavaScript-333333?logo=javascript&logoColor=white)](app/semantic.js)
[![Node.js](https://img.shields.io/badge/Node.js-22%2B-339933?logo=nodedotjs&logoColor=white)](app/shared_query.py)
[![PyTorch](https://img.shields.io/badge/PyTorch-BC361F?logo=pytorch&logoColor=white)](src/zippto/train_language.py)
[![BERT intent classifier](https://img.shields.io/badge/BERT-Intent_classifier-48538A)](app/model/README.md)

[![pytest](https://img.shields.io/badge/pytest-14648B?logo=pytest&logoColor=white)](tests/)
[![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-205FC1?logo=githubactions&logoColor=white)](.github/workflows/tests.yml)
[![CI](https://github.com/simply-mihir/zippto-night-owl/actions/workflows/tests.yml/badge.svg)](https://github.com/simply-mihir/zippto-night-owl/actions/workflows/tests.yml)
[![Docker](https://img.shields.io/badge/Docker-0866C5?logo=docker&logoColor=white)](Dockerfile)

**[Live dashboard](https://zippto-night-owl-mihir.streamlit.app/) · [CFO memo](https://simply-mihir.github.io/zippto-night-owl/report/cfo_memo.pdf) · [Operating review](https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf) · [12 answers with SQL](report/answer_table.md)**

Bengaluru · Mumbai · Hyderabad · Gurugram<br>
Post-launch study period · 28 September to 22 November 2026

</div>

**Recommendation — Restore the ₹25 night fee and test a smaller network for four weeks.** The waiver increased night orders per assigned user by **14.85%** but reduced contribution by **₹12.48 per assigned user** before shared store costs. At the paid group’s order rate, keeping all 16 stores open would still lose money.

This India AI Open case study combines 16 weeks of grocery orders with a randomized experiment involving 42,000 users. DuckDB SQL reconciles order records, Python estimates treatment effects and forecasts demand, and Streamlit lets reviewers explore the results.

## Contents

| Topic | Sections |
|---|---|
| Business decision | [Night vs. day economics](#findings) · [Fee experiment and repeat use](#what-the-fee-experiment-established) · [Four-week store trial](#operating-trial) |
| Interactive dashboard | [Dashboard tour and filters](#dashboard-tour) · [Ask the data](#ask-the-data) |
| Data and engineering | [Technology stack](#technology-stack) · [System architecture](#architecture) · [Order reconciliation](#row-reconciliation-across-16-weeks) · [Data governance](#data-governance) |
| Demand planning | [Four-week forecast](#forecast) · [Forecast validation plan](#prospective-forecast-check) |
| Reproduction and review | [Local setup and rebuild](#quick-start) · [Reports, SQL and supporting evidence](#evidence) |

## Findings

Of 173,726 delivered orders in the eight weeks after launch, **29,343 (16.89%)** were placed at night. Night runs from midnight to just before 04:00 Indian Standard Time (IST). Day covers the remaining 20 hours. All amounts are in Indian rupees.

| Post-launch metric | Night | Day |
|---|---:|---:|
| Delivered orders | 29,343 | 144,383 |
| Average order value | ₹475.08 | ₹575.30 |
| Contribution per order | −₹21.52 | +₹97.17 |
| Refunds as a share of gross merchandise value (GMV) | 2.72% | 1.81% |
| Delivered within the promised time | 80.31% | 66.58% |
| Delivered within 10 minutes | 28.35% | 66.58% |

**The delivery promise changes the comparison.** Night customers were promised 15 minutes. Applying the daytime 10-minute target to both periods reverses the apparent service advantage.

**Why nights lose money.** Net revenue equals 22% of (GMV − discounts) plus delivery fees. After rider and packaging costs, each night order contributed ₹48.71 on average. Keeping 16 stores open for 56 nights at ₹2,300 per store per night cost ₹2,060,800, including nights with no orders. That adds ₹70.23 in cost per order, leaving **−₹21.52**.

The [city results](report/unit_economics.csv) explain the proposed trial. Bengaluru and Mumbai lost ₹1.77 and ₹9.41 per night order respectively. Gurugram and Hyderabad lost ₹50.65 and ₹52.14. These figures follow the cost sheet. The operating scenarios also deduct 22% of refunded GMV.

### What the fee experiment established

Both groups could order overnight. The experiment measures the effect of waiving the fee. It cannot isolate the effect of launching night delivery.

| Night outcome | Free delivery (21,098 users) | ₹25 fee (20,902 users) | Effect of waiver (95% confidence interval) |
|---|---:|---:|---|
| Users placing at least one order | 21.53% | 21.18% | +0.35 percentage points (−0.43 to +1.14) |
| Orders per assigned user | 0.7467 | 0.6501 | +14.85% relative lift (+10.09% to +19.83%) |
| Average order value | ₹475.54 | ₹474.54 | +₹0.99 (−₹4.21 to +₹6.19) |
| Contribution per assigned user before shared store costs | ₹27.82 | ₹40.30 | −₹12.48 (−₹14.16 to −₹10.80) |

**What changed?** After adjusting for multiple tests, the waiver increased orders per assigned user and reduced contribution per assigned user. The data show no clear change in conversion or average order value.

The analysis keeps all users in their assigned groups, including nonbuyers. Average order value equals total GMV divided by delivered orders. Effects use unrounded estimates. Adjusting for a three-day difference in average account age left the conclusion unchanged.

**Did the waiver build a habit?** Among 8,968 night buyers, 85.72% ordered at least twice. Across all assigned users, 2.19% of the free group and 2.20% of the paid group ordered at night in both weeks 7 and 8. Order lift over those weeks was 3.7% (95% confidence interval −2.2% to +9.9%). The waiver was still active, so persistence after withdrawal remains unknown.

**Did night buyers order more during the day?** Night buyers averaged 3.439 daytime orders after launch versus 3.437 for other users. Customers chose whether to order at night, so this [cohort comparison](report/bonus.md) is descriptive.

[Review assignment balance, conversion, frequency, basket size and weekly effects →](report/experiment.md)

## Dashboard tour

[![Zippto dashboard showing post-launch orders, sales, service and contribution](docs/screenshots/overview.png)](https://zippto-night-owl-mihir.streamlit.app/)

[Open Streamlit](https://zippto-night-owl-mihir.streamlit.app/) and select **Night only** to reproduce the 29,343-order view. Use **Filters** to compare cities, weeks, hour bands and experiment groups. Filters apply only to the **Dashboard** tab. Select a city to inspect stores, or open **Drill down** for store-by-week comparisons. If the app is asleep, select the wake button and allow it to restart.

| Margin · Where does contribution turn negative? | Experiment · Does the lift persist? |
|:---:|:---:|
| [![Margin by city and hour band](docs/screenshots/economics.png)](docs/screenshots/economics.png) | [![Fee experiment results and weekly trends](docs/screenshots/experiment.png)](docs/screenshots/experiment.png) |
| **Decision · What would a smaller network save?** | **Forecast · How many orders should teams plan for?** |
| [![Paid service trial and cost assumptions](docs/screenshots/trial.png)](docs/screenshots/trial.png) | [![Four-week demand and staffing outlook](docs/screenshots/forecast.png)](docs/screenshots/forecast.png) |

## Operating trial

Charge ₹25 on every trial night to isolate the effect of store coverage. Pair nights by weekday within each city and randomly assign one night in each pair to reduced coverage.

```mermaid
flowchart TD
    P["28 nights per city · ₹25 fee throughout"] --> A["14 full-coverage nights"]
    P --> B["14 reduced-coverage nights"]
    A --> C["4 stores per city"]
    B --> D["3 each in Bengaluru and Mumbai<br/>2 each in Hyderabad and Gurugram"]
    C --> E["Compare paired city-nights"]
    D --> E
    E --> F["Measure contribution, retained orders and delivery times"]
    F --> G["Apply city-specific rollout and stop rules"]
```

**Projected four-week outcome.** If remaining stores fulfil half the displaced orders, rider rates stay constant and all closed-store costs are avoidable, the trial would lose **₹98,031** after the refund adjustment. Keeping all 16 stores open at the same ₹25 fee would lose ₹223,011. The projected saving is **₹124,980**. An extra ₹5 per delivery on reduced nights cuts that saving to ₹96,601.

**Proposed safeguard.** Restore coverage if late deliveries or cancellations rise by more than two percentage points relative to matched full-coverage nights for two consecutive weekly reviews. At week four, assess each city against its [break-even threshold and stop rules](report/decision.md#trial-and-stop-rule).

<details>
<summary><strong>Eight-week scenarios and the network choice</strong></summary>

The first row uses observed orders. The other rows project eight weeks under a single policy, assuming everyone orders like the paid control group. Transfer is the share of displaced orders fulfilled by remaining stores.

| Operating policy | Refund-adjusted contribution |
|---|---:|
| Observed mix of free and paid delivery, 16 stores | −₹714,893 |
| Paid delivery, 16 stores | −₹446,021 |
| Paid delivery, 6 stores across Bengaluru and Mumbai only, 50% transfer | +₹142,896 |
| Paid delivery, 10 stores across four cities, 50% transfer | +₹53,898 |

At 50% transfer, the six-store option has higher projected contribution but ends overnight service in Hyderabad and Gurugram. The ten-store option preserves access in all four cities and overtakes six above **81.3% transfer** at current rider costs. The trial tests whether continued service in each city can cover its costs.

</details>

## Technology stack

| Area | Tools and responsibilities |
|---|---|
| Data processing | Python 3.12, DuckDB SQL, pandas and NumPy transform source CSV files into analytical tables. Parquet and JSON store the dashboard aggregates. |
| Statistical analysis | SciPy and statsmodels support experiment analysis and robustness checks. NumPy powers forecast simulations. |
| Dashboard | Streamlit Community Cloud hosts the app. PyArrow handles columnar data, Vega-Lite renders charts, and HTML and CSS style the interface. |
| Natural-language queries | JavaScript runs under Node.js alongside Python. The [BERT classifier](app/model/README.md) uses NumPy for inference. PyTorch and Safetensors are needed only for offline fine-tuning. |
| Reporting | Matplotlib and ReportLab generate the PDFs served through GitHub Pages. Mermaid renders the diagrams in this README. |
| Verification and packaging | GitHub Actions runs pytest and artifact checks, including PDF comparisons with pypdfium2. The [Dockerfile](Dockerfile) provides an optional self-hosting configuration. |

[Dashboard dependencies](app/requirements.txt) · [Analysis and test dependencies](requirements.txt) · [Model training details](app/model/README.md#model-and-training)

## Architecture

The warehouse and statistical analysis run offline. Streamlit reads published aggregates, so opening the dashboard does not require downloading the source archive or recomputing the experiment.

```mermaid
flowchart TD
    A["Verified v1.1 archive"] --> B["DuckDB staging and cleaning"]
    B --> C["Delivered orders"]
    B --> D["Eligible store-nights"]
    C --> E["SQL answers and cost allocation"]
    D --> E
    E --> F["Python analysis"]
    F --> G["Tables and PDF reports"]
    E --> H["Parquet and JSON aggregates"]
    F --> H
    H --> I["Streamlit dashboard"]
    H --> J["Question engine"]
    J --> I
```

| Layer | Implementation | Design choice |
|---|---|---|
| Ingestion | [Importer](src/zippto/download.py) · [Staging](sql/01_staging.sql) | Verify the archive checksum and load all raw rows with their original timestamps and city labels. |
| Cleaning | [Order reconciliation](sql/02_clean.sql) | Convert 102,224 UTC timestamps to IST before assigning dates and hour bands. Resolve city names from stores, deduplicate order IDs and link refunds to orders. |
| Warehouse | [Analytical tables](sql/03_marts.sql) · [Pipeline](src/zippto/pipeline.py) | Maintain separate order and store-night tables so empty shifts still incur cost. |
| Analysis | [Experiment](src/zippto/experiment.py) · [Forecast](src/zippto/forecast.py) · [Reports](src/zippto/report_pdf.py) | Estimate effects at the assignment level and publish decision tables alongside the PDFs. |
| Serving | [Aggregate export](src/zippto/public_data.py) · [Metrics](app/metrics.py) · [Streamlit](app/streamlit_app.py) | Query Parquet with DuckDB in memory and serve the interactive views from the same published release. |

### Row reconciliation across 16 weeks

| Processing step | Rows removed from the order count | Rows remaining |
|---|---:|---:|
| Load raw records | 0 | 340,249 |
| Keep one row per order ID | 3,702 | 336,547 |
| Exclude test orders | 900 | 335,647 |
| Attach refund records to original orders | 10,005 | 325,642 |
| Exclude cancelled orders | 8,661 | **316,981** |

The final count covers eight weeks before launch and eight weeks after. Only 1,133 duplicate rows were exact copies, so deduplication used order IDs. Refund amounts reduce net GMV in the original order’s period. City corrections and UTC conversions change classifications without removing rows. See the [exception register](report/data_quality.md) for counts and checks.

## Ask the data

[![Ask Night Owl returning contribution per night order in each city](docs/screenshots/chat.png)](https://zippto-night-owl-mihir.streamlit.app/)

Try **“Night margin by city”**. The answer shows Bengaluru closest to break-even at −₹1.77 per order and Hyderabad furthest away at −₹52.14. Use a follow-up to change the city or period. Include filters in your question. Enter **Q6** to retrieve the published contribution result and its SQL.

```mermaid
flowchart TD
    Q["Question and context"] --> R{"Request type"}
    R -->|Q1 to Q12| P["Published answer and SQL"]
    R -->|Business question| S["Resolve metric, filters and grouping"]
    S -->|Recognized| V{"Valid and supported?"}
    S -->|Unclear phrasing| B["Try local BERT intent classification"]
    B --> V
    V -->|Yes| C["Calculate from published data and show scope"]
    V -->|No| U["Ask for clarification or explain limits"]
```

The [Python coordinator](app/ask.py) calls the [shared query engine](app/shared_query.py) and [JavaScript interpreter](app/semantic.js). The [fine-tuned classifier](app/language.py) helps recognize intent. Calculations use predefined metrics and validated conditions. The live app does not execute model-generated SQL or require a hosted LLM key.

The assistant covers predefined business metrics. Unfamiliar phrasing can lead to a clarification request or a misinterpretation. Check the returned scope before using a result. The [language evaluations](docs/validation/README.md) cover specific planner revisions and question sets. See [deployment details](docs/runtime.md) for the distinction between the live Streamlit app and the archived browser version.

## Forecast

The forecast covers **23 November to 20 December 2026**. The staffing estimate averages two forecasts. One repeats the latest week four times. The other models how demand declined after launch. A separate simulation compares fee policies while holding store coverage constant.

| Planning question | Expected night orders over 28 nights | Uncertainty |
|---|---:|---|
| How much capacity should we plan under the original fee mix? | **13,995** | 13,809–14,227 using the 10th and 90th percentiles of resampled weekly errors |
| What does the fee model predict under the original mix? | 13,847 | Simulated 80% interval of 13,650–14,046 |
| What if everyone pays ₹25? | 13,684 | Simulated 80% interval of 13,477–13,896 |

Compare the last two rows to estimate the pricing effect. The proposed trial also changes store coverage, so its volume depends on how many displaced orders transfer.

Only eight weeks of night demand were available. In the 28-night backtest, actual demand reached 14,280 orders, above the fee model’s simulated 80% range of 13,688–14,208. Allow spare capacity when using the [weekly staffing plan](report/tables/forecast_staffing.csv). See the [backtests and assumptions](report/bonus.md).

### Prospective forecast check

The source data ends on 22 November 2026. The [first independent evaluation](report/bonus.md#next-independent-four-week-check) requires 28 new nights of actuals under the original policy, including zero-order city-nights. The [scorer](src/zippto/prospective.py) checks coverage and policy consistency before comparing predictions with outcomes.

## Quick start

Use Python 3.12 and Node.js 22 or later. The commands below use a POSIX shell on macOS or Linux. The repository includes the dashboard data, so the original archive is needed only for a full rebuild.

```bash
git clone https://github.com/simply-mihir/zippto-night-owl.git
cd zippto-night-owl
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run app/streamlit_app.py
```

Open the local URL printed by Streamlit (usually `http://localhost:8501`). With the default filters, the dashboard should show **173,726 orders**. Select **Night only** to check that the count changes to **29,343**.

<details>
<summary><strong>Rebuild the warehouse, reports and checks from source</strong></summary>

Run these commands from the repository root in a second terminal or stop Streamlit with `Ctrl+C`. The rebuild regenerates local tables and PDFs. Download the [original v1.1 archive](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip) and replace the example path below.

```bash
export PYTHONPATH=src
.venv/bin/python -m zippto.download /path/to/zippto_night_owl_v1.1.zip
.venv/bin/python -m zippto.pipeline
.venv/bin/python -m zippto.analyse
.venv/bin/python -m zippto.report_pdf
.venv/bin/python tests/verify_answers.py
.venv/bin/python tests/verify_artifacts.py
.venv/bin/python -m pytest -q
```

[Continuous integration](.github/workflows/tests.yml) checks the published aggregates separately from the full rebuild. The answer verifier independently calculates all twelve answers from source files. The artifact check compares regenerated results with the committed versions.

</details>

## Evidence

| Review area | Resources |
|---|---|
| Executive decision | [One-page CFO memo](report/cfo_memo.pdf) · [Operating review and SQL appendix](report/zippto_report.pdf) · [Trial design](report/decision.md) |
| Data integrity | [Cleaning exceptions and row counts](report/data_quality.md) · [Answer table](report/answer_table.md) · [Executable SQL](sql/answers/) |
| Unit economics | [Cost model](report/unit_economics.md) · [City and hour-band CSV](report/unit_economics.csv) |
| Statistical analysis | [Randomized experiment](report/experiment.md) · [Cohorts and forecast](report/bonus.md) · [Source tables](report/tables/) |
| Analytical judgment | [AI assistance, the paid-margin error and its correction](docs/AI_LOG.md) |
| Handover | [Dashboard walkthrough](docs/WALKTHROUGH.md) · [Build and verification guide](docs/PLAN.md) |

## Data governance

**Source and integrity.** The analysis uses the Zippto Night Owl v1.1 dataset supplied for the competition. The [importer](src/zippto/download.py) verifies the archive’s SHA-256 checksum before processing. The [data quality report](report/data_quality.md) documents each cleaning rule and reconciles raw records to delivered orders.

**Dashboard data.** The [export pipeline](src/zippto/public_data.py) calculates metrics locally and publishes aggregate tables for Streamlit. The dashboard receives neither customer identifiers nor individual order records. Narrow filter combinations can still represent very few orders.

**Repository history.** Earlier commits retain a publicly accessible order-level dashboard extract. The aggregation described above applies to the current dashboard release.
