"""Bonus: 4-week night demand forecast by city, with a rolling-origin backtest."""
import numpy as np
import pandas as pd

from zippto.policy import PLAN, NIGHTS, STORES_PER_CITY, NIGHT_COST

HORIZON, SIMULATIONS = 28, 2000
ORIGINS = tuple(range(NIGHTS-HORIZON, NIGHTS, 7))
FEE_PAID, FREE = "Everyone pays Rs 25", "Everyone gets free delivery"
AS_RUN = "Offer stays as is (half free)"


def load(con, users) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Counts shaped city x group x night (group 0 = control, 1 = free) and users shaped city x group."""
    cities = sorted(users["city"].unique())
    daily = con.execute("""SELECT city, experiment_group = 'free_delivery' AS free,
        date_diff('day', DATE '2026-09-28', order_date) AS day, count(*) AS n
        FROM fct_orders WHERE is_night GROUP BY ALL""").df()
    counts = np.zeros((len(cities), 2, NIGHTS))
    counts[daily["city"].map(cities.index), daily["free"].astype(int), daily["day"]] = daily["n"]
    size = np.array([[((users["city"] == c) & (users["free"] == f)).sum() for f in (False, True)] for c in cities], dtype=float)
    return counts, size, cities


def decay_rates(theta, base, days):
    """Free-group rate = control rate x (1 + A exp(-day / tau)); A and tau are shared by all cities."""
    lift = 1 + np.exp(theta[0]) * np.exp(-days / np.exp(theta[1]))
    return np.stack([np.repeat(base[:, None], len(days), 1), base[:, None] * lift], axis=1)


def fit_decay(counts, size):
    days = np.arange(counts.shape[2])

    def profile(theta):
        """For a given lift curve, each city's Poisson base rate has a closed form."""
        lift = 1 + np.exp(theta[0]) * np.exp(-days / np.exp(theta[1]))
        return counts.sum(axis=(1, 2)) / (size[:, 0] * len(days) + size[:, 1] * lift.sum())

    # With base rates profiled out, only the city totals and free daily
    # counts depend on the lift parameters. Search a fixed log grid, then
    # refine around its minimum. A deterministic tie rule prevents machine
    # precision differences from changing seeded bootstrap trajectories.
    totals = counts.sum(axis=(1, 2))
    free_daily = counts[:, 1].sum(axis=0)
    lower, upper = np.array([-5., np.log(2)]), np.array([1., np.log(400)])
    center, radius = (lower + upper)/2, (upper - lower)/2
    for level in range(10):
        steps = 16 if level == 0 else 4
        axis = np.linspace(-1., 1., 2*steps + 1)
        amp, tau = np.meshgrid(*(np.clip(center[i] + radius[i]*axis, lower[i], upper[i]) for i in range(2)))
        lift = 1 + np.exp(amp.ravel()[:,None] - days / np.exp(tau.ravel()[:,None]))
        exposure = size[:,0] * len(days) + size[:,1] * lift.sum(axis=1)[:,None]
        loss = (totals * np.log(exposure)).sum(axis=1) - (free_daily * np.log(lift)).sum(axis=1)
        if not np.isfinite(loss).all():
            raise ValueError("Invalid forecast exposures")
        winner = np.argmin(loss.round(8))
        center = np.array([amp.flat[winner], tau.flat[winner]])
        radius = radius * (1.5 / steps)
    theta = center.round(5)
    return theta, profile(theta)


def predict(name, counts, size, horizon):
    """Expected city x group x night counts for the next `horizon` nights."""
    n = counts.shape[2]
    if name == "Same night last week":
        return counts[:, :, n - 7 + np.arange(horizon) % 7]
    if name == "Average of last 14 nights":
        return np.repeat(counts[:, :, -14:].mean(axis=2, keepdims=True), horizon, 2)
    if name == "Average of all nights":
        return np.repeat(counts.mean(axis=2, keepdims=True), horizon, 2)
    theta, base = fit_decay(counts, size)
    return decay_rates(theta, base, np.arange(n, n + horizon)) * size[:, :, None]


