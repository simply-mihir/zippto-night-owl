-- Q6. Contribution margin per order since launch; store cost covers every store-night, even empty ones
SELECT if(is_night, 'night', 'day') AS period,
       round((sum(margin_before_store) - if(is_night, (SELECT sum(store_cost) FROM fct_store_nights), 0)) / count(*), 2) AS margin_per_order
FROM fct_orders WHERE is_post_launch GROUP BY is_night ORDER BY period DESC;
