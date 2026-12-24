"""M2: are nights margin-positive, and what would make them so?"""
import numpy as np
import pandas as pd

from zippto.stats import bootstrap_sums, interval

REPS = 2000
from zippto.policy import STORES_PER_CITY, NIGHTS, NIGHT_COST, GROSS


def scenarios(users: pd.DataFrame, seed: int = 7) -> pd.DataFrame:
    """Scale one arm's behaviour to every user in the city. Assumes it carries over to the other arm."""
    rng, rows = np.random.default_rng(seed), []
    store_nights = STORES_PER_CITY * NIGHTS
    for city, frame in users.groupby("city"):
        for name, arm in (("Everyone pays Rs 25", frame[~frame["free"]]), ("Everyone gets free delivery", frame[frame["free"]])):
            scale = len(frame) / len(arm)
            columns = arm[["night_orders", "night_margin", "night_margin_after_refund"]].to_numpy()
            totals, draws = columns.sum(axis=0), bootstrap_sums(columns, REPS, rng)

            def per_order(sums, column):
                return sums[..., column] / sums[..., 0] - NIGHT_COST * store_nights / (scale * sums[..., 0])
            lo, hi = interval(per_order(draws, 1))
            lo_r, hi_r = interval(per_order(draws, 2))
            unit = totals[1] / totals[0]
            rows.append({"scenario": name, "city": city, "orders_per_store_night": scale * totals[0] / store_nights,
                         "margin_before_store": unit, "break_even_orders": NIGHT_COST / unit,
                         "margin_per_order": per_order(totals, 1), "lo": lo, "hi": hi,
                         "share_of_draws_positive": float((per_order(draws, 1) > 0).mean()),
                         "after_refunds": per_order(totals, 2), "after_refunds_lo": lo_r, "after_refunds_hi": hi_r,
                         "total_8_weeks": scale * totals[1] - NIGHT_COST * store_nights})
    return pd.DataFrame(rows).sort_values(["scenario", "margin_per_order"], ascending=[False, False]).reset_index(drop=True)


def gap(con) -> pd.DataFrame:
    """Walk from day margin to night margin, one component at a time."""
    f = con.execute("""SELECT is_night, avg(gmv)::DOUBLE gmv, avg(discount)::DOUBLE discount, avg(delivery_fee)::DOUBLE fee,
        avg(rider_cost) rider, avg(margin_before_store) before_store, count(*) n
        FROM fct_orders WHERE is_post_launch GROUP BY 1 ORDER BY 1""").df()
    day, night = f.iloc[0], f.iloc[1]
    cost = con.execute("SELECT sum(store_cost) FROM fct_store_nights").fetchone()[0]
    steps = [("Day margin per order", day.before_store), ("Smaller baskets", GROSS * (night.gmv - day.gmv)),
             ("Discounts", -GROSS * (night.discount - day.discount)), ("Delivery fee", night.fee - day.fee),
             ("Rider cost", day.rider - night.rider), ("Night store cost", -cost / night.n)]
    steps.append(("Night margin per order", sum(value for _, value in steps)))
    return pd.DataFrame(steps, columns=["step", "inr_per_order"])


def store_nights(con) -> pd.DataFrame:
    return con.execute("""SELECT city, count(*) AS store_nights, avg(orders) AS avg_orders,
        count(*) FILTER (margin_before_store > store_cost) AS profitable_nights,
        100.0 * count(*) FILTER (margin_before_store > store_cost) / count(*) AS profitable_pct,
        sum(margin_before_store - store_cost) AS total_margin
        FROM fct_store_nights GROUP BY 1 ORDER BY total_margin DESC""").df()


def run(con, users) -> dict:
    build_up = con.execute("SELECT * FROM mart_unit_economics ORDER BY hour_band, city").df()
    service = con.execute("""SELECT IF(is_night,'Night','Day') AS period, count(*) AS orders,
        countif(is_on_time) AS on_time, countif(delivered_minutes <= 10) AS within_ten,
        100*avg((delivered_minutes <= 10)::INT) AS ten_pct, countif(refund_amount>0) AS refunded,
        100*avg((refund_amount>0)::INT) AS incidence FROM fct_orders WHERE is_post_launch GROUP BY ALL ORDER BY 1""").df()
    return {"service": service, "gap": gap(con), "store_nights": store_nights(con), "scenarios": scenarios(users), "build_up": build_up}
