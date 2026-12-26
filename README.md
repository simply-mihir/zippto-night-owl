<div align="center">

# Zippto Night Owl

### Should a 10-minute grocery service keep delivering after midnight?

[![CI](https://github.com/simply-mihir/zippto-night-owl/actions/workflows/tests.yml/badge.svg)](https://github.com/simply-mihir/zippto-night-owl/actions/workflows/tests.yml)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](src/zippto/)
[![DuckDB](https://img.shields.io/badge/DuckDB-SQL-FFF000?logo=duckdb&logoColor=black)](sql/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Live_app-FF4B4B?logo=streamlit&logoColor=white)](https://zippto-night-owl-mihir.streamlit.app/)
[![Node.js](https://img.shields.io/badge/Node.js-22%2B-339933?logo=nodedotjs&logoColor=white)](app/semantic.js)

**[Live dashboard](https://zippto-night-owl-mihir.streamlit.app/) · [CFO memo](https://simply-mihir.github.io/zippto-night-owl/report/cfo_memo.pdf) · [Operating review](https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf) · [12 answers with SQL](report/answer_table.md)**

Bengaluru · Mumbai · Hyderabad · Gurugram<br>
28 September – 22 November 2026

</div>

**Recommendation — Restore the ₹25 night delivery fee and run a four-week trial with fewer stores.** Free delivery brought in more orders, but the extra orders did not recover the lost fees. Charging everyone still leaves a second problem. Sixteen stores cost ₹36,800 every night, even when some receive no orders.

[![Zippto dashboard showing post-launch orders, sales, service and contribution](docs/screenshots/overview.png)](https://zippto-night-owl-mihir.streamlit.app/)

[Findings](#findings) · [Dashboard tour](#dashboard-tour) · [Operating trial](#operating-trial) · [Architecture](#architecture) · [Ask the data](#ask-the-data) · [Forecast](#forecast) · [Quick start](#quick-start) · [Evidence](#evidence)

## Findings

Across 173,726 post-launch deliveries, **29,343 orders (16.89%)** were placed in the midnight window. Night is defined by placement time from 00:00 up to, but excluding, 04:00 IST.

| Metric | Night | Day |
|---|---:|---:|
| Average order value | ₹475.08 | ₹575.30 |
| Contribution per order | −₹21.52 | +₹97.17 |
| Delivered within promise | 80.31% | 66.58% |
| Delivered within 10 minutes | 28.35% | 66.58% |

**The delivery promise changes the comparison.** Night customers were promised 15 minutes. Applying the daytime 10-minute target to both periods reverses the apparent service advantage.

**The store network absorbs the order margin.** Each night order contributed ₹48.71 after rider and packaging costs. Charging ₹2,300 for every eligible store-night, including nights with zero orders, added ₹70.23 per order. The base calculation uses 22% of discounted GMV plus delivery fees as revenue. The operating scenarios also deduct 22% of refunded GMV.

### What the fee experiment established

Both groups could order overnight. Random assignment identifies the effect of waiving the fee. It cannot establish what would have happened without overnight service.

| Outcome | Result | Interpretation |
|---|---|---|
| Night orders per assigned user | 0.7467 free vs 0.6501 paid | **+14.85%** lift, 95% CI +10.09% to +19.83% |
| Contribution per assigned user before shared store costs | **−₹12.48** change | 95% CI −₹14.16 to −₹10.80 |
| Order lift in weeks 7–8 | +3.7% | The 95% CI spans −2.2% to +9.9%, leaving the late effect uncertain. |

The analysis keeps all 42,000 assigned users, including those who never ordered. Among the 8,968 night buyers, **85.72%** ordered at least twice. Across everyone assigned, only 2.19% of the free group and 2.20% of controls ordered in both final weeks. Frequent repeat use among buyers offers little evidence that free delivery created a lasting habit.

[Review assignment balance, conversion, frequency, basket size and weekly effects →](report/experiment.md)

## Dashboard tour

[Open Streamlit](https://zippto-night-owl-mihir.streamlit.app/) and select **Night only** to reproduce the 29,343-order view. Use **Filters** to compare cities, weeks, hour bands and experiment groups. Select a city to inspect stores, or open **Drill down** for store-by-week comparisons. If the app is asleep, select the wake button and allow it to restart.

| Margin · Where does contribution turn negative? | Experiment · Does the lift persist? |
|:---:|:---:|
| [![Margin by city and hour band](docs/screenshots/economics.png)](docs/screenshots/economics.png) | [![Fee experiment results and weekly trends](docs/screenshots/experiment.png)](docs/screenshots/experiment.png) |
| **Decision · What would a smaller network save?** | **Forecast · How many orders should teams plan for?** |
| [![Paid service trial and cost assumptions](docs/screenshots/trial.png)](docs/screenshots/trial.png) | [![Four-week demand and staffing outlook](docs/screenshots/forecast.png)](docs/screenshots/forecast.png) |

## Operating trial

Keep the fee fixed so the trial isolates the effect of store coverage. Pair nights by weekday within each city and randomly assign one night in each pair to reduced coverage.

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

If half the displaced orders move to another store and closed-store costs are fully avoidable, the trial projects a **₹98,031 loss** versus a ₹223,011 loss at full coverage. The ₹124,980 difference is a projected saving. The trial still runs at a loss.

<details>
<summary><strong>Eight-week scenarios and the network choice</strong></summary>

These estimates apply each policy for eight weeks, unlike the four-week trial that alternates coverage.

| Operating policy | Refund-adjusted contribution |
|---|---:|
| Existing waiver, 16 stores | −₹714,893 |
| Paid delivery, 16 stores | −₹446,021 |
| Paid delivery, 6 stores in Bengaluru and Mumbai, 50% transfer | +₹142,896 |
| Paid delivery, 10 stores across four cities, 50% transfer | +₹53,898 |

At current rider costs, ten stores outperform six above **81.3% transfer**. Measuring how many displaced customers still order is critical to deciding whether to retain all four cities.

[City thresholds and stop rules](report/decision.md#trial-and-stop-rule)

</details>

## Architecture

The warehouse and statistical analysis run offline. Streamlit reads published aggregates, so opening the dashboard does not require downloading the source archive or recomputing the experiment.

```mermaid
flowchart LR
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
| Ingestion | [Importer](src/zippto/download.py) · [Staging](sql/01_staging.sql) | Check the archive digest and convert the 102,224 UTC rows to IST before assigning dates or hour bands. |
| Cleaning | [Order reconciliation](sql/02_clean.sql) | Standardize city names, deduplicate by order ID and attach negative refund rows to their original orders. |
| Warehouse | [Analytical tables](sql/03_marts.sql) · [Pipeline](src/zippto/pipeline.py) | Maintain separate order and store-night tables so empty shifts still incur cost. |
| Analysis | [Experiment](src/zippto/experiment.py) · [Forecast](src/zippto/forecast.py) · [Reports](src/zippto/report_pdf.py) | Estimate effects at the assignment level and publish decision tables alongside the PDFs. |
| Serving | [Aggregate export](src/zippto/public_data.py) · [Metrics](app/metrics.py) · [Streamlit](app/streamlit_app.py) | Query Parquet with DuckDB in memory and serve the interactive views from the same published release. |

**Row reconciliation across 16 weeks**

| Raw rows | Duplicates | Test rows | Refund rows | Cancellations | Delivered orders |
|---:|---:|---:|---:|---:|---:|
| 340,249 | −3,702 | −900 | −10,005 | −8,661 | **316,981** |

Removing refund rows from the order count preserves their monetary effect in net GMV. Only 1,133 duplicate rows were exact copies, so matching entire rows would have inflated the order count.

## Ask the data

[![Ask Night Owl returning contribution per night order in each city](docs/screenshots/chat.png)](https://zippto-night-owl-mihir.streamlit.app/)

Try **“Night margin by city”**. The answer shows Bengaluru closest to break-even at −₹1.77 per order and Hyderabad furthest away at −₹52.14. Use a follow-up to change the city or period. Specify the scope in the question rather than assuming the chart filters carry over.

```mermaid
flowchart TD
    Q["Question and last understood turn"] --> R["Resolve follow-up context"]
    R --> S["Match metric, scope and grouping"]
    S --> V{"Supported and unambiguous?"}
    V -->|Yes| C["Calculate from published data"]
    V -->|Unresolved intent| B["Local BERT intent classifier"]
    B --> T{"Passes validation?"}
    T -->|Yes| C
    T -->|No| U["Request clarification or explain limits"]
    C --> A["Return result with scope"]
```

The [Python coordinator](app/ask.py) calls the [shared query engine](app/shared_query.py) and [JavaScript interpreter](app/semantic.js). The [fine-tuned classifier](app/language.py) helps recognize intent. Calculations use predefined metrics and validated conditions. The live app does not execute model-generated SQL or require a hosted LLM key.

[Language evaluation](docs/validation/README.md) · [Deployment and trust boundaries](docs/runtime.md)

## Forecast

For the next four weeks, plan around **13,995 night orders** if the original fee mix and coverage continue. This estimate equally weights a seasonal repeat and a fitted demand-decay model. Restoring the fee changes the planning assumptions.

Only eight weeks of overnight history are available. The separate policy simulation estimates 13,847 orders under the original mix. Its uncertainty interval belongs to that simulation alone. Use the [weekly staffing table](report/tables/forecast_staffing.csv) and [backtests](report/bonus.md) to assess capacity risk.

**Daytime spillover** was small in the observed cohorts. Night buyers averaged 3.439 daytime orders after launch versus 3.437 for other users. Customers chose whether to order at night, so this comparison is descriptive.

### Prospective forecast check

The source data ends on 22 November 2026. The [first independent evaluation](report/bonus.md#next-independent-four-week-check) requires 28 new nights of actuals under the original policy, including zero-order city-nights. The [scorer](src/zippto/prospective.py) checks coverage and policy consistency before comparing predictions with outcomes.

## Quick start

Use Python 3.12 and Node.js 22 or later. The published dashboard data is included in the repository.

```bash
git clone https://github.com/simply-mihir/zippto-night-owl.git
cd zippto-night-owl
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run app/streamlit_app.py
```

<details>
<summary><strong>Rebuild the warehouse, reports and checks from source</strong></summary>

Download the [original v1.1 archive](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip) and replace the example path below.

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

## Data Governance

**Source and integrity.** The analysis uses the Zippto Night Owl v1.1 dataset supplied for the competition. The [importer](src/zippto/download.py) verifies the archive’s SHA-256 checksum before processing. The [data quality report](report/data_quality.md) documents each cleaning rule and reconciles raw records to delivered orders.

**Dashboard data.** The [export pipeline](src/zippto/public_data.py) calculates metrics locally and publishes aggregate tables for Streamlit. The dashboard receives neither customer identifiers nor individual order records. Narrow filter combinations can still represent very few orders.

**Repository history.** Earlier commits retain a publicly accessible order-level dashboard extract. The aggregation described above applies to the current dashboard release.
