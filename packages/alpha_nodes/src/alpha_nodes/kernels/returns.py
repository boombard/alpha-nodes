"""Return kernels: simple, log, compounded NAV, per-period rate, total-return index, the skip-month return and residual momentum.

Pure numpy; conventions pinned in documentation/design/finance/lenses.md (price_behaviour,
Pinned conventions).
"""

import numpy as np

from alpha_nodes.conventions import BARS_PER_MONTH, BARS_PER_YEAR
from alpha_nodes.kernels._validate import as_panel, as_series, check_same_length, check_window
from alpha_nodes.kernels.rolling import _windows


def simple_returns(x: np.ndarray) -> np.ndarray:
    """Simple returns `x[1:] / x[:-1] - 1` (length n-1). `x` must be positive."""
    x = as_series(x, "x", positive=True)
    return x[1:] / x[:-1] - 1.0


def compound_nav(returns: np.ndarray) -> np.ndarray:
    """Net asset value of simple per-period `returns`, starting at 1.0: `nav[0] = 1`, `nav[t] = nav[t-1] * (1 + r[t-1])`.

    Length n + 1 (the start level, then one level per return). Every return must be > -1 (no total loss).
    """
    r = as_series(returns, "returns")
    if (r <= -1.0).any():
        raise ValueError("returns must be greater than -1")
    return np.concatenate([[1.0], np.cumprod(1.0 + r)])


def per_period_rate(annual_rate: float, periods_per_year: int) -> float:
    """Compounding-equivalent rate of one period: `(1 + annual_rate) ** (1 / periods_per_year) - 1`.

    `annual_rate` must be > -1.
    """
    periods_per_year = check_window(periods_per_year, "periods_per_year")
    if not np.isfinite(annual_rate) or annual_rate <= -1.0:
        raise ValueError("annual_rate must be finite and greater than -1")
    return float((1.0 + annual_rate) ** (1.0 / periods_per_year) - 1.0)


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


_RESIDUAL_STD_FLOOR = 1e-12
"""Residual standard deviation (monthly log-return units) below which a fit counts as exact."""


def rolling_residual_momentum(
    x: np.ndarray,
    m: np.ndarray,
    reg_months: int = 36,
    lookback_months: int = 12,
    skip_months: int = 1,
) -> np.ndarray:
    """`residual_momentum` at every month-end row of a monthly level series.

    `x` is the asset's month-end total-return level (NaN = absent, as the lab's tolerance rule
    produces), `m` the market's month-end level on the same rows. At row `t` the regression uses
    the `reg_months` monthly log returns that end `skip_months` rows back (levels `t-skip-reg`
    to `t-skip`). Length n; rows before `reg_months + skip_months` are NaN, and so is any row whose
    regression window holds an absent level (no partial fit). See `residual_momentum`.
    """
    arr = np.asarray(x, dtype=np.float64)
    if arr.ndim != 1:
        raise ValueError(f"x must be 1-D, got {arr.ndim}-D")
    if np.isinf(arr).any() or (arr[~np.isnan(arr)] <= 0).any():
        raise ValueError("x must be positive (NaN marks an absent level)")
    mkt = as_series(m, "m", positive=True)
    check_same_length(arr, mkt, "m")
    reg = check_window(reg_months, "reg_months", minimum=3)
    lookback = check_window(lookback_months, "lookback_months")
    if skip_months < 0 or skip_months >= lookback:
        raise ValueError(f"skip_months must satisfy 0 <= skip_months < lookback_months, got {skip_months}")
    if reg < lookback:
        raise ValueError(f"reg_months must be >= lookback_months, got {reg} < {lookback}")
    out = np.full(arr.size, np.nan)
    first = reg + skip_months  # first row with reg + 1 levels ending skip rows back
    if arr.size <= first:
        return out
    with np.errstate(invalid="ignore", divide="ignore"):
        wy = _windows(np.diff(np.log(arr)), reg)[: arr.size - first]  # type: ignore[index]
        wm = _windows(np.diff(np.log(mkt)), reg)[: arr.size - first]  # type: ignore[index]
        dm = wm - wm.mean(axis=1, keepdims=True)
        dy = wy - wy.mean(axis=1, keepdims=True)
        var = (dm * dm).sum(axis=1)
        slope = np.where(var > 0.0, (dm * dy).sum(axis=1) / var, np.nan)
        resid = dy - slope[:, None] * dm  # the fitted intercept (alpha) is not part of the residual
        spread = resid.std(axis=1, ddof=1)
        signal = resid[:, reg - (lookback - skip_months) :].sum(axis=1) / spread
    out[first:] = np.where(spread > _RESIDUAL_STD_FLOOR, signal, np.nan)
    return out


def residual_momentum(
    x: np.ndarray,
    m: np.ndarray,
    reg_months: int = 36,
    lookback_months: int = 12,
    skip_months: int = 1,
) -> float:
    """Residual momentum of Blitz, Huij and Martens (2011) on a market model, at monthly frequency.

    `x` and `m` are aligned month-end levels of the asset and the market (the last element is the
    formation month-end). Regress the asset's `reg_months` monthly log returns on the market's
    **with an intercept**, over the months ending `skip_months` before the last; the residuals exclude
    the alpha. The signal is the sum of the last `lookback_months - skip_months` residuals (months
    m-11 to m-1 for 12 and 1) divided by the standard deviation of all `reg_months` residuals. `nan`
    with fewer than `reg_months + skip_months + 1` levels, and `nan` when the fit is exact (an asset
    that equals the market has no residual to scale, so the ratio would be rounding noise).

    A departure from the paper: the regressor is the market only (CAPM), not market, size and value
    (documentation/research/signal-lab-lowrisk.md). Verified against the spike in
    documentation/research/factor-regression.md, section 6 (variant C).
    """
    out = rolling_residual_momentum(x, m, reg_months, lookback_months, skip_months)
    return float(out[-1]) if out.size else float("nan")
