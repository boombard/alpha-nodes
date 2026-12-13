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
    equal_weight_index,
    long_term_reversal,
    ma_log_slope,
    max_drawdown_at,
    pct_above_ma,
    rolling_beta_at,
    rolling_residual_momentum,
    rolling_skip_return,
    rolling_volatility,
    seasonal_return,
)


class SignalDef(BaseModel):
    """One lab signal: which panel it reads, how many bars it needs, what it measures.

    Attributes:
        input: `tr_index` reads `PricePanel.tr`; `close` reads `PricePanel.close`.
        bars_needed: bars of a symbol's own history before the signal exists (its full window).
            For a `month_end` signal: month-end rows of the grid (`L[m-12]..L[m]` is 13 rows).
        grid: `bars` signals are computed on the symbol's own daily bars and sampled at the formation
            dates; `month_end` signals are computed on the symbol's month-end levels over the whole
            panel history, before `formation_start` too (see `_month_end_levels`).
        market: the signal is read against the panel's equal-weight market (`market_levels`), which
            is passed to its kernel next to the symbol's own levels (`beta_252`, `resid_mom_12_1`).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: SignalName
    input: Literal["tr_index", "close"]
    bars_needed: int
    description: str
    grid: Literal["bars", "month_end"] = "bars"
    market: bool = False


# One source per window: the kernel calls in `_KERNELS` and `bars_needed` in `SIGNALS` both use these.
_SIX_MONTHS = BARS_PER_YEAR // 2
_MA_WINDOW = 200
_SLOPE_WINDOW = 20
_DD_WINDOW = 3 * BARS_PER_YEAR  # 756
_LTREV_LOOKBACK = 60 * BARS_PER_MONTH  # 1260 bars: 60 months
_LTREV_SKIP = 13 * BARS_PER_MONTH  # 273 bars: 13 months
_SEASON_1Y = (1,)  # years back of the lag-12 return
_SEASON_2_5 = (2, 3, 4, 5)  # years back averaged by season_2_5
_RESID_REG_MONTHS = 36  # monthly regression window of resid_mom_12_1 (Blitz, Huij and Martens 2011)
_RESID_LOOKBACK_MONTHS = 12
_RESID_SKIP_MONTHS = 1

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
        SignalDef(name="ltrev_60_13", input="tr_index", bars_needed=_LTREV_LOOKBACK + 1,
                  description="Long-term reversal: minus the TR return from 1,260 to 273 bars ago (past losers win); registered secondary, TASK-162"),
        SignalDef(name="season_1y", input="tr_index", bars_needed=13, grid="month_end",
                  description="Seasonality, lag 12: the return of the calendar month one year before the month being forecast; registered primary, TASK-162"),
        SignalDef(name="season_2_5", input="tr_index", bars_needed=61, grid="month_end",
                  description="Seasonality, years 2-5: mean return of the forecast month's calendar month 2 to 5 years back; registered secondary, TASK-162"),
        SignalDef(name="beta_252", input="tr_index", bars_needed=BARS_PER_YEAR + 1, market=True,
                  description="Market beta: OLS slope of 252 daily log TR returns on the panel's equal-weight market's; registered expected sign negative, TASK-200"),
        SignalDef(name="resid_mom_12_1", input="tr_index", grid="month_end", market=True,
                  bars_needed=_RESID_REG_MONTHS + _RESID_SKIP_MONTHS + 1,
                  description="Residual momentum: 11 monthly residuals (months m-11 to m-1) of a 36-month market-model regression with intercept, over their standard deviation; registered primary, TASK-200"),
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
    values_at: Callable[..., np.ndarray],
    market: pd.Series | None = None,
) -> pd.DataFrame:
    """Build a `(formation x symbols)` frame, looping over symbols only.

    Each symbol's own bars (NaN rows dropped) go to `values_at(bars, positions)` (found positions only), which returns
    one value per formation date with a bar within tolerance; the others are NaN. With a `market` series
    (levels on the frame's dates, see `market_levels`) the call is `values_at(bars, market_on_bars, positions)`:
    the market on the symbol's own bar dates, so the two arrays are aligned.
    """
    out = np.full((len(formation), frame.shape[1]), np.nan)
    for j, symbol in enumerate(frame.columns):
        own = frame[symbol].dropna()
        pos = sample_positions(pd.DatetimeIndex(own.index), formation, tolerance_days)
        found = pos >= 0
        if own.empty or not found.any():
            continue
        if market is None:
            out[found, j] = values_at(own.to_numpy(), pos[found])
        else:
            out[found, j] = values_at(own.to_numpy(), market.reindex(own.index).to_numpy(), pos[found])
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
    "ltrev_60_13": _from_series(lambda x: long_term_reversal(x, _LTREV_LOOKBACK, _LTREV_SKIP)),
}

_MARKET_KERNELS: dict[SignalName, Callable[[np.ndarray, np.ndarray, np.ndarray], np.ndarray]] = {
    "beta_252": lambda x, m, pos: rolling_beta_at(x, m, BARS_PER_YEAR, pos),
}
"""Kernels of the `market` signals on bars: the symbol's levels, the market's on the same bars, sampled positions."""

_MONTH_END_KERNELS: dict[SignalName, Callable[[np.ndarray], np.ndarray]] = {
    "season_1y": lambda levels: seasonal_return(levels, _SEASON_1Y),
    "season_2_5": lambda levels: seasonal_return(levels, _SEASON_2_5),
}
"""Kernels of the `month_end` signals: month-end levels (NaN = absent) to one value per month row."""

_MONTH_END_MARKET_KERNELS: dict[SignalName, Callable[[np.ndarray, np.ndarray], np.ndarray]] = {
    "resid_mom_12_1": lambda x, m: rolling_residual_momentum(
        x, m, _RESID_REG_MONTHS, _RESID_LOOKBACK_MONTHS, _RESID_SKIP_MONTHS
    ),
}
"""Kernels of the `month_end` `market` signals: the symbol's and the market's month-end levels to one value per row."""


def market_levels(tr: pd.DataFrame) -> pd.Series:
    """The panel's equal-weight market: a total-return level per date, chained from 1.0.

    Each day's market return is the mean simple return over the names with a bar on that day and
    the day before (`equal_weight_index`); a name with no bar that day does not count. A day with no
    such name carries the previous level, so the series has no gaps. It is deterministic and needs no
    index fetch; see documentation/design/finance/evaluation.md, Signal lab (Signals).
    """
    levels = pd.Series(equal_weight_index(tr.to_numpy()), index=tr.index)
    return levels.ffill()


def _month_end_levels(frame: pd.DataFrame, tolerance_days: int) -> pd.DataFrame:
    """Each symbol's level at the last session of every calendar month of the panel history.

    The grid is the last bar date of each calendar month among all the panel's bars, from the first
    bar (not from `formation_start`), so a seasonal signal can look back 5 years from the first
    formation date. A symbol's `L[j]` is its level at its last own bar on or before grid date `j`,
    NaN when that bar is more than `tolerance_days` earlier or the symbol has no bar yet (the
    rule of `sample_positions`). Rows: grid dates; columns: symbols.
    """
    index = pd.DatetimeIndex(frame.index)
    grid = pd.DatetimeIndex(frame.groupby([index.year, index.month]).tail(1).index)
    return _per_symbol(frame, grid, tolerance_days, lambda bars, pos: bars[pos])


def _month_end_signal(
    frame: pd.DataFrame,
    formation: pd.DatetimeIndex,
    tolerance_days: int,
    kernel: Callable[..., np.ndarray],
    market: pd.Series | None = None,
) -> pd.DataFrame:
    """A month-end-grid signal at the formation dates: `kernel` on each symbol's month-end levels.

    The value at a formation date is the kernel's value on the grid row of the same calendar month;
    NaN when the panel has no bar in that month. With a `market` series the kernel also gets the market's
    levels on the grid dates: `kernel(levels, market_levels)`.
    """
    levels = _month_end_levels(frame, tolerance_days)
    values = np.full(levels.shape, np.nan)
    extra = () if market is None else (market.reindex(levels.index).to_numpy(),)
    for j in range(levels.shape[1]):
        values[:, j] = kernel(levels.iloc[:, j].to_numpy(), *extra)
    by_month = pd.DataFrame(values, index=pd.DatetimeIndex(levels.index).to_period("M"), columns=levels.columns)
    out = by_month.reindex(formation.to_period("M"))
    out.index = formation
    return out


def compute_signal(name: SignalName, panel: PricePanel, tolerance_days: int) -> pd.DataFrame:
    """The signal at each formation date for each symbol; NaN = absent.

    Computed on each symbol's own bars with the calc nodes' kernels and windows, then sampled
    at the formation dates (`sample_positions`). The `market` signals also read the panel's equal-weight
    market (`market_levels`). Absent until the symbol has its full window,
    in gaps longer than `tolerance_days`, and before listing. Index `panel.formation`, columns
    `panel.tr.columns`.
    """
    signal = SIGNALS[name]
    source = panel.tr if signal.input == "tr_index" else panel.close
    market = market_levels(panel.tr) if signal.market else None
    if signal.grid == "month_end":
        kernels = _MONTH_END_MARKET_KERNELS if signal.market else _MONTH_END_KERNELS
        return _month_end_signal(source, panel.formation, tolerance_days, kernels[name], market)
    kernel = _MARKET_KERNELS[name] if signal.market else _KERNELS[name]
    return _per_symbol(source, panel.formation, tolerance_days, kernel, market)


def sample_levels(panel: PricePanel, tolerance_days: int) -> pd.DataFrame:
    """The total-return index sampled at the formation dates by the same rule as the signals.

    Forward returns are computed from these levels (`(formation x symbols)`, NaN = absent).
    """
    return _per_symbol(panel.tr, panel.formation, tolerance_days, lambda bars, pos: bars[pos])
