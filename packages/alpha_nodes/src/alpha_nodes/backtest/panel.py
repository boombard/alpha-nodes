"""Loader of the backtest's multi-market panel (design/finance/evaluation.md, Portfolio backtest).

Builds a `BacktestPanel` from the lab's per-market price panels (`evaluation.panel.load_panel`, so no new fetch
path) plus what the portfolio step needs across markets: listing country (of the profile's exchange MIC) and sector from the profile, region at
`PortfolioSpec.region_level`, the trading currency, daily total-return levels in the base currency, and one
formation calendar. Everything is read through the source store; offline serves only what it holds. Historical
market caps are not in free data, so the screen is today's (the report says so).
"""

from collections import defaultdict
from collections.abc import Mapping
from datetime import date, timedelta
from typing import cast

import pandas as pd
from lensgraph.sources import SourceStore
from lensgraph.sources.models import DateInterval

from alpha_nodes.backtest.inputs import BacktestPanel
from alpha_nodes.backtest.models import BacktestSpec
from alpha_nodes.evaluation.models import CostSpec, LabSpec, MarketSpec, PanelExclusion, PricePanel
from alpha_nodes.evaluation.panel import ensure_each, load_panel, month_end_sessions
from alpha_nodes.nodes.peer_rank import profile_country
from alpha_nodes.portfolio.build import region_of
from alpha_nodes.portfolio.returns import FX_MAX_STALE_DAYS, usd_on, usd_series
from alpha_nodes.units import to_major


def _lab_spec(spec: BacktestSpec) -> LabSpec:
    """The lab spec the per-market panels are loaded with: zero costs, the backtest's window and tolerance."""
    return LabSpec(
        markets=[
            MarketSpec(**m.model_dump(), cost=CostSpec(buy_bps=0, sell_bps=0)) for m in spec.markets
        ],
        signals=list(dict.fromkeys(s.field for s in spec.signals)),  # type: ignore[arg-type]  # validated lab names
        history_start=spec.history_start,
        formation_start=spec.start,
        formation_end=spec.end,
        bar_tolerance_days=spec.bar_tolerance_days,
    )


def _check_disjoint(panels: Mapping[str, PricePanel]) -> None:
    """Raise `ValueError` naming a symbol that appears in the panels of two markets."""
    owner: dict[str, str] = {}
    for name, panel in panels.items():
        for symbol in panel.tr.columns:
            if symbol in owner:
                raise ValueError(f"symbol {symbol!r} is in markets {owner[symbol]!r} and {name!r}")
            owner[symbol] = name


def _without(panel: PricePanel, reasons: Mapping[str, str]) -> PricePanel:
    """`panel` minus the symbols in `reasons` (each a coverage exclusion with its reason) and the dates only they traded on."""
    if not reasons:
        return panel
    keep = [s for s in panel.tr.columns if s not in reasons]
    tr = panel.tr[keep].dropna(how="all")  # dates only a dropped symbol traded on go too
    coverage = panel.coverage.model_copy(
        update={
            "with_prices": len(keep),
            "exclusions": [
                *panel.coverage.exclusions,
                *(PanelExclusion(symbol=s, reason=r) for s, r in reasons.items()),
            ],
            "late_start": [s for s in panel.coverage.late_start if s not in reasons],
        }
    )
    return panel.model_copy(
        update={
            "tr": tr,
            "close": panel.close[keep].loc[tr.index],
            "sectors": {s: x for s, x in panel.sectors.items() if s not in reasons},
            "coverage": coverage,
        }
    )


def _trading_currency(store: SourceStore, symbol: str, interval: DateInterval) -> str | None:
    """Major currency code of the symbol's last stored bar (a pence quote gives the pound); None when unreadable."""
    frame = store.query("prices", symbol, interval).frame
    if frame.empty:
        return None
    try:
        return to_major(str(frame.sort_values("date")["currency"].iloc[-1]))[0]
    except ValueError:
        return None


def _formation(spec: BacktestSpec, markets: Mapping[str, str], last_bar: date) -> pd.DatetimeIndex:
    """The last session of each calendar month on the union of the markets' calendars, within the bar data.

    From `history_start` to `spec.end` (or the last bar); a month not yet complete at the last bar has no date.
    """
    last = min(last_bar, spec.end) if spec.end is not None else last_bar
    by_month: dict[tuple[int, int], pd.Timestamp] = defaultdict(lambda: pd.Timestamp.min)
    for mic in sorted(set(markets.values())):
        for ts in month_end_sessions(mic, spec.history_start, last_bar + timedelta(days=45)):
            key = (ts.year, ts.month)
            by_month[key] = max(by_month[key], ts)
    dates = sorted(ts for ts in by_month.values() if ts <= pd.Timestamp(last))
    return pd.DatetimeIndex(dates, dtype="datetime64[ns]")


