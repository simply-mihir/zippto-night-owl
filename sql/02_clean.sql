-- One row per order_id, IST timestamps, canonical city.
-- UTC rule: a trailing 'Z' marks UTC (all of these are legacy_pos). IST = UTC + 5h30m, no DST.
CREATE OR REPLACE TABLE orders_normalised AS
SELECT
    o.*,
    o.raw_created_at LIKE '%Z' AS is_utc,
    CASE WHEN o.raw_created_at LIKE '%Z'
         THEN replace(rtrim(o.raw_created_at, 'Z'), 'T', ' ')::TIMESTAMP + INTERVAL 330 MINUTE
         ELSE o.raw_created_at::TIMESTAMP
    END                                       AS created_ist,
    s.city                                    AS city,
    regexp_replace(o.order_id, '-R$', '')     AS parent_order_id
FROM raw_orders o
LEFT JOIN dim_store s USING (store_id);

-- Copies of an order agree on every business field once time and city are normalised
-- (tests/test_data_quality.py proves it), so which copy survives does not matter.
CREATE OR REPLACE TABLE orders_dedup AS
SELECT * FROM orders_normalised
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY source_system, raw_created_at, raw_city) = 1;

CREATE OR REPLACE TABLE refunds AS
SELECT parent_order_id AS order_id, -sum(gmv) AS refund_amount, min(created_ist) AS refunded_ist
FROM orders_dedup
WHERE status = 'REFUNDED' AND NOT is_test
GROUP BY 1;
