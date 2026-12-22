-- Q2. Net GMV by city since launch, ranked
SELECT rank() OVER (ORDER BY sum(gmv - refund_amount) DESC) AS city_rank, city, sum(gmv - refund_amount) AS net_gmv
FROM fct_orders WHERE is_post_launch GROUP BY city ORDER BY city_rank;
