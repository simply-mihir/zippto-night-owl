"""How many night stores should each city run, and what is each option worth?

Demand is city-level behaviour of the paid (control) group scaled to every user. `kept` is the share of a closed
store's orders that move to the stores that stay open.
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from zippto.policy import NIGHT_COST, NIGHTS, STORES_PER_CITY, PLAN, START, TRIAL, PILOT_PAIRS
from zippto.stats import bootstrap_sums, interval, mean_difference

REPS = 2000
COLUMNS = ["night_orders", "night_margin", "night_margin_after_refund"]
OPTIONS = {
    "End free delivery, keep all 16 stores": dict.fromkeys(PLAN, 4),
    "Bengaluru and Mumbai only, 4 stores each": {"Bengaluru": 4, "Mumbai": 4},
    "Bengaluru and Mumbai only, 3 stores each": START,
    "Recommended: 3 + 3 stores, trial 2 + 2": PLAN,
}


def city_base(users: pd.DataFrame, seed: int = 23) -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    """8-week night totals per city if everyone pays Rs 25, with bootstrap draws."""
    rng, rows, draws = np.random.default_rng(seed), [], {}
    for city, frame in users.groupby("city"):
        paid = frame[~frame["free"]]
        scale = len(frame) / len(paid)
        values = paid[COLUMNS].to_numpy()
        rows.append({"city": city, **dict(zip(("orders", "margin", "margin_after_refunds"), values.sum(axis=0) * scale))})
        draws[city] = bootstrap_sums(values, REPS, rng) * scale
    return pd.DataFrame(rows), draws


def demand_kept(stores, kept):
    """Share of city demand still served. Stores in a city have near-identical volumes, so each holds a quarter."""
    open_share = stores / STORES_PER_CITY
    return np.where(np.asarray(stores) > 0, open_share + kept * (1 - open_share), 0.0)


def plan_value(margin, stores, kept):
    return margin * demand_kept(stores, kept) - stores * NIGHTS * NIGHT_COST


def plans(base: pd.DataFrame, draws: dict) -> pd.DataFrame:
    rows = []
    for r in base.itertuples():
        for stores in (4, 3, 2, 1):
            cost = stores * NIGHTS * NIGHT_COST
            lo, hi = interval(draws[r.city][:, 1] - cost)
            share = stores / STORES_PER_CITY
            needed = {name: (cost / m - share) / (1 - share) if stores < 4 else np.nan
                      for name, m in (("before", r.margin), ("after", r.margin_after_refunds))}
            beat_four = (plan_value(r.margin, 4, 1.0) + cost) / r.margin
            rows.append({"city": r.city, "stores": stores, "orders_per_store_night": r.orders / NIGHTS / stores,
                         "value_all_kept": plan_value(r.margin, stores, 1.0), "lo": lo, "hi": hi,
                         "value_half_kept": float(plan_value(r.margin, stores, 0.5)),
                         "value_none_kept": float(plan_value(r.margin, stores, 0.0)),
                         "after_refunds_all_kept": plan_value(r.margin_after_refunds, stores, 1.0),
                         "kept_to_break_even": needed["before"], "kept_to_break_even_after_refunds": needed["after"],
                         "kept_to_beat_four_stores": max(0.0, (beat_four - share) / (1 - share)) if stores < 4 else np.nan})
    return pd.DataFrame(rows)


def options(users, base, draws) -> pd.DataFrame:
    fixed = 4 * STORES_PER_CITY * NIGHTS * NIGHT_COST
    rng = np.random.default_rng(29)
    actual = bootstrap_sums(users[COLUMNS].to_numpy(), REPS, rng)
    lo, hi = interval(actual[:, 1] - fixed)
    rows = [{"option": "Today: half free, all 16 stores", "night_stores": 16, "value": users["night_margin"].sum() - fixed, "lo": lo, "hi": hi,
             "value_half_kept": np.nan, "after_refunds": users["night_margin_after_refund"].sum() - fixed, "after_refunds_half_kept": np.nan}]
    table = base.set_index("city")
    for name, plan in OPTIONS.items():
        cost = sum(plan.values()) * NIGHTS * NIGHT_COST
        lo, hi = interval(sum(draws[c][:, 1] for c in plan) - cost)
        half, half_refunds = (sum(float(plan_value(table.loc[c, column], s, 0.5)) for c, s in plan.items())
                              if any(s < 4 for s in plan.values()) else np.nan for column in ("margin", "margin_after_refunds"))
        rows.append({"option": name, "night_stores": sum(plan.values()), "value": sum(table.loc[c, "margin"] for c in plan) - cost,
                     "lo": lo, "hi": hi, "value_half_kept": half,
                     "after_refunds": sum(table.loc[c, "margin_after_refunds"] for c in plan) - cost, "after_refunds_half_kept": half_refunds})
    return pd.DataFrame(rows)


def sensitivity(base, draws):
    """Compare paid plans under identical transfer and incremental delivery costs."""
    rows = []
    for plan in (START, PLAN):
        for kept in (0, 0.5, 0.75, 1):
            for extra in (0, 5, 10):
                def value(city, orders, margin):
                    return plan_value(margin - extra * orders, plan[city], kept)
                estimate = sum(value(r.city, r.orders, r.margin_after_refunds)
                               for r in base.itertuples() if r.city in plan)
                sims = sum(value(c, draws[c][:, 0], draws[c][:, 2]) for c in plan)
                lo, hi = interval(sims)
                rows.append(dict(stores=sum(plan.values()), transfer_pct=100*kept, extra_rider=extra,
                                 margin=estimate, lo=lo, hi=hi))
    return pd.DataFrame(rows)


def loyalty(con) -> pd.DataFrame:
    """If customers had a favourite night store, they would return to it more often than chance."""
    return con.execute("""
        WITH n AS (SELECT * FROM fct_orders WHERE is_night),
        pairs AS (SELECT city, store_id = lag(store_id) OVER (PARTITION BY customer_id ORDER BY created_ist, order_id) AS same FROM n),
        shares AS (SELECT city, count(*) * 1.0 / sum(count(*)) OVER (PARTITION BY city) AS share FROM n GROUP BY city, store_id)
        SELECT city, count(same) AS repeat_orders, avg(same::INT) AS same_store_share,
               (SELECT sum(share * share) FROM shares s WHERE s.city = pairs.city) AS expected_by_chance
        FROM pairs GROUP BY city ORDER BY city""").df()


def closed_store_users(con, users) -> dict:
    """Natural test: do users whose usual daytime store is shut at night order less at night? Ties are left out."""
    usual = con.execute("""
        WITH k AS (SELECT customer_id, store_id, count(*) AS n FROM fct_orders WHERE NOT is_post_launch GROUP BY ALL),
        top AS (SELECT * FROM k QUALIFY n = max(n) OVER (PARTITION BY customer_id))
        SELECT customer_id, any_value(night_enabled) AS open_at_night FROM top JOIN dim_store USING (store_id)
        GROUP BY customer_id HAVING count(*) = 1""").df()
    merged = users.merge(usual, on="customer_id")
    shut, is_open = (merged.loc[merged["open_at_night"].eq(flag), "night_orders"].to_numpy() for flag in (False, True))
    return {"users_shut": len(shut), "users_open": len(is_open), **mean_difference(shut, is_open)}


def busy_effect(con) -> dict:
    """Change in on-time share per 10 extra orders in a store-night, comparing each store with itself."""
    s = con.execute("""SELECT store_id, order_date, count(*) AS orders, avg(is_on_time::INT) AS on_time
        FROM fct_orders WHERE is_night GROUP BY ALL ORDER BY ALL""").df()
    fit = smf.wls("on_time ~ orders + C(store_id)", s, weights=s["orders"]).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(s.order_date)[0]})
    lo, hi = fit.conf_int().loc["orders"]
    return {"per_10_orders": float(10 * fit.params["orders"]), "lo": float(10 * lo), "hi": float(10 * hi),
            "busiest_store_night": int(s["orders"].max())}


def baskets(con) -> pd.DataFrame:
    """Paid-fee orders only: which baskets lose money even before store cost?"""
    return con.execute("""
        WITH n AS (SELECT gmv, margin_before_store AS m, CASE WHEN gmv < 150 THEN 'Under 150' WHEN gmv < 300 THEN '150 to 299'
                WHEN gmv < 450 THEN '300 to 449' WHEN gmv < 600 THEN '450 to 599' ELSE '600 and over' END AS basket
            FROM fct_orders WHERE is_night AND experiment_group = 'control')
        SELECT basket, count(*) AS orders, 100.0 * count(*) / sum(count(*)) OVER () AS share_pct, avg(m) AS margin_before_store
        FROM n GROUP BY basket ORDER BY min(gmv)""").df()


def stop_levels(base: pd.DataFrame) -> dict:
    """Orders per store-night that cover store cost after refunds, for the two trial cities."""
    unit = (base.set_index("city")["margin_after_refunds"] / base.set_index("city")["orders"])
    return {f"stop_{city.lower()}": float(np.ceil(NIGHT_COST / unit[city])) for city in TRIAL}


def fee_test(users) -> dict:
    """Design for the next experiment: Rs 25 against Rs 35 in Bengaluru and Mumbai for 8 weeks."""
    pool = users[users["city"].isin(START)]
    paid = pool[~pool["free"]]
    per_arm, unit = len(pool) / 2, paid["night_margin"].sum() / paid["night_orders"].sum()
    rate, extra = paid["night_orders"].mean(), 10.0
    detectable = 2.8016 * paid["night_margin"].std() * np.sqrt(2 / per_arm)
    from scipy.stats import norm
    n3 = len(pool) // 3
    # Two comparisons against the same reference, family alpha 5%.
    mde3 = (norm.ppf(1-.05/4) + norm.ppf(.80)) * paid.night_margin.std() * np.sqrt(2/n3)
    return {"three_arm_n": n3, "three_arm_mde": float(mde3), "users_per_arm": int(per_arm), "margin_per_order_at_25": float(unit), "extra_fee": extra,
            "gain_per_user_if_no_orders_lost": float(extra * rate), "order_loss_that_cancels_gain": float(extra / (unit + extra)),
            "smallest_detectable_margin_change_per_user": float(detectable)}


def thresholds(con):
    return con.execute("""
        SELECT floor_inr, count(*) AS excluded, countif(margin_before_store < 0) AS losses,
            round(-sum(least(margin_before_store,0)),2) AS loss_avoided,
            round(sum(greatest(margin_before_store,0)),2) AS gain_forgone,
            round(-sum(margin_before_store),2) AS net_change
        FROM fct_orders CROSS JOIN (VALUES (150),(180),(200),(250),(1000000)) t(floor_inr)
        WHERE is_night AND experiment_group='control' AND gmv < floor_inr
        GROUP BY floor_inr ORDER BY floor_inr""").df().replace({"floor_inr": {1000000: "All"}})


def crossover(base):
    # Core cities cancel when comparing ten to six. Only trial-city costs and demand differ.
    trial = base[base.city.isin(TRIAL)]
    cost = sum(TRIAL.values()) * NIGHTS * NIGHT_COST
    return {str(extra): float(2*cost/(trial.margin_after_refunds - extra*trial.orders).sum()-1)
            for extra in (0, 5, 10)}


def pilot_exposure(base):
    """Four weeks, half the nights per city at four sites, half with reduced coverage."""
    full = base.margin_after_refunds.sum() - len(base)*STORES_PER_CITY*NIGHTS*NIGHT_COST
    rows = []
    for transfer in (0,.5,1):
        for cost in (0,5):
            reduced = sum(plan_value(r.margin_after_refunds - cost*r.orders, PLAN[r.city], transfer)
                          for r in base.itertuples())
            scale = PILOT_PAIRS/NIGHTS
            rows.append(dict(transfer_pct=100*transfer, extra_rider=cost, baseline=2*full*scale,
                             contribution=(full+reduced)*scale, incremental=(reduced-full)*scale))
    return pd.DataFrame(rows)


def run(con, users) -> dict:
    base, draws = city_base(users)
    return {"pilot": pilot_exposure(base), "thresholds": thresholds(con), "crossover": crossover(base), "sensitivity": sensitivity(base, draws), "city_base": base, "plans": plans(base, draws), "options": options(users, base, draws), "loyalty": loyalty(con),
            "closed_store_users": closed_store_users(con, users), "busy_effect": busy_effect(con), "baskets": baskets(con),
            "fee_test": fee_test(users) | stop_levels(base)}
