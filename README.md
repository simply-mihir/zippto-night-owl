# Zippto Night Owl

Should Zippto keep midnight-to-4 AM delivery, and should it be free? This repo cleans 16 weeks of orders, builds the unit economics and reads out the free-delivery experiment.

**Restore the ₹25 night fee and pilot fewer stores.** Night contribution is −₹21.52 per order versus +₹97.17 by day. Free delivery raised orders per assigned user by 14.85% but reduced night margin by ₹12.48 per user. In both final weeks, 2.19% of the free group and 2.20% of controls ordered at night. Neither arm measures what would have happened without night access.

At 50% transfer of displaced orders, six night stores across Bengaluru and Mumbai project ₹142,896 over eight weeks after the refund adjustment. Adding four trial stores in Hyderabad and Gurugram lowers that to ₹53,898. An extra ₹5 in rider cost per served order makes the ten-store scenario lose ₹59,619. See the [sensitivity table](report/tables/stores_sensitivity.csv).

Ten stores overtake six at 81.3% transfer given current rider cost, or 97.9% with ₹5 extra. Pilot reduced coverage for four weeks and compare paired city nights. The projected figures assume opening costs are avoidable.

The delivery promises differ. Within a common ten minutes, night achieves 28.35% and day 66.58%. At night 4.62% of orders had a refund, representing 2.72% of GMV. See the [service comparison](report/tables/economics_service.csv).

The four-week switchback pilot pairs 14 reduced nights with 14 full nights per city. At 50% transfer and current rider costs the trial projects a ₹98,031 loss, improving on full paid coverage by ₹1,24,980. Stop rules and costs are in the [trial analysis](report/decision.md).

## Prospective forecast check

For the next disjoint holdout, use the published commit and a CSV with one row per city per IST date from 23 November to 20 December 2026. Columns are `date_ist` (YYYY-MM-DD), `city`, `policy` (original_assignment), `open_stores` (4) and `delivered_night_orders` (non-negative integer, including zeros). Use the same cleaned night definition as the analysis. Run `PYTHONPATH=src python -m zippto.prospective actuals.csv`. The [scorer](src/zippto/prospective.py) rejects duplicates, missing nights and changed assumptions. The challenge contains no future outcomes.

## Verify the live submission

Start with the six metrics and **Ask the data** on the opening page. For custom ranges select **Open full Streamlit dashboard**, then **Enter Streamlit with current filters** once ready. In Streamlit, open **Audit** for the cleaning waterfall, data checks and AI corrections. **12 answers** pairs every figure with SQL. In **Ask the data**, type Q1 through Q12 for the corresponding published query or ask a complete question to calculate a filtered result.

- Compare “What percentage of all fully refunded orders came from Mumbai?” (12 / 36) with “What percentage of refunded orders were fully refunded?” (36 / 5,677). Q9 measures a different quantity, refunded rupees divided by GMV.
- Compare early orders (strictly before the promise) with orders exactly at the promised minute. The two counts sum to on-time orders.
- For unchanged fees the four-week staffing estimate is 13,995 orders. The 13,847 estimate comes from the fee model used to compare policies. Keep spare capacity because the primary four-week holdout exceeded the forecast range.

## Results

