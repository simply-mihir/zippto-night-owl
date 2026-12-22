-- Q10. Duplicate order rows removed
SELECT count(*) - count(DISTINCT order_id) AS duplicate_rows FROM raw_orders;