MODELS = ("Same night last week", "Average of last 14 nights", "Average of all nights", "Control rate + decaying lift")


def simulate(counts, size, future, rng, sims=SIMULATIONS):
    """Refit on parametric-bootstrap histories, then add Poisson night-to-night noise. Rates per user."""
    theta, base = fit_decay(counts, size)
    fitted = decay_rates(theta, base, np.arange(counts.shape[2])) * size[:, :, None]
    refits = [fit_decay(rng.poisson(fitted), size) for _ in range(200)]
    return np.stack([decay_rates(*refits[i % len(refits)], future) for i in range(sims)])


def backtest(counts, size, seed=17):
    rng, rows, covered = np.random.default_rng(seed), [], []
    for origin in ORIGINS:
        horizon = min(HORIZON, counts.shape[2] - origin)
        train, actual = counts[:, :, :origin], counts[:, :, origin:origin + horizon].sum(axis=1)
        for name in MODELS:
            forecast = predict(name, train, size, horizon).sum(axis=1)
            rows.append({"origin_night": origin, "horizon": horizon, "model": name,
                         "abs_error": np.abs(forecast - actual).sum(), "actual": actual.sum(),
                         "total_abs_error": np.abs(forecast.sum(axis=1) - actual.sum(axis=1)).sum()})
        rates = simulate(train, size, np.arange(origin, origin + horizon), rng, 1000)
        draws = rng.poisson((rates * size[None, :, :, None]).sum(axis=2))
        lo, hi = np.quantile(draws, [0.1, 0.9], axis=0)
        covered.append((actual >= lo) & (actual <= hi))
    detail = pd.DataFrame(rows)
    grouped = detail.groupby("model")[["abs_error", "total_abs_error", "actual"]].sum()
    summary = pd.DataFrame({"nightly_error_pct": 100 * grouped["abs_error"] / grouped["actual"],
                            "city_total_error_pct": 100 * grouped["total_abs_error"] / grouped["actual"]})
    return summary.sort_values("city_total_error_pct").reset_index(), detail, float(np.concatenate([c.ravel() for c in covered]).mean())


def project(counts, size, cities, unit, seed=19):
    """unit = margin per order before store cost, city x group."""
    rng, future = np.random.default_rng(seed), np.arange(NIGHTS, NIGHTS + HORIZON)
    rates = simulate(counts, size, future, rng)
    assert unit.shape == size.shape, "need one margin per city and group"
    everyone = size.sum(axis=1)
    weights = {AS_RUN: size, FEE_PAID: np.stack([everyone, 0 * everyone], 1), FREE: np.stack([0 * everyone, everyone], 1)}
    summary, nightly, network = [], [], []
    for name, assigned in weights.items():
        orders = rng.poisson(rates * assigned[None, :, :, None])
        margin = (orders.sum(axis=3) * unit[None]).sum(axis=2) - STORES_PER_CITY * HORIZON * NIGHT_COST
        per_night = orders.sum(axis=2)
        # Sum within each simulation to preserve shared parameter uncertainty.
        totals = per_night.sum(axis=1)
        for week in range(5):
            block = totals if week == 0 else totals[:, (week - 1) * 7:week * 7]
            draws = block.sum(axis=1)
            low, high = np.quantile(draws, [0.1, 0.9])
            start = pd.Timestamp("2026-11-23") + pd.Timedelta(weeks=max(0, week - 1))
            network.append({"scenario": name, "period": "All 28 nights" if not week else start.date().isoformat(),
                            "orders": draws.mean(), "lo80": low, "hi80": high})
        for i, city in enumerate(cities):
            total = per_night[:, i].sum(axis=1)
            lo, hi = np.quantile(total, [0.1, 0.9])
            mlo, mhi = np.quantile(margin[:, i], [0.1, 0.9])
            summary.append({"scenario": name, "city": city, "orders": total.mean(), "lo80": lo, "hi80": hi,
                            "orders_per_store_night": total.mean() / (STORES_PER_CITY * HORIZON),
                            "margin": margin[:, i].mean(), "margin_lo80": mlo, "margin_hi80": mhi})
            for d in range(HORIZON):
                nlo, nhi = np.quantile(per_night[:, i, d], [0.1, 0.9])
                nightly.append({"scenario": name, "city": city, "date": pd.Timestamp("2026-11-23") + pd.Timedelta(days=d),
                                "orders": per_night[:, i, d].mean(), "lo80": nlo, "hi80": nhi})
    return pd.DataFrame(summary), pd.DataFrame(nightly), pd.DataFrame(network)


