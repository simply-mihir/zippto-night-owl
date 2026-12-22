-- Q3. Night share of orders since launch
SELECT round(100.0 * count(*) FILTER (is_night) / count(*), 2) AS night_share_pct FROM fct_orders WHERE is_post_launch;