- **[Report (PDF)](report/zippto_report.pdf)**: everything in one document, with charts and every query
- **[CFO memo (PDF)](report/cfo_memo.pdf)**: the decision on one page
- **[Live dashboard and "ask the data" chat](https://simply-mihir.github.io/zippto-night-owl/)**
- [Answer table](report/answer_table.md): the 12 questions, each with its query
- [Decision](report/decision.md): what each option is worth, how many night stores to run, stop rules and risks
- [Data quality](report/data_quality.md): issues, rows affected, fixes, the row waterfall and what each mistake would have done
- [Unit economics](report/unit_economics.md): why nights lose money, break-even and fee scenarios ([build-up by city and hour band](report/unit_economics.csv))
- [Experiment readout](report/experiment.md): free delivery versus control, and whether nights built a habit
- [Bonus](report/bonus.md): daytime ordering and the 4-week night forecast, with and without the store plan
- [Walkthrough and validation](docs/WALKTHROUGH.md)
- [AI log](docs/AI_LOG.md)

## Reproduce

The public app uses aggregate Parquet, JSON and compressed tables. Integer-rupee histogram cells and outcome counts can be small, including one. These aggregates do not provide a formal privacy guarantee. It contains no order records, buyer keys or transaction timestamps. The smallest store × week × hour band × arm cell has seven orders. Exact distinct and repeat counts are precomputed for contiguous week windows and hour-band subsets, separately for stores and cities. Store labels are operational codes. The forecast uses daily city counts.

Run the dashboard directly with the instructions below. To rebuild the private warehouse and all outputs, use Python 3.12 and the original v1.1 archive from the competition brief. Run from the repo root.

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
PYTHONPATH=src .venv/bin/python -m zippto.download /path/to/zippto_night_owl_v1.1.zip
```

```bash
PYTHONPATH=src .venv/bin/python -m zippto.pipeline
```

```bash
PYTHONPATH=src .venv/bin/python -m zippto.analyse
```

```bash
PYTHONPATH=src .venv/bin/python -m zippto.report_pdf
```

```bash
.venv/bin/python tests/verify_answers.py
```

```bash
.venv/bin/python -m pytest
```

Install Node.js 22 or later for local chat parity and calculator tests. Without Node, native Streamlit displays a warning and uses its Python fallback. Browser visitors need no install. The import step checks the dataset's SHA-256. `verify_answers.py` recomputes the 12 answers from the raw files with the standard library only, and the tests recompute them again in pandas. GitHub runs pytest on every push, including aggregate parity, chat, forecast simulation and published PDF checks. The fast job skips tests needing the archive. A separate integration job downloads the challenge ZIP, checks its digest and reruns the analysis, independent checks and entire test suite on the runner. It publishes no raw files. The full suite requires the challenge archive ([workflow](.github/workflows/tests.yml)).

## Check the chat

See [runtime architecture and deployment](docs/runtime.md) for optional local AI drafting, validation, and the server-hosted Streamlit image.

Try “What share of all late and discounted orders came from Mumbai?” The reference population is 9,603 orders across all cities. In contrast, “What share of discounted orders in Mumbai arrived late?” starts with 9,499 Mumbai orders. Both questions count the same 2,896 orders in the numerator.

The chat evaluates joint conditions on counts of mutually exclusive outcomes. “Or” includes orders matching both conditions once. A waived fee means ₹0 on that order. Assignment to the free-delivery arm also includes daytime purchases with a fee. Conditional GMV and AOV use network totals across all hours and both arms, with singleton amounts withheld. Requests outside the published aggregates can require clarification.

## Run the dashboard

The app reads small files in `app/data`, so it does not need the raw download.

```bash
.venv/bin/streamlit run app/streamlit_app.py
```

The public dashboard has an optional [on-device LLM planner](app/local-plan.js). Open **Draft a question with local AI** and select **Plan with on-device LLM**. A compatible browser may request a large initial model download. No hosted inference endpoint or API key is required. Normal Ask, batch analysis and Streamlit continue to work independently.

The shared compiler resolves the last successful question before local inference. The Prompt API chooses one of eight measures or abstains. A proposal must match the original compiled measure, or pass a limited vocabulary and scope check for a simple unresolved request. The model cannot supply filters, SQL, results or arbitrary replacement text. The app displays the proposed scope for review. Recognized requests show an immediate calculator result. Model startup runs in the background for up to two minutes. Once loaded, classification has a separate 20-second limit. Unsupported devices, disagreements and timeouts retain the standard calculator or draft tools. The review button distinguishes model-backed proposals from fallback. Clear conversation to remove prior context.

For a reproducible dashboard build, run `PYTHONPATH=src python -m zippto.release` twice. Both outputs should be byte-identical. The generator verifies one copy of the forecast, staffing section and download link. The forecast panel shows all three overlapping backtests and a separate stress range. Three windows are insufficient to establish reliable 80% coverage.

Both chat interfaces run the same [query planner](app/semantic.js). Streamlit uses [a worker bridge](app/shared_query.py) in the public site and Node.js locally. Additional Python analyses use `app/metrics.py`. The extended chat uses a [locally fine-tuned BERT classifier](app/model/README.md) for wording and a constrained query planner for calculations. It needs no API key. Learned interpretations are visible. Experiment and forecast questions use saved tables. Ask one metric at a time and check the displayed scope. Follow a metric query with “by week” or “what about Mumbai?” to refine it. Dashboard filters apply to the Dashboard tab. The other tabs show independently scoped analyses.

## Layout

| Path | Contents |
|---|---|
| `sql/01_staging.sql` | Typed raw tables, no rows dropped |
| `sql/02_clean.sql` | IST timestamps, canonical city, one row per order |
| `sql/03_marts.sql` | Order fact, store-night fact, unit economics, data quality |
| `sql/answers/` | One query per business question |
| `src/zippto/` | Download, pipeline, analyses and the PDF builder |
| `app/` | Streamlit dashboard, chat and the data files they read |
| `report/tables/` | Analysis results as CSV and JSON |
| `tests/` | Data checks, answer checks, margin checks, statistical checks, app checks |

## Browser deployment

The [public dashboard](https://simply-mihir.github.io/zippto-night-owl/) runs the Streamlit app in the browser using [stlite](https://github.com/whitphx/stlite). GitHub Pages serves the root of main. Only opening Streamlit or sending a question to the extended workspace starts Python. The opening page includes weekly staffing and uncertainty. Browser caching and CDN speed affect the delay. The page embeds a 72 KB aggregate table that powers six immediately filterable KPIs and a selectable eight-week comparison during startup. Both views export weekly CSVs directly in the browser. The charts use Streamlit’s built-in Vega-Lite renderer. Compressed tables download in parallel. A single text bundle replaces separate downloads for the Python modules and report tables. Individual assets remain available as a fallback. Streamlit loads one analysis view at a time in the browser. Daytime, Forecast and Ask the data have dedicated navigation. The browser uses compressed aggregate CSVs and a pre-indexed NumPy lookup for distinct and repeat buyers. The original CSV remains available for verification. The initial view includes the experiment and forecasts without waiting for Python. The local server uses DuckDB. The test suite checks both engines against each other.

The current release uses aggregates only. Earlier commits in this repository contain the original order-level dashboard extract.

### Reading the bonus results

Quick filters carry over to the full browser dashboard. The following cohort and follow-up examples refer to the extended Streamlit chat. The chat uses the scope in your question. Try “What share of night orders were from repeat customers?” for orders including first purchases, or “How many repeat night orders?” for purchases after the first. Repeat status is recalculated within each displayed slice. Ask about refunded orders for counts and refund amount for money. Use “of all orders” for a joint share across dimensions.

The [query planner](app/interpret.py) separates the buyer cohort, order filters, metric, denominator, breakdown and ranking. Assignment counts include non-buyers. Ask for active users to count purchasers. Night and day buyer cohorts qualify over weeks 9–16. Their orders can be measured by week, city and group. Cohorts overlap, so never sum across cohort labels. The [cohort table](report/tables/day_orders_segments.csv) contains aggregate measures only. Questions outside the supported grammar can still require clarification.

The [four-week checks](report/tables/forecast_rolling.csv) use 14, 21 and 28 training nights and predict the next 28. The windows overlap and cannot establish calibration. The [weekly backtests](report/tables/forecast_weekly.csv) use six non-overlapping target weeks. The [forecast notes](report/bonus.md) distinguish the fee scenarios from capacity planning. After a full rebuild, run `python tests/verify_artifacts.py` to compare generated report text, PDF pages, tables and public inputs with the checked-in commit.

Before publishing changed browser files, run `python -m zippto.release` and commit both generated files (index.html and browser-text.json) alongside them. The page versions its data and scripts together so returning visitors pick up changes.

### Checking chat answers

The [opening calculator](app/semantic.js) compiles the metric, reference set, conditions, breakdown and comparison into a plan. Its counts, buyer intersections and sums are [exported from cleaned facts](src/zippto/instant.py). Include the city, group and period in the question. The extended Streamlit chat adds the trained model and follow-ups. Order counts accept whole-rupee cutoffs. Exact continuous order-value percentiles P10, P25, P50, P75, P90, P95 and P99 use at least 20 observations for an individual week, pre-launch, post-launch or the entire period. Pick one city or all four. Delivery medians have separate coverage. The Python extension handles additional questions when the shared planner declines. [First attempts and replay results](docs/validation/README.md) document what was tested.

The [clause tests](tests/test_clause_plans.py) replay 120 audited questions in both engines against order-level SQL. This is regression coverage. The [AI log](docs/AI_LOG.md) reports first attempts separately. The same structured plan represents a reference set and its narrower selection. Use parentheses for mixed AND and OR, and “but not both” for exclusive OR. Delivery-time comparisons cover 10 and 15 minutes. The model needs an explicit timing cue before it can classify an order as on time.


The opening view includes free-text calculation, worked examples and a four-week forecast. In **Ask the data**, specify the reference population after “of”. For example, 440 refunded night orders in Mumbai represent 1.50% of all night orders and 4.90% of Mumbai night orders. The [walkthrough](docs/WALKTHROUGH.md) illustrates how the two scopes differ.

The [question replay](tests/test_holdout.py) checks 144 questions against independent SQL in both dashboard engines after the raw archive is loaded. See the [AI log](docs/AI_LOG.md) for first-pass failures and limitations. The forecast now reports an 80% interval score alongside coverage so wider ranges incur a penalty.

The [scope tests](tests/test_scope_matrix.py) replay 566 distinct questions against warehouse SQL. These checks exercise the Streamlit query plan. The plan records the base separately from the slice. The executor uses the dashboard metrics, published service aggregates, buyer cohorts or saved report tables. Only metric queries with generated SQL show SQL.

Try “Of all late night orders, what percentage came from Bengaluru?” or “How many customers ordered at night in both weeks 15 and 16?” Whole-hour windows use IST and exclude the end. The two-week overlap and first purchase measures use launch weeks only. The dashboard publishes counts without buyer identifiers. Free-form English outside the tested grammar can still require clarification.

### Startup and validation

The initial dashboard supports city, arm, hour band and week filters, weekly comparisons and city-to-store drill-down without waiting for Python. Store figures are computed from each store’s own buyers. Selecting a store carries it into Streamlit totals, charts, drill-down and weekly CSV. Choose All stores to clear the filter. Day-only stores have no night volume and display a dash in that view. Open **How to check an answer** to see the local initialization and query timings. The extended workspace can still take time to initialize. Core chat, filter changes and weekly comparisons stay available while it loads.

The [horizon comparison](report/tables/forecast_horizons.csv) shows forecast errors and interval coverage at 7, 14, 21 and 28 nights. The weekly selection rule is evaluated on outer windows it has never seen. The three 28-night windows overlap. See the [walkthrough](docs/WALKTHROUGH.md) for examples.

### Numeric filters in Ask the data

Try “How many customers placed exactly three night orders since launch?” (2,060), “How many night orders in Mumbai cost less than ₹471 or more than ₹829?” (5,939), or “Show night orders in week 12 excluding Mumbai and Gurugram” (1,829).

Buyer frequencies count active customers with one or more purchases in the selected launch weeks. The exporter counts each customer across the full selected period before grouping. Published counts contain no buyer keys. Numeric basket filters use gross order value and whole rupees. A value exactly on a boundary is handled separately from amounts above it. Mixed AND and OR require parentheses. Outcome-by-price and buyer-by-price intersections cannot be recovered from separate histograms.

The [two evaluation sets](docs/validation/README.md#numeric-and-language-audit) record first attempts and regression results separately. The opening page and Streamlit use the same planner. Opening the workspace adds follow-ups, detailed tables and the Python interpreter. Python packages are requested only for the extended workspace. “How to check an answer” shows page timing. The workspace timer ends at the first rendered Streamlit metric.

For a two-city comparison try “Did Mumbai or Gurugram have a bigger average night basket in week 11?” For a buyer share try “What percentage of Mumbai night buyers made at least five purchases at night?” The second answer counts 605 out of 2,736 active buyers (22.11%). A different period for the purchases would require a separate cohort calculation. See the [200 additional checks](docs/validation/README.md#city-comparisons-and-buyer-percentages).

### Working without a Python startup wait

Open **Weekly trend for this selection** to chart any of the six measures across launch weeks. Selecting a bar switches the KPIs to that week. Filters, store drill-down, comparisons, CSV export, SQL, and chat work before the Python runtime is ready. Full Streamlit still downloads a runtime and packages. Startup time varies by device and network.

Ask “Mumbai night AOV in week 10”, then “same for Bengaluru in week 11”, then “next week”. The opening page shows the resolved question. Clear the conversation to reset. Use complete questions for comparisons and complex buyer cohorts. Both interfaces rely on aggregate data and can decline unsupported language.

### Extending the observed history

Run `PYTHONPATH=src .venv/bin/python -m zippto.prospective actuals.csv --extend` with cumulative observations in the format above starting 23 November 2026. Supply four or more complete weeks in seven-day increments. Include explicit zeros, every city and unchanged fees, assignment and store coverage. The command leaves published results untouched.

The first 28 days score the original frozen forecasts. Subsequent disjoint 28-day checks assess a separate seasonal benchmark using only the four preceding observations for each weekday and city. The output includes the next 28 daily estimates per city, the observed week count and city-night errors. Aggregated city totals cannot identify new treatment effects. Updating the fee model would require arm-level data and exposures. No post-challenge observations are bundled.

### Asking multiple questions

Open **Ask a list of questions** on the [dashboard](https://simply-mihir.github.io/zippto-night-owl/). Paste up to 200 lines. Each starts with a fresh context. To test a follow-up, separate the two turns with →. Each result shows the scope used. The list runs the shared browser calculator without the extended Python fallback.

For order counts, combine **one** whole-rupee basket cutoff with delivery or refund outcomes. For example, “How many Gurugram night orders exceeded ₹617 and arrived late?” returns 207. Alternatively, filter by weekday, weekend or a named day in IST. Combine a single price cutoff with a weekday, weekend or excluded day and delivery outcomes. First-time buyers refer to the first delivery observed across all 16 weeks, with ties broken by order ID. Lifetime acquisition is unknown.

The planner binds requested filters to available aggregate tables. Late and refunded orders may overlap. Joint histograms preserve that overlap and exact whole-rupee boundaries. No individual customer keys or full transaction timestamps are needed. Unsupported questions can still require clarification.

### Business questions and follow-ups

- “Rank cities by night refund rate in week 13” sorts by value, highest first.
- “Count late orders in Mumbai from 03:30 to 04:30 in week 13” includes 03:30 and excludes 04:30 IST.
- After “Show the day GMV in Mumbai in week 12”, try “Do that for the next week in Bengaluru”.
- “Forecast overnight orders if everyone pays” returns the published 28-night network scenario with its model interval.

See [runtime details](docs/runtime.md) for supported combinations and [independent SQL checks](tests/test_business_language.py) for regression examples.

### Weekly staffing

[City staffing CSV](report/tables/forecast_staffing.csv) gives four Monday-start weeks under the original fee and store policy. It uses a fixed equal blend of repeated weekday demand and fitted decay. Largest-remainder rounding preserves the network total. Use the separate fee scenarios for pricing decisions. The fee-model intervals do not measure uncertainty in the staffing blend.
