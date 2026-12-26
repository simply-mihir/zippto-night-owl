# Runtime and trust boundaries

## Public dashboard

GitHub Pages serves the dashboard and calculator in one versioned release. Essential queries run directly over the embedded aggregates. The store drill-down loads separately. Weekly experiment intervals, daytime cohorts, staffing scenarios and SQL are available without a Python session. The extended Streamlit view still starts stlite on demand.

## Optional local generation

Open **Draft a question with local AI** after typing a single question. Transformers.js 3.8.1 runs [Qwen2.5 0.5B Instruct](https://huggingface.co/onnx-community/Qwen2.5-0.5B-Instruct/tree/22942cb7d7ba4cc81bb4673549ca4d4614469b5e) with ONNX Runtime WASM and 4-bit weights in a dedicated worker. This is a pretrained model with a closed set of metric labels. The separately trained intent classifier remains in extended chat.

Explicit measurements bypass inference. The model can suggest only the measure. The local parser keeps control of filters and grouping. The worker receives one question and the allowed field vocabulary. It downloads third-party runtime and model files on request. No inference service receives the question. Use a desktop browser with sufficient free memory and bandwidth. Unloading stops the worker. Browser caches can retain downloaded files.

The calculator accepts a closed set of metric, city, period, week, arm, outcome and grouping values. It rejects unsupported combinations. A valid plan can still miss a condition. The user sees the original and proposed scope, edits the draft and submits it separately. The model cannot submit SQL or supply numeric answers. Drafts start a new conversation. The ordinary Ask button remains available even if inference times out.

Calendar unions count overlapping orders once. Late-order GMV uses pooled city, week, period and lateness bands with at least five orders. A sum is returned only if entire eligible bands account for every matching order. No proportional allocation is used.

## Server-hosted Streamlit

Build from the repository root. The container runs as an unprivileged user. Its build context excludes raw data, Git history and secrets. It uses native DuckDB and Node for the shared planner. The local AI drafting UI belongs to the Pages frontend.

```sh
docker build -t zippto .
docker run --rm -p 127.0.0.1:8501:8501 zippto
```

Open http://localhost:8501 and check /_stcore/health. For a managed host, route TLS and WebSockets to port 8501 with session affinity and keep one instance warm to avoid scale-to-zero cold starts. A container build alone does not create a public server endpoint.
