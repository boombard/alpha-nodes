"""Panel loader of the signal lab: from a `MarketSpec` to a `PricePanel`, through the source store.

See documentation/design/finance/evaluation.md, Evaluation, "Signal lab" (Universe, Formation dates) and
documentation/design/core/source-store.md, Source store. Two spike findings are fixed here rather than in the
provider: a symbol with no bars in the requested range must not abort the fetch (each request
starts at the symbol's listing date, and a failing chunk falls back to one request per symbol),
and late starts are counted in the coverage, never silent.
"""

from collections import Counter
from collections.abc import Sequence
from datetime import date, timedelta
from typing import cast

import numpy as np
import pandas as pd
from lensgraph.sources import SourceStore, SourceUnavailable
from lensgraph.sources.models import DateInterval

from alpha_nodes.evaluation.models import (
    PANEL_SCHEMA,
    LabSpec,
    MarketSpec,
    PanelCoverage,
    PanelExclusion,
    PricePanel,
    SignalName,
)
from alpha_nodes.evaluation.signals import SIGNALS
from alpha_nodes.markets import sessions
from alpha_nodes.series import total_return
from alpha_nodes.units import to_major

CHUNK_SIZE = 50
"""Most symbols per `ensure` call (symbols in a chunk share an interval start)."""

_ERROR_MESSAGE_CHARS = 80


def month_end_sessions(mic: str, start: date, end: date) -> pd.DatetimeIndex:
    """The last session of each calendar month on exchange `mic`, within [start, end].

    A month cut by `start` or `end` contributes the last session inside the range.
    """
    last: dict[tuple[int, int], date] = {}
    for day in sessions(mic, start, end):  # ascending, so the last write per month wins
        last[(day.year, day.month)] = day
    return pd.DatetimeIndex(list(last.values()), dtype="datetime64[ns]")


def _default_formation_end(mic: str, start: date, last_bar: date) -> date | None:
    """Last month-end whose next month-end is on or before `last_bar` (a 1-month forward return exists)."""
    ends = month_end_sessions(mic, start, last_bar + timedelta(days=45))
    # True month-ends only: the extended range covers whole months up to `last_bar`.
    complete = [ts.date() for ts in ends if ts <= pd.Timestamp(last_bar)]
    return complete[-2] if len(complete) >= 2 else None


async def ensure_each(
    store: SourceStore,
    dataset: str,
    symbols: Sequence[str],
    interval: DateInterval | None,
    failures: dict[str, str],
) -> None:
    """`store.ensure` in chunks; a chunk of several symbols raising
    `SourceUnavailable` is retried symbol by symbol (a single-symbol chunk is not retried).

    Each symbol that still fails is recorded in `failures` as `fetch error: <first 80 chars>`.
    `GlobalFailure` propagates: the store keeps finished items, so a rerun resumes.
    """
    for i in range(0, len(symbols), CHUNK_SIZE):
        chunk = list(symbols[i : i + CHUNK_SIZE])
        try:
            await store.ensure(dataset, chunk, interval)
        except SourceUnavailable as exc:
            if len(chunk) == 1:  # retrying the same request would only feed the circuit breaker
                failures[chunk[0]] = _fetch_error(exc)
                continue
            for symbol in chunk:
                try:
                    await store.ensure(dataset, [symbol], interval)
                except SourceUnavailable as each:
                    failures[symbol] = _fetch_error(each)


def _fetch_error(exc: Exception) -> str:
    return f"fetch error: {str(exc)[:_ERROR_MESSAGE_CHARS]}"


async def _universe(market: MarketSpec, store: SourceStore) -> tuple[list[str], dict[str, str], list[str]]:
    """Members (pinned order, or by market cap descending cut to `top_n_by_mcap`), their sectors from the
    population (empty for pinned symbols) and the population's notes."""
    if market.symbols is not None:
        return list(market.symbols), {}, []
    assert market.population is not None
    snapshot = await market.population.snapshot({"sources": store})
    ranked = sorted(snapshot.members, key=lambda m: (-float(m.attrs["mcap_usd"] or 0.0), m.id))
    ranked = ranked[: market.top_n_by_mcap]
    sectors = {m.id: s for m in ranked if isinstance(s := m.attrs.get("sector"), str)}
    return [m.id for m in ranked], sectors, list(snapshot.notes)


FX_LEAD_DAYS = 10
"""Days of fx history fetched before `formation_start`: the last rate within the 7-day staleness window of the first price date."""


