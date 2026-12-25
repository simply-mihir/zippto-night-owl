"""Aggregate locally so no buyer identifiers or order records reach Streamlit."""
import numpy as np
import pandas as pd

BANDS = ("00-04 Night", "06-11 Morning", "11-16 Afternoon", "16-22 Evening", "22-24 Late evening")


def repeat_counts(con):
    """Disjoint cities and arms add. Weeks, stores and bands require distinct counts.

    For each band subset, count buyers and repeaters over every contiguous week
    range, separately within each store and across all stores in the city.
    """
    data = con.execute("""SELECT city, experiment_group, store_id, customer_id, week_no, hour_band
                          FROM fct_orders ORDER BY city, experiment_group, customer_id""").df()
    if data.groupby("customer_id")[["city","experiment_group"]].nunique().max().max() != 1:
        raise ValueError("Buyer counts require disjoint cities and arms")
    data["bit"] = data.hour_band.map({b: 1 << i for i, b in enumerate(BANDS)}).astype(int)
    rows = []
    for (city, arm), group in data.groupby(["city", "experiment_group"]):
        for store, frame in [("*", group), *group.groupby("store_id")]:
            ids, unique = pd.factorize(frame.customer_id)
            loc = ids * 16 + frame.week_no.to_numpy() - 1
            bits = frame.bit.to_numpy()
            for mask in range(1, 32):
                counts = np.bincount(loc[(bits & mask) != 0], minlength=len(unique)*16).reshape(-1, 16)
                cumulative = np.cumsum(counts.T, axis=0, dtype=np.int32)
                for first in range(16):
                    block = cumulative[first:]
                    if first:
                        block = block - cumulative[first-1]
                    buyers = np.count_nonzero(block, axis=1)
                    repeat = np.count_nonzero(block >= 2, axis=1)
                    rows.extend((city, arm, store, mask, first+1, first+j+1, int(n), int(r))
                                for j, (n, r) in enumerate(zip(buyers, repeat)) if n)
    return pd.DataFrame(rows, columns=["city","experiment_group","store_id","mask","first_week",
                                       "last_week","customers","repeat_customers"])


def export(con, target):
    target.mkdir(parents=True, exist_ok=True)
    # Joint counts support set operations without exporting individual purchases.
    # Money uses separate, coarser totals to avoid publishing singleton amounts.
    tables = {
        "outcomes": """SELECT city, week_no, is_night, experiment_group,
            CASE WHEN delivered_minutes<10 THEN 0 WHEN delivered_minutes=10 THEN 1
                 WHEN delivered_minutes<15 THEN 2 WHEN delivered_minutes=15 THEN 3 ELSE 4 END AS duration,
            sign(delivered_minutes-promised_minutes) AS timing, discount>0 AS discounted,
            CASE WHEN refund_amount=0 THEN 0 WHEN refund_amount=gmv THEN 2 ELSE 1 END AS refund,
            delivery_fee::INTEGER AS fee, count(*) AS n
            FROM fct_orders GROUP BY ALL ORDER BY ALL""",
        "amounts": """WITH flags AS (
            SELECT week_no, gmv, refund_amount, unnest([
              if(refund_amount=gmv,'full',NULL),
              if(refund_amount>0 AND refund_amount<gmv,'partial',NULL),
              if(refund_amount>0,'refunded',NULL), if(discount>0,'discounted',NULL),
              if(is_on_time,'ontime','late'), if(delivery_fee=0,'waived','paid')
            ]) AS outcome FROM fct_orders)
            SELECT week_no, outcome, count(*) AS n,
                if(count(*)>=2,sum(gmv),NULL) AS gross,
                if(count(*)>=2,sum(gmv-refund_amount),NULL) AS net
            FROM flags WHERE outcome IS NOT NULL GROUP BY ALL ORDER BY ALL""",
        "audiences": """WITH users AS (
            SELECT city, experiment_group, customer_id, is_night, week_no, is_on_time,
                   bool_or(is_night) over(partition by customer_id) AS ever_night
            FROM fct_orders WHERE is_post_launch)
            SELECT city, experiment_group, is_night, coalesce(week_no,0) AS week_no,
                   count(distinct customer_id) filter(not is_on_time) AS late_buyers,
                   countif(not ever_night) AS never_night
            FROM users GROUP BY GROUPING SETS ((city,experiment_group,is_night,week_no),
                (city,experiment_group,is_night)) ORDER BY ALL""",
        "orders": """SELECT city, store_id, week_no, hour_band, is_night, experiment_group,
              count(*) AS n, sum(gmv) AS gmv, sum(discount) AS discount, sum(delivery_fee) AS delivery_fee,
              sum(refund_amount) AS refund_amount, sum(is_on_time::INT) AS on_time_count,
              countif(delivered_minutes < promised_minutes) AS early_count,
              countif(refund_amount = gmv AND gmv > 0) AS full_refunds,
              countif(refund_amount > 0 AND refund_amount < gmv) AS partial_refunds,
              countif(refund_amount > 0) AS refunded_orders, countif(delivered_minutes <= 10) AS within_ten,
              countif(refund_amount > 0 AND discount>0) AS refunded_discounted,
              countif(refund_amount > 0 AND NOT is_on_time) AS late_refunded,
              countif(delivered_minutes < 15) AS under_fifteen, countif(delivered_minutes < 10) AS under_ten, countif(delivered_minutes <= 15) AS within_fifteen, countif(discount > 0) AS discounted,
              sum(delivered_minutes) AS minutes, round(sum(margin_before_store),4) AS margin_before_store
              FROM fct_orders GROUP BY ALL ORDER BY ALL""",
        "store_nights": """SELECT city, store_id, (date_diff('day', DATE '2026-08-03', night_date) // 7 + 1) AS week_no,
              sum(store_cost) AS store_cost FROM fct_store_nights GROUP BY ALL ORDER BY ALL""",
        "history": """SELECT city, order_date AS date, count(*) AS orders FROM fct_orders
              WHERE is_night GROUP BY ALL ORDER BY ALL"""}
    for name, query in tables.items():
        frame = con.execute(query).df()
        if name == "orders" and frame.n.min() < 5:
            raise ValueError("Review small cells before publishing")
        frame.to_parquet(target / f"{name}.parquet", index=False)
    repeat_counts(con).to_parquet(target / "buyers.parquet", index=False)
