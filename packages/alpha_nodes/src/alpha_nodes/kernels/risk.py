"""Risk kernels: realised volatility, market beta and drawdown measures.

Pure numpy; see documentation/design/finance/lenses.md (price_behaviour, Pinned conventions).
"""

import numpy as np

from alpha_nodes.conventions import BARS_PER_YEAR
from alpha_nodes.kernels._validate import as_series, check_same_length, check_window
from alpha_nodes.kernels.returns import log_returns
from alpha_nodes.kernels.rolling import _windows


def realised_volatility(
    returns: np.ndarray, periods_per_year: int = BARS_PER_YEAR, ddof: int = 1
) -> float:
    """Annualised volatility: `std(returns, ddof) * sqrt(periods_per_year)`.

    `nan` if `len(returns) <= ddof`.
    """
    r = as_series(returns, "returns")
    periods_per_year = check_window(periods_per_year, "periods_per_year")
    if ddof < 0:
        raise ValueError(f"ddof must be >= 0, got {ddof}")
    if r.size <= ddof:
        return float("nan")
    return float(r.std(ddof=ddof) * np.sqrt(periods_per_year))


FLAT_VOLATILITY = 1e-12
"""Per-period standard deviation at or below which a series counts as constant (float noise): no Sharpe ratio."""


def sharpe_ratio(
    returns: np.ndarray, periods_per_year: int = BARS_PER_YEAR, risk_free_per_period: float = 0.0
) -> float:
    """Annualised Sharpe ratio: `(mean(r) - rf) * ppy / (std(r, ddof=1) * sqrt(ppy))` with `rf` per period.

    `nan` if fewer than two returns or the standard deviation is at most `FLAT_VOLATILITY` (a constant series).
    """
    r = as_series(returns, "returns")
    periods_per_year = check_window(periods_per_year, "periods_per_year")
    if not np.isfinite(risk_free_per_period):
        raise ValueError("risk_free_per_period must be finite")
    if r.size < 2:
        return float("nan")
    std = float(r.std(ddof=1))
    if std <= FLAT_VOLATILITY:
        return float("nan")
    return float((r.mean() - risk_free_per_period) * periods_per_year / (std * np.sqrt(periods_per_year)))


def drawdown(x: np.ndarray) -> np.ndarray:
    """Drawdown from the running peak: `x / running_max(x) - 1`, all <= 0. `x` positive."""
    x = as_series(x, "x", positive=True)
    if x.size == 0:
        return x.copy()
    return x / np.maximum.accumulate(x) - 1.0


def max_drawdown(x: np.ndarray) -> float:
    """Worst drawdown `min(drawdown(x))`; 0.0 if never below a prior peak, `nan` if empty."""
    dd = drawdown(x)
    return float(dd.min()) if dd.size else float("nan")


def drawdown_extent(x: np.ndarray) -> tuple[int, int]:
    """`(peak index, trough index)` of the maximum drawdown; earliest trough on ties.

    With no drawdown returns `(i, i)` for the last running-max index. Raises on empty `x`.
    """
    x = as_series(x, "x", positive=True)
    if x.size == 0:
        raise ValueError("x must not be empty")
    dd = x / np.maximum.accumulate(x) - 1.0
    trough = int(np.argmin(dd))  # argmin returns the first minimum
    if dd[trough] == 0.0:
        peak = int(np.flatnonzero(x == x.max())[-1])
        return peak, peak
    peak = int(np.flatnonzero(x[: trough + 1] == x[: trough + 1].max())[-1])
    return peak, trough


def rolling_volatility(
    x: np.ndarray, window: int, periods_per_year: int = BARS_PER_YEAR
) -> np.ndarray:
    """Annualised volatility of the last `window` log returns at every bar.

    `[t] = realised_volatility(log_returns(x[t-window : t+1]), periods_per_year)` (ddof 1).
    Length n; the first `window` values are NaN. Requires `window >= 2`; `x` positive.
    """
    x = as_series(x, "x", positive=True)
    window = check_window(window, minimum=2)
    periods_per_year = check_window(periods_per_year, "periods_per_year")
    out = np.full(x.size, np.nan)
    w = _windows(log_returns(x), window) if x.size > 1 else None
    if w is not None:
        out[window:] = w.std(axis=1, ddof=1) * np.sqrt(periods_per_year)
    return out