def unit_margins(users, cities) -> np.ndarray:
    """Margin per night order before store cost, city x group (0 = control, 1 = free).

    Built cell by cell: df.loc[:, [False, True]] is read as a boolean mask, not as two column labels.
    """
    totals = users.groupby(["city", "free"])[["night_margin", "night_orders"]].sum()
    unit = totals["night_margin"] / totals["night_orders"]
    return np.array([[unit[(city, False)], unit[(city, True)]] for city in cities])


def plan_forecast(projection: pd.DataFrame, plan: dict[str, int]) -> pd.DataFrame:
    """Paid-fee forecast with fewer stores open. Assumes the closed stores' orders move to the open ones."""
    paid = projection[projection["scenario"].eq(FEE_PAID)].copy()
    paid["night_stores"] = paid["city"].map(plan)
    saved = (STORES_PER_CITY - paid["night_stores"]) * HORIZON * NIGHT_COST
    for column in ("margin", "margin_lo80", "margin_hi80"):
        paid[column] += saved
    paid["orders_per_store_night"] = paid["orders"] / paid["night_stores"] / HORIZON
    return paid[["city", "night_stores", "orders", "lo80", "hi80", "orders_per_store_night", "margin", "margin_lo80", "margin_hi80"]]


def transfer_scenarios(paid_plan):
    """Scale each city's paid order forecast by coverage and displaced demand retained."""
    rows = []
    for pct in (0,25,50,75,100):
        for city in paid_plan.itertuples():
            fixed = city.night_stores * HORIZON * NIGHT_COST
            retained = 1 - (1-city.night_stores/STORES_PER_CITY)*(1-pct/100)
            rows.append(dict(transfer_pct=pct, city=city.city, stores=city.night_stores,
                             orders=city.orders*retained, lost=city.orders*(1-retained),
                             margin=(city.margin+fixed)*retained-fixed))
    return pd.DataFrame(rows)


