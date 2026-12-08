"""Inference kernels for the signal lab: t-statistics of the mean of a per-date series.

1-D finite inputs: the caller drops absent dates first. M9 reports and M12 reuse these; see
documentation/design/finance.md, Evaluation, "Signal lab: library decision and design"
(Conventions, Inference).
"""

import math

import numpy as np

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
