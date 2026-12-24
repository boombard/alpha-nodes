"""Signal definitions and sampling for the signal lab.

Turns a `PricePanel` into one `(formation dates x symbols)` frame per signal, using the same
kernels and windows as the price calc nodes, so the lens backtest (M12) can check that as-of
lens runs reproduce the lab. See documentation/design/finance/evaluation.md, Evaluation, "Signal lab"
(Signals, Formation dates).
"""

from collections.abc import Callable
from typing import Any, Literal, cast

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict

from alpha_nodes.conventions import (
    BARS_PER_MONTH,
    BARS_PER_YEAR,
    FILING_LAG_DAYS,
    MAX_ANNUAL_PERIODS,
    MAX_STALE_PERIODS,
)
from alpha_nodes.evaluation.models import PricePanel, SignalName
from alpha_nodes.kernels import (
    equal_weight_index,
    ev_yield,
    invested_capital,
    long_term_reversal,
    ma_log_slope,
    max_drawdown_at,
    mean_tail,
    median_tail,
    owner_earnings,
    pct_above_ma,
    ratio_stats,
    revenue_scale,
    rolling_beta_at,
    rolling_residual_momentum,
    rolling_skip_return,
    rolling_volatility,
    safe_ratio,
    seasonal_return,
)
from alpha_nodes.statements import (
    OWNER_EARNINGS_COLUMNS,
    OWNER_EARNINGS_MAX_SPAN_DAYS,
    OWNER_EARNINGS_YEARS,
    split_events,
)
from alpha_nodes.valuation import MAX_PERIOD_AGE_MONTHS


class SignalDef(BaseModel):
    """One lab signal: which panel it reads, how many bars it needs, what it measures.

    Attributes:
        input: `tr_index` reads `PricePanel.tr`; `close` reads `PricePanel.close`; `fundamentals` reads
            the fundamentals known on each formation date and the close (see `_fundamental_signals`).
        bars_needed: bars of a symbol's own history before the signal exists (its full window).
            For a `month_end` signal: month-end rows of the grid (`L[m-12]..L[m]` is 13 rows).
        grid: `bars` signals are computed on the symbol's own daily bars and sampled at the formation
            dates; `month_end` signals are computed on the symbol's month-end levels over the whole
            panel history, before `formation_start` too (see `_month_end_levels`).
        market: the signal is read against the panel's equal-weight market (`market_levels`), which
            is passed to its kernel next to the symbol's own levels (`beta_252`, `resid_mom_12_1`).
        per_market_cap: a `fundamentals` signal is a numerator over the market cap on the formation date (the
            value signals). False for the profitability signals (`gross_profitability`, `roic_pretax_mean`): a
            ratio of statement lines, so no price, shares or fx enter it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: SignalName
    input: Literal["tr_index", "close", "fundamentals"]
    bars_needed: int
    description: str
    grid: Literal["bars", "month_end"] = "bars"
    market: bool = False
    per_market_cap: bool = True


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
        SignalDef(name="earnings_yield", input="fundamentals", bars_needed=1,
                  description="Latest complete net income over market cap on the formation date; equals the production Valuation.earnings_yield (TASK-292)"),
        SignalDef(name="owner_earnings_yield", input="fundamentals", bars_needed=1,
                  description="Three-year median owner earnings over market cap; equals the production Valuation.owner_earnings_yield (TASK-292)"),
        SignalDef(name="ebit_ev_yield", input="fundamentals", bars_needed=1,
                  description="Operating income over market cap + debt - cash; absent for EV <= 0, a missing input and Financials (TASK-292)"),
        SignalDef(name="book_to_market", input="fundamentals", bars_needed=1,
                  description="Common equity over market cap; negative book kept (TASK-292)"),
        SignalDef(name="cf_yield", input="fundamentals", bars_needed=1,
                  description="Operating cash flow over market cap (TASK-292)"),
        SignalDef(name="earnings_yield_5y", input="fundamentals", bars_needed=1,
                  description="Mean net income of the last 5 consecutive known years over market cap; no partial mean (TASK-292)"),
        SignalDef(name="gross_profitability", input="fundamentals", bars_needed=1, per_market_cap=False,
                  description="Gross profits over total assets of the latest complete period (Novy-Marx); no market-cap denominator; absent for Financials and total assets <= 0 (TASK-297)"),
        SignalDef(name="roic_pretax_mean", input="fundamentals", bars_needed=1, per_market_cap=False,
                  description="Mean pre-tax ROIC over the known periods; equals the production CapitalReturns.roic_pretax_mean; no market-cap denominator (TASK-297)"),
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

FUNDAMENTAL_SIGNALS: tuple[SignalName, ...] = tuple(n for n, d in SIGNALS.items() if d.input == "fundamentals")
"""The signals read from fundamentals: computed together in one pass per panel (`_fundamental_signals`)."""

_FINANCIALS = "Financials"  # canonical sector (sectors.py) with no EV: `ebit_ev_yield` is absent for it
_NO_FINANCIALS: tuple[SignalName, ...] = ("ebit_ev_yield", "gross_profitability")  # absent for the canonical Financials sector
_FIVE_YEARS = 5
_FIVE_YEAR_MAX_SPAN_DAYS = 4 * 366 + 183  # five consecutive fiscal years end about four years apart, plus 6 months of slack
_FX_MAX_STALE = np.timedelta64(7, "D")  # `money.usd_per_unit`'s default: an older rate is no rate


class _StateTable(BaseModel):
    """The fundamentals-derived inputs of one symbol in each knowledge state (see `_fundamental_signals`).

    Row `k` is the state after the `k` earliest knowledge days; row 0 is "nothing known". All arrays have one
    entry per state; NaN / None / NaT mean the input is absent in that state.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    currency: np.ndarray  # object: reporting currency of the newest known period, None when nothing is known
    shares: np.ndarray  # latest complete `shares_outstanding`
    debt: np.ndarray  # `total_debt` and `cash` of the `ebit_ev_yield` period
    cash: np.ndarray
    value: dict[str, np.ndarray]  # signal -> numerator
    limit: dict[str, np.ndarray]  # signal -> datetime64[ns]: last price date the numerator's period may serve (end + 15 months)