def max_drawdown_at(x: np.ndarray, window: int, at: np.ndarray) -> np.ndarray:
    """`max_drawdown` of the trailing `window` bars, evaluated only at indices `at`.

    `out[k] = max_drawdown(x[i-window+1 : i+1])` for `i = at[k]`, NaN when `i < window - 1`.
    Evaluating at sampled bars only avoids the O(n x window) cost of a full rolling series.
    `at` must be integer indices inside `x`; `x` positive.
    """
    x = as_series(x, "x", positive=True)
    window = check_window(window)
    idx = np.asarray(at)
    if idx.ndim != 1 or (idx.size and not np.issubdtype(idx.dtype, np.integer)):
        raise ValueError("at must be a 1-D array of integer indices")
    if idx.size and (idx.min() < 0 or idx.max() >= x.size):
        raise ValueError(f"at must index into x (0..{x.size - 1})")
    out = np.full(idx.size, np.nan)
    for k, i in enumerate(idx):
        if i >= window - 1:
            out[k] = max_drawdown(x[i - window + 1 : i + 1])
    return out


def rolling_beta_at(x: np.ndarray, m: np.ndarray, window: int, at: np.ndarray) -> np.ndarray:
    """Market beta of the trailing `window` daily log returns, evaluated only at indices `at`.

    `out[k]` is the OLS slope (with intercept) of `diff(log x)` on `diff(log m)` over the `window`
    returns ending at level `i = at[k]`: `cov(r_x, r_m) / var(r_m)`. NaN when `i < window` (fewer
    than `window + 1` levels) or when the market return is constant over the window. `x` and `m` are
    aligned level arrays of equal length (the market on the asset's own dates), both positive.
    Evaluating at sampled bars only avoids the cost of a full rolling series, as `max_drawdown_at`.
    """
    x = as_series(x, "x", positive=True)
    m = as_series(m, "m", positive=True)
    check_same_length(x, m, "m")
    window = check_window(window, minimum=2)
    idx = np.asarray(at)
    if idx.ndim != 1 or (idx.size and not np.issubdtype(idx.dtype, np.integer)):
        raise ValueError("at must be a 1-D array of integer indices")
    if idx.size and (idx.min() < 0 or idx.max() >= x.size):
        raise ValueError(f"at must index into x (0..{x.size - 1})")
    out = np.full(idx.size, np.nan)
    ok = idx >= window
    if not ok.any():
        return out
    rows = idx[ok] - window  # window k holds the returns ending at level k + window
    wx = _windows(log_returns(x), window)[rows]  # type: ignore[index]  # not None: idx.max() >= window
    wm = _windows(log_returns(m), window)[rows]  # type: ignore[index]
    dx = wx - wx.mean(axis=1, keepdims=True)
    dm = wm - wm.mean(axis=1, keepdims=True)
    var = (dm * dm).sum(axis=1)
    cov = (dx * dm).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[ok] = np.where(var > 0.0, cov / var, np.nan)
    return out


def rolling_beta(x: np.ndarray, m: np.ndarray, window: int = BARS_PER_YEAR) -> float:
    """Market beta over the last `window` returns: OLS slope of `diff(log x)` on `diff(log m)`.

    `x` is the asset's total-return level, `m` the market's level on the same dates (aligned
    arrays of equal length, both positive). `nan` if fewer than `window + 1` levels, or if the market
    return is constant over the window. The lab's `beta_252` signal; see
    documentation/design/finance/evaluation.md, Signal lab.
    """
    x = as_series(x, "x", positive=True)
    if x.size == 0:
        return float("nan")
    return float(rolling_beta_at(x, m, window, np.array([x.size - 1]))[0])
