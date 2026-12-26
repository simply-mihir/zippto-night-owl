# Business results and SQL

[Operating review](https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf) · [Data quality](https://github.com/simply-mihir/zippto-night-owl/blob/main/report/data_quality.md) · [SQL source](https://github.com/simply-mihir/zippto-night-owl/tree/main/sql/answers/)

The analysis covers delivered orders in four cities. Night starts at midnight and ends before 04:00 IST. Launch was 28 September 2026. Amounts are in INR. Q1 covers all 16 weeks. Q10 and Q11 count raw records.

The [warehouse definitions](https://github.com/simply-mihir/zippto-night-owl/tree/main/sql/) establish the order and store-night tables. Each section pairs the returned values with the executable DuckDB query.

## Summary

| # | Question | Answer |
| --- | --- | --- |
| 1 | Delivered orders after cleaning | 316,981 |
| 2 | Net GMV by city since launch | 1. Bengaluru Rs 32,123,771.74; 2. Mumbai Rs 29,164,027.49; 3. Gurugram Rs 17,017,372.66; 4. Hyderabad Rs 16,815,852.52 |
| 3 | Night share of orders | 16.89% |
| 4 | Average order value | Night Rs 475.08, Day Rs 575.30 |
| 5 | On-time | Night 80.31%, Day 66.58% |
| 6 | Contribution margin per order | Night -Rs 21.52, Day Rs 97.17 |
| 7 | City with the most negative night margin | Hyderabad, -Rs 52.14 per order |
| 8 | Night repeat rate | 85.72% |
| 9 | Refund rate | Night 2.72%, Day 1.81% |
| 10 | Duplicate rows removed | 3,702 |
| 11 | Raw rows in UTC | 102,224 |
| 12 | Night orders per assigned user | Free delivery 0.7467, control 0.6501, lift +14.85% |

## Q1. Delivered orders after cleaning, all 16 weeks

| delivered_orders |
| --- |
| 316981 |

```sql
SELECT count(*) AS delivered_orders FROM fct_orders;
```

## Q2. Net GMV by city since launch, ranked

| city_rank | city | net_gmv |
| --- | --- | --- |
| 1 | Bengaluru | 32123771.74 |
| 2 | Mumbai | 29164027.49 |
| 3 | Gurugram | 17017372.66 |
| 4 | Hyderabad | 16815852.52 |

```sql
SELECT rank() OVER (ORDER BY sum(gmv - refund_amount) DESC) AS city_rank, city, sum(gmv - refund_amount) AS net_gmv
FROM fct_orders WHERE is_post_launch GROUP BY city ORDER BY city_rank;
```

## Q3. Night share of orders since launch

| night_share_pct |
| --- |
| 16.89 |

```sql
SELECT round(100.0 * count(*) FILTER (is_night) / count(*), 2) AS night_share_pct FROM fct_orders WHERE is_post_launch;
```

## Q4. Average order value (GMV) since launch

| period | aov |
| --- | --- |
| night | 475.08 |
| day | 575.3 |

```sql
SELECT if(is_night, 'night', 'day') AS period, round(sum(gmv)::DOUBLE / count(*), 2) AS aov
FROM fct_orders WHERE is_post_launch GROUP BY is_night ORDER BY period DESC;
```

## Q5. On-time % since launch (delivered_minutes <= promised_minutes)

| period | on_time_pct |
| --- | --- |
| night | 80.31 |
| day | 66.58 |

```sql
SELECT if(is_night, 'night', 'day') AS period, round(100.0 * count(*) FILTER (is_on_time) / count(*), 2) AS on_time_pct
FROM fct_orders WHERE is_post_launch GROUP BY is_night ORDER BY period DESC;
```

## Q6. Contribution margin per order since launch; store cost covers every store-night, even empty ones

| period | margin_per_order |
| --- | --- |
| night | -21.52 |
| day | 97.17 |

```sql
SELECT if(is_night, 'night', 'day') AS period,
       round((sum(margin_before_store) - if(is_night, (SELECT sum(store_cost) FROM fct_store_nights), 0)) / count(*), 2) AS margin_per_order
FROM fct_orders WHERE is_post_launch GROUP BY is_night ORDER BY period DESC;
```

## Q7. City with the most negative contribution margin per night order (first row)

| city | night_margin_per_order |
| --- | --- |
| Hyderabad | -52.14 |
| Gurugram | -50.65 |
| Mumbai | -9.41 |
| Bengaluru | -1.77 |

```sql
SELECT city, round((sum(margin_before_store) - sum(store_cost)) / sum(orders), 2) AS night_margin_per_order
FROM fct_store_nights GROUP BY city ORDER BY night_margin_per_order;
```

## Q8. Night repeat rate since launch

| night_repeat_pct |
| --- |
| 85.72 |

```sql
WITH n AS (SELECT customer_id, count(*) AS orders FROM fct_orders WHERE is_post_launch AND is_night GROUP BY customer_id)
SELECT round(100.0 * count(*) FILTER (orders >= 2) / count(*), 2) AS night_repeat_pct FROM n;
```

## Q9. Refund rate since launch; a refund belongs to its parent order's period

| period | refund_rate_pct |
| --- | --- |
| night | 2.72 |
| day | 1.81 |

```sql
SELECT if(is_night, 'night', 'day') AS period, round((100 * sum(refund_amount) / sum(gmv))::DOUBLE, 2) AS refund_rate_pct
FROM fct_orders WHERE is_post_launch GROUP BY is_night ORDER BY period DESC;
```

## Q10. Duplicate order rows removed

| duplicate_rows |
| --- |
| 3702 |

```sql
SELECT count(*) - count(DISTINCT order_id) AS duplicate_rows FROM raw_orders;
```

## Q11. Raw rows stamped in UTC

| utc_rows |
| --- |
| 102224 |

```sql
SELECT count(*) AS utc_rows FROM raw_orders WHERE raw_created_at LIKE '%Z';
```

## Q12. Night orders per assigned user since launch (all assigned users in the denominator) and % lift

| free_delivery | control | lift_pct |
| --- | --- | --- |
| 0.7467 | 0.6501 | 14.85 |

```sql
WITH n AS (SELECT customer_id, count(*) AS orders FROM fct_orders WHERE is_post_launch AND is_night GROUP BY customer_id),
g AS (SELECT sum(orders) FILTER (experiment_group = 'free_delivery') / count(*) FILTER (experiment_group = 'free_delivery') AS f,
             sum(orders) FILTER (experiment_group = 'control') / count(*) FILTER (experiment_group = 'control') AS c
      FROM dim_experiment LEFT JOIN n USING (customer_id))
SELECT round(f, 4) AS free_delivery, round(c, 4) AS control, round(100 * (f / c - 1), 2) AS lift_pct FROM g;
```
