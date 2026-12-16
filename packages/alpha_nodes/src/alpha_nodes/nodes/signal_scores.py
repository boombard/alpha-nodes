"""The shared `signal_scores` node: each screen member's peer percentiles and composite score.

Reads the two stored `PeerDistribution`s (price fields by listing country, fundamentals fields by
sector within region), never a lens output or a `PeerRankResult`, so lenses and the score stay
independent. It feeds the campaign's ranked draw (`SignalScores.score` satisfies lensgraph's
`DrawScores`) and the portfolio's expected returns. See documentation/design/finance/portfolio.md,
Signal scores, and design/finance/lenses.md, Peer ranking.
"""

import json
from collections.abc import Mapping
from typing import Any, ClassVar, Final, Self

from lensgraph.node import CalcNode, NodeContext
from pydantic import model_validator

from alpha_nodes.kernels.cross_section import peer_percentile
from alpha_nodes.kernels.portfolio import (
    blend_coefficients,
    composite,
    pool_ic,
    ridge_coefficients,
    unit_score,
)
from alpha_nodes.peers import POOL_KEY, SCREEN_WIDE, PeerDistribution
from alpha_nodes.portfolio import scoring
from alpha_nodes.portfolio.models import BlendSpec, SignalEvidence, SignalScores, SignalSpec
from alpha_nodes.portfolio.scoring import score_cross_section

UNKNOWN_MARKET: Final = "unknown"
"""Market of a member that is not in the price distribution (its listing country is not known to this node)."""

_SCREEN_SUFFIX: Final = f"@{SCREEN_WIDE}"


class _Membership:
    """Where one member sits in a distribution: its country or region group, and its sector, if any."""

    __slots__ = ("local", "sector", "wide")

    def __init__(self) -> None:
        self.local: str | None = None  # listing country (price) or sector@region key (fundamentals)
        self.wide: str | None = None  # the wider fallback key: POOL_KEY or sector@screen
        self.sector: str | None = None


def _memberships(peers: PeerDistribution, *, fundamental: bool) -> dict[str, _Membership]:
    """Each symbol's local and wide group keys (and sector) in a distribution."""
    out: dict[str, _Membership] = {}
    for key, group in peers.groups.items():
        wide = key == POOL_KEY if not fundamental else key.endswith(_SCREEN_SUFFIX)
        for symbol in group.symbols:
            m = out.setdefault(symbol, _Membership())
            if wide:
                m.wide = key
            else:
                m.local = key
            if fundamental:
                m.sector = key.rsplit("@", 1)[0]
    return out


