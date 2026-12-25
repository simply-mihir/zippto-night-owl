# Walkthrough

## First minute

1. Open the [public page](https://simply-mihir.github.io/zippto-night-owl/). Select Mumbai, week 12, Control and Day. Look for 2,731 orders and ₹575.16 AOV. Expand the store comparison.
2. In **Ask the data**, ask “How many orders in Hyderabad at night in week 13 cost more than ₹600?” Check for 147. Try “Count night orders in Mumbai worth at least ₹525 in week 10”. Expect 362. Exact equality is counted separately from amounts above an integer.
3. Ask “What share of all night orders that were late or refunded came from Hyderabad?” The answer is 1,177 of 6,880 (17.11%). Orders matching both conditions count once. Expand **How to check an answer** to inspect startup and calculation times.
4. When Streamlit is ready, enter with your filters. If automatic preparation is deferred, select **Open full Streamlit dashboard**. Ask both interfaces for the Gurugram week 15 median night order value (₹429.10). Both use the same calculator. Streamlit adds follow-ups, model assistance and the 12 published SQL queries.


## Which cleaning decision changed the answer most?

I converted timestamps ending in Z to IST before deduplicating, assigning weeks or pricing riders. Without that step, 8,769 night orders fall out and 3,302 day orders enter. That gives 23,876 instead of 29,343. Only 1,133 duplicate rows are exact copies after typing. All 3,702 extras agree on business fields after normalising the time and store city, so one record per order ID is safe.

A refund has its own ID ending in -R. Deduplicate, strip the suffix, sum the negative amounts as positive refunds and join to the original order. The order dictates city, period and launch eligibility. This keeps 36 refunds posted beyond the reporting cutoff. See [audit](../report/data_quality.md) and [checks](../tests/test_data_quality.py).

## Why do nights lose money?

A night basket averages ₹475.08. Take 22% of GMV after discounts, add the actual delivery fee, then subtract rider cost for the IST hour and ₹7 packaging. This leaves ₹48.71 per order. Opening 16 stores on 56 nights costs ₹2,060,800. Divide by 29,343 orders for ₹70.23 per order and a contribution of −₹21.52.

The SQL sums costs before dividing by orders. A simple average of store-level margins would give low-volume stores too much weight. All 896 store-nights had orders. A test removes the orders for one night and checks the ₹2,300 charge survives. Refunds affect Q2 and Q9. I also show a sensitivity deducting 22% of refunded GMV, since the cost sheet does not define recovery.

## Could the experiment be wrong?

All 42,000 assigned users count. Free delivery increased night orders per user by 0.0966 (95% CI 0.0670 to 0.1262), but cost ₹12.48 per user (95% CI ₹10.80 to ₹14.16). Fixed costs are shared, so the difference is unchanged by an equal per-user allocation. AOV is a ratio of totals with uncertainty clustered by user. Buyer-only frequency is descriptive because the offer could affect who buys.

Account age differed by roughly three days. Adjustment for tenure, city and prior activity barely changes the estimates. The day-plus-night estimate has a raw p-value of 0.020 and a Holm-adjusted p-value of 0.102 across seven secondary outcomes. Treat it as inconclusive. Shared riders could create spillovers. Eight weeks cannot establish long-run retention. The experiment randomized the fee only. A launch effect needs an access holdout, and persistence needs observation after withdrawal.

## Three bonus demonstrations

1. Open Daytime. Classify early night users in the first four launch weeks and measure daytime demand in the next four. The estimated relative change is −0.005 orders per user, with a 95% interval from −0.051 to +0.042. Selection remains possible.
2. In Forecast, change fee policy and city. At the current fee mix the next 28 nights project 13,847 orders across four cities (80% prediction interval 13,650–14,046). The model interval covered two of three overlapping 28-night windows. These windows cannot establish independent coverage. The policy model assumes lift decays. The full holdout exceeded the 80% upper bound. Repeating the latest week projects 14,152 next month.
3. In Ask the data, try “night orders per assigned user”, “net revenue by city”, “percent of night orders by city” and “percent of orders at night by city”. The last two change the denominator. Follow up a metric question with “by week” to refine it. The chat uses fixed rules and saved results.

## Verify the dashboard and bonus work

Select a city, week, group and hour band while Streamlit loads. Open the full dashboard and check the six values. Switch views and return to check that the filters persist. Other views have their own stated scope.

Try these three questions. Each numerator is 8,973 Mumbai night orders.

| Question | Reference orders | Answer |
| --- | ---: | ---: |
| What percent of orders were at night in Mumbai? | 53,326 Mumbai | 16.83% |
| What percent of night orders came from Mumbai? | 29,343 night | 30.58% |
| What percent of all orders came from Mumbai at night? | 173,726 network | 5.17% |

For unchanged fees, use 13,995 orders for initial planning. Six separate target weeks gave the equal blend 61 orders of mean absolute weekly error. The worst miss repeated over four weeks gives a stress range of 13,392–14,598. The fee model remains useful for policy scenarios, but the actual full holdout exceeded its 80% interval. Reassess weekly.

## Check population and time scope in chat

| Ask | Expected interpretation |
| --- | --- |
| How many users were in the control group? | All 20,902 assignments |
| How many active users were in the control group? | 18,698 buyers with a delivery |
| What is the AOV for night buyers? | ₹526.14 across 60,185 purchases by customers with a night order |
| What share of orders since launch were placed at night in week 16? | 3,538 of 173,726, or 2.04% |
| What share of orders in week 16 were at night? | 3,538 of 21,474, or 16.48% |
| Which city had the lowest share of orders at night? | Hyderabad, 16.52% |

The app displays the chosen population. Ask about a single measure. For cohort questions, weeks restrict purchases while buyer membership stays fixed across the launch period. The experiment tests the delivery fee. It cannot establish the effect of opening at night.

## Demonstrate the denominator

1. Ask “What share of all night orders were refunded in Mumbai?” The chat shows 440 of 29,343, or 1.50%.
2. Ask “What share of night orders in Mumbai were refunded?” The same 440 orders represent 4.90% of 8,973.
3. Ask “What percent of orders with a refund were night orders?” The base now contains 5,677 refunded orders. Of those, 1,357 were night orders, or 23.90%.

For shares with a week and a city, put the week before “were” to fix the week in the denominator. Read both percentages if the app shows two interpretations. Under 10 minutes excludes delivery at minute 10. Within 10 minutes includes it.

## Inspect a city ranking and its denominator

Open **Compare cities and drill down to stores** on the initial page. Select a city, then a store, then a week. Streamlit carries the store into **Drill down**. The top row of Streamlit metrics covers the selected city.

In **Ask the data**, ask “Which city had the lowest percentage of on-time day orders in week 15?” Mumbai had 65.88%. The comparison divides each city's successful deliveries by its own daytime volume.

Ask “What share of all night orders placed in week 12 were refunded in Bengaluru?” The answer is 56 out of 3,560, or 1.57%. The week defines the total. In contrast, “What share of all night orders since launch were refunded in Bengaluru during week 12?” uses 29,343 as the denominator.

A week attached to a buyer cohort usually restricts the purchases. To qualify a customer by activity that week, say “buyers who placed at least two orders that week”. Median delivery time uses precomputed medians for individual launch weeks and the whole launch period. Whole-hour order shares use IST, including the start and excluding the end.

## Verify the reference population

- Ask “What percentage of all orders since launch came from Mumbai between 1 AM and 3 AM?” Check 4,303 / 173,726 = 2.48%. Moving Mumbai into the base gives 4,303 / 53,326 = 8.07%.
- Ask “What proportion of all assigned users placed a night order in Bengaluru?” Check 3,089 / 42,000 = 7.35%. Starting with “In Bengaluru” fixes the assignment population to the city and gives 3,089 / 14,374 = 21.49%.
- Ask “How many customers ordered at night in both weeks 15 and 16?” The 923 buyers are counted once each. The published table joins distinct buyer weeks before aggregating away the IDs.
- Select Night, Mumbai, SMUM00 and W16 in the opening dashboard. The same 296 orders should appear in Streamlit. Clear the store filter to see 1,111 orders across Mumbai.

## Demonstrate the hybrid chat

1. Ask “What share of all night orders that missed their promised time came from Mumbai?” Check the displayed late-order scope and 1,729 / 5,777 = 29.93%.
2. Ask “What share of night orders in Mumbai were late?” Check the same 1,729 orders against 8,973 = 19.27%. The phrase after “of” specifies the base.
3. Ask “What fraction of orders were refunded in Hyderabad between 12 AM and 2 AM?” Review 141 / 3,609 within those hours and 141 / 30,642 across the full period.
4. Explain the limit. A model score describes wording only. The SQL or aggregate lookup determines the number. First purchases cover the observed launch window, and a repeat order can happen on the same date.
5. In Forecast, compare the fixed blend and the weekly winner chosen from earlier errors. The latter had higher mean absolute error. Reserve future non-overlapping windows for validation.

## Three checks to demonstrate live

1. Open Audit. Leaving UTC unchanged misses 8,769 real night orders and introduces 3,302 false ones. The difference of 5,467 reconciles 23,876 to 29,343.
2. Ask Q6. Reconcile the 22% goods margin after discounts plus delivery fees to rider, packaging and calendar store costs. Explain why the experiment compares margin before fixed store costs.
3. Ask “What percentage of all fully refunded orders came from Mumbai?” The answer is 12 / 36. Then ask Q9. That rate weights refunded value by GMV. For the experiment, distinguish randomized fee assignment from self-selected night use. Explain why a waning volume lift and nearly identical final-week repeat participation weaken the habit claim.

## Reconcile scopes and uncertainty

- Ask “What share of night orders were late or refunded by city?” Add the four counts. The union is 6,880 across 29,343 orders. A late order with a refund counts once.
- Ask for Mumbai night GMV and follow with “and net GMV?” Check the city and hours before comparing ₹4,243,680.65 with ₹4,124,152.04.
- In Forecast expand validation. The three 28-night windows overlap. Use the equal blend for unchanged-fee staffing and the policy model to compare fee scenarios. The final 14,280 observations exceeded the 14,208 upper bound. Collect another four weeks before claiming reliable coverage.

## Test whether a week belongs in the denominator

Ask “What share of all orders that were late and discounted in week 14 came from Mumbai?” The numerator is 384 and the denominator is 1,248. Move “in week 14” after “Mumbai” to retain the same numerator but use all 9,603 late discounted launch orders as the base.

In Forecast, open the store transfer scenario. The ten-store paid plan serves about 11,373 orders at 50% transfer. At zero transfer it serves 9,062. This is a sensitivity to displaced demand, separate from the policy forecast under the current fee mix. The staffing estimate averages 14,152 seasonal and 13,838.51 fitted orders. The simulated policy mean includes noise and refitting.
