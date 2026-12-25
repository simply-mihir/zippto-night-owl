# Testing the opening calculator

The browser computes from aggregate counts and sums. Order value comparisons use sparse rupee histograms for whole-rupee cutoffs. An equality count keeps “more than” separate from “at least”. Disjoint cells encode timing, discounts, fee and refund state. For shares, the reference set is filtered first and the selected set is evaluated within it. Buyer intersections use counts prepared before customer keys are removed. No user text is passed to SQL.

## Earlier first attempts

| Set | Correct | Declined | Wrong number | Correct among answers |
| --- | ---: | ---: | ---: | ---: |
| [200 individually written questions](field-first.json) | 163 (81.5%) | 34 | 3 | 98.2% |
| [200 generated combinations](transfer-first.json) | 188 (94%) | 12 | 0 | 100% |

Codex authored both sets. First the parser was frozen, then the first questions and independent SQL expectations were written. The three incorrect answers counted buyers when an experiment group qualified an order count. The parser was corrected and frozen again. The second set used 50 additional sentence patterns with four city, week, arm or period variations each. Its 12 declines came from three patterns involving a missed deadline, a difference between weeks and a range with the word “week” at both ends.

The wording was checked for exact overlap after removing punctuation and spacing against existing tracked text and available earlier probes. The two sets share business concepts and similar constructions with development tests. The generated variations are correlated. Neither sample represents an external blind review or guarantees performance on arbitrary English.

## Shared planner evaluation

The first set below contains 200 individually written questions over ten topics. It was authored after freezing the parser and before running it. Each subsequent set used new sentence structures and sampled dimensions. Cases are distinct after case, punctuation and spacing normalization against the earlier banks and tracked source. These are internal Codex-authored checks. A variant is correlated with others in its family. None is an estimate of accuracy over unrestricted business questions.

| First attempt | Correct | Declined | Wrong | What failed |
|---|---:|---:|---:|---|
| [200 individual prompts](blind-first.json) | 163 | 36 | 1 | The parser counted 1,330 buyers instead of 1,650 orders outside Gurugram when people in the treatment arm qualified the order count. It also declined unfamiliar comparison, price and buyer language. |
| [40 new patterns × 5](composition-first.json) | 190 | 10 | 0 | Assignment qualifiers after the verb and orders per active buyer |
| [25 new patterns × 8](sealed-first.json) | 192 | 8 | 0 | Number of purchases per assigned user |
| [20 new patterns × 10](final-first.json) | 190 | 10 | 0 | A leading experiment user group in a median delivery-time question |

These four runs used successive parser revisions. The first attempts are preserved. After diagnosis the sets became regression cases. SQL checks compare both sides of paired comparisons, gross-value percentiles via continuous interpolation, city winners, counts and ratio components. The Node harness executes the deployed module. Separate browser checks exercise the UI. The Python extension can resolve some shared-planner declines, so they measure the common path only.

| Set | Frozen module SHA-256 | Questions SHA-256 |
|---|---|---|
| [Individual](../../tests/fixtures/blind200.psv) | ba45eebeb2c53ea5c815181b8dff5724446e0fb31d58fc7847edbb1ab2bdbee1 | a9f4605dc3f40498af8fbacf61c8893edbdca135c1e611d45d0544bd332564e3 |
| [Compositions](../../tests/fixtures/composition200.psv) | 15ef47ad7bdacf074e488188e01119930f6cc0a24f76950c6a2ee9e9400864d4 | d614dd657992afba5f123577a774ff050f438b1145c1163d85e1a1a6e0e58e84 |
| [Combinations](../../tests/fixtures/sealed200.psv) | 63bfcf8ca0987df65966bc2d71a367f578685cd45c7d60cfef1a0aacd1314bc3 | 8e0224a58e48f411cdaeb39ac6c3c6015229280663a2f935c8a7278f48b1acb8 |
| [Final combinations](../../tests/fixtures/final200.psv) | 69a130b9364e535202f392af4cbffd05bc66c1087cd022259576a95be10412c5 | ba9658afbc65145c423aa272a2bcfc30800b31fbae0afce54f99f1add00c4eff |

## Replication

[SQL evaluation](../../tests/field_eval.py) runs the JavaScript module in Node.js and compares answers with a separate DuckDB calculation on delivered orders. It also checks the numerator and denominator for conditional shares and the winning city for rankings. The SQL inputs are source-controlled predicates. The first-attempt JSON files retain the original assistant headline and scoring outcome. Both sets were subsequently used to improve the implementation and now function as regression tests. The tests exercise the calculator in the opening page. Streamlit runs this exact module in its Pyodide worker or via Node on a local installation. The Python planner and a locally fine-tuned classifier extend it for additional requests.

| Fingerprint (SHA-256) | First set | Generated set |
| --- | --- | --- |
| Parser at freeze | afc495ed028e7deb9cfc2bcf1ebc47a4dfea2096e268c171509e82e1ebf75899 | d8276998b9f8561e6bd56620d36902423191c5fb0705c2c5bc32e67792c192d4 |
| Question bank | de2845536065db5226d0d7d30d5d7738129d439eaee5c8b762317d67533aaf75 | 8dc984100bd8fe50888f0a3891deea163628f385feff4d8bf847f39ec8cd1334 |

With Node.js 22+, Python dependencies and the original archive imported, run from the repository root.

```sh
PYTHONPATH=src python -m pytest -q tests/test_instant.py
```

The current release replays all 1,200 questions plus 120 earlier clause tests against SQL. The 12 prior live-audit prompts also run in the opening calculator, Streamlit with DuckDB and its browser adapter. Unsupported conditions are tested separately. The engine can still misunderstand uncommon phrasing, and a simpler suggested question can omit constraints. Review its wording and the displayed scope before relying on an answer.

## Measuring startup

Expand **How to check an answer**. The page shows elapsed time from navigation to initialization of the dashboard and calculator, then the time spent computing and displaying the most recent result in the DOM. These times exclude painting and user input. The optional Streamlit workspace downloads a separate Python runtime and may take longer. The store table loads independently.
