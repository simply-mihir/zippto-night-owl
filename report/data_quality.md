# Data quality and reconciliation

[Operating review](https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf) · [Results and SQL](https://github.com/simply-mihir/zippto-night-owl/blob/main/report/answer_table.md) · [Cleaning rules](https://github.com/simply-mihir/zippto-night-owl/blob/main/sql/02_clean.sql)

The reconciliation applies exclusions in sequence. The exception register counts each issue independently, so a raw row can appear more than once.

## Row waterfall

| Step | Action | Rows removed | Rows remaining |
| --- | --- | --- | --- |
| 1 | Raw rows | 0 | 340,249 |
| 2 | Remove duplicate rows | 3,702 | 336,547 |
| 3 | Remove test orders | 900 | 335,647 |
| 4 | Move refund rows to parent | 10,005 | 325,642 |
| 5 | Exclude cancelled orders | 8,661 | 316,981 |

## Issues and corrections

| Issue | Rows before | Rows after | Fix |
| --- | --- | --- | --- |
| UTC timestamps | 102224 | 0 | Add 5h30m where the timestamp ends in Z |
| Duplicate rows | 3702 | 0 | Keep one row per order_id (only 1,133 are exact copies) |
| Non-standard city spelling | 102359 | 0 | Take city from stores.csv |
| Refund rows (negative GMV) | 10128 | 0 | Strip -R and join to the parent order |
| Test orders | 917 | 0 | Drop is_test rows |
| Cancelled orders | 8793 | 0 | Exclude from delivered metrics |

## Impact on reported metrics

| Mistake | Number affected | With mistake | Correct |
| --- | --- | --- | --- |
| Leave UTC times as they are | Night orders since launch | 23876 | 29343 |
| Remove no duplicates | Delivered orders | 320442 | 316981 |
| Remove only exact-copy duplicates | Delivered orders | 319394 | 316981 |
| Keep test orders | Delivered orders | 317851 | 316981 |
| Count cancelled orders | Delivered orders | 325642 | 316981 |
| Keep raw city spellings | Number of cities | 13 | 4 |
| Join refunds without removing -R | Refunds matched to an order | 0 | 10005 |
| Date refunds by their own time | Night refund rate % | 3.71 | 2.72 |

## Boundary audit

| Nights missed | False nights | Refunds after period | Empty store nights |
| --- | --- | --- | --- |
| 8,769 | 3,302 | 36 | 0 |

## Integrity checks

| Check name | Rows found |
| --- | --- |
| Refund without a delivered parent order | 0 |
| Refund larger than its order | 0 |
| Zero or negative GMV on a delivered order | 0 |
| Discount larger than GMV, or negative | 0 |
| Delivered order with no valid delivery time | 0 |
| Customer city differs from store city | 0 |
| Order placed before the customer signed up | 0 |
| Night order before launch or at a day-only store | 0 |
| Night fee that does not match the experiment group | 0 |
| Customer assigned to more than one group | 0 |
| Delivered order with missing or mismatched rider | 0 |
| Invalid or missing experiment assignment | 0 |
| Missing order dimension, promise or rider cost | 0 |
| Refund with invalid sign or parent details | 0 |

The first two boundary counts compare delivered orders with and without UTC conversion. Keep refunds posted after 22 November when their delivered parent falls in scope. The store calendar charges every enabled store even on empty nights.
