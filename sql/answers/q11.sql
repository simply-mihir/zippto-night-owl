-- Q11. Raw rows stamped in UTC
SELECT count(*) AS utc_rows FROM raw_orders WHERE raw_created_at LIKE '%Z';
