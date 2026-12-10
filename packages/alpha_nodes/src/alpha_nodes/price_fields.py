"""Shared per-symbol price fields: the one place each ranked field is computed (layer 2).

Frame adapters over the kernels, used by the price calc nodes (`nodes.price_calcs`), the peer
distribution and the rank nodes, so every path computes a field the same way, and the same way as
the signal lab (`alpha_nodes.evaluation.signals`, whose `SIGNALS` windows these match; the lens
path never imports the lab, and a test compares the two). See documentation/design/finance/lenses.md,
Calculation layers and Peer ranking, and evaluation.md, Signal lab conventions.
"""

from collections.abc import Callable
from typing import Final

import numpy as np
import pandas as pd

from alpha_nodes.conventions import BARS_PER_MONTH, BARS_PER_YEAR
from alpha_nodes.kernels import (
    log_returns,
    max_drawdown,
    realised_volatility,
    seasonal_return,
    skip_return,
)
from alpha_nodes.peers import PeerField
from alpha_nodes.scalars import opt
from alpha_nodes.series import trailing

_SIX_MONTHS = BARS_PER_YEAR // 2
_DD_WINDOW = 3 * BARS_PER_YEAR
_SEASON_ROWS = 13  # month-end levels L[m-12]..L[m]

FIELD_BARS: Final[dict[PeerField, int]] = {
    "mom_12_1": BARS_PER_YEAR + 1,
    "mom_6_1": _SIX_MONTHS + 1,
    "rev_1m": BARS_PER_MONTH + 1,
    "season_1y": _SEASON_ROWS,  # month-end rows, not bars
    "vol_252": BARS_PER_YEAR + 1,
    "max_dd_756": _DD_WINDOW,
}
"""Bars (month-end rows for `season_1y`) a field needs: its full window, the lab's `bars_needed`."""


def skip_return_over(tr: pd.DataFrame, lookback: int, skip: int) -> float:
    """`skip_return` of `tr_index` over the last `lookback + 1` bars; nan with fewer."""
    bars = trailing(tr, lookback + 1)
    return skip_return(bars["tr_index"].to_numpy(), lookback, skip) if len(bars) > lookback else float("nan")


def volatility_over(tr: pd.DataFrame, window: int, min_returns: int) -> float:
    """Annualised volatility of the daily log returns of the last `window + 1` bars; nan under `min_returns` returns."""
    bars = trailing(tr, window + 1)
    if len(bars) - 1 < min_returns:
        return float("nan")
    return realised_volatility(log_returns(bars["tr_index"].to_numpy()), BARS_PER_YEAR)


def _drawdown(tr: pd.DataFrame) -> float:
    bars = trailing(tr, _DD_WINDOW)
    return max_drawdown(bars["tr_index"].to_numpy()) if len(bars) >= _DD_WINDOW else float("nan")


def _season_1y(tr: pd.DataFrame, tolerance_days: int) -> float:
    """Return of the calendar month after the last bar's month, one year earlier: `L[m-11] / L[m-12] - 1`.

    `L` is the symbol's last level of each calendar month on its own bars; a calendar month
    without a bar is absent (NaN), and so is any result needing it. The frame holds only this
    symbol's bars, so a month's last bar is the month's last bar date in the frame and
    `tolerance_days` has nothing to exclude here; it keeps the signature uniform with the lab's.
    """
    if tr.empty:
        return float("nan")
    month = pd.DatetimeIndex(tr["date"]).to_period("M")
    ends = pd.Series(tr["tr_index"].to_numpy(), index=month).groupby(level=0).last()
    levels = ends.reindex(pd.period_range(ends.index[0], ends.index[-1], freq="M")).to_numpy(float)
    return float(seasonal_return(levels, (1,))[-1])


_FIELDS: dict[PeerField, Callable[[pd.DataFrame, int], float]] = {
    "mom_12_1": lambda tr, _: skip_return_over(tr, BARS_PER_YEAR, BARS_PER_MONTH),
    "mom_6_1": lambda tr, _: skip_return_over(tr, _SIX_MONTHS, BARS_PER_MONTH),
    "rev_1m": lambda tr, _: skip_return_over(tr, BARS_PER_MONTH, 0),
    "season_1y": _season_1y,
    "vol_252": lambda tr, _: volatility_over(tr, BARS_PER_YEAR, BARS_PER_YEAR),
    "max_dd_756": lambda tr, _: _drawdown(tr),
}


def field_value(field: PeerField, tr: pd.DataFrame, tolerance_days: int = 7) -> float | None:
    """The field on a `TotalReturnSchema` frame ending at the effective date; None without its full window.

    The caller truncates `tr` at the effective date. Windows are the full ones in `FIELD_BARS`
    (the node params' `min_*` thresholds are looser on purpose: nodes report, peers compare like
    with like).
    """
    value = _FIELDS[field](tr, tolerance_days)
    return None if np.isnan(value) else opt(value)
