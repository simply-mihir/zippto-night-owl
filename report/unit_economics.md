# Contribution by city and time of day

[Operating review](https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf) · [CFO memo](https://simply-mihir.github.io/zippto-night-owl/report/cfo_memo.pdf) · [Results and SQL](https://github.com/simply-mihir/zippto-night-owl/blob/main/report/answer_table.md) · [Source tables](https://github.com/simply-mihir/zippto-night-owl/tree/main/report/tables/)

**Scope**  28 September–22 November 2026 · Four cities · IST · INR unless indicated.

**Overnight delivery loses ₹21.52 per order.** All four cities generate positive contribution before the nightly store charge. The tables below isolate the cost of keeping each location open.

## Contribution bridge per delivered order

| Step | INR per order |
| --- | --- |
| Day margin per order | +97.17 |
| Smaller baskets | -22.05 |
| Discounts | +0.20 |
| Delivery fee | -3.42 |
| Rider cost | -23.19 |
| Night store cost | -70.23 |
| Night margin per order | -21.52 |

## Store-nights that covered their own cost

| City | Store-nights | Average orders | Profitable | Profitable % | 8-week margin |
| --- | --- | --- | --- | --- | --- |
| Bengaluru | 224 | 44.96 | 98 | 43.8 | -17,816 |
| Mumbai | 224 | 40.06 | 42 | 18.8 | -84,422 |
| Hyderabad | 224 | 22.59 | 1 | 0.4 | -263,896 |
| Gurugram | 224 | 23.39 | 0 | 0.0 | -265,380 |

## If one fee policy applied to everyone

| Scenario | City | Orders per store-night | Break-even | Margin per order | 95% low | 95% high | After refunds | 95% low  | 95% high  |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Everyone pays Rs 25 | Bengaluru | 42.64 | 37.20 | 7.90 | 4.67 | 10.90 | 4.88 | 1.54 | 7.83 |
| Everyone pays Rs 25 | Mumbai | 36.70 | 37.14 | -0.7403 | -5.03 | 2.80 | -3.71 | -7.99 | -0.1744 |
| Everyone pays Rs 25 | Hyderabad | 21.47 | 36.35 | -43.85 | -52.22 | -36.56 | -46.02 | -54.24 | -38.86 |
| Everyone pays Rs 25 | Gurugram | 21.10 | 37.66 | -47.92 | -56.63 | -40.53 | -50.94 | -59.55 | -43.53 |
| Everyone gets free delivery | Bengaluru | 47.22 | 59.94 | -10.33 | -13.27 | -7.67 | -13.18 | -16.13 | -10.46 |
| Everyone gets free delivery | Mumbai | 43.35 | 63.07 | -16.59 | -19.86 | -13.69 | -19.49 | -22.73 | -16.57 |
| Everyone gets free delivery | Gurugram | 25.72 | 63.03 | -52.94 | -59.71 | -46.50 | -55.62 | -62.38 | -49.19 |
| Everyone gets free delivery | Hyderabad | 23.72 | 61.65 | -59.66 | -67.80 | -52.87 | -62.51 | -70.48 | -55.64 |

- Bengaluru is profitable at the paid fee: +7.90 per order (4.67 to 10.90), and still +4.88 after refunds.
- Mumbai is too close to call: -0.74 (-5.03 to 2.80). It leans to a loss after refunds (-3.71).
- Gurugram and Hyderabad lose money under either policy.
- Assumption: users who had free delivery would behave like the control group once charged.

## NIGHT15 discount sensitivity

- 18% of paid night orders use it. Their baskets are no bigger: Rs 476 against Rs 474 (95% range of the difference -8 to 11).
- Ending it would save up to Rs 65,919 over 8 weeks if everyone pays the fee and no orders are lost. The saving is gone if 20% of promo orders disappear.
- Promo use was not random, so test it before ending it. It is not counted in the plan's value.

Test whether fewer stores can cover demand in each city. See [the decision](decision.md).

### Service performance at a common ten-minute threshold

The promise allows 15 minutes at night and 10 by day. Q5 uses those promises. The common target below compares speed directly. Refund incidence counts affected orders once, while Q9 weights by GMV.

| Period | Orders | Met promise | Within 10 min | Within 10 min % | Refunded orders | Affected % |
| --- | --- | --- | --- | --- | --- | --- |
| Day | 144,383 | 96,136 | 96,136 | 66.58 | 4,320 | 2.99 |
| Night | 29,343 | 23,566 | 8,319 | 28.35 | 1,357 | 4.62 |

## Full build-up by city and hour band

Every figure is INR per order. Net revenue = 22% x (GMV - discount) + delivery fee. Margin = net revenue - rider - packaging - store.

| Hour band | City | Orders | GMV | Discount | Fee | Net revenue | Rider | Packaging | Store | Margin | Refund leakage |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 00-04 Night | Bengaluru | 10,070 | 477.32 | 10.74 | 11.75 | 114.39 | 58.00 | 7.00 | 51.16 | -1.77 | 2.92 |
| 00-04 Night | Gurugram | 5,239 | 471.39 | 10.92 | 11.38 | 112.68 | 58.00 | 7.00 | 98.34 | -50.65 | 2.83 |
| 00-04 Night | Hyderabad | 5,061 | 478.21 | 11.08 | 11.89 | 114.65 | 58.00 | 7.00 | 101.80 | -52.14 | 2.53 |
| 00-04 Night | Mumbai | 8,973 | 472.94 | 10.77 | 11.33 | 113.01 | 58.00 | 7.00 | 57.42 | -9.41 | 2.93 |
| 06-11 Morning | Bengaluru | 7,296 | 575.35 | 11.30 | 15.00 | 139.09 | 34.00 | 7.00 | 0.00 | 98.09 | 2.45 |
| 06-11 Morning | Gurugram | 3,854 | 573.41 | 11.56 | 15.00 | 138.61 | 34.00 | 7.00 | 0.00 | 97.61 | 2.61 |
| 06-11 Morning | Hyderabad | 3,945 | 571.09 | 12.07 | 15.00 | 137.98 | 34.00 | 7.00 | 0.00 | 96.98 | 2.50 |
| 06-11 Morning | Mumbai | 6,687 | 573.90 | 11.93 | 15.00 | 138.63 | 34.00 | 7.00 | 0.00 | 97.63 | 2.22 |
| 11-16 Afternoon | Bengaluru | 13,174 | 580.21 | 12.17 | 15.00 | 139.97 | 34.00 | 7.00 | 0.00 | 98.97 | 2.27 |
| 11-16 Afternoon | Gurugram | 7,038 | 580.34 | 11.91 | 15.00 | 140.06 | 34.00 | 7.00 | 0.00 | 99.06 | 2.40 |
| 11-16 Afternoon | Hyderabad | 7,013 | 573.99 | 11.39 | 15.00 | 138.77 | 34.00 | 7.00 | 0.00 | 97.77 | 2.26 |
| 11-16 Afternoon | Mumbai | 12,042 | 576.54 | 11.50 | 15.00 | 139.31 | 34.00 | 7.00 | 0.00 | 98.31 | 2.46 |
| 16-22 Evening | Bengaluru | 23,252 | 571.70 | 11.49 | 15.00 | 138.25 | 34.00 | 7.00 | 0.00 | 97.25 | 2.28 |
| 16-22 Evening | Gurugram | 12,267 | 577.48 | 12.13 | 15.00 | 139.38 | 34.00 | 7.00 | 0.00 | 98.38 | 2.16 |
| 16-22 Evening | Hyderabad | 12,067 | 575.78 | 11.97 | 15.00 | 139.04 | 34.00 | 7.00 | 0.00 | 98.04 | 2.13 |
| 16-22 Evening | Mumbai | 21,092 | 574.14 | 11.56 | 15.00 | 138.77 | 34.00 | 7.00 | 0.00 | 97.77 | 2.21 |
| 22-24 Late evening | Bengaluru | 4,957 | 570.44 | 12.02 | 15.00 | 137.85 | 42.00 | 7.00 | 0.00 | 88.85 | 2.37 |
| 22-24 Late evening | Gurugram | 2,611 | 575.90 | 11.07 | 15.00 | 139.26 | 42.00 | 7.00 | 0.00 | 90.26 | 2.02 |
| 22-24 Late evening | Hyderabad | 2,556 | 581.59 | 11.73 | 15.00 | 140.37 | 42.00 | 7.00 | 0.00 | 91.37 | 2.20 |
| 22-24 Late evening | Mumbai | 4,532 | 577.30 | 11.82 | 15.00 | 139.41 | 42.00 | 7.00 | 0.00 | 90.41 | 2.56 |

Every day band is profitable in every city. Every city loses money at night. No orders fall between 04:00 and 06:00.
