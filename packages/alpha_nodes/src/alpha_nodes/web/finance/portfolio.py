"""The finance portfolio view: the latest stored `PortfolioResult` of a campaign, formatted for the app.

See documentation/design/frontend.md, Views (`PortfolioView`). Read-only: it reads the stored
portfolio (`PortfolioStore`) and the campaign's snapshot attrs (names, sectors, listing countries) and never
touches the source store, so the server cannot fetch.
"""

import re
from collections.abc import Mapping
from threading import Lock

from lensgraph.campaign.models import CampaignResult, PopulationSnapshot
from lensgraph.store.base import CampaignReader
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation

from ...portfolio.models import DROPPED_NOTE, NO_COMPOSITE_WHY, PortfolioResult, Trade
from ...portfolio.pg_store import PortfolioStore
from .models import (
    ContributionView,
    EvidenceRow,
    NotHeldRow,
    PortfolioEmpty,
    PortfolioRow,
    PortfolioSummary,
    PortfolioTrade,
    PortfolioView,
    Shown,
    TradeRow,
    WeightGroup,
)


class PortfolioAccess:
    """The app's one `PortfolioStore`, opened on first use and shared by the finance routes and the event stream.

    Opening applies the index and finance migrations, so it waits for the first request that needs it instead of
    `create_app`. The store's engine is thread-safe; `close` disposes it (see design/frontend.md, Server).
    """

    def __init__(self, location: StoreLocation) -> None:
        self._location = location
        self._store: PortfolioStore | None = None
        self._lock = Lock()

    @property
    def store(self) -> PortfolioStore:
        """The shared store, opened now if it is not yet."""
        with self._lock:
            if self._store is None:
                self._store = PortfolioStore.open(self._location)
            return self._store

    def notice_count(self, campaign_id: str) -> int:
        """How many change notices the campaign has: the event stream's DB source (a count, not a `seq`; see `sse.change_notices`)."""
        return len(self.store.notices(campaign_id))

    def close(self) -> None:
        """Dispose the store if it was opened."""
        with self._lock:
            if self._store is not None:
                self._store.close()
                self._store = None


TERMS = {
    "weight": "target-weight",
    "mu": "expected-return-mu",
    "composite": "composite-score",
    "ic": "rank-ic",
    "volatility": "ex-ante-volatility",
    "prior": "information-coefficient-prior",
}
"""Column or flag key -> glossary entry id linked from the header or chip (the portfolio contracts' entries)."""

BUILD_COMMAND = "alpha-nodes portfolio <config> --campaign {campaign_id}"
"""The CLI line shown when no portfolio exists (design/finance/portfolio.md, Build and storage)."""

NOT_CHOSEN = "not chosen by the optimiser"
UNKNOWN_SECTOR = "Unknown"
UNKNOWN_REGION = "Unknown"
_DROPPED = re.compile(
    "^" + re.escape(DROPPED_NOTE).replace(r"\{symbol\}", r"(?P<symbol>\S+)").replace(r"\{why\}", r"(?P<why>.+)") + "$"
)
"""`DROPPED_NOTE` as a regex with named groups `symbol` and `why`."""


def _pct(value: float | None) -> Shown:
    return Shown(raw=value, display=None if value is None else f"{value:.1%}")


def _num(value: float | None, fmt: str = ",.2f") -> Shown:
    return Shown(raw=value, display=None if value is None else format(value, fmt))


def _shares(shares: float) -> str:
    """Up to 4 decimals, trailing zeros trimmed (as the CLI summary shows shares)."""
    return f"{shares:.4f}".rstrip("0").rstrip(".")


def _trade_view(trade: Trade, currency: str) -> PortfolioTrade:
    return PortfolioTrade(
        side=trade.side, shares=trade.shares, shares_display=_shares(trade.shares),
        price=_num(trade.price), currency=trade.currency,
        value=Shown(raw=trade.value_base, display=f"{trade.value_base:,.0f} {currency}"),
        cost=Shown(raw=trade.cost_base, display=f"{trade.cost_base:,.2f} {currency}"),
    )  # fmt: skip


def _groups(weights: Mapping[str, float], key: Mapping[str, str | None], unknown: str) -> list[WeightGroup]:
    totals: dict[str, float] = {}
    for symbol, weight in weights.items():
        label = key.get(symbol) or unknown
        totals[label] = totals.get(label, 0.0) + weight
    return [WeightGroup(label=k, weight=_pct(v)) for k, v in sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))]


