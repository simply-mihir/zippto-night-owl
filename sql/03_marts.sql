-- Grain: one row per delivered, non-test order.
CREATE OR REPLACE TABLE fct_orders AS
WITH base AS (
    SELECT
        o.order_id, o.customer_id, o.store_id, o.city, o.created_ist,
        o.created_ist::DATE                              AS order_date,
        hour(o.created_ist)                              AS order_hour,
        hour(o.created_ist) < 4                          AS is_night,
        o.created_ist >= p.launch_date                   AS is_post_launch,
        date_diff('day', p.period_start, o.created_ist::DATE) // 7 + 1 AS week_no,
        CASE WHEN hour(o.created_ist) < 4  THEN '00-04 Night'
             WHEN hour(o.created_ist) < 6  THEN '04-06 Pre-dawn'
             WHEN hour(o.created_ist) < 11 THEN '06-11 Morning'
             WHEN hour(o.created_ist) < 16 THEN '11-16 Afternoon'
             WHEN hour(o.created_ist) < 22 THEN '16-22 Evening'
             ELSE '22-24 Late evening' END               AS hour_band,
        e.experiment_group,
        o.promo_code, o.gmv, o.discount, o.delivery_fee,
        coalesce(r.refund_amount, 0)                     AS refund_amount,
        o.promised_minutes, o.delivered_minutes,
        o.delivered_minutes <= o.promised_minutes        AS is_on_time,
        p.gross_margin * (o.gmv - o.discount)::DOUBLE + o.delivery_fee::DOUBLE AS net_revenue,
        c.rider_cost, p.packaging_cost,
        p.gross_margin * coalesce(r.refund_amount, 0)::DOUBLE AS refund_margin_leak
    FROM orders_dedup o
    CROSS JOIN params p
    LEFT JOIN refunds r USING (order_id)
    LEFT JOIN dim_experiment e USING (customer_id)
    LEFT JOIN cost_rider c ON c.hour = hour(o.created_ist)
    WHERE o.status = 'DELIVERED' AND NOT o.is_test
)
SELECT *, net_revenue - rider_cost - packaging_cost AS margin_before_store FROM base;

-- Grain: every night-enabled store x every night since launch, INCLUDING nights with no orders.
CREATE OR REPLACE TABLE fct_store_nights AS
WITH calendar AS (
    SELECT unnest(generate_series(launch_date::TIMESTAMP, period_end::TIMESTAMP, INTERVAL 1 DAY))::DATE AS night_date
    FROM params
), agg AS (
    SELECT store_id, order_date AS night_date, count(*) AS orders, sum(margin_before_store) AS margin_before_store
    FROM fct_orders WHERE is_night AND is_post_launch GROUP BY 1, 2
)
SELECT s.store_id, s.city, c.night_date,
       coalesce(a.orders, 0)              AS orders,
       coalesce(a.margin_before_store, 0) AS margin_before_store,
       p.night_store_cost                 AS store_cost
FROM dim_store s CROSS JOIN calendar c CROSS JOIN params p
LEFT JOIN agg a ON a.store_id = s.store_id AND a.night_date = c.night_date
WHERE s.night_enabled;

-- M2: margin build-up per order since launch, by city and hour band.
CREATE OR REPLACE TABLE mart_unit_economics AS
WITH store_cost AS (SELECT city, sum(store_cost) AS cost FROM fct_store_nights GROUP BY 1)
SELECT f.city, f.hour_band, count(*) AS orders,
       avg(f.gmv)::DOUBLE AS gmv, avg(f.discount)::DOUBLE AS discount, avg(f.delivery_fee)::DOUBLE AS delivery_fee,
       avg(f.net_revenue) AS net_revenue, avg(f.rider_cost) AS rider_cost, avg(f.packaging_cost) AS packaging_cost,
       avg(f.margin_before_store) AS margin_before_store,
       CASE WHEN f.hour_band = '00-04 Night' THEN any_value(s.cost) / count(*) ELSE 0 END AS store_cost,
       avg(f.margin_before_store)
         - CASE WHEN f.hour_band = '00-04 Night' THEN any_value(s.cost) / count(*) ELSE 0 END AS contribution_margin,
       avg(f.refund_margin_leak) AS refund_margin_leak
FROM fct_orders f JOIN store_cost s USING (city)
WHERE f.is_post_launch
GROUP BY 1, 2 ORDER BY 1, 2;

