"""The shared `peer_distribution` node: the peer screen's price fields and equal-weight index per group.

Runs the peer screen once per run, reads every member's prices through the source store and
stores each peer's field values plus an equal-weight total-return index per group. Rank nodes
(M10.5) and the market-state node (M11.2) read the stored `PeerDistribution`. See
documentation/design/finance/lenses.md, Peer ranking, and design/core/nodes.md (shared scope,
Memoization).
"""

import json
from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta
from typing import Any, ClassVar, Final, Literal

import numpy as np
import pandas as pd
from lensgraph.node import CalcNode, NodeContext
from lensgraph.sources import SourceStore, SourceUnavailable
from lensgraph.sources.clock import SystemClock
from lensgraph.sources.models import DateInterval

from alpha_nodes.kernels import equal_weight_index
from alpha_nodes.peers import (
    MIN_PEERS_DEFAULT,
    PEER_FIELDS,
    POOL_KEY,
    PeerDistribution,
    PeerField,
    PeerGroup,
)
from alpha_nodes.price_fields import field_value
from alpha_nodes.series import total_return
from alpha_nodes.universe import ListingScreen

CHUNK_SIZE: Final = 50
"""Most symbols per `ensure` call; mirrors the signal lab's panel loader."""

_ERROR_MESSAGE_CHARS = 80

SCREEN_DATASETS: Final = ("listings", "fx", "profile")
"""Datasets the screen snapshot reads (`ListingScreen.snapshot`); shared peer nodes key their memo on them too."""

PRICE_DATASETS: Final = ("prices", *SCREEN_DATASETS)
"""Datasets `peer_distribution` and its screen snapshot read; their store revision is in its memo salt."""

GROUPINGS: Final[dict[str, Callable[[Mapping[str, Any]], str | None]]] = {
    "listing_country": lambda attrs: str(attrs["listing_country"]) if attrs.get("listing_country") else None,
}
"""Grouping rule name -> function(member attrs) -> group key (None: the member is in the pool only).

A later grouping (a sector within a region, say) is a new entry here plus a name in the node's
`grouping` literal, not a rewrite.
"""


def fetch_error(exc: Exception) -> str:
    """The `excluded` reason of a symbol whose fetch failed."""
    return f"fetch error: {str(exc)[:_ERROR_MESSAGE_CHARS]}"


async def ensure_each(
    store: SourceStore,
    dataset: str,
    symbols: Sequence[str],
    interval: DateInterval | None,
    failures: dict[str, str],
) -> None:
    """`store.ensure` a dataset in chunks (`interval` None for datasets with no axis); a multi-symbol chunk raising `SourceUnavailable` is retried per symbol.

    Each symbol that still fails goes to `failures` as `fetch error: ...`. `GlobalFailure` propagates
    (the store keeps what finished, so a rerun resumes).
    """
    for i in range(0, len(symbols), CHUNK_SIZE):
        chunk = list(symbols[i : i + CHUNK_SIZE])
        try:
            await store.ensure(dataset, chunk, interval)
        except SourceUnavailable as exc:
            if len(chunk) == 1:
                failures[chunk[0]] = fetch_error(exc)
                continue
            for symbol in chunk:
                try:
                    await store.ensure(dataset, [symbol], interval)
                except SourceUnavailable as each:
                    failures[symbol] = fetch_error(each)


def _group_index(tr_index: pd.DataFrame) -> tuple[list[date], list[float], list[int]]:
    """Equal-weight index of a `(dates, symbols)` panel of total-return levels: dates, levels, members with a bar.

    Only dates that have an index level are returned.
    """
    panel = tr_index.dropna(how="all")
    if panel.empty:
        return [], [], []
    levels = equal_weight_index(panel.to_numpy(float))
    keep = ~np.isnan(levels)
    dates = [ts.date() for ts in pd.DatetimeIndex(panel.index[keep])]
    counts = panel.notna().sum(axis=1).to_numpy()[keep]
    return dates, [float(v) for v in levels[keep]], [int(c) for c in counts]