def _not_held(result: PortfolioResult, accepted: list[str], held: set[str], names: Mapping[str, str | None]) -> list[NotHeldRow]:
    """Accepted names without weight, each with the reason the build recorded (else not chosen)."""
    dropped = {m["symbol"]: m["why"] for n in result.notes if (m := _DROPPED.match(n))}
    rows = []
    for symbol in accepted:
        if symbol in held:
            continue
        why = dropped.get(symbol)
        if why is None:
            reason = NOT_CHOSEN
        elif why == NO_COMPOSITE_WHY:
            reason = why
        else:
            reason = f"no returns: {why}"
        rows.append(NotHeldRow(symbol=symbol, name=names.get(symbol), reason=reason))
    return rows


def build_portfolio_view(
    campaign_id: str, location: StoreLocation, campaigns: CampaignReader, portfolios: PortfolioStore | None = None
) -> PortfolioView | PortfolioEmpty:
    """The campaign's latest stored portfolio as a `PortfolioView`, or `PortfolioEmpty` when none is stored.

    Names, sectors and listing countries come from the campaign's snapshot attrs; the accepted
    names from its stored result (to list those the portfolio does not hold). Raises `KeyError`
    for an unknown campaign. `portfolios` is the app's shared store; without it the view opens (and closes) its own.
    """
    record = campaigns.campaign_record(campaign_id)
    store_root = location.root
    if portfolios is not None:
        result = portfolios.latest_portfolio(campaign_id)
    else:
        own = PortfolioStore.open(location)
        try:
            result = own.latest_portfolio(campaign_id)
        finally:
            own.close()
    if result is None:
        return PortfolioEmpty(campaign_id=campaign_id, command=BUILD_COMMAND.format(campaign_id=campaign_id))
    blobs = FileBlobStore(store_root / "blobs")
    snapshot = blobs.get(record.snapshot_hash)
    assert isinstance(snapshot, PopulationSnapshot)
    attrs = {m.id: m.attrs for m in snapshot.members}
    campaign_result = blobs.get(record.result_hash) if record.result_hash else None
    accepted = [c.id for c in campaign_result.accepted] if isinstance(campaign_result, CampaignResult) else []

    def attr(symbol: str, key: str) -> str | None:
        value = attrs.get(symbol, {}).get(key)
        return None if value is None else str(value)

    names = {s: attr(s, "name") for s in attrs}
    sectors = {s: attr(s, "sector") for s in attrs}
    regions = {s: attr(s, "un_region") for s in attrs}
    base = result.spec.base_currency
    weights = {s: w for s, w in result.target.weights.items() if w > 0}
    expected = result.expected
    trades = {t.symbol: t for t in result.trades.trades}
    rows = []
    for symbol in sorted(weights, key=lambda s: (-weights[s], s)):
        i = expected.symbols.index(symbol)
        flags = expected.flags.get(symbol, [])
        trade = trades.get(symbol)
        rows.append(
            PortfolioRow(
                symbol=symbol, name=names.get(symbol), listing_country=attr(symbol, "listing_country"),
                region=regions.get(symbol), sector=sectors.get(symbol), weight=_pct(weights[symbol]),
                mu_monthly=_pct(expected.mu[i]), mu_annual=_pct((1 + expected.mu[i]) ** 12 - 1),
                composite=_num(expected.composite[i], ".3f"),
                contributions=[
                    ContributionView(signal_id=sid, value=_pct(vals[i])) for sid, vals in expected.contributions.items()
                ],
                flags=list(flags), trade=_trade_view(trade, base) if trade else None,
            )
        )  # fmt: skip
    target = result.target
    summary = PortfolioSummary(
        portfolio_id=result.portfolio_id, created_at=result.created_at, formation_date=result.formation_date,
        policy=target.policy, base_currency=base, account_value=result.spec.account_value, names_held=len(weights),
        ex_ante_vol=_pct(target.ex_ante_vol), cash=_pct(target.cash),
        sector_weights=_groups(weights, sectors, UNKNOWN_SECTOR), region_weights=_groups(weights, regions, UNKNOWN_REGION),
        total_trade_cost=Shown(raw=result.trades.total_cost_base, display=f"{result.trades.total_cost_base:,.2f} {base}"),
        turnover=_pct(result.trades.turnover), binding=list(target.binding),
    )  # fmt: skip
    evidence = [
        EvidenceRow(
            signal_id=e.signal_id, market=e.market, status=e.status,
            ic=_num(None if e.status == "unmeasured" else e.ic_mean, ".3f"), source=e.source, window_end=e.window_end,
        )
        for e in result.evidence
    ]  # fmt: skip
    return PortfolioView(
        campaign_id=campaign_id, summary=summary, rows=rows,
        trades=[
            TradeRow(symbol=t.symbol, name=names.get(t.symbol), exit=t.symbol not in weights, trade=_trade_view(t, base))
            for t in result.trades.trades
        ],
        not_held=_not_held(result, accepted, set(weights), names),
        evidence=evidence, notes=list(result.notes), terms=dict(TERMS),
    )  # fmt: skip