async def load_backtest_panel(
    spec: BacktestSpec, store: SourceStore, *, offline: bool = False
) -> BacktestPanel:
    """Load the panel the backtest runs on, reusing the lab's per-market loader for prices and coverage.

    `base_tr` is each symbol's total-return level times the value of one listing-currency unit in
    `spec.portfolio.base_currency` on that date (the last fx rate within `FX_MAX_STALE_DAYS`, else NaN; a pence
    quote is converted to its pound first, once). `formation` is the last session of each calendar month from
    `history_start` on the union of the markets' calendars; each market's level at a date is its last bar within
    `bar_tolerance_days`, applied by the loop with the lab's rule. A symbol with no listing country in its profile
    or no fx rate for its currency is left out of its panel as a coverage exclusion.

    Raises:
        ValueError: a symbol is in two markets.
    Args:
        offline: serve only what the store holds, never fetch; an unstored symbol is a coverage exclusion.
    """
    lab = _lab_spec(spec)
    panels = {
        market.name: await load_panel(lab, market, store, offline=offline) for market in lab.markets
    }
    _check_disjoint(panels)
    base = spec.portfolio.base_currency
    today = store.clock.now().date()
    interval = DateInterval(start=spec.history_start, end=today)

    country: dict[str, str] = {}
    sector: dict[str, str | None] = {}
    currency: dict[str, str] = {}
    market_of: dict[str, str] = {}
    drops: dict[str, dict[str, str]] = {name: {} for name in panels}
    for name, panel in panels.items():
        for symbol in panel.tr.columns:
            market_of[symbol] = name
            profile = store.query("profile", symbol).frame
            code = profile_country(profile)  # the listing exchange's country, as the live rank nodes (not the domicile)
            ccy = _trading_currency(store, symbol, interval)
            if not isinstance(code, str):
                drops[name][symbol] = "no listing country"
            elif ccy is None:
                drops[name][symbol] = "no trading currency"
            else:
                country[symbol], currency[symbol] = code, ccy
                sector[symbol] = panel.sectors.get(symbol)

    index = pd.DatetimeIndex(
        sorted({d for p in panels.values() for d in p.tr.index}), dtype="datetime64[ns]"
    )
    rates, fx_drops = await _base_rates(
        store, set(currency.values()), base, index, interval, offline
    )
    for symbol, ccy in currency.items():
        if ccy in fx_drops:
            drops[market_of[symbol]][symbol] = fx_drops[ccy]

    panels = {name: _without(panel, drops[name]) for name, panel in panels.items()}
    kept = [s for p in panels.values() for s in p.tr.columns]
    index = pd.DatetimeIndex(  # only the kept symbols' bars: a dropped symbol's dates leave no empty rows
        sorted({d for p in panels.values() for d in p.tr.index}), dtype="datetime64[ns]"
    )
    base_tr = pd.DataFrame(
        {
            s: panels[market_of[s]].tr[s].reindex(index) * rates[currency[s]].reindex(index)
            for s in kept
        },
        index=index,
        columns=kept,
        dtype=float,
    )
    last_bar = cast(pd.Timestamp, index[-1]).date() if len(index) else spec.history_start
    return BacktestPanel(
        panels=panels,
        listing_country={s: country[s] for s in kept},
        region={s: region_of(country[s], spec.portfolio.region_level) for s in kept},
        sector={s: sector[s] for s in kept},
        currency={s: currency[s] for s in kept},
        base_tr=base_tr,
        formation=_formation(spec, {m.name: m.calendar_mic for m in spec.markets}, last_bar)
        if len(index)
        else index,
        coverage={name: panel.coverage for name, panel in panels.items()},
    )


async def _base_rates(
    store: SourceStore,
    currencies: set[str],
    base: str,
    index: pd.DatetimeIndex,
    interval: DateInterval,
    offline: bool,
) -> tuple[dict[str, pd.Series], dict[str, str]]:
    """Per currency, the base-currency value of one unit on each of `index` (NaN beyond the staleness window),
    plus currency -> reason for those with no rate at all (their symbols are dropped).

    Fetches the fx histories (USD per unit) unless `offline`; a listing in the base currency needs none.
    """
    foreign = currencies - {base}
    needed = (foreign | {base}) - {"USD"} if foreign else set()
    fx_interval = DateInterval(
        start=interval.start - timedelta(days=FX_MAX_STALE_DAYS + 3), end=interval.end
    )
    failures: dict[str, str] = {}
    if not offline and needed:
        await ensure_each(store, "fx", sorted(needed), fx_interval, failures)
    usd = {c: usd_series(store, c, fx_interval) for c in needed}
    base_usd = usd_on(usd.get(base), base, index) if foreign else None
    rates: dict[str, pd.Series] = {}
    dropped: dict[str, str] = {}
    for ccy in sorted(currencies):
        if ccy == base:
            rates[ccy] = pd.Series(1.0, index=index)
            continue
        own = usd_on(usd.get(ccy), ccy, index)
        missing = ccy if own is None else base if base_usd is None else None
        if missing is not None:
            detail = f" ({failures[missing]})" if missing in failures else ""
            dropped[ccy] = f"no fx rate for {missing}{detail}"
        else:
            assert own is not None and base_usd is not None
            rates[ccy] = own / base_usd
    return rates, dropped
