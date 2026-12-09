"""Signal definitions and sampling for the signal lab.

Turns a `PricePanel` into one `(formation dates x symbols)` frame per signal, using the same
kernels and windows as the price calc nodes, so the lens backtest (M12) can check that as-of
lens runs reproduce the lab. See documentation/design/finance/evaluation.md, Evaluation, "Signal lab"
(Signals, Formation dates).
"""

from collections.abc import Callable
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict

from alpha_nodes.conventions import BARS_PER_MONTH, BARS_PER_YEAR
from alpha_nodes.evaluation.models import PricePanel, SignalName
from alpha_nodes.kernels import (
    ma_log_slope,
    max_drawdown_at,
    pct_above_ma,
    rolling_skip_return,
    rolling_volatility,
)


class SignalDef(BaseModel):
    """One lab signal: which panel it reads, how many bars it needs, what it measures.

    Attributes:
        input: `tr_index` reads `PricePanel.tr`; `close` reads `PricePanel.close`.
        bars_needed: bars of a symbol's own history before the signal exists (its full window).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: SignalName
    input: Literal["tr_index", "close"]
    bars_needed: int
    description: str


# One source per window: the kernel calls in `_KERNELS` and `bars_needed` in `SIGNALS` both use these.
_SIX_MONTHS = BARS_PER_YEAR // 2
_MA_WINDOW = 200
_SLOPE_WINDOW = 20
_DD_WINDOW = 3 * BARS_PER_YEAR  # 756

SIGNALS: dict[SignalName, SignalDef] = {
    d.name: d
    for d in (
        SignalDef(name="mom_12_1", input="tr_index", bars_needed=BARS_PER_YEAR + 1,
                  description="12-1 momentum: TR return from 252 to 21 bars ago (Momentum node)"),
        SignalDef(name="mom_6_1", input="tr_index", bars_needed=_SIX_MONTHS + 1,
                  description="6-1 momentum: TR return from 126 to 21 bars ago (control)"),
        SignalDef(name="rev_1m", input="tr_index", bars_needed=BARS_PER_MONTH + 1,
                  description="1-month return, 21 bars (short-term reversal control)"),
        SignalDef(name="rev_1m_neg", input="tr_index", bars_needed=BARS_PER_MONTH + 1,
                  description="Minus rev_1m, so a high value is the predicted winner: the bottom-quartile reversal portfolio is costed as the top quartile (TASK-163)"),
        SignalDef(name="vol_252", input="tr_index", bars_needed=BARS_PER_YEAR + 1,
                  description="Annualised volatility of 252 daily log TR returns (Volatility node)"),
        SignalDef(name="pct_above_ma_200", input="close", bars_needed=_MA_WINDOW,
                  description="Close over its 200-bar average, minus 1 (close-basis variant kept for the basis comparison)"),
        SignalDef(name="ma_slope_200_20", input="close", bars_needed=_MA_WINDOW + _SLOPE_WINDOW - 1,
                  description="Annualised log slope of the 200-bar average of the close over 20 bars (close-basis variant kept for the basis comparison)"),
        SignalDef(name="pct_above_ma_200_tr", input="tr_index", bars_needed=_MA_WINDOW,
                  description="pct_above_ma_200 on the total-return basis (Trend.pct_above_ma)"),
        SignalDef(name="ma_slope_200_20_tr", input="tr_index", bars_needed=_MA_WINDOW + _SLOPE_WINDOW - 1,
                  description="ma_slope_200_20 on the total-return basis (Trend.ma_slope)"),
        SignalDef(name="max_dd_756", input="tr_index", bars_needed=_DD_WINDOW,
                  description="Max drawdown of the TR index over 756 bars (Drawdown node)"),
    )
}  # fmt: skip
"""Every lab signal; keys equal the `SignalName` literal (a test pins it)."""


def sample_positions(
    bar_dates: pd.DatetimeIndex, formation: pd.DatetimeIndex, tolerance_days: int
) -> np.ndarray:
    """Position of the last bar on or before each formation date; -1 when none is close enough.

    A bar more than `tolerance_days` calendar days before the date counts as none (a gap or a
    late listing). `bar_dates` must be ascending.
    """
    pos = np.searchsorted(bar_dates.to_numpy(), formation.to_numpy(), side="right") - 1
    if len(bar_dates) == 0:
        return pos
    age = formation.to_numpy() - bar_dates.to_numpy()[np.maximum(pos, 0)]
    stale = age > np.timedelta64(tolerance_days, "D")
    return np.where((pos < 0) | stale, -1, pos)


def _per_symbol(
    frame: pd.DataFrame,
    formation: pd.DatetimeIndex,
    tolerance_days: int,
    values_at: Callable[[np.ndarray, np.ndarray], np.ndarray],
) -> pd.DataFrame:
    """Build a `(formation x symbols)` frame, looping over symbols only.

    Each symbol's own bars (NaN rows dropped) go to `values_at(bars, positions)` (found positions only), which returns
    one value per formation date with a bar within tolerance; the others are NaN.
    """
    out = np.full((len(formation), frame.shape[1]), np.nan)
    for j, symbol in enumerate(frame.columns):
        own = frame[symbol].dropna()
        pos = sample_positions(pd.DatetimeIndex(own.index), formation, tolerance_days)
        found = pos >= 0
        if own.empty or not found.any():
            continue
        out[found, j] = values_at(own.to_numpy(), pos[found])
    return pd.DataFrame(out, index=formation, columns=frame.columns)


def _from_series(
    kernel: Callable[[np.ndarray], np.ndarray],
) -> Callable[[np.ndarray, np.ndarray], np.ndarray]:
    """Adapt a full-series kernel to `_per_symbol`: compute it, then pick the sampled bars."""
    return lambda bars, pos: kernel(bars)[pos]


_KERNELS: dict[SignalName, Callable[[np.ndarray, np.ndarray], np.ndarray]] = {
    "mom_12_1": _from_series(lambda x: rolling_skip_return(x, BARS_PER_YEAR, BARS_PER_MONTH)),
    "mom_6_1": _from_series(lambda x: rolling_skip_return(x, _SIX_MONTHS, BARS_PER_MONTH)),
    "rev_1m": _from_series(lambda x: rolling_skip_return(x, BARS_PER_MONTH, 0)),
    "rev_1m_neg": _from_series(lambda x: -rolling_skip_return(x, BARS_PER_MONTH, 0)),
    "vol_252": _from_series(lambda x: rolling_volatility(x, BARS_PER_YEAR, BARS_PER_YEAR)),
    "pct_above_ma_200": _from_series(lambda x: pct_above_ma(x, _MA_WINDOW)),
    "ma_slope_200_20": _from_series(lambda x: ma_log_slope(x, _MA_WINDOW, _SLOPE_WINDOW, BARS_PER_YEAR)),
    "pct_above_ma_200_tr": _from_series(lambda x: pct_above_ma(x, _MA_WINDOW)),
    "ma_slope_200_20_tr": _from_series(lambda x: ma_log_slope(x, _MA_WINDOW, _SLOPE_WINDOW, BARS_PER_YEAR)),
    "max_dd_756": lambda x, pos: max_drawdown_at(x, _DD_WINDOW, pos),
}


def compute_signal(name: SignalName, panel: PricePanel, tolerance_days: int) -> pd.DataFrame:
    """The signal at each formation date for each symbol; NaN = absent.

    Computed on each symbol's own bars with the calc nodes' kernels and windows, then sampled
    at the formation dates (`sample_positions`). Absent until the symbol has its full window,
    in gaps longer than `tolerance_days`, and before listing. Index `panel.formation`, columns
    `panel.tr.columns`.
    """
    source = panel.tr if SIGNALS[name].input == "tr_index" else panel.close
    return _per_symbol(source, panel.formation, tolerance_days, _KERNELS[name])


def sample_levels(panel: PricePanel, tolerance_days: int) -> pd.DataFrame:
    """The total-return index sampled at the formation dates by the same rule as the signals.

    Forward returns are computed from these levels (`(formation x symbols)`, NaN = absent).
    """
    return _per_symbol(panel.tr, panel.formation, tolerance_days, lambda bars, pos: bars[pos])