_COLUMNS = (
    *OWNER_EARNINGS_COLUMNS, "shares_outstanding", "operating_income", "total_debt", "cash", "common_equity", "operating_cash_flow",
    "gross_profit", "total_assets", "total_equity", "revenue",
)  # fmt: skip
"""The statement columns the signals read: the columns of `_Filings.values`."""
_COL = {name: i for i, name in enumerate(_COLUMNS)}
_ROIC_COLUMNS = ("operating_income", "total_debt", "total_equity", "cash")  # the columns `CapitalReturns` needs for ROIC
_OE_COLS = [_COL[c] for c in OWNER_EARNINGS_COLUMNS]


class _Filings(BaseModel):
    """One symbol's `fundamentals` frame as numpy arrays, built once (`_digest`) so each knowledge state is cheap.

    The rows are the annual, non-rejected filings sorted as `statements.annual_periods` sorts them (period end,
    then filing date, unfiled first). `splits` are the split events its `split_events` infers over all of them; an
    event is known from its filing date on, and every known event is a prefix of the filing order, so
    deciding them once is exact.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    period: np.ndarray  # int: per row, its index in `period_end`
    period_end: np.ndarray  # datetime64[ns]: the distinct period ends, ascending
    filed: np.ndarray  # datetime64[ns] per row, NaT when unfiled
    known: np.ndarray  # datetime64[ns] per row: the first day `statements.known_on` admits it
    currency: np.ndarray  # object per row
    values: np.ndarray  # (rows, len(_COLUMNS)) float, NaN = missing
    splits: list[tuple[np.datetime64, float]]  # (filing date, nominal factor)
    knowledge: np.ndarray  # datetime64[ns]: the distinct `known` days, ascending; the state only changes on these


def _digest(frame: pd.DataFrame) -> _Filings | None:
    """`_Filings` of `frame`; None when it holds no annual, non-rejected row."""
    rows = frame
    if "quality" in rows:
        rows = cast(pd.DataFrame, rows[rows["quality"] != "rejected"])
    if "period_type" in rows:
        rows = cast(pd.DataFrame, rows[rows["period_type"] == "annual"])
    if rows.empty:
        return None
    rows = rows.sort_values(["period_end", "filed_at"], kind="stable", na_position="first")
    filed = pd.to_datetime(rows["filed_at"]).to_numpy("datetime64[ns]")
    lagged = (rows["period_end"] + pd.Timedelta(days=FILING_LAG_DAYS)).to_numpy("datetime64[ns]")
    known = pd.DatetimeIndex(np.where(np.isnat(filed), lagged, filed)).ceil("D").to_numpy("datetime64[ns]")
    ends, period = np.unique(rows["period_end"].to_numpy("datetime64[ns]"), return_inverse=True)
    return _Filings(
        period=period,
        period_end=ends,
        filed=filed,
        known=known,
        currency=rows["currency"].to_numpy(object),
        values=rows.reindex(columns=list(_COLUMNS)).to_numpy(float),
        splits=[(ts.to_datetime64(), float(factor)) for ts, factor in split_events(rows).items()],
        knowledge=np.unique(known),
    )


def _merged_state(filings: _Filings, day: np.datetime64) -> tuple[np.ndarray, np.ndarray, str] | None:
    """The annual periods known on `day` as `(period_end, values, currency)`, as `statements.annual_periods` gives them.

    The last `MAX_ANNUAL_PERIODS` periods ascending; `values` has one row per period and one column per `_COLUMNS`
    entry. Share counts are first put on the latest split basis known on `day`, then each column takes, per period, the
    value of the latest-filed filing that has one (unfiled counts as oldest). None when nothing is known or the kept
    periods mix currencies (production raises `CurrencyMismatch`).
    """
    rows = np.flatnonzero(filings.known <= day)
    if len(rows) == 0:
        return None
    values = filings.values[rows].copy()
    filed = filings.filed[rows]
    for when, factor in filings.splits:
        if when <= day:
            values[np.isnat(filed) | (filed < when), _COL["shares_outstanding"]] *= factor
    pid = filings.period[rows]
    starts = np.flatnonzero(np.r_[True, pid[1:] != pid[:-1]])
    position = np.where(np.isnan(values), -1, np.arange(len(rows))[:, None])
    last = np.maximum.reduceat(position, starts, axis=0)[-MAX_ANNUAL_PERIODS:]
    merged = np.where(last >= 0, values[np.maximum(last, 0), np.arange(values.shape[1])], np.nan)
    kept = pid[starts][-MAX_ANNUAL_PERIODS:]
    in_kept = np.isin(pid, kept)
    currencies = {c for c in filings.currency[rows][in_kept] if isinstance(c, str)}
    if len(currencies) != 1:
        return None
    newest = [c for c in filings.currency[rows][pid == kept[-1]] if isinstance(c, str)]
    return filings.period_end[kept], merged, newest[-1]


def _latest_complete(merged: np.ndarray, columns: list[int]) -> int | None:
    """Row of the newest of the last `MAX_STALE_PERIODS + 1` periods holding every `columns` value: `statements.latest_complete`."""
    lo = max(0, len(merged) - (MAX_STALE_PERIODS + 1))
    complete = np.flatnonzero(~np.isnan(merged[lo:, columns]).any(axis=1))
    return None if len(complete) == 0 else lo + int(complete[-1])


def _days(span: Any) -> int:
    return int(span.astype("timedelta64[D]").astype(int))


def _state_inputs(ends: np.ndarray, merged: np.ndarray) -> dict[str, tuple[float, np.datetime64]]:
    """Numerator and period end of each fundamental signal from the periods of one knowledge state.

    The numpy form of the production selections: `latest_complete` per field, owner earnings as in
    `statements.normalised_owner_earnings`, `earnings_yield_5y` from the last five periods (consecutive, all with net income).
    The keys `shares`, `ebit_ev_yield_debt` and `ebit_ev_yield_cash` carry the other inputs (the date is unused).
    """
    out: dict[str, tuple[float, np.datetime64]] = {}

    def take(name: str, column: str, row: int | None, source: str | None = None) -> None:
        if row is not None:
            out[name] = (float(merged[row, _COL[source or column]]), ends[row])

    take("shares", "shares_outstanding", _latest_complete(merged, [_COL["shares_outstanding"]]))
    take("earnings_yield", "net_income", _latest_complete(merged, [_COL["net_income"]]))
    ev_row = _latest_complete(merged, [_COL["operating_income"], _COL["total_debt"], _COL["cash"]])
    take("ebit_ev_yield", "operating_income", ev_row)
    take("ebit_ev_yield_debt", "total_debt", ev_row)
    take("ebit_ev_yield_cash", "cash", ev_row)
    take("book_to_market", "common_equity", _latest_complete(merged, [_COL["common_equity"]]))
    take("cf_yield", "operating_cash_flow", _latest_complete(merged, [_COL["operating_cash_flow"]]))
    row = _latest_complete(merged, _OE_COLS)
    if row is not None:
        complete = np.flatnonzero(~np.isnan(merged[:, _OE_COLS]).any(axis=1))
        recent = complete[ends[complete] <= ends[row]][-OWNER_EARNINGS_YEARS:]
        oe = owner_earnings(*(merged[recent, c] for c in _OE_COLS))
        consecutive = len(recent) == OWNER_EARNINGS_YEARS and _days(ends[recent[-1]] - ends[recent[0]]) <= OWNER_EARNINGS_MAX_SPAN_DAYS
        out["owner_earnings_yield"] = (float(median_tail(oe, OWNER_EARNINGS_YEARS) if consecutive else oe[-1]), ends[row])
    gp_row = _latest_complete(merged, [_COL["gross_profit"], _COL["total_assets"]])
    if gp_row is not None:  # a ratio of two lines of one period; `safe_ratio` leaves total assets <= 0 as NaN
        ratio = safe_ratio(merged[[gp_row], _COL["gross_profit"]], merged[[gp_row], _COL["total_assets"]])
        out["gross_profitability"] = (float(ratio[0]), ends[gp_row])
    cap_cols = [_COL[c] for c in _ROIC_COLUMNS]
    used = np.flatnonzero(~np.isnan(merged[:, cap_cols]).any(axis=1))  # `statements.values`: every input present
    if len(used):
        rows = merged[used]
        capital = invested_capital(rows[:, _COL["total_debt"]], rows[:, _COL["total_equity"]], rows[:, _COL["cash"]])
        mean = ratio_stats(rows[:, _COL["operating_income"]], capital, revenue_scale(rows[:, _COL["revenue"]]))[0]
        if not np.isnan(mean):
            out["roic_pretax_mean"] = (mean, ends[int(used[-1])])
    net = merged[-_FIVE_YEARS:, _COL["net_income"]]
    if len(net) == _FIVE_YEARS and not np.isnan(net).any() and _days(ends[-1] - ends[-_FIVE_YEARS]) <= _FIVE_YEAR_MAX_SPAN_DAYS:
        out["earnings_yield_5y"] = (mean_tail(net, _FIVE_YEARS), ends[-1])
    return out


def _state_table(filings: _Filings, needed: set[int]) -> _StateTable:
    """`_StateTable` of one symbol, computing only the states in `needed` (state `k` is the day `filings.knowledge[k-1]`)."""
    n = len(filings.knowledge) + 1
    table = _StateTable(
        currency=np.full(n, None, dtype=object),
        shares=np.full(n, np.nan),
        debt=np.full(n, np.nan),
        cash=np.full(n, np.nan),
        value={name: np.full(n, np.nan) for name in FUNDAMENTAL_SIGNALS},
        limit={name: np.full(n, np.datetime64("NaT", "ns")) for name in FUNDAMENTAL_SIGNALS},
    )
    limits: dict[np.datetime64, np.datetime64] = {}  # period end -> end + MAX_PERIOD_AGE_MONTHS
    for k in needed:
        state = _merged_state(filings, filings.knowledge[k - 1])
        if state is None:
            continue
        ends, merged, currency = state
        table.currency[k] = currency
        inputs = _state_inputs(ends, merged)
        table.shares[k] = inputs.get("shares", (np.nan,))[0]
        table.debt[k] = inputs.get("ebit_ev_yield_debt", (np.nan,))[0]
        table.cash[k] = inputs.get("ebit_ev_yield_cash", (np.nan,))[0]
        for name in FUNDAMENTAL_SIGNALS:
            if name in inputs:
                value, ended = inputs[name]
                if ended not in limits:
                    limits[ended] = (pd.Timestamp(ended) + pd.DateOffset(months=MAX_PERIOD_AGE_MONTHS)).to_datetime64()
                table.value[name][k] = value
                table.limit[name][k] = limits[ended]
    return table


def _usd_histories(fx: pd.DataFrame | None) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Per currency the ascending rate dates and USD-per-unit values of the panel's `fx` frame."""
    if fx is None or fx.empty:
        return {}
    out = {}
    for currency, group in fx.sort_values("date", kind="stable").groupby("entity"):
        deduped = group.drop_duplicates("date", keep="last")
        out[str(currency)] = (deduped["date"].to_numpy("datetime64[ns]"), deduped["usd_per_unit"].to_numpy(float))
    return out


