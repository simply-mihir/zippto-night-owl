"""Did nights build a habit, are night orders extra business, and does the NIGHT15 promo earn its cost?"""
import numpy as np
import pandas as pd

from zippto.stats import mean_difference, ratio_difference
from zippto.users import WEEKS

GROSS_MARGIN = 0.22


def return_rates(users) -> pd.DataFrame:
    """Of users who ordered in one night-week, the share who ordered again exactly k weeks later.
    A growing habit would climb with k and a fad would fall. A stable group of regulars stays flat."""
    rows = []
    for name, arm in (("Free", users[users["free"]]), ("Control", users[~users["free"]])):
        active = arm[[f"night_w{w}" for w in WEEKS]].to_numpy() > 0
        for gap in range(1, 8):
            start, later = active[:, :8 - gap], active[:, gap:]
            rows.append({"group": name, "weeks_later": gap, "return_rate": later[start].mean(), "user_weeks": int(start.sum())})
    return pd.DataFrame(rows)


def early_buyers(users) -> dict:
    """Users who ordered in weeks 1 or 2: how much do they order in weeks 7 and 8, once the novelty has gone?"""
    early = users[(users["night_w1"] + users["night_w2"]) > 0]
    late = early["night_w7"] + early["night_w8"]
    return mean_difference(late[early["free"]].to_numpy(), late[~early["free"]].to_numpy())


def before_after(con, users) -> dict:
    """Day orders before and after night delivery launched. If nights only moved orders, day orders would fall."""
    change = users["day_orders"] - users["pre_orders"]
    half = 1.96 * change.std() / np.sqrt(len(change))
    gmv = con.execute("""SELECT sum(gmv) FILTER (NOT is_post_launch)::DOUBLE / 8, sum(gmv) FILTER (is_post_launch AND NOT is_night)::DOUBLE / 8,
        sum(gmv) FILTER (is_night)::DOUBLE / 8 FROM fct_orders""").fetchone()
    return {"day_orders_per_week_before": float(users["pre_orders"].sum() / 8), "day_orders_per_week_after": float(users["day_orders"].sum() / 8),
            "night_orders_per_week": float(users["night_orders"].sum() / 8), "change_per_user": float(change.mean()),
            "lo": float(change.mean() - half), "hi": float(change.mean() + half),
            "gmv_per_week_before": gmv[0], "day_gmv_per_week_after": gmv[1], "night_gmv_per_week": gmv[2]}


def promo(con, users) -> dict:
    """NIGHT15 among users who pay the fee, scaled to every user. Promo use was not random, so this is descriptive."""
    d = con.execute("""
        SELECT customer_id, sum(gmv) FILTER (promo_code IS NOT NULL)::DOUBLE AS gmv_p, count(*) FILTER (promo_code IS NOT NULL) AS n_p,
               sum(gmv) FILTER (promo_code IS NULL)::DOUBLE AS gmv_n, count(*) FILTER (promo_code IS NULL) AS n_n,
               sum(discount)::DOUBLE AS discount, sum(margin_before_store) FILTER (promo_code IS NOT NULL) AS margin_p
        FROM fct_orders WHERE is_night AND experiment_group = 'control' GROUP BY customer_id""").df().fillna(0)
    scale, orders = len(users) / (~users["free"]).sum(), d["n_p"].sum()
    cost = GROSS_MARGIN * d["discount"].sum()
    basket = ratio_difference(d["gmv_p"], d["n_p"], d["gmv_n"], d["n_n"])
    return {"basket_with": basket["treatment"], "basket_without": basket["control"], "basket_diff_lo": basket["lo"], "basket_diff_hi": basket["hi"],
            "share_of_orders": float(orders / (orders + d["n_n"].sum())), "saving_if_no_orders_lost": float(cost * scale),
            "promo_order_loss_that_cancels_saving": float(cost / (d["margin_p"].sum() + cost))}


def run(con, users) -> dict:
    return {"return_rates": return_rates(users), "early_buyers": early_buyers(users), "before_after": before_after(con, users), "promo": promo(con, users)}