class PeerDistributionNode(CalcNode):
    """Shared node: the peer screen's members, their price fields and an equal-weight index per group.

    Members come from `screen.snapshot`; each is put in the group its `grouping` rule names, and
    every member is also in the `POOL_KEY` group. Prices are read in chunks through the source
    store over `lookback_days` up to the effective date (`ctx.as_of`, else the store clock's today;
    the executor does not set `as_of` until M12, so runs are live). `rejected` rows never reach a
    calculation, `suspect` rows are used. A symbol whose fetch fails or that has no prices lands in
    `PeerDistribution.excluded` with the reason. A symbol with prices but a short history stays in
    its groups with None for the fields it lacks a full window for. A group with no priced member
    is omitted.

    Each group's equal-weight index is the mean of its members' daily simple total-return returns
    over the members with a bar on that date and the previous date of the group's bar calendar,
    chained from 1.0 (`kernels.equal_weight_index`); a member joins from its second bar.

    Memoized, unlike the other calc nodes: it reads hundreds of symbols. The memo salt carries the
    effective date (the store clock's today; a new day recomputes), whether the store is offline and the screen and node params.
    The node stays price-only; a fundamentals variant would produce the same `PeerDistribution`.

    Args:
        screen: the peer screen (required; a run without one fails at plan time).
        min_peers: smallest peer count a rank node accepts for a group before falling back to the pool.
        lookback_days: calendar days of prices read per peer (covers 756 bars with slack).
        tolerance_days: passed to `field_value`.
        fields: the price fields to compute; the groups carry only these.
        grouping: name of the rule in `GROUPINGS` that maps a member to its group key.
        with_index: False skips the equal-weight index and leaves the index lists empty.
    """

    name: ClassVar[str] = "peer_distribution"
    scope: ClassVar = "shared"
    output: ClassVar = PeerDistribution

    screen: ListingScreen
    min_peers: int = MIN_PEERS_DEFAULT
    lookback_days: int = 1500
    tolerance_days: int = 7
    fields: tuple[PeerField, ...] = PEER_FIELDS
    grouping: Literal["listing_country"] = "listing_country"
    with_index: bool = True

    def memo_salt(self, services: Mapping[str, Any]) -> str:
        """The effective date (store clock's today), the store's offline state, its `revision` of `prices` and the screen snapshot datasets (`listings`, `fx`, `profile`), the screen and node params as JSON.

        An offline run cannot fetch the peers whose prices are missing, so they land in `excluded`;
        keying on `offline` stops a later online run reusing that thinner distribution
        (design/core/nodes.md, Memoization).
        """
        return json.dumps(
            {
                **memo_salt_facts(services, PRICE_DATASETS),
                "screen": self.screen.model_dump(mode="json"),
                "fields": list(self.fields),
                "grouping": self.grouping,
                "with_index": self.with_index,
            },
            sort_keys=True,
        )

    async def run(self, ctx: NodeContext) -> PeerDistribution:  # type: ignore[override]
        """Snapshot the screen, read prices, compute field values and indices per group."""
        store: SourceStore = ctx.services["sources"]
        effective = ctx.as_of or today(store)
        snapshot = await self.screen.snapshot(ctx.services)
        group_of = GROUPINGS[self.grouping]
        keys = {m.id: group_of(m.attrs) for m in snapshot.members}

        interval = DateInterval(start=effective - timedelta(days=self.lookback_days), end=effective)
        failures: dict[str, str] = {}
        await ensure_each(store, "prices", [m.id for m in snapshot.members], interval, failures)

        excluded: dict[str, str] = dict(failures)
        values: dict[str, dict[str, float | None]] = {}
        levels: dict[str, pd.Series] = {}
        for symbol in sorted(keys):
            if symbol in failures:
                continue
            frame = store.query("prices", symbol, interval, as_of=ctx.as_of).frame
            if frame.empty:
                excluded[symbol] = "no prices"
                continue
            tr = total_return(frame)
            values[symbol] = {f: field_value(f, tr, self.tolerance_days) for f in self.fields}
            if self.with_index:
                levels[symbol] = pd.Series(
                    tr["tr_index"].to_numpy(float), index=pd.DatetimeIndex(tr["date"]).astype("datetime64[ns]")
                )

        members: dict[str, list[str]] = {POOL_KEY: sorted(values)}
        for symbol in sorted(values):
            if (key := keys[symbol]) is not None:
                members.setdefault(key, []).append(symbol)
        groups = {key: self._group(key, symbols, values, levels) for key, symbols in members.items() if symbols}
        return PeerDistribution(
            effective_date=effective,
            screen=screen_label(self.screen),
            min_peers=self.min_peers,
            groups=groups,
            excluded=excluded,
            fields=list(self.fields),
            grouping=self.grouping,
        )

    def _group(
        self, key: str, symbols: list[str], values: dict[str, dict[str, float | None]], levels: dict[str, pd.Series]
    ) -> PeerGroup:
        """One group's aligned field values and, with `with_index`, its equal-weight index."""
        dates: list[date] = []
        index_levels: list[float] = []
        counts: list[int] = []
        if self.with_index:
            dates, index_levels, counts = _group_index(pd.DataFrame({s: levels[s] for s in symbols}))
        return PeerGroup(
            key=key,
            symbols=symbols,
            values={f: [values[s][f] for s in symbols] for f in self.fields},
            index_dates=dates,
            index_levels=index_levels,
            index_counts=counts,
        )


def today(store: Any) -> date:
    """The store clock's today (the system clock when the run has no source store)."""
    clock = getattr(store, "clock", None) or SystemClock()
    return clock.now().date()


def memo_salt_facts(services: Mapping[str, Any], datasets: Sequence[str]) -> dict[str, Any]:
    """The store-dependent part of a shared peer node's memo salt: today, offline state and `store_revision`.

    `store_revision` is `SourceStore.revision(datasets)`, so a renormalise or expire of a dataset
    the node reads gives the node a new memo key the same day; ordinary fetches do not
    (design/core/nodes.md, Memoization). With no `sources` service the key is left out.
    """
    store = services.get("sources")
    facts: dict[str, Any] = {
        "date": today(store).isoformat(),
        "offline": bool(getattr(store, "offline", False)),
    }
    if store is not None:
        facts["store_revision"] = store.revision(datasets)
    return facts


def screen_label(screen: ListingScreen) -> str:
    """Human label of the peer screen: countries, floors, broker, excluded sectors, per-country top-n cut."""
    parts = [
        "countries=" + ",".join(screen.selected_countries()),
        f"min_mcap_usd={screen.min_mcap_usd:g}",
        f"min_adv_usd={screen.min_adv_usd:g}",
    ]
    if screen.broker:
        parts.append(f"broker={screen.broker}")
    if screen.exclude_sectors:
        parts.append("exclude_sectors=" + ",".join(screen.exclude_sectors))
    if screen.top_n_by_mcap:
        parts.append("top_n_by_mcap=" + ",".join(f"{c}:{n}" for c, n in sorted(screen.top_n_by_mcap.items())))
    return " ".join(parts)
