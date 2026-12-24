"""M4: free delivery versus control, analysed by assignment (intention to treat)."""
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.stats.multitest import multipletests

from zippto.stats import bootstrap_sums, interval, mean_difference, ratio_difference
from zippto.users import WEEKS
from zippto.policy import PAID_FEE

REPS = 2000


def split(users, column):
    return users.loc[users["free"], column].to_numpy(), users.loc[~users["free"], column].to_numpy()


def randomisation(users) -> pd.DataFrame:
    free = int(users["free"].sum())
    rows = [{"check": "Group sizes, 50/50 split", "free": free, "control": len(users) - free,
             "p": stats.chisquare([free, len(users) - free]).pvalue}]
    table = pd.crosstab(users["city"], users["free"])
    rows.append({"check": "City mix", "free": np.nan, "control": np.nan, "p": stats.chi2_contingency(table).pvalue})
    for column, label in (("pre_orders", "Orders before launch"), ("pre_gmv", "GMV before launch"), ("tenure_days", "Account age, days")):
        r = mean_difference(*split(users, column))
        rows.append({"check": label, "free": r["treatment"], "control": r["control"], "p": r["p"]})
    out = pd.DataFrame(rows)
    out["p_holm"] = multipletests(out["p"], method="holm")[1]
    return out


def primary(users) -> pd.DataFrame:
    t, c = users[users["free"]], users[~users["free"]]
    results = {
        "Night conversion (share of users)": mean_difference(*split(users.assign(x=(users["night_orders"] > 0).astype(float)), "x")),
        "Night orders per user": mean_difference(*split(users, "night_orders")),
        "Night AOV (Rs per order)": ratio_difference(t["night_gmv"], t["night_orders"], c["night_gmv"], c["night_orders"]),
        "Night margin per user, before store cost (Rs)": mean_difference(*split(users, "night_margin")),
    }
    out = pd.DataFrame(results).T.rename_axis("metric").reset_index()
    out["p_holm"] = multipletests(out["p"].astype(float), method="holm")[1]
    return out


def secondary(users) -> pd.DataFrame:
    t, c = users[users["free"]], users[~users["free"]]
    results = {
        "Night margin per order, before store cost (Rs)": ratio_difference(t["night_margin"], t["night_orders"], c["night_margin"], c["night_orders"]),
        "Night margin per user after refunds (Rs)": mean_difference(*split(users, "night_margin_after_refund")),
        "Night on-time share": ratio_difference(t["night_on_time"], t["night_orders"], c["night_on_time"], c["night_orders"]),
        "Night refund rate": ratio_difference(t["night_refund"], t["night_gmv"], c["night_refund"], c["night_gmv"]),
        "Day orders per user": mean_difference(*split(users, "day_orders")),
        "Day margin per user (Rs)": mean_difference(*split(users, "day_margin")),
        "Day + night margin per user, before store cost (Rs)": mean_difference(*split(users.assign(x=users["day_margin"] + users["night_margin"]), "x")),
    }
    out = pd.DataFrame(results).T.rename_axis("metric").reset_index()
    out["p_holm"] = multipletests(out.p.astype(float), method="holm")[1]
    return out


def balance(users):
    features = pd.concat([users[["pre_orders","pre_gmv","tenure_days"]],
                          pd.get_dummies(users.city, dtype=float)], axis=1)
    t, c = features[users.free], features[~users.free]
    sd = np.sqrt((t.var() + c.var()) / 2)
    return ((t.mean() - c.mean()) / sd).rename("smd").rename_axis("feature").reset_index()


def night_buyers(users) -> pd.DataFrame:
    """Frequency among users who ordered at night. Descriptive: who ends up in this group could depend on the offer."""
    buyers = users[users["night_orders"] > 0]
    results = {"Night orders per night buyer": mean_difference(*split(buyers, "night_orders")),
               "Share of night buyers with 2 or more": mean_difference(
                   *split(buyers.assign(x=(buyers["night_orders"] >= 2).astype(float)), "x"))}
    out = pd.DataFrame(results).T.rename_axis("metric").reset_index()
    out["p_holm"] = multipletests(out.p.astype(float), method="holm")[1]
    return out


def robustness(users, seed: int = 11) -> pd.DataFrame:
    """Same effects under a user bootstrap and with pre-launch covariates (regression-adjusted CUPED)."""
    rng = np.random.default_rng(seed)
    columns = ["night_orders", "night_margin"]
    t, c = users.loc[users["free"], columns].to_numpy(), users.loc[~users["free"], columns].to_numpy()
    draws = bootstrap_sums(t, REPS, rng) / len(t) - bootstrap_sums(c, REPS, rng) / len(c)
    covariates = pd.concat([users[["pre_orders", "pre_gmv", "tenure_days"]],
                            pd.get_dummies(users["city"], drop_first=True, dtype=float)], axis=1)
    centred = covariates - covariates.mean()
    flag = users["free"].astype(float).rename("free")
    design = sm.add_constant(pd.concat([flag, centred, centred.mul(flag, axis=0).add_suffix("_x")], axis=1))
    rows = []
    for i, column in enumerate(columns):
        simple = mean_difference(*split(users, column))
        fit = sm.OLS(users[column], design).fit(cov_type="HC1")
        lo, hi = fit.conf_int().loc["free"]
        blo, bhi = interval(draws[:, i])
        rows += [{"metric": column, "method": "Difference in means", "diff": simple["diff"], "lo": simple["lo"], "hi": simple["hi"]},
                 {"metric": column, "method": "User bootstrap", "diff": draws[:, i].mean(), "lo": blo, "hi": bhi},
                 {"metric": column, "method": "Covariate adjusted", "diff": fit.params["free"], "lo": lo, "hi": hi}]
    return pd.DataFrame(rows)


