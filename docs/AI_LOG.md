# AI log

Kept during the build as raw material for M7. Only things that actually happened go here. AI tools included Claude Code and Codex.

## Where AI helped
- Profiled the raw files and found that duplicates cross the two source systems.
- Wrote the SQL pipeline, the 12 queries, the statistical analyses, the store plan, the dashboard, the chat and the tests.

## How it was checked
- The answers were computed in SQLite, then DuckDB, then pandas in the test suite, then in plain Python with no project code (`tests/verify_answers.py`). All agree.
- The row waterfall must reconcile at every step, or the tests fail.
- The experiment method is run on 1,000 random reshuffles of the groups. It should flag about 5% of them, and does.
- The forecast model is checked on simulated data where the true answer is known.
- A test removes one store-night's orders and confirms its Rs 2,300 cost is still charged.

## Where AI was wrong
| When | What happened | How it was caught | Fix |
|---|---|---|---|
| Profiling | A query used a `night` column that did not exist on that table, and the script stopped before the later checks | The run failed with an error | Reran the missed checks |
| Pipeline | The SQL loader treated the `$` in the regex `-R$` as a template placeholder | The first build failed | Plain text replacement of `${raw}` |
| Forecast | The forecast said Bengaluru would lose about Rs 77,000 over 4 weeks if everyone paid the fee. The correct figure is a gain of about Rs 33,000. The code asked pandas for columns `[False, True]`, meaning control and free. Pandas read that as a filter mask and returned only the free column, so every scenario used the free-delivery margin (about Rs 38 per order) instead of the paid margin (about Rs 62). | No error was raised. The result contradicted the separate margin analysis, which had Bengaluru making money at the paid fee | Margins are now picked by name, a shape check guards the function, and `tests/test_analyses.py` ties the forecast margin to the margin analysis |
| Dashboard | The first trend chart zoomed in so far that Rs 1 of weekly noise looked like a real swing in margin | Looking at the page in a browser; every test had passed | The axis now always shows at least 10% of the value |
| Chat | A question naming two numbers, such as "GMV and AOV by city", would have answered only the first | Reviewing the question rules after a round of trial questions | The chat now refuses and asks for one number at a time |
| Deployment | The ignore rule for raw data, `data/`, also matched `app/data`, so the files the live app needs were left out of the repo | Running the app from a fresh clone with only its own packages; it worked on the development machine | The rule is now `/data/` |
| Live update | After an update, three tabs of the live app failed. The server had kept the previous results file in memory, so new pages read old data | Opening each tab on the live app; it worked locally and every test had passed | Cached results are now tied to the file they came from, and a test swaps the file while the app is running |
| Live update, again | The first fix covered old results but not old code. After the next update the Experiment tab failed, because the server paired the new page with the old chart module | Opening each tab on the live app | The app reloads its own modules when their files change, and a test runs the page against an outdated module |
| Headline figure | The first write-up of the store plan led with its best case, Rs 4.05 lakh, which assumes every order moves and ignores refunds | A second review requested before writing the memo | The memo and report lead with the range after refunds: Rs 53,898 if half move, Rs 3.27 lakh if all do |
| **Recommendation (use this one)** | The AI treated 4 night stores per city as fixed. It advised a Mumbai trial at a loss and pausing Hyderabad and Gurugram, worth about Rs 69,000 over 8 weeks. It had looked at running fewer stores, but only as a side note for two cities. | A request to check whether the solution could be improved. Every test had passed, because the numbers were right and the question was too narrow | The decision now compares 1 to 4 stores in every city. The recommended plan is worth about Rs 4.05 lakh if the closed stores' orders move, and Rs 1.19 lakh if half do |
| Chat | 40 new questions showed at least 3 wrong answers. "What percent of orders are at night?" gave 29,343 instead of 16.89%, because words like "percent" were skipped as filler | Asking questions the rules were not written for | Words that change the calculation now select a different one or cause a refusal, and the failed questions are tests |

The store mistake matters most. The forecast bug was a coding slip that a cross-check caught. The store mistake was a reasoning error, and no test can catch a question nobody asked.

