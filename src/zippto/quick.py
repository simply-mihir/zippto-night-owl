"""Small post-launch cube for immediate interaction during Streamlit initialization."""
import json


def publish(con, path):
    rows = con.execute("""
      WITH expanded AS (
        SELECT city, week_no, experiment_group, customer_id, gmv, margin_before_store, is_on_time,
               unnest(if(is_night, ['All','Night'], ['All','Day',hour_band])) AS band
        FROM fct_orders WHERE is_post_launch
      ), buyers AS (
        SELECT city, week_no, experiment_group, band, customer_id,
               count(*) AS n, sum(gmv) AS amount, sum(margin_before_store) AS cm,
               countif(is_on_time) AS timely
        FROM expanded GROUP BY band, customer_id, CUBE(city,week_no,experiment_group)
      ), costs AS (
        SELECT s.city, date_diff('day',p.period_start,night_date)//7+1 AS week_no, store_cost
        FROM fct_store_nights s CROSS JOIN params p
      ), fixed AS (
        SELECT city,week_no,sum(store_cost) AS cost FROM costs GROUP BY CUBE(city,week_no)
      )
      SELECT coalesce(b.city,'All'),coalesce(b.week_no,0),coalesce(experiment_group,'All'),band,
             sum(n),sum(amount),sum(amount)/sum(n),
             (sum(cm)-if(experiment_group IS NULL AND band IN ('All','Night'),cost,0))/sum(n),
             100*avg((n>=2)::int),100*sum(timely)/sum(n)
      FROM buyers b JOIN fixed f ON b.city IS NOT DISTINCT FROM f.city
         AND b.week_no IS NOT DISTINCT FROM f.week_no
      GROUP BY b.city,b.week_no,experiment_group,band,cost ORDER BY ALL
    """).fetchall()
    cube = {"|".join(map(str,row[:4])):[round(float(v),2) for v in row[4:]] for row in rows}
    path.write_text(json.dumps(cube, separators=(",",":"))+"\n")
