"""Return kernels: simple, log, total-return index and the skip-month return.

Pure numpy; conventions pinned in documentation/design/finance/lenses.md (price_behaviour,
Pinned conventions).
"""

import numpy as np

from alpha_nodes.conventions import BARS_PER_MONTH, BARS_PER_YEAR
from alpha_nodes.kernels._validate import as_panel, as_series, check_same_length, check_window


def simple_returns(x: np.ndarray) -> np.ndarray:
    """Simple returns `x[1:] / x[:-1] - 1` (length n-1). `x` must be positive."""
    x = as_series(x, "x", positive=True)
    return x[1:] / x[:-1] - 1.0


def log_returns(x: np.ndarray) -> np.ndarray:
    """Log returns `diff(log x)` (length n-1). `x` must be positive."""
    x = as_series(x, "x", positive=True)
    return np.diff(np.log(x))


def total_return_index(close: np.ndarray, dividends: np.ndarray) -> np.ndarray:
    """Total-return index: `TR[0] = 1`, `TR[t] = TR[t-1] * (close[t] + dividends[t]) / close[t-1]`.

    Dividends sit on their ex-date row; splits are not applied (closes are assumed already
    split-adjusted). `close` > 0, `dividends` >= 0, equal lengths. Length n.
    """
    close = as_series(close, "close", positive=True)
    dividends = as_series(dividends, "dividends")
    check_same_length(close, dividends, "dividends")
    if (dividends < 0).any():
        raise ValueError("dividends must be >= 0")
    if close.size == 0:
        return close.copy()
    factors = (close[1:] + dividends[1:]) / close[:-1]
    return np.concatenate(([1.0], np.cumprod(factors)))


def skip_return(x: np.ndarray, lookback: int = BARS_PER_YEAR, skip: int = BARS_PER_MONTH) -> float:
    """Momentum with a skipped recent window: `x[-1-skip] / x[-1-lookback] - 1`.

    `nan` if `len(x) < lookback + 1`. Requires `0 <= skip < lookback`; `x` positive.
    """
    x = as_series(x, "x", positive=True)
    lookback = check_window(lookback, "lookback")
    if skip < 0 or skip >= lookback:
        raise ValueError(f"skip must satisfy 0 <= skip < lookback, got {skip}")
    if x.size < lookback + 1:
        return float("nan")
    return float(x[-1 - skip] / x[-1 - lookback] - 1.0)


def rolling_skip_return(x: np.ndarray, lookback: int, skip: int) -> np.ndarray:
    """`skip_return` at every bar: `[t] = x[t-skip] / x[t-lookback] - 1`.

    Length n; the first `lookback` values are NaN (a shorter history is absent, not partial).
    Requires `0 <= skip < lookback`; `x` positive. Used by the signal lab
    (documentation/design/finance/evaluation.md, Evaluation, "Signal lab").
    """
    x = as_series(x, "x", positive=True)
    lookback = check_window(lookback, "lookback")
    if skip < 0 or skip >= lookback:
        raise ValueError(f"skip must satisfy 0 <= skip < lookback, got {skip}")
    out = np.full(x.size, np.nan)
    if x.size > lookback:
        out[lookback:] = x[lookback - skip : x.size - skip] / x[: x.size - lookback] - 1.0
    return out


def long_term_reversal(x: np.ndarray, lookback: int, skip: int) -> np.ndarray:
    """Long-term reversal at every bar: `[t] = 1 - x[t-skip] / x[t-lookback]`.

    The negated `rolling_skip_return`, so a high value (a past loser) is the predicted
    winner. Length n; the first `lookback` values are NaN (full window). The lab's
    `ltrev_60_13` is `long_term_reversal(x, 1260, 273)` (documentation/research/signal-lab-candidates.md,
    section 4; design/finance/evaluation.md, Signal lab).
    """
    return -rolling_skip_return(x, lookback, skip)


def seasonal_return(levels: np.ndarray, years: tuple[int, ...]) -> np.ndarray:
    """Return of the forecast month's calendar month in past years, averaged over `years`.

    `levels` is a month-end level series (one row per calendar month, NaN = absent, the
    absences the lab's tolerance rule produces). With `R[j] = levels[j] / levels[j-1] - 1`,
    row `m` holds the mean over `k` in `years` of `R[m + 1 - 12k]`: the return of month `m + 1`
    twelve months earlier, `k` years back (Heston and Sadka 2008, 2010). `years=(1,)` is
    `season_1y` (`R[m-11]`), `years=(2, 3, 4, 5)` is `season_2_5`. Absent (NaN) when any
    needed level is absent, with no partial mean; rows before `12 * max(years)` are NaN.
    NaN is the one exception to the finite-input rule here; `inf` or a non-positive level raises.
    See documentation/research/signal-lab-candidates.md, section 4.
    """
    arr = np.asarray(levels, dtype=np.float64)
    if arr.ndim != 1:
        raise ValueError(f"levels must be 1-D, got {arr.ndim}-D")
    if np.isinf(arr).any() or (arr[~np.isnan(arr)] <= 0).any():
        raise ValueError("levels must be positive (NaN marks an absent level)")
    if not years or any(k < 1 for k in years) or len(set(years)) != len(years):
        raise ValueError(f"years must be distinct positive integers, got {years}")
    out = np.full(arr.size, np.nan)
    deepest = 12 * max(years)
    if arr.size <= deepest:
        return out
    rows = np.arange(deepest, arr.size)
    returns = [arr[rows + 1 - 12 * k] / arr[rows - 12 * k] - 1.0 for k in years]
    out[deepest:] = np.mean(returns, axis=0)  # NaN in any lag propagates: all lags needed
    return out


def equal_weight_index(levels: np.ndarray) -> np.ndarray:
    """Equal-weight index of a `(dates, assets)` panel of positive levels (NaN = no bar), chained from 1.0.

    Row `t` is the mean over assets with a level on both `t` and `t - 1` of the simple return
    `levels[t] / levels[t-1] - 1`, compounded: `I[0] = 1`, `I[t] = I[t-1] * (1 + mean_t)`. A date
    with no such asset has no return and is NaN (skipped); the next date then compounds from the
    last level. An asset joins from its second bar. Length T; empty input gives an empty array.
    """
    panel = as_panel(levels, "levels")
    if (panel <= 0).any():
        raise ValueError("levels must be positive")
    out = np.full(panel.shape[0], np.nan)
    if panel.shape[0] == 0:
        return out
    out[0] = 1.0
    with np.errstate(invalid="ignore", divide="ignore"):
        rets = panel[1:] / panel[:-1] - 1.0
    present = ~np.isnan(rets)
    count = present.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(present, rets, 0.0).sum(axis=1) / count
    growth = np.where(count > 0, 1.0 + mean, np.nan)
    last = 1.0
    for t, g in enumerate(growth, start=1):
        if not np.isnan(g):
            last *= g
            out[t] = last
    return out
