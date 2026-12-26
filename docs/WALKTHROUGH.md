# Dashboard guide

[Open Night Owl](https://simply-mihir.github.io/zippto-night-owl/) · [Read the operating review](../report/zippto_report.pdf) · [View the SQL](../report/answer_table.md)

The dashboard opens on all four cities, both experiment groups and all eight post-launch weeks. Night covers orders placed from midnight until 04:00 IST, excluding 04:00. Week 9 is the first launch week.

## Reading the six measures

| Measure | Calculation | All night orders since launch |
|---|---|---:|
| Orders | Delivered orders after cleaning | 29,343 |
| GMV | Gross order value before refunds | ₹13,940,154.26 |
| AOV | Gross order value divided by delivered orders | ₹475.08 |
| Contribution per order | Net revenue less rider, packaging and applicable store costs, divided by deliveries | −₹21.52 |
| Repeat rate | Buyers with at least two orders divided by active buyers in the selection | 85.72% |
| On-time rate | Deliveries within the applicable promise divided by delivered orders | 80.31% |

Night orders have a 15-minute promise. Day orders have a 10-minute promise. When both use a ten-minute threshold, 28.35% of night deliveries qualify, compared with 66.58% by day.

## Inspect a location

1. Select **Hyderabad**, **Week 11**, **Control** and **00-04 Night**.
2. Confirm 313 deliveries, ₹148,771.94 in GMV and an AOV of ₹475.31. The repeat rate is 18.77% and on-time performance is 81.15%.
3. Review the ₹61.63 contribution per delivery. Experiment groups share the same premises, so the group view excludes the fixed store bill. Select both groups to assess store economics.
4. Expand **Compare cities and drill down to stores** and choose a location. Review its weekly trend and download the weekly CSV.

Repeat buyers can appear in multiple weeks. The dashboard counts distinct buyers again for the combined period. Adding weekly buyer counts would double-count some customers.

## Query the data

Include the city, time period and experiment group in your question. The chat has its own scope. A follow-up can change a previous selection. Use **Clear conversation** to start over.

| Question | Expected result | Interpretation |
|---|---:|---|
| What was the mean ticket for the holdout in Hyderabad at night in week 11? | ₹475.31 | Average order value in the control arm |
| Move forward two weeks and switch to Bengaluru | ₹461.06 | Same measure and arm, now in week 13 |
| How many Mumbai night deliveries missed the deadline or had a refund in week 15? | 261 | Orders meeting both conditions count once |
| Refund rate in Gurugram at night in week 14 | 3.35% | Refunded GMV divided by gross GMV |

Use **Ask the data** for a calculation. **Draft a question with local AI** offers optional wording assistance. On supported browsers, the on-device model checks the measure. Review the proposed scope before running it. A result labelled *Calculator* can appear while the model loads or after it declines. The [AI review record](AI_LOG.md) explains how the two paths are evaluated.

The dashboard cannot identify payment methods, product contents or customer demographics. Ask for a supported measure when prompted. For batch review, **Ask a list of questions** accepts up to 200 lines.

## Interpret the decision

The experiment compares waived and paid fees among all assigned users, including those who never ordered. Dashboard repeat rates use active buyers. These denominators answer different questions.

The [forecast](../report/bonus.md) gives 13,847 night orders under the existing offer. The staffing plan uses 13,995, the average of the policy forecast and a seasonal baseline. The forecast panel shows historical misses and a separate stress range. A change in fee or store coverage requires a different scenario.

The opening page includes the experiment, forecast and SQL. **Open full Streamlit dashboard** starts the extended workspace for custom ranges and further investigation. Its first load depends on the browser and network.
