"""The shared `fundamental_peer_distribution` node: the fundamentals peer ranking's values per sector group.

Runs the peer screen once, reads every non-financial member's fundamentals, prices and fx through
the source store and computes the ranked fields with the candidate's own calc nodes, so a peer's
value is exactly what the candidate path would give for it. Values are stored per sector-within-region
group in a `PeerDistribution`; the rank nodes (M15.3) read it. See documentation/design/finance/lenses.md,
Fundamental peer ranking (M15), and design/core/nodes.md (shared scope, Memoization).
"""

import json
from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any, ClassVar, Final, cast

import pandas as pd
from lensgraph.node import CalcNode, NodeContext
from lensgraph.sources import SourceStore
from lensgraph.sources.models import DateInterval

from alpha_nodes.nodes.fundamental_calcs import (
    AnnualFundamentals,
    BalanceSheet,
    CapitalReturns,
    CashGeneration,
    FundamentalTrend,
    Profitability,
)
from alpha_nodes.nodes.peers import SCREEN_DATASETS, ensure_each, memo_salt_facts, screen_label
from alpha_nodes.nodes.valuation_calcs import Valuation
from alpha_nodes.peers import (
    FUNDAMENTAL_FIELD_SOURCES,
    FUNDAMENTAL_PEER_FIELDS,
    MAX_PEER_PERIOD_AGE_MONTHS,
    MIN_PEERS_DEFAULT,
    PERIOD_AGE_FIELD,
    SCREEN_WIDE,
    SECTOR_REGION_GROUPING,
    FundamentalPeerField,
    PeerDistribution,
    PeerGroup,
    period_older_than,
    sector_group_key,
)
from alpha_nodes.reference import reference_day
from alpha_nodes.sectors import FINANCIAL_INDUSTRIES
from alpha_nodes.universe import ListingScreen

FUNDAMENTAL_DATASETS: Final = ("fundamentals", "prices", *SCREEN_DATASETS)
"""Datasets `fundamental_peer_distribution` and its screen snapshot read; their store revision is in its memo salt."""

_CALC_NODES: dict[str, Any] = {
    "profitability": Profitability(),
    "capital_returns": CapitalReturns(),
    "cash_generation": CashGeneration(),
    "fundamental_trend": FundamentalTrend(),
    "balance_sheet": BalanceSheet(),
}
"""The annual-frame calc nodes by name, run with default params (the candidate path's); `valuation` is run apart."""


