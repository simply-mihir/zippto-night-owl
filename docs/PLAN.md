# Reproducing the operating review

[Overview](../README.md) · [Published results](../report/answer_table.md) · [Dashboard architecture](runtime.md)

## Inputs and environment

Use Python 3.12, Node.js 22 or later and the original [Zippto Night Owl v1.1 archive](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip). The importer checks the archive digest. Run the commands below from the repository root in a POSIX shell.

The [public dashboard](https://zippto-night-owl-mihir.streamlit.app/) requires no local installation. For a local Streamlit session using the published aggregates, install the dependencies and run the app directly.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run app/streamlit_app.py
```

## Rebuild from source

Replace the archive path with the local download location. These commands regenerate the warehouse, published tables and PDFs.

```bash
export PYTHONPATH=src
.venv/bin/python -m zippto.download /path/to/zippto_night_owl_v1.1.zip
.venv/bin/python -m zippto.pipeline
.venv/bin/python -m zippto.analyse
.venv/bin/python -m zippto.report_pdf
```

| Stage | Source | Output and control |
|---|---|---|
| Normalize | [Staging](../sql/01_staging.sql) and [cleaning](../sql/02_clean.sql) | Convert UTC to IST, standardize cities and reconcile records before aggregation. |
| Model | [Analytical tables](../sql/03_marts.sql) | One row per delivered order and one row per eligible store-night. |
| Reconcile | [Business queries](../sql/answers/) | Compare all twelve results with an independent raw-file calculation. |
| Estimate | [Analysis modules](../src/zippto/) | Experiment effects, cost scenarios, buyer cohorts and forecast backtests. |
| Publish | [PDF generator](../src/zippto/report_pdf.py) | A one-page memo and an operating review with a SQL appendix. |

## Verification

```bash
.venv/bin/python tests/verify_answers.py
.venv/bin/python tests/verify_artifacts.py
.venv/bin/python -m pytest -q
```

The artifact check compares rebuilt outputs with the committed revision. Run it against the revision under review. PDF comparisons use extracted text by page. Review charts, pagination and links visually after any layout change.

The [GitHub workflow](../.github/workflows/tests.yml) checks the published aggregates in one job. A second job imports the verified archive into a temporary runner and performs a full rebuild. Tests requiring the archive are skipped in the aggregate-only job.

## Dashboard releases

After updating browser assets or the published data they reference, run the release generator twice. The second build must leave both files unchanged.

```bash
PYTHONPATH=src .venv/bin/python -m zippto.release
shasum .github/fixtures/browser.html browser-text.json
PYTHONPATH=src .venv/bin/python -m zippto.release
shasum .github/fixtures/browser.html browser-text.json
```

Check the [archived browser fixture](../.github/fixtures/browser.html) and browser bundle together. Confirm one forecast panel, one staffing table and working PDF links. Keep the raw archive, local warehouse and credentials out of release files.

## Prospective forecast evaluation

The first independent 28-night evaluation covers 23 November–20 December 2026. Use a CSV with one row per city per IST date, including zero-order nights.

| Field | Required value |
|---|---|
| `date_ist` | Calendar date in YYYY-MM-DD format |
| `city` | One of the four study cities |
| `policy` | `original_assignment` |
| `open_stores` | 4 |
| `delivered_night_orders` | Non-negative integer |

```bash
PYTHONPATH=src .venv/bin/python -m zippto.prospective actuals.csv
```

The [scorer](../src/zippto/prospective.py) checks completeness and policy consistency. Use `--extend` with cumulative observations for subsequent windows. The supplied archive ends on 22 November, so no prospective results are claimed.
