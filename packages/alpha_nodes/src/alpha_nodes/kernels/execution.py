"""Execution kernels: the daily range and the limit offset and level of a marketable limit order.

Pure numpy; see documentation/design/finance/portfolio.md, Orders.
"""

import math
from typing import Literal

import numpy as np

from alpha_nodes.kernels._validate import check_same_length, check_window

_NOISE_DP = 9
"""Places a scaled value is rounded to before ceil/floor, so float noise never moves a level a step."""


def mean_daily_range(high: np.ndarray, low: np.ndarray, close: np.ndarray, window: int) -> float:
    """Mean of (high - low) / close over the last `window` rows; rows with a NaN are ignored.

    `nan` when fewer than `window // 2` valid rows remain.
    """
    h, lo, c = (np.asarray(x, dtype=np.float64) for x in (high, low, close))
    check_same_length(h, lo, "low")
    check_same_length(h, c, "close")
    window = check_window(window, "window")
    rng = ((h - lo) / c)[-window:]
    rng = rng[np.isfinite(rng)]
    return float(rng.mean()) if rng.size >= window // 2 and rng.size > 0 else float("nan")


def limit_offset(mean_range: float, mult: float, min_bps: float, max_bps: float) -> float:
    """Limit offset as a fraction: `mult` x `mean_range` clipped to [`min_bps`, `max_bps`].

    A NaN range gives the maximum (an unknown range gets the widest protection).
    """
    if math.isnan(mean_range):
        return max_bps / 1e4
    return min(max(mult * mean_range, min_bps / 1e4), max_bps / 1e4)


def limit_level(close: float, offset: float, side: Literal["buy", "sell"], decimals: int) -> float:
    """Limit price: buys `close` x (1 + offset) rounded up, sells `close` x (1 - offset) rounded down.

    Rounds to 9 places of the scaled value first so float noise (0.3 x 1.1 = 0.33000000000000007)
    does not bump an exact level a step, as in `portfolio.trades._floor`.
    """
    scale = 10**decimals
    if side == "buy":
        return math.ceil(round(close * (1 + offset) * scale, _NOISE_DP)) / scale
    return math.floor(round(close * (1 - offset) * scale, _NOISE_DP)) / scale
