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

-- rows_after is measured on the final order table, joined back to the row each order came from.
CREATE OR REPLACE TABLE dq_issues AS
WITH kept AS (SELECT o.*, f.created_ist AS final_time, f.city AS final_city, f.gmv AS final_gmv FROM fct_orders f JOIN orders_dedup o USING (order_id))
SELECT 'UTC timestamps' AS issue, count(*) FILTER (is_utc) AS rows_before,
       (SELECT count(*) FROM kept WHERE is_utc AND final_time <> replace(rtrim(raw_created_at, 'Z'), 'T', ' ')::TIMESTAMP + INTERVAL 330 MINUTE) AS rows_after,
       'Add 5h30m where the timestamp ends in Z' AS fix FROM orders_normalised
UNION ALL SELECT 'Duplicate rows', count(*) - count(DISTINCT order_id), (SELECT count(*) - count(DISTINCT order_id) FROM fct_orders),
       'Keep one row per order_id (only ' || format('{:,}', count(*) - (SELECT count(*) FROM (SELECT DISTINCT * FROM raw_orders))) || ' are exact copies)' FROM raw_orders
UNION ALL SELECT 'Non-standard city spelling', count(*) FILTER (raw_city <> city),
       (SELECT count(*) FROM kept WHERE final_city NOT IN ('Bengaluru', 'Mumbai', 'Gurugram', 'Hyderabad')), 'Take city from stores.csv' FROM orders_normalised
UNION ALL SELECT 'Refund rows (negative GMV)', count(*) FILTER (status = 'REFUNDED'), (SELECT count(*) FROM kept WHERE final_gmv < 0),
       'Strip -R and join to the parent order' FROM raw_orders
UNION ALL SELECT 'Test orders', count(*) FILTER (is_test), (SELECT count(*) FROM kept WHERE is_test), 'Drop is_test rows' FROM raw_orders
UNION ALL SELECT 'Cancelled orders', count(*) FILTER (status = 'CANCELLED'), (SELECT count(*) FROM kept WHERE status = 'CANCELLED'),
       'Exclude from delivered metrics' FROM raw_orders;

-- M1: things that could have been wrong and were not.
CREATE OR REPLACE TABLE dq_checks AS
SELECT 'Refund without a delivered parent order' AS check_name, count(*) AS rows_found FROM refunds ANTI JOIN fct_orders USING (order_id)
UNION ALL SELECT 'Refund larger than its order', count(*) FROM fct_orders WHERE refund_amount > gmv
UNION ALL SELECT 'Zero or negative GMV on a delivered order', count(*) FROM fct_orders WHERE gmv <= 0
UNION ALL SELECT 'Discount larger than GMV, or negative', count(*) FROM fct_orders WHERE discount > gmv OR discount < 0
UNION ALL SELECT 'Delivered order with no valid delivery time', count(*) FROM fct_orders WHERE delivered_minutes IS NULL OR delivered_minutes <= 0
UNION ALL SELECT 'Customer city differs from store city', count(*) FROM fct_orders f JOIN dim_customer c USING (customer_id) WHERE f.city <> c.city
UNION ALL SELECT 'Order placed before the customer signed up', count(*) FROM fct_orders f JOIN dim_customer c USING (customer_id) WHERE f.order_date < c.signup_date
UNION ALL SELECT 'Night order before launch or at a day-only store', count(*) FROM fct_orders JOIN dim_store USING (store_id) WHERE is_night AND (NOT is_post_launch OR NOT night_enabled)
UNION ALL SELECT 'Night fee that does not match the experiment group', count(*) FROM fct_orders WHERE is_night AND delivery_fee <> if(experiment_group = 'control', 25, 0)
UNION ALL SELECT 'Customer assigned to more than one group', count(*) - count(DISTINCT customer_id) FROM dim_experiment;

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

INSERT INTO dq_checks
SELECT 'Delivered order with missing or mismatched rider', count(*)
FROM orders_dedup o LEFT JOIN dim_rider r USING (rider_id)
WHERE NOT is_test AND status='DELIVERED' AND (r.rider_id IS NULL OR r.city IS DISTINCT FROM o.city)
UNION ALL SELECT 'Invalid or missing experiment assignment', count(*)
FROM (dim_customer FULL JOIN dim_experiment USING (customer_id)) CROSS JOIN params
WHERE signup_date IS NULL OR assigned_at IS DISTINCT FROM launch_date
OR coalesce(experiment_group, '') NOT IN ('control', 'free_delivery')
UNION ALL SELECT 'Missing order dimension, promise or rider cost', count(*)
FROM fct_orders f LEFT JOIN dim_customer c USING (customer_id)
WHERE f.city IS NULL OR c.city IS NULL OR experiment_group IS NULL OR rider_cost IS NULL OR promised_minutes IS NULL
UNION ALL SELECT 'Refund with invalid sign or parent details', count(*)
FROM orders_dedup r LEFT JOIN fct_orders f ON r.parent_order_id = f.order_id
WHERE r.status='REFUNDED' AND NOT r.is_test AND (r.gmv >= 0 OR r.customer_id IS DISTINCT FROM f.customer_id
OR r.store_id IS DISTINCT FROM f.store_id OR r.created_ist < f.created_ist);

CREATE OR REPLACE TABLE dq_boundaries AS
WITH times AS (
    SELECT f.is_post_launch AND f.is_night AS actual,
           replace(rtrim(raw_created_at, 'Z'), 'T', ' ')::TIMESTAMP AS naive
    FROM fct_orders f JOIN orders_dedup USING (order_id)
), flags AS (
    SELECT actual, naive >= launch_date AND hour(naive) < 4 AS naive_night FROM times CROSS JOIN params
)
SELECT countif(actual AND NOT naive_night) AS nights_missed,
       countif(NOT actual AND naive_night) AS false_nights,
       (SELECT count(*) FROM refunds CROSS JOIN params WHERE refunded_ist::DATE > period_end) AS refunds_after_period,
       (SELECT count(*) FROM fct_store_nights WHERE orders = 0) AS empty_store_nights
FROM flags;
