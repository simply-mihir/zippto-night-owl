"""Small post-launch cube for immediate interaction during Streamlit initialization."""
import json
from decimal import Decimal, ROUND_HALF_UP


def display_values(values):
    """Round exact half-paise ties consistently across platforms."""
    return [float(Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) for v in values]


def publish(con, path):
    rows = con.execute("""
      WITH expanded AS (
        SELECT city, week_no, experiment_group, customer_id, gmv, margin_before_store, is_on_time,
               unnest(if(is_night, ['All','Night'], ['All','Day',hour_band])) AS band
        FROM fct_orders WHERE is_post_launch
      ), buyers AS (
        SELECT city, week_no, experiment_group, band, customer_id,
               count(*) AS n, sum(gmv) AS amount, sum(margin_before_store::DECIMAL(18,4)) AS cm,
               countif(is_on_time) AS timely
        FROM expanded GROUP BY band, customer_id, CUBE(city,week_no,experiment_group)
      ), costs AS (
        SELECT s.city, date_diff('day',p.period_start,night_date)//7+1 AS week_no, store_cost
        FROM fct_store_nights s CROSS JOIN params p
      ), fixed AS (
        SELECT city,week_no,sum(store_cost::DECIMAL(18,4)) AS cost FROM costs GROUP BY CUBE(city,week_no)
      )
      SELECT coalesce(b.city,'All'),coalesce(b.week_no,0),coalesce(experiment_group,'All'),band,
             sum(n),sum(amount),sum(amount)/sum(n),
             (sum(cm)-if(experiment_group IS NULL AND band IN ('All','Night'),cost,0))/sum(n),
             100*avg((n>=2)::int),100*sum(timely)/sum(n)
      FROM buyers b JOIN fixed f ON b.city IS NOT DISTINCT FROM f.city
         AND b.week_no IS NOT DISTINCT FROM f.week_no
      GROUP BY b.city,b.week_no,experiment_group,band,cost ORDER BY ALL
    """).fetchall()
    cube = {"|".join(map(str,row[:4])):display_values(row[4:]) for row in rows}
    path.write_text(json.dumps(cube, separators=(",",":"))+"\n")
    # Independent store grain. Distinct buyers cannot be summed across stores.
    stores = con.execute("""
      WITH expanded AS (
        SELECT city, store_id, week_no, experiment_group, customer_id, gmv, margin_before_store, is_on_time,
               unnest(if(is_night, ['All','Night'], ['All','Day',hour_band])) AS band
        FROM fct_orders WHERE is_post_launch
      ), buyers AS (
        SELECT city,store_id,week_no,experiment_group,band,customer_id,
               count(*) AS n,sum(gmv) AS amount,sum(margin_before_store::DECIMAL(18,4)) AS cm,countif(is_on_time) AS timely
        FROM expanded GROUP BY city,store_id,band,customer_id,CUBE(week_no,experiment_group)
      ), fixed AS (
        SELECT store_id,week_no,sum(store_cost::DECIMAL(18,4)) AS cost FROM (
            SELECT store_id,date_diff('day',p.period_start,night_date)//7+1 AS week_no,store_cost
            FROM fct_store_nights CROSS JOIN params p
        ) GROUP BY store_id,ROLLUP(week_no)
      )
      SELECT city,b.store_id,coalesce(b.week_no,0),coalesce(experiment_group,'All'),band,
             sum(n),sum(amount),sum(amount)/sum(n),
             (sum(cm)-if(experiment_group IS NULL AND band IN ('All','Night'),coalesce(cost,0),0))/sum(n),
             100*avg((n>=2)::int),100*sum(timely)/sum(n)
      FROM buyers b LEFT JOIN fixed f ON b.store_id=f.store_id AND b.week_no IS NOT DISTINCT FROM f.week_no
      GROUP BY city,b.store_id,b.week_no,experiment_group,band,cost ORDER BY ALL
    """).fetchall()
    drill = {}
    for city,store,week,arm,band,*values in stores:
        drill.setdefault(city,{}).setdefault(store,{})[f"{week}|{arm}|{band}"] = display_values(values)
    path.with_name("drill.json").write_text(json.dumps(drill,separators=(",",":"))+"\n")

    # Medians do not add. Compute them for each supported selection directly.
    medians = con.execute("""
        SELECT coalesce(city,'All'),coalesce(experiment_group,'All'),coalesce(week_no,0),
               coalesce(if(is_night IS NULL,NULL,if(is_night,'night','day')),'all'),
               median(delivered_minutes),count(*) FROM fct_orders WHERE is_post_launch
        GROUP BY CUBE(city,experiment_group,week_no,is_night) ORDER BY ALL
    """).fetchall()
    hours = con.execute("""
        SELECT city,experiment_group,week_no,order_hour,count(*) FROM fct_orders
        WHERE is_post_launch GROUP BY ALL ORDER BY ALL
    """).fetchall()
    if min(row[-1] for row in hours+medians) < 5:
        raise ValueError("Review small service cells before publication")
    # Only publish aggregate counts. A buyer belongs to one city and one arm.
    events = con.execute("""
        WITH active AS (
            SELECT DISTINCT city,experiment_group,customer_id,week_no,
                unnest(['all',if(is_night,'night','day')]) AS period
            FROM fct_orders WHERE is_post_launch
        )
        SELECT city,experiment_group,period,first_week,0,count(*) FROM (
            SELECT city,experiment_group,period,customer_id,min(week_no) first_week
            FROM active GROUP BY ALL
        ) GROUP BY ALL
        UNION ALL
        SELECT a.city,a.experiment_group,a.period,a.week_no,b.week_no,count(*)
        FROM active a JOIN active b USING(city,experiment_group,period,customer_id)
        WHERE a.week_no<b.week_no GROUP BY ALL ORDER BY ALL
    """).fetchall()
    if min(r[-1] for r in events)<5:
        raise ValueError("Review small buyer cells before publication")
    outcomes = con.execute("""
        SELECT city,experiment_group,week_no,order_hour,countif(not is_on_time),
               countif(refund_amount>0),countif(discount>0),countif(delivered_minutes<10),
               countif(delivered_minutes<=10),countif(delivered_minutes<15),countif(delivered_minutes<=15)
        FROM fct_orders WHERE is_post_launch GROUP BY ALL ORDER BY ALL
    """).fetchall()
    assert [r[:4] for r in hours]==[r[:4] for r in outcomes]
    # First observed launch purchase, prior-night status, and distinct service dates
    # are computed before dropping the user keys. Joining aggregate buyer counts
    # across time would double-count a buyer or miss a cross-period intersection.
    cross = con.execute("""
        WITH active AS (
            SELECT DISTINCT city,experiment_group,customer_id,week_no,is_night
            FROM fct_orders WHERE is_post_launch
        )
        SELECT a.city,a.experiment_group,a.week_no,b.week_no,count(*)
        FROM active a JOIN active b USING(city,experiment_group,customer_id)
        WHERE NOT a.is_night AND b.is_night GROUP BY ALL ORDER BY ALL
    """).fetchall()
    first = con.execute("""
        WITH ranked AS (
            SELECT *, row_number() OVER (PARTITION BY customer_id ORDER BY created_ist,order_id) seq,
                   min(week_no) FILTER(is_night) OVER (PARTITION BY customer_id) debut
            FROM fct_orders WHERE is_post_launch
        )
        SELECT city,experiment_group,week_no,if(is_night,'night','day'),countif(seq=1),
               countif(debut IS NULL OR debut>=week_no),count(*)
        FROM ranked GROUP BY ALL ORDER BY ALL
    """).fetchall()
    dated = con.execute("""
        WITH active AS (
            SELECT DISTINCT city,experiment_group,customer_id,week_no,order_date
            FROM fct_orders WHERE is_post_launch AND is_night
        ), spans AS (
            SELECT a.range lo,b.range hi FROM range(9,17) a,range(9,17) b WHERE a.range<=b.range
        ), buyers AS (
            SELECT city,experiment_group,lo,hi,customer_id,count(*) n FROM active
            JOIN spans ON week_no BETWEEN lo AND hi GROUP BY ALL
        )
        SELECT city,experiment_group,lo,hi,countif(n>=2),count(*) FROM buyers GROUP BY ALL ORDER BY ALL
    """).fetchall()
    if min(row[-1] for row in cross+dated+first)<5:
        raise ValueError("Review buyer history cells")
    service = {"cross":cross,"first":first,"dated":dated,"events":events,"outcomes":[r[4:] for r in outcomes],"hours":hours,"medians":{"|".join(map(str,r[:4])):float(r[4]) for r in medians}}
    path.with_name("service.json").write_text(json.dumps(service,separators=(",",":"))+"\n")