def _usd_at(histories: dict[str, tuple[np.ndarray, np.ndarray]], currency: str, dates: np.ndarray) -> np.ndarray:
    """USD per unit of `currency` on each of `dates`: the last rate on or before, NaN when older than a week or absent.

    The vector form of `money.usd_per_unit` (USD is 1.0 without reading `fx`).
    """
    if currency == "USD":
        return np.ones(len(dates))
    if currency not in histories:
        return np.full(len(dates), np.nan)
    when, rate = histories[currency]
    at = np.searchsorted(when, dates, side="right") - 1
    fresh = (at >= 0) & ((dates - when[np.maximum(at, 0)]) <= _FX_MAX_STALE)
    return np.where(fresh, rate[np.maximum(at, 0)], np.nan)


def _fundamental_signals(panel: PricePanel, tolerance_days: int) -> dict[SignalName, pd.DataFrame]:
    """All fundamental signals at the formation dates (design/finance/evaluation.md, Signal lab: fundamental signals).

    A symbol's fundamentals change a few times a year (each filing), so its numerators are a step series:
    one knowledge state per distinct day in `_Filings.knowledge`, evaluated once and looked up per formation date.
    A state is a numpy mirror of the production adapters (`annual_periods`, `latest_complete`,
    `normalised_owner_earnings`): `_digest` turns the symbol's frame into arrays, `_merged_state` rebuilds the annual periods
    known on a day and `_state_inputs` picks the numerators. Calling the adapters per state was about 15 times slower. The parity
    tests in `test_fundamental_signals.py` guard the mirror against drift from production. The
    denominator is the market cap the production `valuation_on` builds: the close on the last bar within tolerance
    times the shares of the state, converted to the reporting currency on the price date (`_usd_at`). A numerator whose period ended
    more than `MAX_PERIOD_AGE_MONTHS` before the price date is absent, as in `valuation_on`. The two profitability
    signals (`SignalDef.per_market_cap` False) skip the market cap and its fx; their age limit is the same.
    """
    if panel.fundamentals is None:
        raise ValueError("the panel has no fundamentals loaded: build it with a fundamental signal in the lab spec")
    formation = panel.formation
    values = {name: np.full((len(formation), panel.close.shape[1]), np.nan) for name in FUNDAMENTAL_SIGNALS}
    histories = _usd_histories(panel.fx)
    for j, symbol in enumerate(panel.close.columns):
        frame = panel.fundamentals.get(symbol)
        trading = panel.trading_currency.get(symbol)
        own = panel.close[symbol].dropna()
        if frame is None or frame.empty or trading is None or own.empty:
            continue
        pos = sample_positions(pd.DatetimeIndex(own.index), formation, tolerance_days)
        found = pos >= 0
        if not found.any():
            continue
        days = formation.to_numpy("datetime64[ns]")[found]
        price_dates = own.index.to_numpy("datetime64[ns]")[pos[found]]
        close = own.to_numpy()[pos[found]]
        filings = _digest(frame)
        if filings is None:
            continue
        state = np.searchsorted(filings.knowledge, days, side="right")
        table = _state_table(filings, {int(k) for k in np.unique(state)} - {0})
        currency = table.currency[state]
        rate = np.full(len(days), np.nan)
        for reporting in {c for c in currency if c is not None}:
            here = currency == reporting
            if reporting == trading:
                rate[here] = 1.0
            else:
                rate[here] = _usd_at(histories, trading, price_dates[here]) / _usd_at(histories, reporting, price_dates[here])
        market_cap = close * table.shares[state] * rate
        for name in FUNDAMENTAL_SIGNALS:
            if name in _NO_FINANCIALS and panel.sectors.get(symbol) == _FINANCIALS:
                continue
            numerator = table.value[name][state]
            usable = np.isfinite(numerator) & (table.limit[name][state] >= price_dates)
            out = np.full(len(days), np.nan)
            if not SIGNALS[name].per_market_cap:
                out[usable] = numerator[usable]
                values[name][found, j] = out
                continue
            usable &= np.isfinite(market_cap)
            if name == "ebit_ev_yield":
                debt, cash = table.debt[state], table.cash[state]
                usable &= np.isfinite(debt) & np.isfinite(cash)
                out[usable] = ev_yield(numerator[usable], market_cap[usable], debt[usable], cash[usable])
            else:
                out[usable] = safe_ratio(numerator[usable], market_cap[usable])
            values[name][found, j] = out
    return {cast(SignalName, name): pd.DataFrame(v, index=formation, columns=panel.close.columns) for name, v in values.items()}


def compute_signal(name: SignalName, panel: PricePanel, tolerance_days: int) -> pd.DataFrame:
    """The signal at each formation date for each symbol; NaN = absent.

    Computed on each symbol's own bars with the calc nodes' kernels and windows, then sampled
    at the formation dates (`sample_positions`). The `market` signals also read the panel's equal-weight
    market (`market_levels`). Absent until the symbol has its full window,
    in gaps longer than `tolerance_days`, and before listing. Index `panel.formation`, columns
    `panel.tr.columns`.

    A `fundamentals` signal needs `panel.fundamentals` (ValueError otherwise); the six come from one pass
    over the symbols, memoised on the panel per tolerance.
    """
    signal = SIGNALS[name]
    if signal.input == "fundamentals":
        key = ("fundamentals", tolerance_days)
        if key not in panel._memo:
            panel._memo[key] = _fundamental_signals(panel, tolerance_days)
        return panel._memo[key][name].copy()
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
