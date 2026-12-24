import numpy as np
import pandas as pd
import pytest
from scipy import stats as sps

from zippto import day_orders, economics, experiment, forecast, habit, stores
from zippto.pipeline import RAW, answer
from zippto.stats import bootstrap_sums, mean_difference
from zippto.users import user_table


@pytest.fixture(scope="session")
def users(con):
    return user_table(con)


@pytest.fixture(scope="session")
def scenarios(users):
    return economics.scenarios(users)


def test_user_table_covers_every_assigned_user_and_every_order(con, users):
    assert len(users) == users["customer_id"].nunique() == 42000
    night, day, pre = con.execute("SELECT count(*) FILTER (is_night), count(*) FILTER (is_post_launch AND NOT is_night), "
                                  "count(*) FILTER (NOT is_post_launch) FROM fct_orders").fetchone()
    assert (users["night_orders"].sum(), users["day_orders"].sum(), users["pre_orders"].sum()) == (night, day, pre)
    assert users[[f"night_w{w}" for w in range(1, 9)]].sum(axis=1).equals(users["night_orders"])


def test_mean_difference_matches_scipy_welch(users):
    t, c = experiment.split(users, "night_margin")
    ours, ref = mean_difference(t, c), sps.ttest_ind(t, c, equal_var=False)
    ci = ref.confidence_interval()
    assert (ours["lo"], ours["hi"]) == pytest.approx((ci.low, ci.high), abs=0.002)
    assert mean_difference(*experiment.split(users, "day_orders"))["p"] == pytest.approx(
        sps.ttest_ind(*experiment.split(users, "day_orders"), equal_var=False).pvalue, abs=1e-4)


def test_fast_bootstrap_matches_theory(users):
    x = users[["night_orders", "night_margin"]].to_numpy()
    draws = bootstrap_sums(x, 2000, np.random.default_rng(1)) / len(x)
    assert draws.mean(axis=0) == pytest.approx(x.mean(axis=0), rel=0.005)
    assert draws.std(axis=0) == pytest.approx(x.std(axis=0) / np.sqrt(len(x)), rel=0.08)


def test_experiment_effect_matches_independent_pandas(users, clean):
    groups = pd.read_csv(RAW / "experiment_assignment.csv").set_index("customer_id")["experiment_group"]
    night = clean[clean["post"] & clean["night"]]
    margin = night.groupby(night["customer_id"].map(groups))["margin"].sum() / groups.value_counts()
    assert experiment.economics(users)["net_per_user"] == pytest.approx(margin["free_delivery"] - margin["control"], abs=1e-6)


def test_method_has_the_right_false_positive_rate(users):
    """Shuffle the group labels 1,000 times: a sound test should flag about 5%."""
    rng, x, flag = np.random.default_rng(3), users["night_orders"].to_numpy(), users["free"].to_numpy()
    hits = []
    for _ in range(1000):
        f = rng.permutation(flag)
        hits.append(mean_difference(x[f], x[~f])["p"] < 0.05)
    assert 0.03 < np.mean(hits) < 0.07


def test_fee_breakdown_adds_up(users):
    e = experiment.economics(users)
    assert e["fee_given_up_per_user"] + e["margin_from_extra_orders_per_user"] + e["mix_per_user"] == pytest.approx(e["net_per_user"])


def test_gap_walk_ends_at_the_published_answers(con):
    steps, published = economics.gap(con).set_index("step")["inr_per_order"], dict(answer(con, 6)[1])
    assert steps["Day margin per order"] == pytest.approx(published["day"], abs=0.006)
    assert steps["Night margin per order"] == pytest.approx(published["night"], abs=0.006)


def test_break_even_volume_really_breaks_even(scenarios):
    assert (scenarios["margin_before_store"] * scenarios["break_even_orders"]).to_numpy() == pytest.approx(2300)
    above = scenarios["orders_per_store_night"] > scenarios["break_even_orders"]
    assert above.equals(scenarios["margin_per_order"] > 0)


def test_decay_model_recovers_known_values():
    size, base, days = np.array([[7000.0, 7000.0]] * 4), np.array([0.012, 0.011, 0.013, 0.012]), np.arange(56)
    truth = np.array([np.log(0.4), np.log(20)])
    mu = forecast.decay_rates(truth, base, days) * size[:, :, None]
    rng = np.random.default_rng(5)
    fits = np.array([forecast.fit_decay(rng.poisson(mu), size)[0] for _ in range(60)])
    assert np.median(np.exp(fits), axis=0) == pytest.approx([0.4, 20], rel=0.15)


