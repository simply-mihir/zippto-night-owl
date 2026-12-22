-- Q9. Refund rate since launch; a refund belongs to its parent order's period
SELECT if(is_night, 'night', 'day') AS period, round((100 * sum(refund_amount) / sum(gmv))::DOUBLE, 2) AS refund_rate_pct
FROM fct_orders WHERE is_post_launch GROUP BY is_night ORDER BY period DESC;
