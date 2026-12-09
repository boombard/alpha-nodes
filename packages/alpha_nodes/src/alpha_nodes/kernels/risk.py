"""Risk kernels: realised volatility and drawdown measures.

Pure numpy; see documentation/design/finance/lenses.md (price_behaviour, Pinned conventions).
"""

import numpy as np

from alpha_nodes.conventions import BARS_PER_YEAR
from alpha_nodes.kernels._validate import as_series, check_window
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