def test_forecast_margins_use_the_right_group(users, scenarios):
    """Regression test: a boolean-mask bug once applied the free-delivery margin to every scenario."""
    cities = sorted(users["city"].unique())
    unit = forecast.unit_margins(users, cities)
    assert unit.shape == (4, 2)
    for column, name in ((0, forecast.FEE_PAID), (1, forecast.FREE)):
        expected = scenarios[scenarios["scenario"].eq(name)].set_index("city")["margin_before_store"]
        assert unit[:, column] == pytest.approx(expected.loc[cities].to_numpy())


def test_forecast_agrees_with_history_and_margin_identity(con, users):
    r = forecast.run(con, users)
    f = r["forecast"]
    for name, path in r["network"].groupby("scenario"):
        assert path.orders.iloc[0] == pytest.approx(path.orders.iloc[1:].sum())
        assert path.orders.iloc[0] == pytest.approx(f.loc[f.scenario == name, "orders"].sum())
        assert (path.lo80 < path.orders).all() and (path.hi80 > path.orders).all()
    unit = forecast.unit_margins(users, sorted(users["city"].unique()))
    paid = f[f["scenario"].eq(forecast.FEE_PAID)].sort_values("city")
    assert paid["margin"].to_numpy() == pytest.approx(paid["orders"].to_numpy() * unit[:, 0] - 4 * 28 * 2300, abs=1)
    recent = con.execute("SELECT count(*) / 14.0 FROM fct_orders WHERE is_night AND order_date > DATE '2026-11-08'").fetchone()[0]
    assert f[f["scenario"].eq(forecast.AS_RUN)]["orders"].sum() / 28 == pytest.approx(recent, rel=0.05)
    assert 0.70 < r["coverage_of_80pct_interval"] < 0.90


def test_day_order_result_matches_direct_calculation(con, users):
    r = day_orders.run(con, users)["groups"].iloc[0]
    change = (users["day_orders"] - users["pre_orders"]).groupby(users["night_orders"] > 0).mean()
    assert r["did_vs_never"] == pytest.approx(change[True] - change[False])


def test_store_plan_matches_the_margin_analysis(users, scenarios):
    """Four open stores must give the same totals as the fee scenarios, which are computed separately."""
    base, _ = stores.city_base(users)
    paid = scenarios[scenarios["scenario"].str.contains("pays")].set_index("city")
    for r in base.itertuples():
        value = stores.plan_value(r.margin, 4, 0.0)
        assert value == pytest.approx(stores.plan_value(r.margin, 4, 1.0))
        assert value / r.orders == pytest.approx(paid.loc[r.city, "margin_per_order"], abs=0.01)


def test_store_break_even_share_really_breaks_even(users):
    base, draws = stores.city_base(users)
    table, margins = stores.plans(base, draws), base.set_index("city")["margin"]
    for r in table[table["kept_to_break_even"].between(0, 1)].itertuples():
        assert float(stores.plan_value(margins[r.city], r.stores, r.kept_to_break_even)) == pytest.approx(0, abs=1e-6)
    for r in table[table["kept_to_beat_four_stores"].between(0.001, 1)].itertuples():
        four = stores.plan_value(margins[r.city], 4, 1.0)
        assert float(stores.plan_value(margins[r.city], r.stores, r.kept_to_beat_four_stores)) == pytest.approx(four, abs=1e-6)


def test_store_evidence_matches_independent_pandas(con, users, clean):
    night = clean[clean["post"] & clean["night"]].sort_values(["customer_id", "ist", "order_id"])
    previous = night.groupby("customer_id")["store_id"].shift()
    same = night["store_id"].eq(previous)[previous.notna()].groupby(night["true_city"]).mean()
    ours = stores.loyalty(con).set_index("city")["same_store_share"]
    assert ours.to_dict() == pytest.approx(same.to_dict())

    day = clean[~clean["post"]].groupby(["customer_id", "store_id"]).size().rename("n").reset_index()
    top = day[day["n"].eq(day.groupby("customer_id")["n"].transform("max"))].drop_duplicates("customer_id", keep=False)
    is_open = top.set_index("customer_id")["store_id"].isin(clean.loc[clean["night"], "store_id"].unique())
    orders = night.groupby("customer_id").size().reindex(is_open.index, fill_value=0)
    result = stores.closed_store_users(con, users)
    assert (result["users_shut"], result["users_open"]) == ((~is_open).sum(), is_open.sum())
    assert (result["treatment"], result["control"]) == pytest.approx((orders[~is_open].mean(), orders[is_open].mean()))


def test_weekly_margin_effects_add_up_to_the_total(users):
    assert experiment.weekly_margin(users)["diff"].sum() == pytest.approx(experiment.economics(users)["net_per_user"])


