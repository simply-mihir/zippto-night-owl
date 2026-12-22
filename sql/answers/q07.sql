-- Q7. City with the most negative contribution margin per night order (first row)
SELECT city, round((sum(margin_before_store) - sum(store_cost)) / sum(orders), 2) AS night_margin_per_order
FROM fct_store_nights GROUP BY city ORDER BY night_margin_per_order;
