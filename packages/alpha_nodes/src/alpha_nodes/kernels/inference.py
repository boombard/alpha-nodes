"""Inference kernels for the signal lab: t-statistics of the mean of a per-date series.

1-D finite inputs: the caller drops absent dates first. M9 reports and M12 reuse these; see
documentation/design/finance.md, Evaluation, "Signal lab: library decision and design"
(Conventions, Inference).
"""

import math
from functools import lru_cache

import numpy as np
from scipy import stats

from alpha_nodes.kernels._validate import as_series, check_window


def nw_lag(n: int, horizon: int = 1) -> int:
    """Newey-West lag for `n` observations of an `horizon`-period overlapping series.

    `clamp(max(floor(4 (n/100)^(2/9)), horizon - 1), 1, max(1, n // 2))`: the standard
    rule of thumb, widened to cover the overlap of multi-period returns.
    """
    n = check_window(n, "n", minimum=0)
    horizon = check_window(horizon, "horizon")
    rule = max(math.floor(4 * (n / 100) ** (2 / 9)), horizon - 1)
    return max(1, min(rule, max(1, n // 2)))


def naive_t(x: np.ndarray) -> float:
    """Classical t of the mean: `mean / (std(ddof=1) / sqrt(n))`; NaN if n < 2 or std is 0."""
    arr = as_series(x)
    n = arr.size
    if n < 2 or np.ptp(arr) == 0:
        return math.nan
    return float(arr.mean()) / (float(np.std(arr, ddof=1)) / math.sqrt(n))


def newey_west_t(x: np.ndarray, lags: int, small_sample: bool = True) -> float:
    """t of the mean with a Newey-West (Bartlett kernel) heteroskedasticity/autocorrelation variance.

    With demeaned `e`, `gamma_k = sum(e[k:] * e[:-k]) / n` and
    `S = gamma_0 + 2 * sum_k (1 - k/(lags+1)) * gamma_k`; the variance of the mean is `S / n`.
    `small_sample` multiplies the variance by `n / (n - 1)` (so `lags=0` equals `naive_t`).
    NaN if n < 2 or the variance is not positive. Matches statsmodels HAC when it is off.
    """
    lags = check_window(lags, "lags", minimum=0)
    arr = as_series(x)
    n = arr.size
    if n < 2 or np.ptp(arr) == 0:
        return math.nan
    e = arr - arr.mean()
    s = float(e @ e) / n
    for k in range(1, min(lags, n - 1) + 1):
        s += 2 * (1 - k / (lags + 1)) * float(e[k:] @ e[:-k]) / n
    var = s / n
    if small_sample:
        var *= n / (n - 1)
    if not var > 0:
        return math.nan
    return float(arr.mean()) / math.sqrt(var)


FIXED_B_REPS: int = 20_000
"""Replications of the simulated Newey-West fixed-b null (also sets the p-value resolution)."""

FIXED_B_SEED: int = 20_181_014
"""Seed of the fixed-b simulation: any fixed value; it makes p-values and critical values reproducible."""


def ewc_dof(n: int) -> int:
    """EWC degrees of freedom `floor(0.4 n^(2/3))` (LLSW 2018), clamped to `[0, n - 1]`.

    0 means too few dates for the test. See documentation/research/signal-lab-inference.md, section 3.
    """
    n = check_window(n, "n", minimum=0)
    return max(0, min(math.floor(0.4 * n ** (2 / 3)), n - 1))


def ewc_t(x: np.ndarray, nu: int) -> float:
    """LLSW equal-weighted-cosine t of the mean, to be referred to Student `t_nu`.

    With `e = x - mean(x)`, `Lambda_j = sqrt(2/n) * sum_t cos(pi j (t - 1/2) / n) e_t` for
    `j = 1..nu`, `omega = mean_j Lambda_j^2` and `t = mean(x) / sqrt(omega / n)`. Exactly `t_nu`
    under iid normal data. NaN if `n < 2`, the series is constant, `nu < 1` or `nu >= n`.
    """
    arr = as_series(x)
    n = arr.size
    if n < 2 or np.ptp(arr) == 0 or nu < 1 or nu >= n:
        return math.nan
    e = arr - arr.mean()
    j = np.arange(1, nu + 1)[:, None]
    basis = np.cos(np.pi * j * (np.arange(1, n + 1) - 0.5) / n)
    lam = math.sqrt(2 / n) * (basis @ e)
    omega = float(np.mean(lam**2))
    if not omega > 0:
        return math.nan
    return float(arr.mean()) / math.sqrt(omega / n)


def ewc_p(t: float, nu: int) -> float:
    """Two-sided p-value of an EWC `t` from Student `t_nu`; NaN for a NaN `t` or `nu < 1`."""
    if math.isnan(t) or nu < 1:
        return math.nan
    return float(2 * stats.t.sf(abs(t), nu))


def llsw_nw_lag(n: int, horizon: int = 1) -> int:
    """Newey-West lag from the LLSW bandwidth `S = max(ceil(1.3 sqrt(n)), horizon)`, as `S - 1`.

    Our Bartlett weights `1 - k/(lags+1)` equal `1 - k/S`. The `horizon` floor keeps the
    overlap safeguard (`lags >= horizon - 1`), which LLSW do not derive. Returned as
    `max(1, min(S - 1, n - 1))`.
    """
    n = check_window(n, "n", minimum=0)
    horizon = check_window(horizon, "horizon")
    bandwidth = max(math.ceil(1.3 * math.sqrt(n)), horizon)
    return max(1, min(bandwidth - 1, n - 1))


def _nw_t_rows(rows: np.ndarray, lags: int) -> np.ndarray:
    """Row-wise `newey_west_t(row, lags, small_sample=False)` for a 2-D array (rows vectorised)."""
    n = rows.shape[1]
    e = rows - rows.mean(axis=1, keepdims=True)
    s = np.einsum("ij,ij->i", e, e) / n
    for k in range(1, min(lags, n - 1) + 1):
        s += 2 * (1 - k / (lags + 1)) * np.einsum("ij,ij->i", e[:, k:], e[:, :-k]) / n
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(s > 0, rows.mean(axis=1) / np.sqrt(s / n), np.nan)


@lru_cache(maxsize=32)
def nw_fixed_b_null(n: int, lags: int) -> np.ndarray:
    """Sorted simulated `|t|` null of the Newey-West t (fixed-b), read-only and cached per `(n, lags)`.

    LLSW give no table and the fixed-b law depends only on `b = S/n`, so we simulate it:
    `FIXED_B_REPS` iid N(0,1) series of length `n` (seeded `FIXED_B_SEED`) through the same
    estimator as `newey_west_t(x, lags, small_sample=False)`. See
    documentation/research/signal-lab-inference.md, section 3.
    """
    rng = np.random.default_rng(FIXED_B_SEED)
    draws = np.abs(_nw_t_rows(rng.standard_normal((FIXED_B_REPS, n)), lags))
    out = np.sort(draws[~np.isnan(draws)])
    out.flags.writeable = False
    return out


def nw_fixed_b_p(t: float, n: int, lags: int) -> float:
    """Two-sided fixed-b p-value of a Newey-West `t`: `(#{|t_null| >= |t|} + 1) / (reps + 1)`; NaN for NaN `t`."""
    if math.isnan(t):
        return math.nan
    null = nw_fixed_b_null(n, lags)
    exceed = null.size - int(np.searchsorted(null, abs(t), side="left"))
    return (exceed + 1) / (FIXED_B_REPS + 1)


def nw_fixed_b_crit(n: int, lags: int, alpha: float = 0.05) -> float:
    """Two-sided critical value: the `1 - alpha` quantile of the simulated null `|t|`."""
    return float(np.quantile(nw_fixed_b_null(n, lags), 1 - alpha))