def test_return_rates_match_independent_pandas(users, clean):
    groups = pd.read_csv(RAW / "experiment_assignment.csv").set_index("customer_id")["experiment_group"]
    night = clean[clean["post"] & clean["night"]]
    week = (night["ist"].dt.normalize() - pd.Timestamp("2026-09-28")).dt.days // 7
    active = pd.crosstab(night["customer_id"], week).gt(0)
    ours = habit.return_rates(users).set_index(["group", "weeks_later"])["return_rate"]
    for name, label in (("Free", "free_delivery"), ("Control", "control")):
        arm = active[active.index.map(groups) == label]
        for gap in range(1, 8):
            pairs = [(arm[w], arm[w + gap]) for w in range(8 - gap)]
            expected = sum((a & b).sum() for a, b in pairs) / sum(a.sum() for a, _ in pairs)
            assert ours[name, gap] == pytest.approx(expected)


def test_return_rate_tells_regulars_from_a_growing_habit():
    """On simulated users the measure must stay flat for stable regulars and climb when ordering grows."""
    rng = np.random.default_rng(5)
    regular = rng.random(20000) < 0.3
    def simulate(rate_by_week):
        frame = pd.DataFrame({f"night_w{w}": (regular & (rng.random(20000) < rate)).astype(float) for w, rate in enumerate(rate_by_week, 1)})
        rates = habit.return_rates(frame.assign(free=np.arange(20000) % 2 == 0)).query("group == 'Control'")["return_rate"].to_numpy()
        return rates[-1] - rates[0]
    assert abs(simulate([0.3] * 8)) < 0.04
    assert simulate(np.linspace(0.1, 0.6, 8)) > 0.15


def test_before_after_and_promo_match_direct_calculation(con, users, clean):
    ba, promo = habit.before_after(con, users), habit.promo(con, users)
    day = clean[~clean["night"]]
    assert ba["day_orders_per_week_before"] == (~day["post"]).sum() / 8 and ba["day_orders_per_week_after"] == day["post"].sum() / 8
    groups = pd.read_csv(RAW / "experiment_assignment.csv").set_index("customer_id")["experiment_group"]
    paid = clean[clean["post"] & clean["night"] & clean["customer_id"].map(groups).eq("control")]
    used = paid["promo_code"].notna()
    assert (promo["basket_with"], promo["basket_without"]) == pytest.approx((paid[used]["gmv"].mean(), paid[~used]["gmv"].mean()))
    saving = 0.22 * paid["discount"].sum() * 42000 / groups.eq("control").sum()
    assert promo["saving_if_no_orders_lost"] == pytest.approx(saving)


def test_persistence_and_future_day_windows(con, users):
    both = experiment.novelty(users)["both_late"]
    for free, key in [(True, "treatment"), (False, "control")]:
        arm = users[users.free == free]
        assert both[key] == pytest.approx(((arm.night_w7 > 0) & (arm.night_w8 > 0)).mean())
    assert users.late_day_orders.sum() == con.execute(
        "SELECT count(*) FROM fct_orders WHERE NOT is_night AND week_no >= 13").fetchone()[0]


def test_transfer_sensitivity_matches_options(users):
    base, draws = stores.city_base(users)
    risk = stores.sensitivity(base, draws)
    half = risk.query("transfer_pct == 50 and extra_rider == 0")
    assert half.margin.to_numpy() == pytest.approx(stores.options(users, base, draws).after_refunds_half_kept.tail(2).to_numpy())
    assert (risk.lo < risk.margin).all() and (risk.hi > risk.margin).all()


def test_grid_fit_against_direct_poisson_likelihood(con, users):
    """Check the profiled grid against the full joint likelihood at each cutoff."""
    from scipy.optimize import minimize
    counts, size, _ = forecast.load(con, users)
    for end in range(14, 57, 7):
        y = counts[:, :, :end]
        theta, baseline = forecast.fit_decay(y, size)

        def loss(params):
            mu = forecast.decay_rates(params[:2], np.exp(params[2:]), np.arange(end)) * size[:, :, None]
            return (mu - y * np.log(mu)).sum()

        bounds = [(-5, 1), (np.log(2), np.log(400))] + [(None, None)]*len(size)
        initial = np.r_[np.log([.4, 20]), np.log(y.sum(axis=(1,2)) / (size.sum(axis=1)*end))]
        fit = minimize(loss, initial, method="L-BFGS-B", bounds=bounds, options={"ftol":1e-13})
        assert fit.success
        assert loss(np.r_[theta, np.log(baseline)]) <= fit.fun + 0.001
