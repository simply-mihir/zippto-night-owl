# AI use and analytical review

[Operating review](../report/zippto_report.pdf) · [Verification procedure](PLAN.md) · [Evaluation records](validation/README.md)

## Scope of assistance

Claude Code assisted with data profiling, SQL, statistical routines, dashboard implementation, tests and report drafting. Codex reviewed calculations against the supplied archive, investigated discrepancies, helped fine-tune the intent classifier and tested the deployed dashboard.

The business recommendation depends on three decisions that require explicit judgment. The base margin follows the cost sheet. The trial scenarios include a separate refund sensitivity. The randomized comparison identifies the effect of the fee offer because both groups received overnight access.

## Material error identified during review

**A forecast reversed the sign of Bengaluru’s contribution.** An early implementation projected an approximately ₹77,000 loss over four weeks if everybody paid the delivery fee. The separate city margin analysis implied a gain under that policy.

The forecast selected pandas columns with `[False, True]`. Pandas interpreted the values as a Boolean mask. The forecast therefore applied the free-delivery margin of roughly ₹38 per order to the paid scenario, where the applicable margin was about ₹62. The code ran without raising an exception.

Selecting the assignment columns by name changed the estimate to an approximately **₹33,000 gain**. A shape check and a [cross-check against the margin analysis](../tests/test_analyses.py) now guard this calculation. The change corrected a scenario estimate. Realized future demand remains unknown.

## Additional findings

| Area | Finding | Review action |
|---|---|---|
| Store coverage | An early recommendation assumed every operating city required four stores. | Evaluate one to four locations per city. Report contribution at different demand-transfer and rider-cost assumptions. |
| Randomization | Mean account age differed by about three days. The Holm-adjusted p-value was 0.04. | Show the imbalance and compare estimates adjusted for city, prior orders and account age. |
| Chat interpretation | An early query returned 29,343 orders when the requested quantity was the 16.89% night share. | Test the numerator, reference population and units separately. |
| Native model | The model interpreted “mean checkout spend in Mumbai” as order count. | Restrict the model to a measure selection. Validate against the question and show the scope before execution. |
| Publishing | A partial replacement of nested HTML repeated the forecast after successive builds. | Use explicit section boundaries and require identical output after a second render. |

## Verification controls

| Control | Evidence | Limitation |
|---|---|---|
| Source reconciliation | [Cleaning record](../report/data_quality.md) and [SQL transformations](../sql/) | A record can have multiple issues. Sequential removals and raw issue counts differ. |
| Independent calculation | [Standard-library verifier](../tests/verify_answers.py) recomputes all 12 answers from the raw files. | Separate implementations can share a mistaken interpretation of the brief. |
| Experiment checks | [Balance, confidence intervals and randomization checks](../report/experiment.md) | Assignment does not isolate the value of overnight access itself. |
| Forecast validation | [Rolling 28-night checks](../report/tables/forecast_rolling.csv) and [weekly checks](../report/tables/forecast_weekly.csv) | Overlapping targets limit evidence about future coverage. |
| Release verification | [Artifact comparisons](../tests/verify_artifacts.py), [PDF tests](../tests/test_report.py) and [planner tests](../tests/test_local_plan.py) | Automated model doubles test rejection rules. Live inference requires a compatible browser. |

## Live model observations

The [on-device planner](../app/local-plan.js) selects one of eight measures or abstains. The [calculator](../app/semantic.js) applies the filters, resolves follow-ups and calculates the result. The separate [BERT classifier](../app/model/README.md) assists with short metric phrases.

A manual Chrome review of revision `8ab9d1d` exercised eight prompts. Of seven analytical requests, three produced accepted native proposals and two more received correct calculator results after the model declined. Two required clarification. The remaining request asked for UPI usage, which the dataset cannot establish.

| Example | Observed outcome |
|---|---|
| Holdout night AOV in Hyderabad, week 11, followed by a move to Bengaluru two weeks later | The model-backed results were ₹475.31 and ₹461.06. The follow-up retained the control group. |
| City losing the most per overnight order in week 10 | The model declined. The calculator identified Hyderabad at −₹48.15 per order. |
| Percentage of Gurugram overnight GMV “given back” in week 14 | The wording required clarification. The explicit refund-rate query gives 3.35%. |
| Mumbai buyers who “came back for seconds” in week 12 | The distinction between exactly two and at least two purchases required clarification. |

This small, deliberately challenging sample describes behavior on one device. It does not establish accuracy across browsers or prove that the model improved the calculator. Historical first attempts and regression replays are recorded separately in the [validation notes](validation/README.md). The [development log](https://github.com/simply-mihir/zippto-night-owl/blob/8ab9d1d/docs/AI_LOG.md) retains earlier investigations.