def weekly(users) -> pd.DataFrame:
    return pd.DataFrame([{"week": w, **mean_difference(*split(users, f"night_w{w}"))} for w in WEEKS])


def weekly_margin(users) -> pd.DataFrame:
    return pd.DataFrame([{"week": w, **mean_difference(*split(users, f"margin_w{w}"))} for w in WEEKS])


def novelty(users) -> dict:
    """Per-user linear trend, compared between arms, so repeated orders by one user stay in one unit."""
    weeks = np.array(list(WEEKS), dtype=float)
    weight = (weeks - weeks.mean()) / ((weeks - weeks.mean()) ** 2).sum()
    counts = users[[f"night_w{w}" for w in WEEKS]].to_numpy()
    frame = users.assign(slope=counts @ weight, late=counts[:, 6:].sum(axis=1), early=counts[:, :2].sum(axis=1))
    slopes = {name: arm["slope"] for name, arm in (("free", frame[frame["free"]]), ("control", frame[~frame["free"]]))}
    own = {name: {"slope": float(s.mean()), "p": float(stats.ttest_1samp(s, 0).pvalue)} for name, s in slopes.items()}
    # All assigned users remain in the denominator, including nonbuyers.
    frame["late_active"] = (frame.late > 0).astype(float)
    frame["both_late"] = (counts[:, 6:] > 0).all(axis=1).astype(float)
    return {"late_active": mean_difference(*split(frame, "late_active")),
            "both_late": mean_difference(*split(frame, "both_late")),
            "slope_difference": mean_difference(*split(frame, "slope")), "own_trend": own,
            "weeks_1_2": mean_difference(*split(frame, "early")), "weeks_7_8": mean_difference(*split(frame, "late"))}


def by_city(users) -> tuple[pd.DataFrame, float]:
    rows = [{"city": city, **mean_difference(*split(frame, "night_orders"))} for city, frame in users.groupby("city")]
    out = pd.DataFrame(rows)
    weight = 1 / out["se"] ** 2
    q = (weight * (out["diff"] - (weight * out["diff"]).sum() / weight.sum()) ** 2).sum()
    return out, float(stats.chi2.sf(q, len(out) - 1))


def economics(users) -> dict:
    t, c = users[users["free"]], users[~users["free"]]
    unit_t, unit_c = (g["night_margin"].sum() / g["night_orders"].sum() for g in (t, c))
    rate_t, rate_c = t["night_orders"].mean(), c["night_orders"].mean()
    fee_lost, new_orders = -PAID_FEE * rate_c, (rate_t - rate_c) * unit_t
    total = t["night_margin"].mean() - c["night_margin"].mean()
    return {"lift_needed_to_pay_back": float(unit_c / unit_t - 1), "fee_given_up_per_user": float(fee_lost),
            "margin_from_extra_orders_per_user": float(new_orders), "mix_per_user": float(total - fee_lost - new_orders),
            "net_per_user": float(total), "cost_over_8_weeks": float(-total * len(t))}


def randomization_check(users, draws=4999):
    """Fixed-size assignment under the sharp null. Permute users, preserving zeros."""
    rng = np.random.default_rng(740)
    x = users[["night_orders", "night_margin"]].to_numpy()
    n = int(users.free.sum())
    total = x.sum(axis=0)
    def effect(indices):
        treated = x[indices].sum(axis=0)
        return treated/n - (total-treated)/(len(x)-n)
    observed = effect(users.free.to_numpy())
    extreme = np.zeros(2, dtype=int)
    for _ in range(draws):
        extreme += np.abs(effect(rng.permutation(len(x))[:n])) >= np.abs(observed)-1e-10
    return pd.DataFrame(dict(outcome=["Orders per user", "Margin per user"], effect=observed,
                             shuffles=draws, p_random=(1+extreme)/(draws+1)))


def congestion(con):
    # The split is descriptive. Volume and the buyers selected can both respond to assignment.
    return con.execute("""
        WITH loads AS (
            SELECT *, count(*) OVER (PARTITION BY store_id, order_date) AS load_n
            FROM fct_orders WHERE is_night
        ), ranked AS (
            SELECT *, median(load_n) OVER (PARTITION BY store_id) AS typical FROM loads
        ), rates AS (
            SELECT IF(load_n > typical, 'Above median', 'At or below median') AS congestion,
                   experiment_group, count(*) AS orders, 100*avg(is_on_time::int) AS on_time,
                   avg(delivered_minutes) AS minutes, avg(margin_before_store) AS margin
            FROM ranked GROUP BY ALL
        ) SELECT * FROM rates ORDER BY 1,2""").df()


def run(con, users) -> dict:
    primary_table = primary(users)
    cities, heterogeneity = by_city(users)
    se = float(primary_table.loc[1, "se"])
    return {"randomization_check": randomization_check(users), "congestion": congestion(con), "balance": balance(users), "randomisation": randomisation(users), "primary": primary_table, "secondary": secondary(users),
            "night_buyers": night_buyers(users), "weekly_margin": weekly_margin(users),
            "robustness": robustness(users), "weekly": weekly(users), "novelty": novelty(users), "by_city": cities,
            "city_heterogeneity_p": heterogeneity, "economics": economics(users),
            "minimum_detectable_lift": 2.8016 * se / float(primary_table.loc[1, "control"])}
