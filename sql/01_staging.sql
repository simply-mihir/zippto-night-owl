-- Raw rows, untouched apart from typing. No row is dropped here.
-- Placeholder: ${raw} = folder holding the source CSV files.
CREATE OR REPLACE TABLE raw_orders AS
SELECT
    order_id, customer_id, store_id, rider_id,
    city                                AS raw_city,
    created_at                          AS raw_created_at,
    source_system, status,
    gmv::DECIMAL(12, 2)                 AS gmv,
    discount::DECIMAL(12, 2)            AS discount,
    delivery_fee::DECIMAL(12, 2)        AS delivery_fee,
    promo_code,
    promised_minutes::DOUBLE            AS promised_minutes,
    delivered_minutes::DOUBLE           AS delivered_minutes,
    is_test::BOOLEAN                    AS is_test
FROM read_csv('${raw}/orders.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE dim_customer AS
SELECT customer_id, city, signup_date::DATE AS signup_date
FROM read_csv('${raw}/customers.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE dim_store AS
SELECT store_id, city, night_enabled::BOOLEAN AS night_enabled
FROM read_csv('${raw}/stores.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE dim_experiment AS
SELECT customer_id, experiment_group, assigned_at::DATE AS assigned_at
FROM read_csv('${raw}/experiment_assignment.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE cost_rider AS
SELECT hour::INTEGER AS hour, rider_cost_per_order::DOUBLE AS rider_cost
FROM read_csv('${raw}/cost_rider_by_hour.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE params AS
SELECT
    gross_margin_on_goods::DOUBLE                    AS gross_margin,
    packaging_cost_per_order::DOUBLE                 AS packaging_cost,
    night_store_cost_per_store_per_night_inr::DOUBLE AS night_store_cost,
    DATE '2026-08-03'                                AS period_start,
    DATE '2026-09-28'                                AS launch_date,
    DATE '2026-11-22'                                AS period_end
FROM read_json('${raw}/cost_sheet.json');

CREATE OR REPLACE TABLE dim_rider AS
SELECT rider_id, city FROM read_csv('${raw}/riders.csv', header = true, all_varchar = true);
