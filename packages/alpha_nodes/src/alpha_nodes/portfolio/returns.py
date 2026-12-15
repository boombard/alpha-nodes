"""Base-currency returns matrices and levels from the source store, for the portfolio's risk inputs.

Feeds the covariance (accepted names, weekly) and the dispersion scale (the whole screen, daily
levels); see design/finance/portfolio.md, Returns. Reads through the source store like the signal
lab panel (`evaluation/panel.py`): `ensure` unless offline, `rejected` rows never served. A return
whose start or end bar is `suspect` is NaN (the store's quality flags replace the spike's blunt
return guard); the count is reported. Nothing is written to the store and no price is interpolated.
"""

import math
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Literal, cast

import numpy as np
import pandas as pd
from lensgraph.sources import SourceStore
from lensgraph.sources.models import DateInterval
from pydantic import BaseModel, ConfigDict

from alpha_nodes.evaluation.panel import ensure_each
from alpha_nodes.kernels.portfolio import to_base_returns
from alpha_nodes.series import total_return
from alpha_nodes.units import to_major

Frequency = Literal["weekly", "daily"]

MAX_HOLIDAY_RUN: dict[str, int] = {"weekly": 1, "daily": 5}
"""Longest run of no-bar periods `complete()` zero-fills, per frequency; a longer run is a data gap and stays NaN."""

FX_MAX_STALE_DAYS = 7
"""How old the last fx rate may be for a bar (same tolerance as `money.usd_per_unit`)."""


class ReturnsMatrix(BaseModel):
    """Simple returns in one base currency, one column per symbol; the covariance input.

    Attributes:
        returns: index = period end dates, columns = symbols. NaN where the return touches a
            suspect bar, a bar is missing or a rate is missing.
        frequency: `weekly` (last bar of each W-FRI week) or `daily` (each symbol's own sessions).
        excluded: symbol -> why it has no column (no bars, short history, no fx rate, ...).
        suspect_masked: returns made NaN because their start or end bar is `suspect`.
        holiday_filled: cells `complete()` fills with 0 (see `gaps`).
        gaps: True where the symbol has no bar inside its own history on a period other symbols
            traded (a closed market); `complete()` may fill those. None means no cell is fillable.
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    returns: pd.DataFrame
    frequency: Frequency
    base_currency: str
    excluded: dict[str, str] = {}
    suspect_masked: int = 0
    holiday_filled: int = 0
    gaps: pd.DataFrame | None = None

    def complete(self) -> pd.DataFrame:
        """The columns with no NaN over the window, after the holiday fill.

        A NaN return is filled with 0 only where the symbol had no bar (a closed market) and the
        run of such periods is at most `MAX_HOLIDAY_RUN[frequency]` long and bounded by valid
        returns on both sides; the move over the closure sits in the first return after it. A longer
        run (an outage, a suspension), suspect-masked and rate-missing NaN are never filled.
        """
        filled = self.returns.mask(_fillable(self.returns, self.gaps, self.frequency), 0.0)
        return filled.loc[:, filled.notna().all().to_numpy()]


def _fillable(
    returns: pd.DataFrame, gaps: pd.DataFrame | None, frequency: Frequency
) -> pd.DataFrame:
    """Boolean frame of the cells the holiday rule fills (see `ReturnsMatrix.complete`)."""
    fill = pd.DataFrame(False, index=returns.index, columns=returns.columns)
    if gaps is None:
        return fill
    ok = returns.notna().to_numpy()
    gap = gaps.reindex_like(returns).fillna(False).to_numpy(bool)
    out = np.zeros_like(ok)
    n = len(ok)
    longest = MAX_HOLIDAY_RUN[frequency]
    for j in range(ok.shape[1]):
        i = 0
        while i < n:
            if ok[i, j] or not gap[i, j]:
                i += 1
                continue
            k = i
            while k < n and gap[k, j] and not ok[k, j]:
                k += 1
            if k - i <= longest and i > 0 and k < n and ok[i - 1, j] and ok[k, j]:
                out[i:k, j] = True
            i = k
    return pd.DataFrame(out, index=returns.index, columns=returns.columns)


def usd_series(store: SourceStore, currency: str, interval: DateInterval) -> pd.Series | None:
    """Stored USD-per-unit history of `currency` (None when the store holds none)."""
    frame = store.query("fx", currency, interval).frame
    if frame.empty:
        return None
    deduped = frame.drop_duplicates("date", keep="last").sort_values("date")
    index = pd.DatetimeIndex(deduped["date"]).astype("datetime64[ns]")
    return pd.Series(deduped["usd_per_unit"].to_numpy(float), index=index)


def usd_on(series: pd.Series | None, currency: str, dates: pd.DatetimeIndex) -> pd.Series | None:
    """USD per unit on each of `dates` (last rate within `FX_MAX_STALE_DAYS`; NaN beyond); USD is 1.0."""
    if currency == "USD":
        return pd.Series(1.0, index=dates)
    if series is None:
        return None
    return series.reindex(dates, method="ffill", tolerance=pd.Timedelta(days=FX_MAX_STALE_DAYS))


async def _load_bars(
    store: SourceStore,
    symbols: Sequence[str],
    start: date,
    end: date,
    base_currency: str,
    offline: bool,
) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Per symbol a frame indexed by bar date with `tr` (local total-return index), `fxv` (base-currency
    value of one listing-currency unit) and `suspect`; plus symbol -> exclusion reason.

    Bars after `end` are dropped. A bar with no fx rate within the staleness window is kept with NaN
    `fxv`, so its returns and levels are NaN and never filled; only a symbol with no rate at all is
    excluded. The listing currency is the bars' own `currency`, normalised to its major code (a GBp series gives GBP).
    """
    unique = list(dict.fromkeys(symbols))
    interval = DateInterval(start=start, end=end)
    failures: dict[str, str] = {}
    if not offline:
        await ensure_each(store, "prices", unique, interval, failures)
    excluded: dict[str, str] = {}
    bars: dict[str, pd.DataFrame] = {}
    currency: dict[str, str] = {}
    for symbol in unique:
        if symbol in failures:
            excluded[symbol] = failures[symbol]
            continue
        frame = store.query("prices", symbol, interval).frame
        if frame.empty:
            excluded[symbol] = "not stored (offline)" if offline else "no bars"
            continue
        try:
            ccy = to_major(str(frame.sort_values("date")["currency"].iloc[-1]))[0]
        except ValueError as exc:
            excluded[symbol] = f"bad currency: {exc}"
            continue
        tr = total_return(frame)
        index = pd.DatetimeIndex(tr["date"]).astype("datetime64[ns]")
        bars[symbol] = pd.DataFrame(
            {"tr": tr["tr_index"].to_numpy(float), "suspect": tr["suspect"].to_numpy(bool)},
            index=index,
        )
        currency[symbol] = ccy

    foreign = {
        c for c in currency.values() if c != base_currency
    }  # a listing in the base currency needs no rate
    needed = (foreign | {base_currency} if foreign else set()) - {"USD"}
    fx_interval = DateInterval(start=start - timedelta(days=FX_MAX_STALE_DAYS + 3), end=end)
    fx_failures: dict[str, str] = {}
    if not offline and needed:
        await ensure_each(store, "fx", sorted(needed), fx_interval, fx_failures)
    usd = {c: usd_series(store, c, fx_interval) for c in needed}
    for symbol, frame in list(bars.items()):
        if currency[symbol] == base_currency:
            frame["fxv"] = 1.0
            continue
        dates = pd.DatetimeIndex(frame.index)
        own = usd_on(usd.get(currency[symbol]), currency[symbol], dates)
        base = usd_on(usd.get(base_currency), base_currency, dates)
        missing = next(
            (c for c, s in ((currency[symbol], own), (base_currency, base)) if s is None), None
        )
        if missing is not None:
            reason = f"no fx rate for {missing}"
            excluded[symbol] = (
                f"{reason} ({fx_failures[missing]})" if missing in fx_failures else reason
            )
            del bars[symbol]
            continue
        assert own is not None and base is not None
        frame["fxv"] = own / base
        # A bar with a stale or missing rate stays (NaN fxv): its returns are NaN, and it is not a gap to fill.
        if frame["fxv"].isna().to_numpy().all():
            excluded[symbol] = f"no fx rate for {currency[symbol]} near the bars"
            del bars[symbol]
    return bars, excluded