class SignalScoresNode(CalcNode):
    """Shared node: peer percentiles per signal and one evidence-weighted composite per screen member.

    Output symbols are the union of both distributions' members, sorted. A member's market is its
    listing country (its price-distribution country group; `UNKNOWN_MARKET` when it is only in the
    fundamentals distribution), its sector comes from its fundamentals group key.

    Peer sets follow the rank nodes (design/finance/lenses.md, Peer ranking and Fundamental peer
    ranking): a price signal ranks among the listing-country group, else the pool when the country
    has fewer than `min_peers` other members with a value; a fundamentals signal among
    `sector@region`, else `sector@screen`, else no rank. Unlike `rank_in_chain` the percentile is
    `peer_percentile` over the whole group's values with the member included, as a cross-section;
    the numbers equal the rank node's for the same stored value (both are `(r - 1) / (n - 1)` with
    tie-averaged ranks). A signal restricted to `markets` ranks only members of those markets.

    Per market the blend coefficients are `kernels.portfolio.blend_coefficients` over the market's
    evidence: signals with `measured` or `prior` evidence and a positive IC are admitted, any other
    signal (no evidence there, `unmeasured`, or outside its `markets`) has weight 0 and is still
    listed in `weights_used`. The composite is `kernels.portfolio.composite` of the unit scores;
    a missing rank scores 0, and a member with no ranked signal has composite None (drawn last).

    Memoized like the peer nodes. Both distributions' content, effective date included, are in the
    memo key through the input hashes; the salt adds the params.

    Args:
        signals: the signals that enter the score (see `SignalSpec`); ids unique.
        evidence: IC evidence per signal and market; each `signal_id` must name a signal.
        blend: how the signals are combined.
    """

    name: ClassVar[str] = "signal_scores"
    scope: ClassVar = "shared"
    inputs: ClassVar[dict[str, str]] = {
        "peers": "peer_distribution",
        "fundamental_peers": "fundamental_peer_distribution",
    }
    output: ClassVar = SignalScores
    code_deps: ClassVar = (peer_percentile, unit_score, blend_coefficients, pool_ic, ridge_coefficients, composite, scoring)

    signals: list[SignalSpec]
    evidence: list[SignalEvidence]
    blend: BlendSpec = BlendSpec()

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        """Signal ids are unique and every evidence row names a signal (one row per signal and market)."""
        ids = [s.signal_id for s in self.signals]
        if len(set(ids)) != len(ids):
            raise ValueError("signal ids must be unique")
        keys = [(e.signal_id, e.market) for e in self.evidence]
        if unknown := {k[0] for k in keys} - set(ids):
            raise ValueError(f"evidence for unknown signals: {sorted(unknown)}")
        if len(set(keys)) != len(keys):
            raise ValueError("at most one evidence row per signal and market")
        if self.blend.weighting == "ridge":
            raise ValueError(
                "blend weighting 'ridge' is backtest-only: a live run has no score history to estimate the correlation"
            )
        return self

    def memo_salt(self, services: Mapping[str, Any]) -> str:
        """The node params as JSON (the distributions are in the input hashes)."""
        return json.dumps(
            {"signals": [s.model_dump(mode="json") for s in self.signals],
             "evidence": [e.model_dump(mode="json") for e in self.evidence],
             "blend": self.blend.model_dump(mode="json")},
            sort_keys=True,
        )  # fmt: skip

    @staticmethod
    def _signal_inputs(
        spec: SignalSpec,
        peers: PeerDistribution,
        member: Mapping[str, _Membership],
        symbols: list[str],
        markets: list[str],
    ) -> tuple[list[float | None], list[list[str]], list[bool], list[dict[str, float]]]:
        """Raw value, peer-group chain and "no rank" flag of every symbol for one signal.

        A member's value is read from its own group in each distribution group it sits in. The
        chain lists the `[local, wide]` groups where it holds a value, so a member with no value
        in a group is not a peer there. A member with no value in its local group (or no local
        group) is `unranked`: it still counts in its wide group but gets no rank, as the rank
        rules require. `values` is the first held value (the one the member is ranked on) and the
        last list gives each group's own stored value, as the group cross-sections read them.

        A group without the signal's field raises only when it is reachable: for members of the
        signal's markets with a local group (the old node raised on first ranking there).
        """
        tables: dict[str, dict[str, float | None] | None] = {}

        def table(key: str) -> dict[str, float | None] | None:
            """Symbol -> value of the signal's field in a group (built once), None if it has no such field."""
            if key not in tables:
                group = peers.groups[key]
                has = spec.field in group.values
                tables[key] = dict(zip(group.symbols, group.values[spec.field], strict=True)) if has else None
            return tables[key]

        values: list[float | None] = []
        chains: list[list[str]] = []
        unranked: list[bool] = []
        per_group: list[dict[str, float]] = []
        for symbol, market in zip(symbols, markets, strict=True):
            where = member.get(symbol)
            keys = [k for k in (where.local, where.wide) if k in peers.groups] if where else []
            has_local = where is not None and where.local in peers.groups
            reachable = has_local and (not spec.markets or market in spec.markets)
            held: list[tuple[str, float]] = []
            for key in keys:
                t = table(key)
                if t is None and reachable:
                    raise ValueError(f"group {key} has no values for field {spec.field}")
                if t is not None and t.get(symbol) is not None:
                    held.append((key, t[symbol]))  # type: ignore[arg-type]
            values.append(held[0][1] if held else None)
            chains.append([k for k, _ in held])
            per_group.append(dict(held))
            unranked.append(not (has_local and held and held[0][0] == where.local))  # type: ignore[union-attr]
        return values, chains, unranked, per_group

    def run(  # type: ignore[override]
        self, ctx: NodeContext, peers: PeerDistribution, fundamental_peers: PeerDistribution
    ) -> SignalScores:
        """Percentile per signal and member, then the per-market blend and composite."""
        price = _memberships(peers, fundamental=False)
        fund = _memberships(fundamental_peers, fundamental=True)
        symbols = sorted(set(price) | set(fund))
        markets = [(price[s].local if s in price else None) or UNKNOWN_MARKET for s in symbols]
        sectors = [fund[s].sector if s in fund else None for s in symbols]

        dists = {"peer_distribution": peers, "fundamental_peer_distribution": fundamental_peers}
        member = {"peer_distribution": price, "fundamental_peer_distribution": fund}
        values, chains, unranked, group_values = {}, {}, {}, {}
        for spec in self.signals:
            values[spec.signal_id], chains[spec.signal_id], unranked[spec.signal_id], group_values[spec.signal_id] = self._signal_inputs(
                spec, dists[spec.source], member[spec.source], symbols, markets
            )
        return score_cross_section(
            effective_date=max(peers.effective_date, fundamental_peers.effective_date),
            signals=self.signals,
            symbols=symbols,
            markets=markets,
            sectors=sectors,
            values=values,
            chains=chains,
            min_peers=peers.min_peers,
            evidence=self.evidence,
            blend=self.blend,
            unranked=unranked,
            group_values=group_values,
        )
