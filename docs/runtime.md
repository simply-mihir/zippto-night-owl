# Runtime and trust boundaries

## Public dashboard

[Streamlit Community Cloud](https://zippto-night-owl-mihir.streamlit.app/) serves the app from `main` and `app/streamlit_app.py`. It reads published aggregates. Questions run on the server with Node.js and Python. GitHub Pages redirects the root address and still hosts the PDF reports. The browser-only edition is retained as a regression fixture.

## Archived browser edition · on-device query review

The [native planner](../app/local-plan.js) runs only when requested. The shared calculator first resolves the previous question and computes any supported result. Chrome receives the resolved question and selects an order count, gross GMV, net GMV, AOV, contribution per order, refund rate, repeat rate, on-time rate or an abstention.

A compiled query must agree with the proposed measure. For simpler unresolved requests, the planner checks the remaining vocabulary and the explicit filters before allowing a proposal. The user reviews the scope. No generated SQL is accepted.

A first use can require a model download. Initialization runs in the background for up to two minutes, with a separate 20-second limit for classification. Unsupported browsers and declined proposals retain the calculator or draft tools. See the [observed limitations](AI_LOG.md#live-model-observations).

## Local intent classification

Explicit measures use the calculator directly. When Ask cannot resolve a measure, it can offer a draft for review. Both Ask and the separate Draft control use the same [fine-tuned BERT checkpoint](../app/model/README.md) as Streamlit. It downloads about 781 KiB from this site on the first eligible request and verifies the SHA-256 digest before decoding the pinned NumPy archive. Browser inference uses typed arrays and native decompression. No external model service, CDN runtime or API key is needed for drafting.

The worker sees only a metric phrase. The parser handles the scope and rejects unsupported words, conflicting fields and missing business evidence. The score threshold is 0.90, an uncalibrated classifier score. Low-confidence or unsupported phrases receive no draft. Ambiguous sales requests require a choice between gross and net GMV. The model classifies metric phrases. It does not generate SQL or numbers.

The calculator accepts a closed set of metric, city, period, week, arm, outcome and grouping values. It rejects unsupported combinations. A valid plan can still miss a condition. The user sees the original and proposed scope, edits the draft and submits it separately. The model cannot submit SQL or supply numeric answers. Drafts start a new conversation. The ordinary Ask button remains available even if inference times out.

Calendar unions count overlapping orders once. Late-order GMV uses pooled city, week, period and lateness bands with at least five orders. A sum is returned only if entire eligible bands account for every matching order. No proportional allocation is used.

## Time, ranking and policy questions

Clock ranges use IST and exclude the ending minute. A range spanning midnight selects minutes on either side of midnight on the specified order dates. Separate weekly histograms support minute windows with lateness and refund flags, or calendar days with whole-hour counts. Combining weekdays with minutes would require a finer data release. No inference fills missing cells.

Rankings default to descending numeric order. Ask for ascending order to reverse the list. “Best” and “worst” use the direction of the selected measure. A loss per order is displayed as signed contribution.

Experiment windows use all randomized users. A forecast under a specified fee uses the published network scenario, reports the model interval and states the exact 28-night horizon. A calendar month and a four-week forecast can differ.

## Server-hosted Streamlit

Build from the repository root. The container runs as an unprivileged user. Its build context excludes raw data, Git history and secrets. It uses native DuckDB and Node for the shared planner. The local AI drafting UI belongs to the Pages frontend.

```sh
docker build -t zippto .
docker run --rm -p 127.0.0.1:8501:8501 zippto
```

Open http://localhost:8501 and check /_stcore/health. For a managed host, route TLS and WebSockets to port 8501 with session affinity and keep one instance warm to avoid scale-to-zero cold starts. A container build alone does not create a public server endpoint.


[Deploy the Docker service on Render](https://render.com/deploy?repo=https://github.com/simply-mihir/zippto-night-owl) using the repository blueprint. This opens hosting setup and requires an authorized account. The free instance can sleep. Keep the Pages dashboard as the submission entry point.

## Interpreting business questions

The shared planner binds comparison direction, basket units, price operators and fee policies before evaluating filters. The policy route checks remaining words against the published scenario scope. Unsupported horizons and subgroups need clarification.

For “how much of GMV was refunded”, the calculator reports both refunded rupees and their share of gross GMV. For a typical checkout value, it reports the mean and median when the requested selection has a published percentile. It never averages weekly medians to produce a missing period median. The [scope tests](../tests/test_semantic_roles.py) compare both measures with order-level SQL.

### Denominators and conversation state

Net revenue, refunded GMV and delivery fees can be divided by delivered orders or distinct active buyers. Both operands use the same city, period, assignment and week selection. Ranking uses the unrounded quotient within each group. An active buyer has a delivery in that selection. This differs from an assigned experiment user, who may have no orders.

A follow-up can move an explicit week forward or backward by a specified number of weeks while changing city or group. Requests outside the observed weeks are declined. In the fee experiment, frequency means night orders per assigned user. The opening and closing fortnight results apply to the network.