def _weekly_points(frame: pd.DataFrame, end: date) -> pd.DataFrame:
    """The last bar of each W-FRI week, labelled by that Friday (the final partial week is labelled `end`)."""
    labels = pd.DatetimeIndex(frame.index).to_period("W-FRI").end_time.normalize()
    clamped = np.minimum(labels.to_numpy(), np.datetime64(end)).astype("datetime64[ns]")
    labelled = pd.DatetimeIndex(clamped)
    last = ~labelled.duplicated(
        keep="last"
    )  # bars are date-sorted, so a week's last bar is its last row
    points = cast(pd.DataFrame, frame[last]).copy()
    points.index = labelled[last]
    return points


def lookback_days(periods: int, frequency: Frequency) -> int:
    """Calendar days of bars to read for `periods` returns, with margin for holidays and the first level."""
    return periods * 7 + 21 if frequency == "weekly" else math.ceil(periods * 7 / 5) + 21


def _period_returns(points: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Base-currency returns between consecutive points (at the later point's date) and whether each is masked.

    A return is masked (NaN) when its start or end point is `suspect`.
    """
    tr, fx = points["tr"].to_numpy(), points["fxv"].to_numpy()
    suspect = points["suspect"].to_numpy(bool)
    n = len(points)
    values = np.full(n, np.nan)
    masked = np.zeros(n, dtype=bool)
    if n > 1:
        values[1:] = to_base_returns(tr[1:] / tr[:-1] - 1.0, fx[1:] / fx[:-1] - 1.0)
        masked[1:] = suspect[1:] | suspect[:-1]
        values[masked] = np.nan
    return pd.Series(values, index=points.index), pd.Series(masked, index=points.index)


def returns_matrix(
    bars: Mapping[str, pd.DataFrame],
    symbols: Sequence[str],
    excluded: Mapping[str, str],
    *,
    end: date,
    periods: int,
    frequency: Frequency,
    base_currency: str,
    min_obs: int,
) -> ReturnsMatrix:
    """The `ReturnsMatrix` of the last `periods` returns from per-symbol bar frames: the pure core of `load_returns`.

    `bars[symbol]` is indexed by bar date (none after `end`) with `tr`, `fxv` and `suspect` columns (see `_load_bars`);
    `excluded` holds the symbols already left out. Weekly points, masking, gaps and the `min_obs` rule are those of
    `load_returns`; the M13 backtest calls this directly with levels as of each formation date.
    """
    excluded = dict(excluded)
    series: dict[str, pd.Series] = {}
    masks: dict[str, pd.Series] = {}
    spans: dict[str, tuple[pd.Timestamp, pd.Timestamp]] = {}
    for symbol, frame in bars.items():
        points = _weekly_points(frame, end) if frequency == "weekly" else frame
        series[symbol], masks[symbol] = _period_returns(points)
        spans[symbol] = (points.index[0], points.index[-1])
    union = sorted({ts for s in series.values() for ts in s.index})
    index = pd.DatetimeIndex(union[-periods:], dtype="datetime64[ns]")
    order = [s for s in dict.fromkeys(symbols) if s in series]
    returns = pd.DataFrame(
        {s: series[s].reindex(index) for s in order}, index=index, columns=order, dtype=float
    )
    masked = pd.DataFrame(
        {s: masks[s].reindex(index, fill_value=False) for s in order}, index=index, columns=order
    )
    gaps = pd.DataFrame(
        {
            s: (index >= spans[s][0]) & (index <= spans[s][1]) & ~index.isin(series[s].index)
            for s in order
        },
        index=index,
        columns=order,
    )
    for symbol in order:
        count = int(returns[symbol].notna().to_numpy().sum())
        if count < min_obs:
            excluded[symbol] = f"short history: {count} returns < {min_obs}"
    keep = [s for s in order if s not in excluded]
    kept_returns, kept_masked, kept_gaps = (
        cast(pd.DataFrame, frame[keep]) for frame in (returns, masked, gaps)
    )
    return ReturnsMatrix(
        returns=kept_returns,
        frequency=frequency,
        base_currency=base_currency,
        excluded=excluded,
        suspect_masked=int(kept_masked.to_numpy().sum()),
        holiday_filled=int(_fillable(kept_returns, kept_gaps, frequency).to_numpy().sum()),
        gaps=kept_gaps,
    )


async def load_returns(
    store: SourceStore,
    symbols: Sequence[str],
    *,
    end: date,
    periods: int,
    frequency: Frequency,
    base_currency: str,
    min_obs: int,
    offline: bool = False,
) -> ReturnsMatrix:
    """Load the last `periods` simple returns in `base_currency` for `symbols`, read-only.

    `weekly` uses each symbol's last bar of the week (W-FRI) and returns between its consecutive
    week-ends, which keeps non-synchronous closes across markets to a few hours; `daily` uses each
    symbol's own consecutive sessions on the union calendar. A return touching a `suspect` bar is NaN
    and counted in `suspect_masked`; `rejected` rows are never read. A symbol with fewer than `min_obs`
    valid returns is left out and named in `excluded` with the reason, as is one without bars or fx.

    Args:
        end: last bar date used.
        periods: number of return periods in the window (rows of `returns`).
        offline: serve only what the store holds, never fetch.
    """
    bars, excluded = await _load_bars(
        store,
        symbols,
        end - timedelta(days=lookback_days(periods, frequency)),
        end,
        base_currency,
        offline,
    )
    return returns_matrix(
        bars,
        symbols,
        excluded,
        end=end,
        periods=periods,
        frequency=frequency,
        base_currency=base_currency,
        min_obs=min_obs,
    )


async def load_levels(
    store: SourceStore,
    symbols: Sequence[str],
    *,
    end: date,
    sessions: int,
    base_currency: str,
    offline: bool = False,
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Daily base-currency total-return levels of `symbols` on the union calendar, plus exclusions.

    The input of `kernels.portfolio.return_dispersion`: the last `sessions` dates on which any
    symbol has a bar up to `end`, one column per symbol with NaN where it has no bar (the kernel
    uses only names with a bar at both window ends). A `suspect` bar's level is NaN. Symbols without
    bars or fx rates are named in the second element with the reason.
    """
    bars, excluded = await _load_bars(
        store,
        symbols,
        end - timedelta(days=lookback_days(sessions, "daily")),
        end,
        base_currency,
        offline,
    )
    union = sorted({ts for frame in bars.values() for ts in frame.index})
    index = pd.DatetimeIndex(union[-sessions:], dtype="datetime64[ns]")
    order = [s for s in dict.fromkeys(symbols) if s in bars]
    levels = pd.DataFrame(
        {
            s: (bars[s]["tr"] * bars[s]["fxv"]).where(~bars[s]["suspect"]).reindex(index)
            for s in order
        },
        index=index,
        columns=order,
        dtype=float,
    )
    return levels, excluded
