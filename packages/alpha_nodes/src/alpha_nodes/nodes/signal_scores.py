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

import numpy as np
from lensgraph.node import CalcNode, NodeContext
from pydantic import model_validator

from alpha_nodes.kernels.cross_section import peer_percentile
from alpha_nodes.kernels.portfolio import blend_coefficients, composite, pool_ic, unit_score
from alpha_nodes.peers import POOL_KEY, SCREEN_WIDE, PeerDistribution, PeerGroup
from alpha_nodes.portfolio.models import BlendSpec, SignalEvidence, SignalScores, SignalSpec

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


class _Percentiles:
    """Percentile of every symbol with a value in a (group, field), computed once and cached."""

    def __init__(self, peers: PeerDistribution) -> None:
        self.peers = peers
        self._cache: dict[tuple[str, str], dict[str, float]] = {}

    def of(self, group: PeerGroup, field: str) -> dict[str, float]:
        """`kernels.cross_section.peer_percentile` over the group's present values, member included."""
        if field not in group.values:
            raise ValueError(f"group {group.key} has no values for field {field}")
        if (group.key, field) not in self._cache:
            symbols = [s for s, v in zip(group.symbols, group.values[field], strict=True) if v is not None]
            present = np.array([v for v in group.values[field] if v is not None], dtype=np.float64)
            pct = peer_percentile(present[None, :])[0] if present.size else present
            self._cache[(group.key, field)] = dict(zip(symbols, map(float, pct), strict=True))
        return self._cache[(group.key, field)]

    def rank(self, symbol: str, field: str, chain: list[str | None]) -> tuple[float, str] | None:
        """The member's percentile and group key from the first group in `chain` with enough peers, else None.

        Same group rule as `peer_rank.rank_in_chain`: a group qualifies with at least
        `peers.min_peers` *other* members holding a value (so the member's own cross-section has
        one more). A first key that is not a group, or a member with no value, gives None.
        """
        if not chain or chain[0] is None or chain[0] not in self.peers.groups:
            return None
        for key in chain:
            group = self.peers.groups.get(key) if key else None
            if group is None:
                continue
            pcts = self.of(group, field)
            if symbol not in pcts:
                return None
            if len(pcts) - 1 >= self.peers.min_peers:
                return pcts[symbol], group.key
        return None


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
    code_deps: ClassVar = (peer_percentile, unit_score, blend_coefficients, pool_ic, composite)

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
        return self

    def memo_salt(self, services: Mapping[str, Any]) -> str:
        """The node params as JSON (the distributions are in the input hashes)."""
        return json.dumps(
            {"signals": [s.model_dump(mode="json") for s in self.signals],
             "evidence": [e.model_dump(mode="json") for e in self.evidence],
             "blend": self.blend.model_dump(mode="json")},
            sort_keys=True,
        )  # fmt: skip

    def run(  # type: ignore[override]
        self, ctx: NodeContext, peers: PeerDistribution, fundamental_peers: PeerDistribution
    ) -> SignalScores:
        """Percentile per signal and member, then the per-market blend and composite."""
        price = _memberships(peers, fundamental=False)
        fund = _memberships(fundamental_peers, fundamental=True)
        symbols = sorted(set(price) | set(fund))
        markets = [(price[s].local if s in price else None) or UNKNOWN_MARKET for s in symbols]
        sectors = [fund[s].sector if s in fund else None for s in symbols]

        ranked = {"peer_distribution": _Percentiles(peers), "fundamental_peer_distribution": _Percentiles(fundamental_peers)}
        member = {"peer_distribution": price, "fundamental_peer_distribution": fund}
        pct = np.full((len(symbols), len(self.signals)), np.nan)
        group_keys: dict[str, list[str | None]] = {s.signal_id: [None] * len(symbols) for s in self.signals}
        for k, spec in enumerate(self.signals):
            for i, symbol in enumerate(symbols):
                where = member[spec.source].get(symbol)
                if where is None or (spec.markets and markets[i] not in spec.markets):
                    continue
                result = ranked[spec.source].rank(symbol, spec.field, [where.local, where.wide])
                if result is not None:
                    pct[i, k], group_keys[spec.signal_id][i] = result

        z = np.column_stack([unit_score(pct[:, k], s.sign) for k, s in enumerate(self.signals)]) if self.signals else pct
        z = np.where(np.isnan(pct), np.nan, z)  # keep "no rank" visible to `composite`
        scores: list[float | None] = [None] * len(symbols)
        weights_used: dict[str, dict[str, float]] = {}
        for market in sorted(set(markets)):
            b = self._coefficients(market)
            weights_used[market] = {s.signal_id: float(b[k]) for k, s in enumerate(self.signals)}
            rows = [i for i, m in enumerate(markets) if m == market]
            for i, value in zip(rows, composite(z[rows], b), strict=True):
                scores[i] = None if np.isnan(value) else float(value)

        return SignalScores(
            effective_date=max(peers.effective_date, fundamental_peers.effective_date),
            signals=self.signals,
            symbols=symbols,
            markets=markets,
            sectors=sectors,
            percentiles={
                s.signal_id: [None if np.isnan(v) else float(v) for v in pct[:, k]] for k, s in enumerate(self.signals)
            },
            groups=group_keys,
            weights_used=weights_used,
            composite=scores,
            evidence=self.evidence,
        )

    def _coefficients(self, market: str) -> np.ndarray:
        """Blend coefficients of the signals in one market (zero where not admitted).

        Each signal's IC in this market is first pooled with its admitted ICs in every evidence
        market (`pool_ic`, `blend.pool_markets`); a market with no admitted row is never admitted
        by pooling. Status (`prior`) stays that of the market's own row.
        """
        evidence_markets = sorted({e.market for e in self.evidence})
        at = evidence_markets.index(market) if market in evidence_markets else None
        found = {(e.signal_id, e.market): e for e in self.evidence}
        ic, admitted, is_prior = [], [], []
        for spec in self.signals:
            rows = [self._admitted(found.get((spec.signal_id, m)), spec, m) for m in evidence_markets]
            pooled = pool_ic(
                np.array([e.ic_mean if e is not None else np.nan for e in rows]),
                np.array([e is not None for e in rows]),
                self.blend.pool_markets,
            )
            e = rows[at] if at is not None else None
            ic.append(pooled[at] if at is not None and e is not None else np.nan)
            admitted.append(e is not None)
            is_prior.append(e is not None and e.status == "prior")
        return blend_coefficients(
            np.array(ic), np.array(admitted), np.array(is_prior),
            weighting=self.blend.weighting, shrink_to_equal=self.blend.shrink_to_equal,
            max_prior_weight=self.blend.max_prior_weight,
        )  # fmt: skip

    @staticmethod
    def _admitted(e: SignalEvidence | None, spec: SignalSpec, market: str) -> SignalEvidence | None:
        """The evidence row if it counts for this signal in this market (not unmeasured, market in `spec.markets`)."""
        applies = not spec.markets or market in spec.markets
        return e if e is not None and e.status != "unmeasured" and applies else None
