-- Q4. Average order value (GMV) since launch
SELECT if(is_night, 'night', 'day') AS period, round(sum(gmv)::DOUBLE / count(*), 2) AS aov
FROM fct_orders WHERE is_post_launch GROUP BY is_night ORDER BY period DESC;
