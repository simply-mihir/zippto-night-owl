-- Q5. On-time % since launch (delivered_minutes <= promised_minutes)
SELECT if(is_night, 'night', 'day') AS period, round(100.0 * count(*) FILTER (is_on_time) / count(*), 2) AS on_time_pct
FROM fct_orders WHERE is_post_launch GROUP BY is_night ORDER BY period DESC;