def block_check(counts, size, seed=173):
    """Resample whole calendar weeks jointly across cities and arms. No extra Poisson draws."""
    rng = np.random.default_rng(seed)
    rows = []
    for origin in (*ORIGINS, counts.shape[2]):
        train = counts[:,:,:origin]
        horizon = counts.shape[2]-origin or HORIZON
        theta, base = fit_decay(train, size)
        mu = decay_rates(theta, base, np.arange(origin))*size[:,:,None]
        dispersion = ((train-mu)**2/mu).sum()/(train.size-len(base)-2)
        residual = (train-mu).sum(axis=(0,1))
        blocks = (residual-residual.mean()).reshape(-1,7).sum(axis=1)
        center = predict(MODELS[-1], train, size, horizon).sum()
        samples = center + rng.choice(blocks, size=(SIMULATIONS,horizon//7)).sum(axis=1)
        low, high = np.quantile(samples,[.1,.9])
        rows.append(dict(training=origin, horizon=horizon, dispersion=dispersion,
                         lag1=np.corrcoef(residual[1:],residual[:-1])[0,1],
                         low=low, high=high, actual=counts[:,:,origin:].sum() if origin < counts.shape[2] else np.nan))
    return pd.DataFrame(rows)


TREND = "Weekday plus linear trend"


def weekday_trend(train, horizon):
    """Fit an intercept for each weekday and a common daily slope per city."""
    n = train.shape[-1]
    def design(t):
        return np.column_stack((np.eye(7)[t % 7], t))
    coef = np.linalg.lstsq(design(np.arange(n)), train.sum(axis=1).T, rcond=None)[0]
    return (design(np.arange(n,n+horizon)) @ coef).T.clip(min=0)


def weekly_checks(counts, size):
    """Disjoint target weeks. Each fit sees only observations prior to its cutoff."""
    rows = []
    for end in range(14, counts.shape[2] - 6, 7):
        train = counts[:, :, :end]
        forecasts = {name: predict(name, train, size, 7).sum() for name in MODELS}
        forecasts["Equal seasonal and decay"] = (forecasts[MODELS[0]] + forecasts[MODELS[-1]]) / 2
        forecasts[TREND] = weekday_trend(train,7).sum()
        actual = counts[:, :, end:end+7].sum()
        for name, estimate in forecasts.items():
            rows.append(dict(training=end, model=name, predicted=estimate, actual=actual,
                             error=estimate-actual, absolute_error=abs(estimate-actual)))
    return pd.DataFrame(rows)


def replay_selection(weekly):
    """Score a weekly rule using only errors available before each cutoff."""
    errors = weekly.pivot(index="training", columns="model", values="absolute_error")
    # Fall back to repeating last week until two forecasts have settled.
    past = errors.expanding(min_periods=2).mean().shift()
    rows = []
    for cutoff, losses in past.iterrows():
        name = MODELS[0] if losses.isna().all() else losses.idxmin()
        row = weekly[(weekly.training==cutoff) & (weekly.model==name)].iloc[0]
        rows.append(dict(week=int(cutoff//7+9),training=int(cutoff),selected=name,
                         forecast=row.predicted,actual=row.actual,absolute_error=row.absolute_error))
    return pd.DataFrame(rows)


def horizon_checks(counts, size, weekly):
    """Select on completed inner weeks only, then score untouched outer windows.

    Origins shift weekly. All interval scores concern the fee model, regardless
    of which point predictor wins the inner comparison.
    """
    origins = []
    for end in range(14, counts.shape[2], 7):
        train = counts[:, :, :end]
        past = weekly.loc[weekly.training+7 <= end]
        losses = past.groupby("model").absolute_error.mean()
        folds = past.training.nunique()
        name = losses.idxmin() if folds >= 2 else MODELS[0]
        days = min(HORIZON, counts.shape[2]-end)
        seasonal = predict(MODELS[0],train,size,days)
        policy = predict(MODELS[-1],train,size,days)
        blend = (seasonal+policy)/2
        if name == TREND:
            forecast = weekday_trend(train,days)
        elif name in MODELS:
            forecast = predict(name,train,size,days)
        else:
            assert name == "Equal seasonal and decay"
            forecast = blend
        rng = np.random.default_rng(2080+end)
        rates = simulate(train,size,np.arange(end,end+days),rng)
        paths = rng.poisson((rates*size[None,:,:,None]).sum(axis=2)).sum(axis=1).cumsum(axis=1)
        for h in range(7,days+1,7):
            actual = int(counts[:,:,end:end+h].sum())
            low,high = np.quantile(paths[:,h-1],[.1,.9])
            miss = max(0.,low-actual,actual-high)
            origins.append(dict(training=end, inner_weeks=folds, horizon=h, selected=name,
                predicted=forecast[...,:h].sum(), blend=blend[...,:h].sum(),
                actual=actual,low=low,high=high,covered=int(miss==0),score80=high-low+10*miss))
    details = pd.DataFrame(origins)
    summary = details.assign(selected_mae=(details.predicted-details.actual).abs(),
        blend_mae=(details.blend-details.actual).abs()).groupby("horizon",as_index=False).agg(
        windows=("training","size"), covered=("covered","sum"), interval_score=("score80","mean"),
        selected_mae=("selected_mae","mean"),blend_mae=("blend_mae","mean"))
    return details, summary


def run(con, users) -> dict:
    counts, size, cities = load(con, users)
    unit = unit_margins(users, cities)
    summary, detail, coverage = backtest(counts, size)
    theta, _ = fit_decay(counts, size)
    projection, nightly, network = project(counts, size, cities, unit)
    validation = []
    for origin in ORIGINS:
        actual = counts[:, :, origin:].sum(axis=1)
        candidates = {name:predict(name, counts[:, :, :origin], size, actual.shape[1]).sum(axis=1)
                      for name in MODELS}
        candidates["Equal seasonal and decay"] = (candidates[MODELS[0]] + candidates[MODELS[-1]])/2
        candidates[TREND] = weekday_trend(counts[:,:,:origin],actual.shape[1])
        for name, prediction in candidates.items():
            for city, y, pred in zip([*cities, "Network"], [*actual, actual.sum(axis=0)],
                                     [*prediction, prediction.sum(axis=0)]):
                error = pred - y
                validation.append(dict(city=city, horizon=len(y), model=name, actual=y.sum(), predicted=pred.sum(),
                                       bias=error.sum(), mae=np.abs(error).mean(),
                                       wape=100*np.abs(error).sum()/y.sum(), total_error_pct=100*abs(error.sum())/y.sum()))
    rng = np.random.default_rng(17)
    rates = simulate(counts[:, :, :HORIZON], size, np.arange(HORIZON, NIGHTS), rng, 1000)
    draws = rng.poisson((rates * size[None,:,:,None]).sum(axis=2)).sum(axis=(1,2))
    bounds = np.quantile(draws, [.1,.9])
    check = dict(low=float(bounds[0]), high=float(bounds[1]), actual=int(counts[:,:,HORIZON:].sum()),
                 seasonal=int(predict(MODELS[0], counts, size, HORIZON).sum()))
    check["decay_point"] = float(predict(MODELS[-1], counts, size, HORIZON).sum())
    check["ensemble"] = (check["seasonal"] + check["decay_point"])/2
    # Two earlier origins probe the same horizon with shorter training histories.
    # They overlap the primary evaluation and cannot increase independent sample size.
    rolling = []
    for origin in range(14, NIGHTS-HORIZON+1, 7):
        train = counts[:, :, :origin]
        actual = int(counts[:, :, origin:origin+HORIZON].sum())
        seasonal = int(predict(MODELS[0], train, size, HORIZON).sum())
        policy = predict(MODELS[-1], train, size, HORIZON).sum()
        blend_point = (seasonal + policy) / 2
        sim = np.random.default_rng(17)
        rates = simulate(train, size, np.arange(origin, origin+HORIZON), sim, 1000)
        samples = sim.poisson((rates * size[None,:,:,None]).sum(axis=2)).sum(axis=(1,2))
        low, high = np.quantile(samples, [.1,.9])
        rolling.append(dict(training=origin, actual=actual, seasonal=seasonal, policy=policy,
                            blend=blend_point, blend_error=blend_point-actual, low=low, high=high,
                            miss=max(0., low-actual, actual-high)))
    rolling = pd.DataFrame(rolling)
    # Central interval score = width + 2/alpha times distance outside.
    rolling["score80"] = rolling.high - rolling.low + 10 * rolling.miss
    check["score80"] = float(rolling.score80.mean())
    check["covered"] = int(rolling.miss.eq(0).sum())
    check["origins"] = len(rolling)
    weekly = weekly_checks(counts, size)
    selection = replay_selection(weekly)
    nested, horizons = horizon_checks(counts,size,weekly)
    check["selection_mae"] = round(float(selection.absolute_error.mean()),3)
    # Independent target weeks for a shorter-horizon interval diagnostic.
    # Freeze each simulated forecast before looking at the next seven nights.
    intervals = []
    for end in range(14, counts.shape[2]-6, 7):
        sim = np.random.default_rng(1000+end)
        rates = simulate(counts[:,:,:end], size, np.arange(end,end+7), sim)
        draws = sim.poisson((rates * size[None,:,:,None]).sum(axis=2)).sum(axis=(1,2))
        low,high = np.quantile(draws,[.1,.9])
        observed = int(counts[:,:,end:end+7].sum())
        miss = max(0.,low-observed,observed-high)
        intervals.append(dict(training=end,week=9+end//7,actual=observed,low=low,high=high,
                              miss=miss,score80=high-low+10*miss))
    intervals = pd.DataFrame(intervals)
    check.update(weekly_covered=int(intervals.miss.eq(0).sum()),weekly_score=float(intervals.score80.mean()))
    check["weekly_errors"] = {k:round(float(v),3) for k,v in weekly.groupby("model").absolute_error.mean().items()}
    check["trend_orders"] = round(float(weekday_trend(counts,HORIZON).sum()))
    blend = weekly[weekly.model == "Equal seasonal and decay"]
    # Stress case: the worst observed weekly miss persists in all four weeks.
    stress = float(blend.absolute_error.max() * HORIZON / 7)
    check.update(stress_low=max(0., check["ensemble"]-stress), stress_high=check["ensemble"]+stress,
                 weekly_mae=float(blend.absolute_error.mean()), weeks_tested=len(blend))
    # Exhaustive empirical residual bootstrap. Draw one of six network
    # errors per week, retaining cross-city dependence within a week.
    errors = blend.error.to_numpy()
    paths = np.zeros(1)
    for _ in range(HORIZON//7):
        paths = (paths[:,None] - errors).ravel()
    low,high = np.quantile(check["ensemble"] + paths, [.1,.9])
    assert len(paths)==len(errors)**4 and np.isfinite([low,high]).all() and low<=high
    check.update(staff_low=float(low), staff_high=float(high), staff_paths=len(paths),
                 staff_max_miss=float(rolling.blend_error.abs().max()))
    # Frozen 50:50 staffing rule. Allocate integer forecasts by largest
    # remainder across city-weeks so displayed totals reconcile exactly.
    seasonal = predict(MODELS[0], counts, size, HORIZON)
    policy = predict(MODELS[-1], counts, size, HORIZON)
    demand = ((seasonal + policy)/2).sum(axis=1).reshape(len(cities),4,7).sum(axis=2)
    whole = np.floor(demand).astype(int)
    missing = round(check["ensemble"]) - whole.sum()
    whole.flat[np.argsort((whole-demand).ravel(),kind="stable")[:missing]] += 1
    staffing = pd.DataFrame(whole, columns=pd.date_range("2026-11-23", periods=4, freq="7D").strftime("%Y-%m-%d"))
    staffing.insert(0,"city",cities)
    staffing["total"] = whole.sum(axis=1)
    assert int(whole.sum()) == round(check["ensemble"])
    plan = plan_forecast(projection, PLAN)
    return {"staffing":staffing, "nested":nested, "horizons":horizons, "transfer":transfer_scenarios(plan), "selection":selection, "intervals": intervals, "rolling": rolling, "weekly": weekly, "block": block_check(counts,size), "validation": pd.DataFrame(validation), "check": check, "network": network, "backtest": summary, "backtest_detail": detail, "coverage_of_80pct_interval": coverage,
            "decay": {"starting_lift": float(np.exp(theta[0])), "half_life_days": float(np.exp(theta[1]) * np.log(2))},
            "forecast": projection, "plan": plan, "forecast_nightly": nightly}