def needs_fundamentals(spec: LabSpec) -> bool:
    """True when a signal the run computes (a requested signal or a member of an overlap pair) reads fundamentals."""
    names: set[SignalName] = {*spec.signals, *(n for pair in spec.overlaps for n in (pair.a, pair.b))}
    return any(SIGNALS[n].input == "fundamentals" for n in names)


async def _load_fundamentals(
    spec: LabSpec,
    store: SourceStore,
    symbols: Sequence[str],
    trading: dict[str, str],
    today: date,
    offline: bool,
) -> tuple[dict[str, pd.DataFrame], list[PanelExclusion], pd.DataFrame, list[str]]:
    """The fundamentals of the priced `symbols`, what is missing and the fx the statements need.

    Returns `(frames, missing, fx, notes)`. A symbol without rows, whose fetch failed or (offline) that the store
    lacks stays in the panel but is listed in `missing` with the reason; its fundamental signals are absent. `fx`
    holds a rate history (columns `entity`, `date`, `usd_per_unit`) for every non-USD currency in a pair of trading
    and statement currency that differ; a currency whose history cannot be had is named in `notes` and its names
    stay absent. Nothing is fetched when `offline`.
    """
    failures: dict[str, str] = {}
    if not offline:
        await ensure_each(store, "fundamentals", list(symbols), None, failures)
    frames: dict[str, pd.DataFrame] = {}
    missing: list[PanelExclusion] = []
    for symbol in symbols:
        frame = store.query("fundamentals", symbol).frame
        if symbol in failures:
            missing.append(PanelExclusion(symbol=symbol, reason=failures[symbol]))
        elif frame.empty:
            missing.append(PanelExclusion(symbol=symbol, reason="not stored (offline)" if offline else "no fundamentals"))
        else:
            frames[symbol] = frame

    needed: set[str] = set()
    for symbol, frame in frames.items():
        for reporting in frame["currency"].dropna().unique():
            if reporting != trading[symbol]:
                needed |= {str(reporting), trading[symbol]}
    needed.discard("USD")
    interval = DateInterval(start=spec.formation_start - timedelta(days=FX_LEAD_DAYS), end=today)
    fx_failures: dict[str, str] = {}
    if not offline:
        await ensure_each(store, "fx", sorted(needed), interval, fx_failures)
    histories: list[pd.DataFrame] = []
    notes: list[str] = []
    for currency in sorted(needed):
        rates = store.query("fx", currency, interval).frame
        if rates.empty:
            notes.append(f"no fx history for {currency}" + (f" ({fx_failures[currency]})" if currency in fx_failures else ""))
        else:
            histories.append(rates[["date", "usd_per_unit"]].assign(entity=currency))
    fx = pd.concat(histories, ignore_index=True) if histories else pd.DataFrame({"entity": [], "date": pd.to_datetime([]), "usd_per_unit": []})
    return frames, missing, fx, notes


def _profile(store: SourceStore, symbol: str) -> pd.Series | None:
    frame = store.query("profile", symbol).frame
    return None if frame.empty else frame.iloc[-1]


