-- Q12. Night orders per assigned user since launch (all assigned users in the denominator) and % lift
WITH n AS (SELECT customer_id, count(*) AS orders FROM fct_orders WHERE is_post_launch AND is_night GROUP BY customer_id),
g AS (SELECT sum(orders) FILTER (experiment_group = 'free_delivery') / count(*) FILTER (experiment_group = 'free_delivery') AS f,
             sum(orders) FILTER (experiment_group = 'control') / count(*) FILTER (experiment_group = 'control') AS c
      FROM dim_experiment LEFT JOIN n USING (customer_id))
SELECT round(f, 4) AS free_delivery, round(c, 4) AS control, round(100 * (f / c - 1), 2) AS lift_pct FROM g;