## Judgement calls worth explaining
- Account age differs slightly between the experiment groups (p = 0.04 after correction). The first write-up plan called the groups balanced. The report now shows the difference and an adjusted estimate.
- The chosen forecast model is not the most accurate in the backtest. The report says so, and says why it is used.

Limit: the same AI wrote all three calculations, so they catch coding slips, not a shared misreading of a definition. The definitions still need a human check against `questions.md`.

## Codex review

Codex reviewed the SQL, dashboard, statistical code and report against the supplied archive. It checked the checksum and compared the extracted files byte for byte. It also reran the independent raw-file calculation.

One error survived the earlier tests. Asking for net revenue returned GMV less refunds. The cost sheet defines net revenue as 22% of discounted GMV plus fees. The corrected chat now uses separate metrics. A regression test compares every city's answer to the warehouse. Another test verifies that Mumbai's share of night orders (30.58%) differs from the share of Mumbai orders placed at night (16.83%).

The earlier recommendation also leaned too heavily on customers switching stores. Switching does not measure how far a rider must travel after closure. Codex added a rider-cost stress test, a comparison with the six-store alternative, a forward daytime comparison and a sustained-use check among all assigned users. The cost scenarios are assumptions to validate in a pilot.

## Public dashboard verification

Codex replaced the transaction-level extract with store, week, hour band and experiment aggregates. Counting buyers across weeks is not additive. The public version precomputes distinct buyers and repeaters for each supported filter combination. The test suite compares the results with grouped raw-source SQL, including store-specific filters and mixed bands.

## Final audit and corrections

Codex found that the earlier write-up confused a basket band's average with individual outcomes. A direct count found 447 negative paid orders before store costs, 305 at or above ₹150. The [basket sensitivity](../report/tables/stores_thresholds.csv) also counts profitable orders a minimum could displace.

The chat had treated a question about refunded orders as a share of refund money. A direct numerator check gives 1,357 affected night orders out of 29,343, or 4.62%. The separate refund-to-GMV ratio is 2.72%. The [regression tests](../tests/test_release.py) exercise counts, rates, geographic denominators and follow-ups.

The forecast had highlighted nightly coverage. Repeating the full four-week holdout showed that 14,280 actual orders exceeded the model's upper bound of 14,208 after the reproducibility update. The report now separates nightly coverage from horizon uncertainty and compares the fee scenarios with a simpler staffing benchmark.

## Follow-up audit

Codex checked previously unseen questions against warehouse totals. The earlier parser counted free-delivery buyers (4,542) when asked for their night orders (15,754). It also answered the reverse conditional probability for the share of refunded orders at night (23.90%). The parser now distinguishes the requested unit and reference population. Separate anonymous city-by-arm counts support the 30,842 daytime orders placed by night buyers.

The four-week paired pilot includes full-coverage comparison nights. Its modeled loss at 50% transfer is ₹98,031, even though it improves on keeping all stores open by ₹1,24,980. Presenting eight-week reduced-coverage earnings as the pilot outcome would have understated the budget required.

### Repeat buyers and repeat orders

An audit found the chat returned the buyer count for “How many night orders were placed by repeat customers?” A repeat buyer placed at least two orders within the selection. There are 8,968 night buyers, including 7,687 repeat buyers. Subtract 1,281 one-time buyers from 29,343 orders to get 28,062 orders from repeat buyers. Subtracting all buyers instead gives 20,375 orders after the first. The revised tests independently group delivered orders by customer and city, exercise the browser and SQL paths, and check which population each percentage uses.

Ambiguous refund shares now request a choice between money and affected orders. The rules still have a finite vocabulary. For a new question, check the displayed population and denominator before using the result.

### Auditing new wording

The chat previously counted only 18,698 active buyers when asked for control group size. The assignment file has 20,902 control users. It also treated night buyers as a filter on order time, omitting their daytime purchases. Codex introduced explicit buyer and order populations and separate reference windows for percentages. Independent SQL checks compare cohort GMV and counts in every city by week. New prompts also test ranking direction, synonymous buyer descriptions and the distinction between active and assigned users.

The forecast now tests two earlier starting points in addition to the original four-week holdout. The three windows share observations. The added checks describe sensitivity to the cutoff and cannot prove reliable interval coverage.

## Checking the interpretation layer