async def load_panel(
    spec: LabSpec, market: MarketSpec, store: SourceStore, *, offline: bool = False
) -> PricePanel:
    """Load the wide price panel of one market from the source store.

    Universe: a `population` snapshot (largest `top_n_by_mcap` by market cap, population notes go
    to the coverage) or the pinned `symbols`. Each symbol is fetched from
    `max(history_start, profile listing date)` to the store clock's today; one listed after that
    is excluded without a request. When a signal reads fundamentals (`needs_fundamentals`) the statements and
    the fx they need are loaded too (`_load_fundamentals`); names without any stay in the panel and are listed in
    `coverage.no_fundamentals`. A symbol without bars, or whose fetch fails, is a
    `PanelExclusion`; the others load. `GlobalFailure` propagates (a rerun resumes from the store).

    Args:
        offline: serve only what the store holds (never fetch); a symbol the store lacks is
            excluded as `not stored (offline)`. Otherwise the store must be writable.
    """
    symbols, population_sectors, notes = await _universe(market, store)
    today = store.clock.now().date()
    failures: dict[str, str] = {}
    exclusions: list[PanelExclusion] = []

    if not offline:
        await ensure_each(store, "profile", symbols, None, failures)
    profiles: dict[str, pd.Series | None] = {s: _profile(store, s) for s in symbols}

    starts: dict[str, date] = {}
    for symbol in symbols:
        profile = profiles[symbol]
        if symbol in failures:
            exclusions.append(PanelExclusion(symbol=symbol, reason=failures[symbol]))
        elif profile is None and market.symbols is not None and not offline:
            exclusions.append(PanelExclusion(symbol=symbol, reason="no profile"))
        else:
            listed = None if profile is None else cast(pd.Timestamp | None, profile["listing_date"])
            start = spec.history_start
            if listed is not None and not pd.isna(listed):
                start = max(start, listed.date())
            if start > today:
                exclusions.append(PanelExclusion(symbol=symbol, reason="listed after the history window"))
            else:
                starts[symbol] = start

    if not offline:
        price_failures: dict[str, str] = {}
        for start in sorted(set(starts.values())):
            group = [s for s in starts if starts[s] == start]
            await ensure_each(store, "prices", group, DateInterval(start=start, end=today), price_failures)
        failures.update(price_failures)

    tr_cols: dict[str, pd.Series] = {}
    close_cols: dict[str, pd.Series] = {}
    trading: dict[str, str] = {}  # symbol -> major-unit currency of its bars
    suspect_bars = 0
    suspect_reasons: Counter[str] = Counter()
    for symbol, start in starts.items():
        if symbol in failures:
            exclusions.append(PanelExclusion(symbol=symbol, reason=failures[symbol]))
            continue
        frame = store.query("prices", symbol, DateInterval(start=start, end=today)).frame
        if frame.empty:
            reason = "not stored (offline)" if offline else "no bars"
            exclusions.append(PanelExclusion(symbol=symbol, reason=reason))
            continue
        tr = total_return(frame)
        dates = pd.DatetimeIndex(tr["date"]).astype("datetime64[ns]")
        tr_cols[symbol] = pd.Series(tr["tr_index"].to_numpy(float), index=dates)
        close_cols[symbol] = pd.Series(tr["close"].to_numpy(float), index=dates)
        trading[symbol] = to_major(str(tr["currency"].iloc[-1]))[0]
        suspect_bars += int(np.count_nonzero(tr["suspect"].to_numpy(bool)))
        if "quality" in frame and "quality_reasons" in frame:
            suspect_reasons.update(r for rs in frame.loc[frame["quality"] == "suspect", "quality_reasons"] for r in rs)

    bar_dates = sorted({d for col in tr_cols.values() for d in col.index})
    index = pd.DatetimeIndex(bar_dates, dtype="datetime64[ns]")
    order = [s for s in symbols if s in tr_cols]
    tr_wide = pd.DataFrame({s: tr_cols[s] for s in order}, index=index, columns=order, dtype=float)
    close_wide = pd.DataFrame({s: close_cols[s] for s in order}, index=index, columns=order, dtype=float)
    if order:  # the schema's column regex needs at least one column; a market with no priced symbol is empty
        PANEL_SCHEMA.validate(tr_wide)
        PANEL_SCHEMA.validate(close_wide)

    late_cutoff = pd.Timestamp(spec.formation_start) + pd.Timedelta(days=spec.bar_tolerance_days)
    late_start = [s for s in order if cast(pd.Timestamp, tr_wide[s].first_valid_index()) > late_cutoff]
    sectors: dict[str, str | None] = {}
    for symbol in order:
        profile = profiles[symbol]
        sector = None if profile is None else profile["sector"]
        sectors[symbol] = sector if isinstance(sector, str) else population_sectors.get(symbol)

    formation_end = spec.formation_end
    if formation_end is None and not index.empty:
        formation_end = _default_formation_end(market.calendar_mic, spec.formation_start, cast(pd.Timestamp, index[-1]).date())
    formation = (
        month_end_sessions(market.calendar_mic, spec.formation_start, formation_end)
        if formation_end is not None
        else pd.DatetimeIndex([], dtype="datetime64[ns]")
    )
    fundamentals = fx = None
    no_fundamentals: list[PanelExclusion] = []
    if needs_fundamentals(spec):
        fundamentals, no_fundamentals, fx, fx_notes = await _load_fundamentals(spec, store, order, trading, today, offline)
        notes = [*notes, *fx_notes]
    return PricePanel(
        market=market.name,
        tr=tr_wide,
        close=close_wide,
        sectors=sectors,
        formation=formation,
        fundamentals=fundamentals,
        trading_currency=trading,
        fx=fx,
        coverage=PanelCoverage(
            market=market.name,
            members=len(symbols),
            with_prices=len(order),
            exclusions=exclusions,
            late_start=late_start,
            suspect_bars=suspect_bars,
            suspect_reasons=dict(suspect_reasons),
            notes=notes,
            no_fundamentals=no_fundamentals,
        ),
    )
