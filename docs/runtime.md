# Runtime and trust boundaries

## Public dashboard

GitHub Pages serves the dashboard and calculator in one versioned release. Essential queries run directly over the embedded aggregates. The store drill-down loads separately. Weekly experiment intervals, daytime cohorts, staffing scenarios and SQL are available without a Python session. The extended Streamlit view still starts stlite on demand.

## Local intent classification

Explicit measures use the calculator directly. The optional drafting worker uses the same [fine-tuned BERT checkpoint](../app/model/README.md) as Streamlit. It downloads about 781 KiB from this site on the first eligible request and verifies the SHA-256 digest before decoding the pinned NumPy archive. Browser inference uses typed arrays and native decompression. No external model service, CDN runtime or API key is needed for drafting.

The worker sees only a metric phrase. The parser handles the scope and rejects unsupported words, conflicting fields and missing business evidence. The score threshold is 0.90, an uncalibrated classifier score. Low-confidence or unsupported phrases receive no draft. Ambiguous sales requests require a choice between gross and net GMV. The model is a classifier, not a general conversational generator.

The calculator accepts a closed set of metric, city, period, week, arm, outcome and grouping values. It rejects unsupported combinations. A valid plan can still miss a condition. The user sees the original and proposed scope, edits the draft and submits it separately. The model cannot submit SQL or supply numeric answers. Drafts start a new conversation. The ordinary Ask button remains available even if inference times out.

Calendar unions count overlapping orders once. Late-order GMV uses pooled city, week, period and lateness bands with at least five orders. A sum is returned only if entire eligible bands account for every matching order. No proportional allocation is used.

## Server-hosted Streamlit

Build from the repository root. The container runs as an unprivileged user. Its build context excludes raw data, Git history and secrets. It uses native DuckDB and Node for the shared planner. The local AI drafting UI belongs to the Pages frontend.

```sh
docker build -t zippto .
docker run --rm -p 127.0.0.1:8501:8501 zippto
```

Open http://localhost:8501 and check /_stcore/health. For a managed host, route TLS and WebSockets to port 8501 with session affinity and keep one instance warm to avoid scale-to-zero cold starts. A container build alone does not create a public server endpoint.


[Deploy the Docker service on Render](https://render.com/deploy?repo=https://github.com/simply-mihir/zippto-night-owl) using the repository blueprint. This opens hosting setup and requires an authorized account. The free instance can sleep. Keep the Pages dashboard as the submission entry point.