A review caught a silent change of denominator. The chat gave Mumbai’s local 4.90% refund incidence for a joint share of **all** launch night orders. The numerator was correct at 440. The denominator should have been 29,343 rather than 8,973. A separate rewrite lost the meaning of “orders with a refund”. The parser now reads the reference phrase before removing measures and applies the same scope rules to orders and buyer cohorts. Strict delivery thresholds use their own aggregate.

We replayed 48 earlier audit questions and checked six outcomes against order SQL in every city and period. We then constructed 80 new questions with independent warehouse queries, checking that the normalized wording was absent from the code and documentation. On first use 72 matched the expected result. Eight questions put the week after the destination. The app used only the selected week's total. For ambiguous destination shares it now displays both the launch and selected-week denominators. All 80 then matched. A separate set of 64 new questions matched on the first pass in both execution engines. These are generated variations across cities, weeks, outcomes and arms. They measure coverage of those constructions, not general language accuracy.

The two sets are now reproducible in [test_holdout.py](../tests/test_holdout.py). Future independent tests need fresh prompts. Check scope, counts and the source when using unfamiliar phrasing. The rules cannot answer arbitrary intersections of buyer histories.

## City rates and weeks

A later independent review found that “lowest percentage of on-time day orders in week 15” selected Hyderabad at 17.45%. That was its share of successful deliveries across cities. The lowest local rate was Mumbai at 65.88%. Another failure divided 56 refunded orders by all 29,343 launch night orders, even though the question restricted the base to 3,560 night orders in week 12. The corrected result is 1.57%.

We checked these failures against order-level SQL, separated rate rankings from distributions and kept time constraints inside the reference phrase. We also added direct aggregates for hourly volumes, delivery medians and orders from customers who repeated within a week. The public data contains no buyer identifiers in these additions.

Five new SQL question sets used wording checked against the source and documentation before the first run. The first pass matched 94/126, 97/97, 65/77, 70/85 and 65/65 respectively. The missed constructions involved placement of assignment words and phrases such as “from the control arm” and “got refunded”. Each set was rerun on both engines after correction. These 450 generated examples are now regression coverage in [test_scope_matrix.py](../tests/test_scope_matrix.py). The questions vary the same constructions across different slices and are correlated. The numbers cannot predict accuracy on arbitrary English. Future evaluations should reserve new constructions.

## Hourly shares, buyer scope and final checks

Codex traced an error where an hourly calculation filtered the denominator to Mumbai before calculating the city's share of all launch orders. It gave 8.07% instead of 2.48%. Another error treated a leading phrase about late deliveries as a local late rate. The shared plan now keeps the reference population separate. The conversion calculation also distinguishes all 42,000 assigned users from 14,374 in Bengaluru.

Two fresh sets of 72 and 44 questions matched warehouse SQL on both engines and are now rounds 6 and 7 in the scope matrix. Separate conversational probes found that “orders delivered late at night” could still reverse the base. After that fix, another 12 independently phrased questions matched 11 on the first run. The remaining question about distinct buyers in two weeks was refused because removing “distinct” broke the buyer phrase. All 12 matched on replay, including 343 night buyers in Bengaluru in both weeks 11 and 16. A final set of 35 previously unseen variants matched on the first pass. These are related constructions, so the pass counts measure specific coverage. They cannot establish accuracy for unrestricted language.

Whole-hour summaries cannot answer half-hour windows. Buyer intersections cover two launch weeks, and the first purchase is the first observed since launch. The weekday trend forecast averaged 133 orders of absolute error across six weekly targets, versus 61 for the blend. We retained it as a benchmark. The history is too short to validate an 80% four-week interval reliably.

## Hybrid interpretation and fresh tests

The earlier rules returned 401 / 29,343 for a question about the treatment arm's week 11 share of late night orders. The correct base was the 5,777 late night orders. The model now proposes meanings for short phrases such as “missed their promised time”. Deterministic rules bind qualifiers to reference populations before selecting the metric. Original wording survives when the model abstains. Two plausible clock-window bases are displayed together for ambiguous local incidence.