class FundamentalPeerDistributionNode(CalcNode):
    """Shared node: the screen's non-financial members' fundamentals fields, grouped by sector within UN region.

    Members come from `screen.snapshot`. A member in `FINANCIAL_INDUSTRIES` is excluded. For the
    rest, fundamentals and prices are fetched in chunks through the source store and each ranked
    field is read from the candidate's own calc node (`FUNDAMENTAL_FIELD_SOURCES`, default params,
    each node run once per member), so peers and candidate are measured identically. A missing
    value stays None and the member stays; a member with no fundamentals, no known annual period, a
    latest period older than `max_period_age_months`, a failed fetch or a raising calc is in
    `PeerDistribution.excluded` with the reason. `PERIOD_AGE_FIELD` (days from the latest period
    end to the effective date) is carried beside the ranked fields, never ranked.

    A member is in the group `sector@un_region` when it has a region, and in `sector@screen` as well
    when the kept members span more than one region. There is no pool group and no index.

    Memoized: it reads hundreds of symbols. The effective date is `ctx.as_of`, else the store clock's
    today; the executor does not set `ctx.as_of` until M12, so the memo salt carries the store
    clock's today and a new day recomputes.

    Args:
        screen: the peer screen (required).
        min_peers: smallest peer count a rank node accepts for a group before falling back to `sector@screen`.
        fields: the ranked fields to store.
        max_period_age_months: a member whose latest known period is older than this is excluded.
        price_lookback_days: calendar days of prices read for the valuation price.
    """

    name: ClassVar[str] = "fundamental_peer_distribution"
    scope: ClassVar = "shared"
    inputs: ClassVar[dict[str, str]] = {"fx": "fx"}
    output: ClassVar = PeerDistribution

    screen: ListingScreen
    min_peers: int = MIN_PEERS_DEFAULT
    fields: tuple[FundamentalPeerField, ...] = FUNDAMENTAL_PEER_FIELDS
    max_period_age_months: int = MAX_PEER_PERIOD_AGE_MONTHS
    price_lookback_days: int = 30

    def memo_salt(self, services: Mapping[str, Any]) -> str:
        """The effective date (store clock's today), the store's offline state, its `revision` of the datasets read, the screen and the node params as JSON.

        A renormalise or expire of `fundamentals`, `prices`, `profile`, `listings` or `fx` changes the key the same day.

        An offline run cannot fetch missing peers, so they land in `excluded`; keying on `offline`
        stops a later online run reusing that thinner distribution (design/core/nodes.md, Memoization).
        """
        return json.dumps(
            {
                **memo_salt_facts(services, FUNDAMENTAL_DATASETS),
                "screen": self.screen.model_dump(mode="json"),
                "fields": list(self.fields),
                "max_period_age_months": self.max_period_age_months,
                "price_lookback_days": self.price_lookback_days,
            },
            sort_keys=True,
        )

    async def run(self, ctx: NodeContext, fx: pd.DataFrame) -> PeerDistribution:  # type: ignore[override]
        """Snapshot the screen, fetch, compute each kept member's fields and group them."""
        store: SourceStore = ctx.services["sources"]
        effective = reference_day(ctx)
        snapshot = await self.screen.snapshot(ctx.services)
        attrs = {m.id: m.attrs for m in snapshot.members}

        excluded: dict[str, str] = {}
        candidates: list[str] = []
        for symbol in sorted(attrs):
            industry = _industry(store, symbol)
            if industry in FINANCIAL_INDUSTRIES:
                excluded[symbol] = f"financial industry: {industry}"
            elif not attrs[symbol].get("sector"):
                excluded[symbol] = "no sector"
            else:
                candidates.append(symbol)

        interval = DateInterval(
            start=effective - timedelta(days=self.price_lookback_days), end=effective
        )
        failures: dict[str, str] = {}
        await ensure_each(store, "fundamentals", candidates, None, failures)
        await ensure_each(
            store, "prices", [s for s in candidates if s not in failures], interval, failures
        )
        excluded.update(failures)

        values: dict[str, dict[str, float | None]] = {}
        for symbol in candidates:
            if symbol in failures:
                continue
            fundamentals = store.query(
                "fundamentals", symbol, as_of=ctx.as_of, include_rejected=True
            ).frame
            prices = store.query("prices", symbol, interval, as_of=ctx.as_of).frame
            try:
                row = self._member_values(ctx, effective, fundamentals, prices, fx)
            except _Excluded as reason:
                excluded[symbol] = str(reason)
            except Exception as exc:  # noqa: BLE001 - any calc failure excludes the member, with its type
                excluded[symbol] = f"calc error: {type(exc).__name__}"
            else:
                values[symbol] = row

        groups = self._groups(sorted(values), attrs, values)
        return PeerDistribution(
            effective_date=effective,
            screen=screen_label(self.screen),
            min_peers=self.min_peers,
            groups=groups,
            excluded=excluded,
            fields=[*self.fields, PERIOD_AGE_FIELD],
            grouping=SECTOR_REGION_GROUPING,
        )

    def _member_values(
        self,
        ctx: NodeContext,
        effective: date,
        fundamentals: pd.DataFrame,
        prices: pd.DataFrame,
        fx: pd.DataFrame,
    ) -> dict[str, float | None]:
        """One member's field values (and period age) from the candidate's calc nodes; raises `_Excluded`."""
        if fundamentals.empty:
            raise _Excluded("no fundamentals")
        annual = AnnualFundamentals().run(ctx, fundamentals)
        if annual.empty:
            raise _Excluded("no annual periods known")
        last = cast(pd.Timestamp, pd.Timestamp(annual["period_end"].iloc[-1])).date()
        if period_older_than(last, effective, self.max_period_age_months):
            raise _Excluded(f"latest period {last} older than {self.max_period_age_months} months")
        needed = {FUNDAMENTAL_FIELD_SOURCES[f] for f in self.fields}
        results: dict[str, Any] = {
            n: _CALC_NODES[n].run(ctx, annual) for n in needed if n != "valuation"
        }
        if "valuation" in needed:
            results["valuation"] = Valuation().run(ctx, prices, fundamentals, fx)
        row: dict[str, float | None] = {
            f: getattr(results[FUNDAMENTAL_FIELD_SOURCES[f]], f) for f in self.fields
        }
        row[PERIOD_AGE_FIELD] = float((effective - last).days)
        return row

    def _groups(
        self,
        symbols: list[str],
        attrs: Mapping[str, Mapping[str, Any]],
        values: dict[str, dict[str, float | None]],
    ) -> dict[str, PeerGroup]:
        """Sector@region groups, plus sector@screen when the kept members span more than one region."""
        regions = {attrs[s].get("un_region") for s in symbols} - {None}
        members: dict[str, list[str]] = {}
        for symbol in symbols:
            sector, region = attrs[symbol]["sector"], attrs[symbol].get("un_region")
            if region:
                members.setdefault(sector_group_key(sector, region), []).append(symbol)
            if len(regions) > 1:
                members.setdefault(sector_group_key(sector, SCREEN_WIDE), []).append(symbol)
        fields = [*self.fields, PERIOD_AGE_FIELD]
        return {
            key: PeerGroup(
                key=key, symbols=syms, values={f: [values[s][f] for s in syms] for f in fields}
            )
            for key, syms in members.items()
        }


class _Excluded(Exception):
    """A member left out of the distribution; the message is the `excluded` reason."""


def _industry(store: SourceStore, symbol: str) -> str | None:
    """The member's canonical industry from its stored profile (None when there is no profile row)."""
    frame = store.query("profile", symbol).frame
    return (
        None
        if frame.empty or pd.isna(frame["industry"].iloc[0])
        else str(frame["industry"].iloc[0])
    )
