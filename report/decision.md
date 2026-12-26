# Overnight store coverage and pilot design

[Operating review](https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf) · [CFO memo](https://simply-mihir.github.io/zippto-night-owl/report/cfo_memo.pdf) · [Results and SQL](https://github.com/simply-mihir/zippto-night-owl/blob/main/report/answer_table.md) · [Source tables](https://github.com/simply-mihir/zippto-night-owl/tree/main/report/tables/)

**Scope**  28 September–22 November 2026 · Four cities · IST · INR unless indicated.

**Restore the ₹25 fee and authorize a four-week coverage trial.** Test three stores each in Bengaluru and Mumbai and two each in Hyderabad and Gurugram. Judge each city on its own contribution and service levels.

**Expansion threshold.** Transfer measures the share of orders from closed stores that remaining locations fulfil. Ten stores outperform six only above 81.3% common transfer at current rider cost, or 97.9% with Rs 5 extra per delivery. This compares the two trial cities together. Require each to cover its own cost. The thresholds assume all closed-store costs can be saved.

The eight-week scenarios deduct 22% of refunded GMV as a sensitivity. These are run rates, distinct from the four-week trial. The current 16 stores lose 714,893. Ten stores project 53,898 if half the closed stores' orders move to the open ones, and 326,779 if all do. Before refunds, the measure used in question 6, the range is 119,046 to 404,771.

## Four-week pilot exposure

Each city has 14 nights at four stores and 14 with reduced coverage. The baseline charges Rs 25 and keeps four stores in every city for 28 nights. Extra rider spend applies only on reduced nights. All figures include the refund sensitivity. A relative improvement can still leave a loss.

| Transfer % | Extra rider Rs | Baseline Rs | Pilot Rs | Change Rs |
| --- | --- | --- | --- | --- |
| 0.00 | 0 | -223,011 | -166,251 | 56,760 |
| 0.00 | 5 | -223,011 | -188,873 | 34,137 |
| 50.00 | 0 | -223,011 | -98,031 | 124,980 |
| 50.00 | 5 | -223,011 | -126,410 | 96,601 |
| 100.00 | 0 | -223,011 | -29,811 | 193,200 |
| 100.00 | 5 | -223,011 | -63,947 | 159,064 |

## Eight-week contribution by operating model

| Option | Night stores | Margin | 95% low | 95% high | If half the closed stores' orders are lost | After refunds | After refunds, half lost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Today: half free, all 16 stores | 16 | -631,513 | -666,990 | -594,805 | - | -714,893 | - |
| End free delivery, keep all 16 stores | 16 | -368,029 | -425,918 | -310,186 | - | -446,021 | - |
| Bengaluru and Mumbai only, 4 stores each | 8 | 69,344 | 22,611 | 112,992 | - | 16,110 | - |
| Bengaluru and Mumbai only, 3 stores each | 6 | 326,944 | 280,211 | 370,592 | 189,476 | 273,710 | 142,896 |
| Recommended: 3 + 3 stores, trial 2 + 2 | 10 | 404,771 | 346,882 | 462,614 | 119,046 | 326,779 | 53,898 |

Only the first row is what happened. The others assume everyone behaves like the control group, which paid Rs 25. The ranges cover sampling error, not that assumption.

## Sensitivity to rider cost and demand transfer

At 50% transfer, Bengaluru and Mumbai alone outperform the ten-store plan. Treat Hyderabad and Gurugram as time-limited tests. The six-store case assumes nights stop in those two cities and all night store costs there are avoidable. Zero stores everywhere gives zero direct night contribution if every cost is avoidable. The impact on daytime loyalty is unknown.

| Stores | Transfer % | Extra rider cost per order | After refunds | 95% low | 95% high |
| --- | --- | --- | --- | --- | --- |
| 6 | 0.00 | 0 | 12,083 | -21,679 | 43,831 |
| 6 | 0.00 | 5 | -54,566 | -86,075 | -25,301 |
| 6 | 50.00 | 0 | 142,896 | 103,507 | 179,936 |
| 6 | 50.00 | 5 | 65,140 | 28,380 | 99,282 |
| 6 | 75.00 | 0 | 208,303 | 166,101 | 247,989 |
| 6 | 75.00 | 5 | 124,993 | 85,607 | 161,574 |
| 6 | 100.00 | 0 | 273,710 | 228,694 | 316,041 |
| 6 | 100.00 | 5 | 184,846 | 142,834 | 223,866 |
| 10 | 0.00 | 0 | -218,983 | -256,385 | -182,887 |
| 10 | 0.00 | 5 | -309,472 | -344,398 | -275,939 |
| 10 | 50.00 | 0 | 53,898 | 6,881 | 98,648 |
| 10 | 50.00 | 5 | -59,619 | -103,229 | -17,646 |
| 10 | 75.00 | 0 | 190,338 | 138,698 | 240,547 |
| 10 | 75.00 | 5 | 65,307 | 17,701 | 111,757 |
| 10 | 100.00 | 0 | 326,779 | 270,769 | 381,707 |
| 10 | 100.00 | 5 | 190,234 | 138,728 | 240,972 |

Ranges resample paid users within cities 2,000 times at fixed transfer and cost assumptions. Refund sensitivity subtracts 22% of refunded GMV. The cost sheet does not specify inventory recovery.

## Evidence for testing consolidation

| City | Repeat night orders | From the same store as last time | Expected by chance |
| --- | --- | --- | --- |
| Bengaluru | 6,981 | 0.2521 | 0.2501 |
| Gurugram | 3,656 | 0.2478 | 0.2501 |
| Hyderabad | 3,501 | 0.2554 | 0.2501 |
| Mumbai | 6,237 | 0.2484 | 0.2501 |

- **Store switching.** Customers return to the same night store about a quarter of the time, which is what chance gives with 4 stores.
- **Indirect evidence.** Users whose usual pre-launch daytime store is shut at night placed 0.685 night orders each, against 0.696 for users whose store is open (difference -1.6%, 95% range -7.5% to 4.7%). This compares users, not a real closure, so the first weeks of the change are the real test.
- **Capacity risk.** Store fixed effects with uncertainty clustered by night capture association only. Each 10 extra orders in a store-night goes with a -0.8 point change in on-time share (-1.45 to -0.11). Bengaluru at 3 stores would average 57, and about 10% of its store-nights would pass the current record of 66.

## Coverage options by city

| City | Night stores | Orders per store-night | Margin if all orders move | 95% low | 95% high | If half move | If none move | After refunds, all move | Must move to break even | Same, after refunds | Must move to beat 4 stores |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | 4 | 42.64 | 75,430 | 43,693 | 109,560 | 75,430 | 75,430 | 46,640 | - | - | - |
| Bengaluru | 3 | 56.86 | 204,230 | 172,493 | 238,360 | 130,401 | 56,573 | 175,440 | none | none | 13% |
| Bengaluru | 2 | 85.29 | 333,030 | 301,293 | 367,160 | 185,373 | 37,715 | 304,240 | none | none | 13% |
| Bengaluru | 1 | 170.58 | 461,830 | 430,093 | 495,960 | 240,344 | 18,858 | 433,040 | none | none | 13% |
| Gurugram | 4 | 21.10 | -226,502 | -250,016 | -203,836 | -226,502 | -226,502 | -240,784 | - | - | - |
| Gurugram | 3 | 28.13 | -97,702 | -121,216 | -75,036 | -133,789 | -169,877 | -111,984 | not possible | not possible | none |
| Gurugram | 2 | 42.20 | 31,098 | 7,584 | 53,764 | -41,077 | -113,251 | 16,816 | 78% | 88% | none |
| Gurugram | 1 | 84.40 | 159,898 | 136,384 | 182,564 | 51,636 | -56,626 | 145,616 | 26% | 29% | none |
| Hyderabad | 4 | 21.47 | -210,871 | -234,751 | -187,793 | -210,871 | -210,871 | -221,347 | - | - | - |
| Hyderabad | 3 | 28.63 | -82,071 | -105,951 | -58,993 | -120,112 | -158,153 | -92,547 | not possible | not possible | none |
| Hyderabad | 2 | 42.94 | 46,729 | 22,849 | 69,807 | -29,353 | -105,436 | 36,253 | 69% | 75% | none |
| Hyderabad | 1 | 85.88 | 175,529 | 151,649 | 198,607 | 61,406 | -52,718 | 165,053 | 23% | 25% | none |
| Mumbai | 4 | 36.70 | -6,086 | -37,283 | 23,774 | -6,086 | -6,086 | -30,530 | - | - | - |
| Mumbai | 3 | 48.93 | 122,714 | 91,517 | 152,574 | 59,075 | -4,564 | 98,270 | 4% | 19% | none |
| Mumbai | 2 | 73.40 | 251,514 | 220,317 | 281,374 | 124,236 | -3,043 | 227,070 | 1% | 6% | none |
| Mumbai | 1 | 146.79 | 380,314 | 349,117 | 410,174 | 189,396 | -1,521 | 355,870 | 0% | 2% | none |

- Mumbai: 3 stores beat 4 even if none of the closed store's orders move.
- Bengaluru: 3 stores beat 4 if 13% of them move.
- Hyderabad and Gurugram: 69% and 78% must move just to break even, so these are trials.
- Even fewer stores look better on paper, but would average more orders than the busiest store-night on record (66). The data cannot say whether a store could cope.

## Trial and stop rule

For four weeks, randomize city nights between current and reduced coverage within weekday pairs, holding the fee fixed. Compare total city contribution per night, on-time share, cancellations and rider spend. Analyse paired nights, since stores share demand. Treat 14 pairs per city as a pilot. Go back, or close the city at night, if orders per open store fall below the after-refund break-even: about 38 a night in Hyderabad and 40 in Gurugram. In Bengaluru and Mumbai, watch on-time as well.

Track transfer against paid four-store nights on the same weekday. Estimate displaced volume from historical store shares. Restore coverage if late delivery or cancellation rates rise by over 2 percentage points versus paired nights for two consecutive weekly reviews. Reprice rider spend weekly and stop a trial city if its reduced nights fall below cost at the four-week review. This proposed tolerance needs an operations check. Recompute thresholds with observed rider spend.

## Next experiment and minimum basket sensitivity

| Basket (INR, paid fee) | Orders | Share % | Margin before store cost |
| --- | --- | --- | --- |
| Under 150 | 142 | 1.04 | -12.02 |
| 150 to 299 | 2,788 | 20.52 | 11.99 |
| 300 to 449 | 4,465 | 32.86 | 40.06 |
| 450 to 599 | 3,065 | 22.56 | 70.99 |
| 600 and over | 3,129 | 23.03 | 132.35 |

Only the lowest band averages a loss. At Rs 25 delivery, variable contribution breaks even at Rs 181.82 after discounts, from (58 + 7 − 25) / 0.22. Of 13,589 paid night orders, 447.0 lost money individually and 305.0 of those had GMV of at least Rs 150. Even perfect targeting would recover only Rs 2,815.77 before store costs and refunds.

If all baskets below a gross GMV floor disappear without substitution, the effect on observed control contribution over eight weeks is as follows. The last row totals all paid orders.

| Floor Rs | Orders | Loss makers | Loss avoided | Positive margin lost | Net change |
| --- | --- | --- | --- | --- | --- |
| 150 | 142 | 142.00 | 1,707 | 0.00 | 1,707 |
| 180 | 360 | 360.00 | 2,604 | 0.00 | 2,604 |
| 200 | 605 | 407.00 | 2,768 | 403.00 | 2,365 |
| 250 | 1,577 | 447.00 | 2,816 | 8,816 | -6,000 |
| All | 13,589 | 447.00 | 2,816 | 845,134 | -842,318 |

- Test Rs 25 against Rs 35 in Bengaluru and Mumbai, with 13,507 users in each group for 8 weeks.
- If no orders are lost, margin rises by Rs 6.58 per user. The test can reliably detect a change of Rs 3.36.
- The higher fee loses if it cuts orders by more than 14%.

If the team also needs a price response curve, randomize Rs 25, 30 and 35 within city and former assignment after the coverage pilot. With about 9,005 users per arm, 80% power and two Bonferroni-adjusted two-sided comparisons at family alpha 5%, the minimum detectable eight-week margin change is Rs 4.53 per assigned user, assuming historical paid-arm variance. Prefer two arms for smaller effects. Hold coverage fixed and monitor conversion, late delivery and cancellations. Follow everyone for four weeks back at Rs 25 to test persistence.

## Assumptions and downside risks

- Delivery distance is not in the data. Fewer stores may mean longer trips, higher rider cost and later deliveries.
- Rider cost per order is held at Rs 58. A busier store could need more riders.
- Users who had free delivery may react badly to a new fee, unlike the control group, who never had it free.
- The no-loyalty pattern comes from how orders were assigned to stores. Confirm with operations that any store can serve any customer in its city.