Codex fine-tuned [Google's small BERT encoder](../app/model/README.md) locally and wrote the NumPy inference path. The fine-tune used synthetic language only. The numerical backend still uses aggregate tables and a fixed query vocabulary. Training fit was excluded from the evaluation.

- A first conversational check caught a rate being returned for “most orders that were late”. Ranking explicitly by order count now uses counts. An unclear customer-spend request prompts for a metric.
- First SQL challenge after fine-tuning, 62 of 78 matched. Two wordings put the reference population before the question. The classifier identified the correct outcome, but the parser removed the relative clause too early. Moving clause normalization after base recognition fixed all 16 failures.
- A second, separate SQL challenge matched 56 of 56 on first use. The two batches now form 134 fixed checks in both engines. Eighty invoked the classifier. These are related English templates. The counts do not imply perfect coverage of new questions.
- The model can abstain even on valid phrases. It scored “profit per transaction” below the acceptance threshold. A direct metric alias handles that definition without lowering the threshold.
- The weekly forecast selection replay chose each model using only previously completed targets. Its average absolute error was 79 orders against 61 for the fixed blend. This retrospective comparison supports retaining a simple staffing benchmark pending new observations.
- A final 12 new questions combining clock windows, buyer histories, negation, payment groups and service outcomes matched SQL in both engines on first use. Four triggered learned mappings. Separately, replaying the previous 48 audit prompts caught the phrase “was refunded” being treated as an order outcome inside a GMV question. Keeping that monetary wording intact restored the 57,119.17 / 83,063,651.18 calculation. All 48 then returned matching responses across both engines. Engine agreement alone cannot establish semantic correctness.

## Audit against the two versions of the brief

Codex checked the portal and the archive separately. Nine of the archive's 12 questions initially failed as chat inputs. The analytical tables were correct. The parser rejected explanatory parentheses, repeated day and night wording and the combined experiment question. The fix normalizes known definitions and leaves other qualifications for validation. A numbered lookup such as Q6 displays the published SQL. Filtered questions use the calculator.

The new training run adds contrasts such as missing a deadline versus arriving by it. [The model card](../app/model/README.md) records the phrase comparison and limitations. The classifier abstained on four supported phrases. Counts and rates still require separate tests. For example, an early version of the new refund logic divided Mumbai's 12 fully refunded orders by every delivered order. The correct denominator for Mumbai's share of full refunds is 36. [The brief tests](../tests/test_brief.py) check both public and SQL engines against warehouse counts across cities and periods.

The AI tools did not supply the answer key or the missing counterfactual for night access. The fee assignment identifies the effect of the offer. Eight launch weeks cannot validate a seasonal demand curve.

## Joint outcomes and denominators

Codex tested 20 new questions against a separate DuckDB reconstruction from the raw CSVs. Both the native and compressed browser tables produced 17 matching answers and three refusals on the first run. The three involved an implied conjunction, “but had no” and “people” for customers. All 20 matched after parser changes. These questions now belong to the regression suite.

A previous check found that learned phrase replacement dropped “or”. The app now identifies compound outcomes before model inference. It separates reference conditions from destination filters and counts each matching cell once. A question about all late and discounted orders coming from Mumbai initially divided by every launch order. The corrected denominator is 9,603. The learned wording model is unchanged. The observed checks cannot establish accuracy on arbitrary language.

A further 16 questions, checked for exact wording overlap with the tracked code and documentation, matched independent raw SQL in both engines on the first attempt. They included conditional amounts, distinct late buyers, negation, partial refunds and city shares with compound denominators. This was a small, targeted evaluation of supported operations.

## Scope and language evaluation after the independent audit

The audit exposed two incorrect ratios. A week inside a restrictive clause was dropped from a denominator. In another question, the verb after OR incorrectly started the destination clause. The corrected shares are 384 / 1,248 (30.77%) and 1,177 / 6,880 (17.11%). Codex compared native DuckDB and browser pandas results with a separate reconstruction using the raw order, assignment, store and rider-cost files.

| First attempt | Questions | Correct | Declined | Wrong |
|---|---:|---:|---:|---:|
| Previous audit, before these changes | 48 | 32 | 14 | 2 |
| New questions on scope, time and logic | 28 | 22 | 5 | 1 |
| New questions including fees | 24 | 22 | 2 | 0 |
| New questions across metrics | 20 | 19 | 0 | 1 |
| Final fresh hand-written check | 20 | 20 | 0 | 0 |

The first four sets became [120 regression questions](../tests/fixtures/order_questions.psv). The final set was kept out of the repository and training. Wording was checked for exact overlap after removing punctuation and spaces. Related constructions may occur in earlier questions. These are small diagnostic sets, so no general accuracy estimate follows. A separate generated test varied city, timing, condition and week attachment across 96 fresh questions. All reference counts and numerator counts matched on the first run in both engines. Those are variations of three patterns.

The first new batch exposed a dangling OR after outcome words were removed. The second exposed currency before the fee noun and “but no delivery fee”. The third exposed an overconfident mapping of “made” to “on time”. This affected 5,519 Mumbai day orders in week 15, of which only 3,636 met the promise. The local classifier now requires separate evidence of timing. No weights were adjusted against these evaluations.

A shared query plan carries the selected orders, denominator and Boolean expressions to a validated executor. Counts use disjoint cells, so overlapping events count once. Delivery time is grouped into five buckets around 10 and 15 minutes. Ambiguous Boolean combinations require parentheses. Customer histories, conditional monetary totals and saved experimental readouts use their own published data grains. The classifier still has a limited vocabulary.

## Opening calculator and fresh questions

A live audit found only five correct answers in twelve questions, with seven declines. The opening form also waited for Python, including one observation of more than eight minutes on a heavily loaded machine. Codex moved the first calculation into the browser page and kept the full Streamlit workspace available on demand. The two implementations use the same source data but have different language coverage.

The first new calculator treated “control users” as a request for a distinct buyer count. In one example this returned 256 buyers for a request about 305 night orders in Hyderabad. The fix separates the governing measure from the experiment qualifier. The [validation notes](validation/README.md) include the first attempts, SQL comparison method and limitations for both 200-question sets. The current passing replays are regression evidence.

Codex also compared models at weekly cutoffs using only settled inner results. The fixed blend missed by 234 orders on average over the three overlapping 28-night targets, compared with 574 for the weekly selection rule. These few windows cannot prove future accuracy.

## Shared calculator and independent checks

The next live audit found eight correct answers and four declines in twelve new questions. Both interfaces declined the average basket ranking, a comparison across two different cities and weeks, a median and a ₹525 cutoff. Codex replaced the fixed-price grid with aggregate integer bins plus equality counts, exported supported percentiles directly from orders and moved both interfaces to the same query planner. The fine-tuned classifier remains an extension for additional wording.

On the first new 200-question set the planner wrongly counted distinct people in a request for orders made by the treatment arm. The expected 1,650 came from SQL on delivered orders. The returned 1,330 was the number of distinct buyers. The fix separates the noun being counted from the experiment qualifier. Three later checks on new combinations also revealed declines involving assignment and frequency modifiers. See the [first attempts](validation/README.md). Replays are regression checks and cannot be described as unseen.

Codex also added an independent future forecast scorer. The tests supply synthetic counts to verify the scorer only. All actual validation estimates still come from the original 56 launch nights.

### Numeric filters and language evaluation

The opening calculator had interpreted “₹471 or more than ₹829” as a single cutoff. The AI-generated first revision also mishandled singular “one order” and several comparison phrases. A new evaluator compared returned values and group labels with queries over the cleaned order facts. The [evaluation log](validation/README.md#numeric-and-language-audit) preserves both sets of first attempts. The updated planner combines Boolean numeric predicates over disjoint price intervals or active-buyer counts. No new model training was used. The published aggregates cannot answer arbitrary joint conditions.

### Native planner review

A real browser model proposed order count for “mean checkout spend in Mumbai”. Both computations were valid, but one measured transactions and the other measured rupees per order. The first design checked query syntax without independently verifying that distinction. The revised interaction asks the model to classify the measure and checks it against the compiler and a limited set of safe interpretations. The model cannot rewrite filters. A conflicting response is rejected. Automated tests deliberately supply wrong labels, which checks rejection behavior but cannot measure real inference accuracy.

A separate browser review found repeated staffing tables after successive builds. Nested HTML had been replaced only up to the first closing div. Explicit boundaries and repeated-render tests now check that the dashboard contains one generated section.