-- M1: row waterfall. Each step counts only rows still present after the previous step.
CREATE OR REPLACE TABLE dq_waterfall AS
SELECT * FROM (VALUES
  (1, 'Raw rows',                    0,                                                              (SELECT count(*) FROM raw_orders)),
  (2, 'Remove duplicate rows',       (SELECT count(*) FROM raw_orders) - (SELECT count(*) FROM orders_dedup), (SELECT count(*) FROM orders_dedup)),
  (3, 'Remove test orders',          (SELECT count(*) FROM orders_dedup WHERE is_test),              (SELECT count(*) FROM orders_dedup WHERE NOT is_test)),
  (4, 'Move refund rows to parent',  (SELECT count(*) FROM orders_dedup WHERE NOT is_test AND status = 'REFUNDED'),  (SELECT count(*) FROM orders_dedup WHERE NOT is_test AND status <> 'REFUNDED')),
  (5, 'Exclude cancelled orders',    (SELECT count(*) FROM orders_dedup WHERE NOT is_test AND status = 'CANCELLED'), (SELECT count(*) FROM fct_orders))
) t(step, action, rows_removed, rows_remaining) ORDER BY step;

CREATE OR REPLACE TABLE dq_issues AS
SELECT 'UTC timestamps' AS issue, count(*) FILTER (is_utc) AS raw_rows_affected, 'Add 5h30m where the timestamp ends in Z' AS fix FROM orders_normalised
UNION ALL SELECT 'Duplicate rows', count(*) - count(DISTINCT order_id), 'Keep one row per order_id' FROM raw_orders
UNION ALL SELECT 'of which exact copies', (SELECT count(*) FROM raw_orders) - (SELECT count(*) FROM (SELECT DISTINCT * FROM raw_orders)), 'Exact-row dedup would find only these'
UNION ALL SELECT 'Non-standard city spelling', count(*) FILTER (raw_city <> city), 'Take city from stores.csv' FROM orders_normalised
UNION ALL SELECT 'Refund rows (negative GMV)', count(*) FILTER (status = 'REFUNDED'), 'Strip -R and join to the parent order' FROM raw_orders
UNION ALL SELECT 'Test orders', count(*) FILTER (is_test), 'Drop is_test rows' FROM raw_orders
UNION ALL SELECT 'Cancelled orders', count(*) FILTER (status = 'CANCELLED'), 'Exclude from delivered metrics' FROM raw_orders;

-- M1: what each mistake would have done to a real number.
CREATE OR REPLACE TABLE dq_impact AS
WITH delivered AS (SELECT * FROM orders_dedup WHERE status = 'DELIVERED' AND NOT is_test),
raw_time AS (SELECT replace(rtrim(raw_created_at, 'Z'), 'T', ' ')::TIMESTAMP AS t FROM delivered),
night AS (SELECT * FROM fct_orders WHERE is_night)
SELECT 'Leave UTC times as they are' AS mistake, 'Night orders since launch' AS number_affected,
       (SELECT count(*) FROM raw_time, params WHERE hour(t) < 4 AND t >= launch_date)::DOUBLE AS with_mistake, (SELECT count(*) FROM night)::DOUBLE AS correct
UNION ALL SELECT 'Remove no duplicates', 'Delivered orders',
       (SELECT count(*) FROM orders_normalised WHERE status = 'DELIVERED' AND NOT is_test), (SELECT count(*) FROM fct_orders)
UNION ALL SELECT 'Remove only exact-copy duplicates', 'Delivered orders',
       (SELECT count(*) FROM (SELECT DISTINCT * FROM raw_orders) WHERE status = 'DELIVERED' AND NOT is_test), (SELECT count(*) FROM fct_orders)
UNION ALL SELECT 'Keep test orders', 'Delivered orders',
       (SELECT count(*) FROM orders_dedup WHERE status = 'DELIVERED'), (SELECT count(*) FROM fct_orders)
UNION ALL SELECT 'Count cancelled orders', 'Delivered orders',
       (SELECT count(*) FROM orders_dedup WHERE status IN ('DELIVERED', 'CANCELLED') AND NOT is_test), (SELECT count(*) FROM fct_orders)
UNION ALL SELECT 'Keep raw city spellings', 'Number of cities', (SELECT count(DISTINCT raw_city) FROM raw_orders), (SELECT count(DISTINCT city) FROM fct_orders)
UNION ALL SELECT 'Join refunds without removing -R', 'Refunds matched to an order',
       (SELECT count(*) FROM orders_dedup r JOIN fct_orders f USING (order_id) WHERE r.status = 'REFUNDED'), (SELECT count(*) FROM refunds)
UNION ALL SELECT 'Date refunds by their own time', 'Night refund rate %',
       (SELECT round((100 * (SELECT sum(refund_amount) FROM refunds, params WHERE hour(refunded_ist) < 4 AND refunded_ist >= launch_date) / sum(gmv))::DOUBLE, 2) FROM night),
       (SELECT round((100 * sum(refund_amount) / sum(gmv))::DOUBLE, 2) FROM night);
