"""Bonus: do night users order more during the day too?"""
import numpy as np
import pandas as pd

from zippto.stats import bootstrap_sums, interval, mean_difference


def compare(users, mask, label) -> dict:
    """Before/after change in day orders for a group, minus the change for users with no night order."""
    never = users["night_orders"].eq(0)
    change = users["day_orders"] - users["pre_orders"]
    r = mean_difference(change[mask].to_numpy(), change[never].to_numpy())
    return {"group": label, "users": int(mask.sum()), "day_orders_before": users.loc[mask, "pre_orders"].mean(),
            "day_orders_after": users.loc[mask, "day_orders"].mean(),
            "did_vs_never": r["diff"], "lo": r["lo"], "hi": r["hi"], "p": r["p"]}


def run(con, users, seed: int = 13) -> dict:
    n = users["night_orders"]
    groups = pd.DataFrame([compare(users, n >= 1, "Any night order"), compare(users, n.between(1, 3), "1 to 3 night orders"),
                           compare(users, n >= 4, "4 or more night orders")])
    # Freeze cohort membership before measuring future daytime demand.
    early = users[[f"night_w{i}" for i in range(1, 5)]].sum(axis=1).gt(0)
    change = users["late_day_orders"] - users["pre_second_half"]
    forward = mean_difference(change[early].to_numpy(), change[~early].to_numpy())
    forward = {k: v for k, v in forward.items() if not k.startswith("lift")}
    forward.update(early_buyers=int(early.sum()), others=int((~early).sum()))
    never = users[n.eq(0)]
    baseline = {"users": len(never), "before": float(never["pre_orders"].mean()), "after": float(never["day_orders"].mean())}
    placebo_change = users["pre_second_half"] - users["pre_first_half"]
    placebo = mean_difference(placebo_change[n >= 1].to_numpy(), placebo_change[n.eq(0)].to_numpy())
    # Causal version: the random offer moved night orders. Did it move day orders?
    columns, rng = ["night_orders", "day_orders"], np.random.default_rng(seed)
    t, c = (users.loc[flag, columns].to_numpy() for flag in (users["free"], ~users["free"]))
    delta = t.mean(axis=0) - c.mean(axis=0)
    draws = bootstrap_sums(t, 2000, rng) / len(t) - bootstrap_sums(c, 2000, rng) / len(c)
    lo, hi = interval(draws[:, 1] / draws[:, 0])
    # Matched calendar weeks for never-buyers remove common weekly demand shocks.
    daily = con.execute("""SELECT customer_id, week_no, count(*) AS n FROM fct_orders
        WHERE NOT is_night GROUP BY ALL""").df().pivot(index="customer_id", columns="week_no", values="n")
    daily = daily.reindex(users.customer_id).fillna(0).to_numpy()
    start = users[[f"night_w{i}" for i in range(1,9)]].to_numpy().argmax(axis=1) + 8
    cohort = n.gt(0).to_numpy() & (start <= 12)
    idx = start[cohort, None] + np.arange(-3,4)
    path = daily[cohort][np.arange(cohort.sum())[:,None], idx].mean(axis=0)
    comparison = daily[n.eq(0).to_numpy()].mean(axis=0)[idx].mean(axis=0)
    event = pd.DataFrame(dict(relative_week=np.arange(-3,4), users=cohort.sum(), adopters=path,
                              never=comparison, gap=path-comparison))
    cohorts = users.assign(night_buyer=n.gt(0), both=n.gt(0) & users.day_orders.gt(0)).groupby(
        ["city", "experiment_group", "night_buyer"], as_index=False).agg(
            assigned=("night_orders","size"), day_orders=("day_orders","sum"), both=("both","sum"))
    # Freeze membership over launch weeks. Only aggregate measures leave DuckDB.
    # Cohorts overlap. Select exactly one before summing across order dimensions.
    segments = con.execute("""
        WITH scoped AS (
            SELECT *, bool_or(is_night) OVER w AS night_buyer,
                   bool_or(NOT is_night) OVER w AS day_buyer,
                   count(*) OVER (PARTITION BY customer_id,week_no) >= 2 AS weekly_repeat,
                   count(*) OVER w >= 2 AS repeat_buyer
            FROM fct_orders WHERE is_post_launch WINDOW w AS (PARTITION BY customer_id)
        )
        SELECT cohort, city, experiment_group, week_no, is_night,
               count(*) AS orders, sum(gmv) AS gmv, sum(refund_amount) AS refunds,
               sum(discount) AS discounts, countif(is_on_time) AS on_time
        FROM scoped CROSS JOIN unnest(['all','night','day','repeat','weekly-repeat']) t(cohort)
        WHERE CASE cohort WHEN 'night' THEN night_buyer WHEN 'day' THEN day_buyer
                          WHEN 'weekly-repeat' THEN weekly_repeat WHEN 'repeat' THEN repeat_buyer ELSE true END
        GROUP BY ALL ORDER BY ALL""").df()
    if segments.orders.min() < 5:
        raise ValueError("Review small cohort cells before publication")
    return {"segments": segments, "cohorts": cohorts, "event": event, "forward": forward, "groups": groups, "never_night_users": baseline, "placebo_before_launch": placebo,
            "offer_effect_on_day_orders": mean_difference(t[:, 1], c[:, 1]),
            "day_orders_per_extra_night_order": {"estimate": float(delta[1] / delta[0]), "lo": lo, "hi": hi}}
