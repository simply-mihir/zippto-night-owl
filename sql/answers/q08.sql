-- Q8. Night repeat rate since launch
WITH n AS (SELECT customer_id, count(*) AS orders FROM fct_orders WHERE is_post_launch AND is_night GROUP BY customer_id)
SELECT round(100.0 * count(*) FILTER (orders >= 2) / count(*), 2) AS night_repeat_pct FROM n;
