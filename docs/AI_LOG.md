# AI log

Kept during the build as raw material for M7. Only things that actually happened go here. AI tool: Claude Code.

## Where AI helped
- Profiled the raw files and found that duplicates cross the two source systems.
- Wrote the SQL pipeline, the 12 queries and the tests.

## How it was checked
- The answers were computed in SQLite, then DuckDB, then pandas in the test suite. All three agree.
- The row waterfall must reconcile at every step, or the tests fail.
- A test removes one store-night's orders and confirms its Rs 2,300 cost is still charged.

## Where AI was wrong
| When | What happened | How it was caught | Fix |
|---|---|---|---|
| Profiling | A query used a `night` column that did not exist on that table, and the script stopped before the later checks | The run failed with an error | Reran the missed checks |
| Pipeline | The SQL loader treated the `$` in the regex `-R$` as a template placeholder | The first build failed | Plain text replacement of `${raw}` |

Both were loud errors. Quiet mistakes in reasoning matter more and will be added if they come up.

Limit: the same AI wrote all three calculations, so they catch coding slips, not a shared misreading of a definition. The definitions still need a human check against `questions.md`.
