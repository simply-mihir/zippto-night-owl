# Zippto Night Owl

Should Zippto keep midnight-to-4 AM delivery, and should it be free? This repo cleans 16 weeks of orders, builds the unit economics and reads out the free-delivery experiment.

## Results so far

- [Answer table](report/answer_table.md): the 12 questions, each with its query
- [Decision](report/decision.md): what each option is worth, how many night stores to run, stop rules and risks
- [Data quality](report/data_quality.md): issues, rows affected, fixes, the row waterfall and what each mistake would have done
- [Unit economics](report/unit_economics.md): why nights lose money, break-even and fee scenarios ([build-up by city and hour band](report/unit_economics.csv))
- [Experiment readout](report/experiment.md): free delivery versus control
- [Bonus](report/bonus.md): daytime ordering and the 4-week night forecast, with and without the store plan
- [Plan](docs/PLAN.md) and [AI log](docs/AI_LOG.md)

- **[Live dashboard and "ask the data" chat](https://zippto-night-owl-mihir.streamlit.app)**

Still to come: report and CFO memo.

## Reproduce

Needs Python 3.12. Run from the repo root.

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
PYTHONPATH=src .venv/bin/python -m zippto.download
```

```bash
PYTHONPATH=src .venv/bin/python -m zippto.pipeline
```

```bash
PYTHONPATH=src .venv/bin/python -m zippto.analyse
```

```bash
.venv/bin/python -m pytest
```

The download step checks the dataset's SHA-256. The tests recompute all 12 answers in pandas, separately from the SQL. GitHub runs the same steps on every push ([workflow](.github/workflows/tests.yml)).

## Run the dashboard

The app reads small files in `app/data`, so it does not need the raw download.

```bash
.venv/bin/streamlit run app/streamlit_app.py
```

The dashboard and the chat share one set of metric definitions, `app/metrics.py`, which the tests compare with the answer table. The chat uses fixed rules, not a language model: it needs no API key, shows its SQL, and refuses a question if it does not recognise a word.

## Layout

| Path | Contents |
|---|---|
| `sql/01_staging.sql` | Typed raw tables, no rows dropped |
| `sql/02_clean.sql` | IST timestamps, canonical city, one row per order |
| `sql/03_marts.sql` | Order fact, store-night fact, unit economics, data quality |
| `sql/answers/` | One query per business question |
| `src/zippto/` | Download, pipeline and analyses |
| `app/` | Streamlit dashboard, chat and the data files they read |
| `report/tables/` | Analysis results as CSV and JSON |
| `tests/` | Data checks, answer checks, margin checks, statistical checks, app checks |
