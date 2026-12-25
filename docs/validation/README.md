# Testing the opening calculator

The browser computes from aggregate counts and sums. Order value comparisons support ₹100 through ₹1,500 at ₹50 steps. An equality count keeps “more than” separate from “at least”. Disjoint cells encode timing, discounts, fee and refund state. For shares, the reference set is filtered first and the selected set is evaluated within it. Buyer intersections use counts prepared before customer keys are removed. No user text is passed to SQL.

## First attempts

| Set | Correct | Declined | Wrong number | Correct among answers |
| --- | ---: | ---: | ---: | ---: |
| [200 individually written questions](field-first.json) | 163 (81.5%) | 34 | 3 | 98.2% |
| [200 generated combinations](transfer-first.json) | 188 (94%) | 12 | 0 | 100% |

Codex authored both sets. First the parser was frozen, then the first questions and independent SQL expectations were written. The three incorrect answers counted buyers when an experiment group qualified an order count. The parser was corrected and frozen again. The second set used 50 additional sentence patterns with four city, week, arm or period variations each. Its 12 declines came from three patterns involving a missed deadline, a difference between weeks and a range with the word “week” at both ends.

The wording was checked for exact overlap after removing punctuation and spacing against existing tracked text and available earlier probes. The two sets share business concepts and similar constructions with development tests. The generated variations are correlated. Neither sample represents an external blind review or guarantees performance on arbitrary English.

## Replication

[SQL evaluation](../../tests/field_eval.py) runs the JavaScript module in Node.js and compares answers with a separate DuckDB calculation on delivered orders. It also checks the numerator and denominator for conditional shares and the winning city for rankings. The SQL inputs are source-controlled predicates. The first-attempt JSON files retain the original assistant headline and scoring outcome. Both sets were subsequently used to improve the implementation and now function as regression tests. The tests exercise the calculator in the opening page. Streamlit uses a separate Python planner with a locally fine-tuned classifier for additional requests.

| Fingerprint (SHA-256) | First set | Generated set |
| --- | --- | --- |
| Parser at freeze | afc495ed028e7deb9cfc2bcf1ebc47a4dfea2096e268c171509e82e1ebf75899 | d8276998b9f8561e6bd56620d36902423191c5fb0705c2c5bc32e67792c192d4 |
| Question bank | de2845536065db5226d0d7d30d5d7738129d439eaee5c8b762317d67533aaf75 | 8dc984100bd8fe50888f0a3891deea163628f385feff4d8bf847f39ec8cd1334 |

With Node.js 22+, Python dependencies and the original archive imported, run from the repository root.

```sh
PYTHONPATH=src python -m pytest -q tests/test_instant.py
```

The current release replays all 400 questions plus 120 earlier clause tests against SQL. The 12 prior live-audit prompts also run in the opening calculator, Streamlit with DuckDB and its browser adapter. Unsupported conditions are tested separately. The engine can still misunderstand uncommon phrasing, and a simpler suggested question can omit constraints. Review its wording and the displayed scope before relying on an answer.

## Measuring startup

Expand **How to check an answer**. The page shows elapsed time from navigation to initialization of the dashboard and calculator, then the time spent computing and displaying the most recent result in the DOM. These times exclude painting and user input. The optional Streamlit workspace downloads a separate Python runtime and may take longer. The store table loads independently.
