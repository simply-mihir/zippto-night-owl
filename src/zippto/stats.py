"""Small statistical helpers. The unit of analysis is always the assigned user."""
import numpy as np
from scipy import stats

Z = stats.norm.ppf(0.975)


def two_sided_p(z: float) -> float:
    return float(2 * stats.norm.sf(abs(z)))


def mean_difference(t: np.ndarray, c: np.ndarray) -> dict:
    """Difference in means with unequal variances, plus a log-ratio interval for the % lift."""
    mt, mc = t.mean(), c.mean()
    vt, vc = t.var(ddof=1) / len(t), c.var(ddof=1) / len(c)
    diff, se = mt - mc, np.sqrt(vt + vc)
    out = {"treatment": mt, "control": mc, "diff": diff, "lo": diff - Z * se, "hi": diff + Z * se,
           "se": se, "p": two_sided_p(diff / se)}
    if mt > 0 and mc > 0:
        log_ratio, log_se = np.log(mt / mc), np.sqrt(vt / mt**2 + vc / mc**2)
        out |= {"lift": np.exp(log_ratio) - 1, "lift_lo": np.exp(log_ratio - Z * log_se) - 1,
                "lift_hi": np.exp(log_ratio + Z * log_se) - 1}
    return {k: float(v) for k, v in out.items()}


def ratio_difference(num_t, den_t, num_c, den_c) -> dict:
    """Difference of per-order ratios (e.g. AOV), clustered by user with the delta method."""
    def ratio(num, den):
        r = num.sum() / den.sum()
        return r, (num - r * den).var(ddof=1) / len(num) / den.mean() ** 2
    (rt, vt), (rc, vc) = ratio(num_t, den_t), ratio(num_c, den_c)
    diff, se = rt - rc, np.sqrt(vt + vc)
    return {k: float(v) for k, v in {"treatment": rt, "control": rc, "diff": diff, "lo": diff - Z * se,
            "hi": diff + Z * se, "se": se, "p": two_sided_p(diff / se), "lift": rt / rc - 1}.items()}


def bootstrap_sums(values: np.ndarray, reps: int, rng: np.random.Generator) -> np.ndarray:
    """Resample users with replacement; return column totals, one row per replicate.

    All-zero users add nothing to a total, so only the number of active users drawn (binomial)
    and which ones (uniform) matter. This gives the same distribution as resampling every row.
    """
    active = values[np.any(values != 0, axis=1)]
    drawn = rng.binomial(len(values), len(active) / len(values), reps)
    out = np.empty((reps, values.shape[1]))
    for i, size in enumerate(drawn):
        out[i] = np.bincount(rng.integers(0, len(active), size), minlength=len(active)) @ active
    return out


def interval(draws: np.ndarray, level: float = 0.95) -> tuple[float, float]:
    lo, hi = np.quantile(draws, [(1 - level) / 2, (1 + level) / 2])
    return float(lo), float(hi)
