"""Candidate-scope peer-rank nodes and the risk profile (M10.5).

Each rank node places the candidate's price field among its peers in the stored
`PeerDistribution`; `RiskProfile` combines the volatility and drawdown ranks. The group choice
and fallback are one generic helper, `rank_in_chain`, so a later fundamentals rank can reuse it.
See documentation/design/finance/lenses.md, Peer ranking (M10). Like the other calc nodes these
are not memoized (design/finance/lenses.md, Calculation layers).
"""

from typing import ClassVar, Final

import numpy as np
import pandas as pd
from lensgraph.node import CalcNode, NodeContext

from alpha_nodes.geography import mic_country
from alpha_nodes.kernels.cross_section import percentile_among, quartile_of
from alpha_nodes.peers import (
    POOL_KEY,
    PeerDistribution,
    PeerField,
    PeerGroup,
    PeerRankResult,
    RiskProfileResult,
)
from alpha_nodes.price_fields import field_value

_NO_VALUE: Final = "no value: short history"
_LOW_BELOW: Final = 1 / 3
_MID_UPTO: Final = 2 / 3


def _none_result(field: str, note: str, *, fallback: bool = False) -> PeerRankResult:
    """An unranked result: no percentile, no peers, `peer_set="none"`."""
    return PeerRankResult(
        field=field,
        percentile=None,
        quartile=None,
        peer_count=0,
        peer_set="none",
        fallback=fallback,
        note=note,
    )


def rank_in_chain(
    value: float | None,
    symbol: str,
    field: str,
    chain: list[str],
    peers: PeerDistribution,
    *,
    group_label: str = "group",
) -> PeerRankResult:
    """Rank `value` among the peers of the first group in `chain` that has enough of them.

    Finance-neutral: a chain is an ordered list of group keys, most specific first (a listing
    country then `POOL_KEY`; later e.g. a sector within a region, then a wider region). A group
    qualifies with at least `peers.min_peers` members holding a value for `field`, the candidate
    `symbol` excluded. Result `fallback` is True when a later key than the first is used.

    A None `value` gives no rank (`no value: short history`). A first key that is not in
    `peers.groups` gives no rank (`<group_label> <key> not in peer screen`). A chain in which no
    group qualifies gives no rank and a note listing each group's count. The percentile is
    `percentile_among`, which is the signal lab's rule (design/finance/evaluation.md).

    Raises:
        ValueError: a group in the chain does not carry `field`.
    """
    if value is None:
        return _none_result(field, _NO_VALUE)
    if not chain or chain[0] not in peers.groups:
        return _none_result(field, f"{group_label} {chain[0] if chain else '?'} not in peer screen")
    notes: list[str] = []
    for i, key in enumerate(chain):
        group = peers.groups.get(key)
        if group is None:
            continue
        if field not in group.values:
            raise ValueError(f"group {key} has no values for field {field}")
        found = [
            v
            for s, v in zip(group.symbols, group.values[field], strict=True)
            if v is not None and s != symbol
        ]
        if len(found) >= peers.min_peers:
            pct = percentile_among(value, np.array(found, dtype=np.float64))
            return PeerRankResult(
                field=field, percentile=pct, quartile=quartile_of(pct), peer_count=len(found), peer_set=key,
                fallback=i > 0, note="; ".join(notes) or None,
            )  # fmt: skip
        notes.append(f"{key} has {len(found)} peers, below {peers.min_peers}")
    return _none_result(field, "; ".join(notes), fallback=len(chain) > 1)


def profile_country(profile: pd.DataFrame) -> str | None:
    """The candidate's listing country (ISO alpha-2) from its profile's exchange MIC, or None if unknown."""
    mic = str(profile["exchange"].iloc[0]) if len(profile) else ""
    return mic_country(mic) if mic else None


def choose_group(country: str | None, peers: PeerDistribution) -> PeerGroup | None:
    """The candidate's peer group: its listing country, else `POOL_KEY` when the country has too few symbols.

    The country group is used when it has at least `peers.min_peers` symbols. A None country or one
    absent from `peers.groups` (outside the screen) gives None. Shared by the nodes that read a
    whole group rather than a ranked field (`market_state`); see design/finance/lenses.md, Peer ranking.
    """
    if country is None or country not in peers.groups:
        return None
    group = peers.groups[country]
    if len(group.symbols) >= peers.min_peers:
        return group
    return peers.groups.get(POOL_KEY)


class PeerRank(CalcNode):
    """Abstract base: the candidate's `field` among its listing country's peers, pool as fallback.

    Reads the shared `peer_distribution`, the candidate's total return (truncated at the
    distribution's effective date, so value and peers share a date) and its profile (exchange MIC,
    mapped to the listing country). Subclasses set `name` and `field`; the rule is pinned in
    design/finance/lenses.md, Peer ranking (M10).
    """

    field: ClassVar[PeerField]
    inputs: ClassVar[dict[str, str]] = {
        "tr": "total_return",
        "peers": "peer_distribution",
        "profile": "profile",
    }
    output: ClassVar = PeerRankResult
    memoize: ClassVar[bool] = False  # calc-node rule
    code_deps: ClassVar = (rank_in_chain, field_value, percentile_among, quartile_of, profile_country, mic_country)

    def run(  # type: ignore[override]
        self, ctx: NodeContext, tr: pd.DataFrame, peers: PeerDistribution, profile: pd.DataFrame
    ) -> PeerRankResult:
        """Rank the candidate on `field`; see `rank_in_chain` for the group choice and notes."""
        symbol = ctx.candidate.id if ctx.candidate else ""
        cutoff = pd.Timestamp(peers.effective_date)
        known = tr.loc[pd.to_datetime(tr["date"]) <= cutoff]
        value = field_value(self.field, pd.DataFrame(known))
        country = profile_country(profile)
        if country is None:
            if value is None:
                return _none_result(self.field, _NO_VALUE)
            mic = str(profile["exchange"].iloc[0]) if len(profile) else ""
            return _none_result(
                self.field, f"listing country unknown for exchange {mic or '(none)'}"
            )
        return rank_in_chain(
            value, symbol, self.field, [country, POOL_KEY], peers, group_label="listing country"
        )


class MomentumRank(PeerRank):
    """Rank of 12-1 momentum among peers."""

    name: ClassVar[str] = "momentum_rank"
    field: ClassVar[PeerField] = "mom_12_1"


class Momentum6Rank(PeerRank):
    """Rank of 6-1 momentum among peers."""

    name: ClassVar[str] = "momentum_6_1_rank"
    field: ClassVar[PeerField] = "mom_6_1"


class Reversal1mRank(PeerRank):
    """Rank of the 1-month return (short-term reversal) among peers."""

    name: ClassVar[str] = "reversal_1m_rank"
    field: ClassVar[PeerField] = "rev_1m"


class Season1yRank(PeerRank):
    """Rank of the one-year seasonal return among peers."""

    name: ClassVar[str] = "season_1y_rank"
    field: ClassVar[PeerField] = "season_1y"


class VolatilityRank(PeerRank):
    """Rank of 252-bar volatility among peers (feeds the risk profile; not a `price_behaviour` input)."""

    name: ClassVar[str] = "volatility_rank"
    field: ClassVar[PeerField] = "vol_252"


class DrawdownRank(PeerRank):
    """Rank of the 756-bar maximum drawdown among peers (negative values: low percentile = deep fall)."""

    name: ClassVar[str] = "drawdown_rank"
    field: ClassVar[PeerField] = "max_dd_756"


def _level(worst: float | None) -> str | None:
    """Tercile of the larger risk percentile: `< 1/3` low, `<= 2/3` mid, else high."""
    if worst is None:
        return None
    return "low" if worst < _LOW_BELOW else "mid" if worst <= _MID_UPTO else "high"


class RiskProfile(CalcNode):
    """Volatility and drawdown peer percentiles and a low/mid/high level (see `RiskProfileResult`).

    `drawdown_pct` is one minus the drawdown rank's percentile, so a deeper fall than peers reads
    higher. Peer count, set and fallback come from the volatility rank, or from the drawdown rank
    when volatility has no percentile.
    """

    name: ClassVar[str] = "risk_profile"
    memoize: ClassVar[bool] = False  # calc-node rule
    inputs: ClassVar[dict[str, str]] = {
        "volatility": "volatility_rank",
        "drawdown": "drawdown_rank",
    }
    output: ClassVar = RiskProfileResult

    def run(  # type: ignore[override]
        self, ctx: NodeContext, volatility: PeerRankResult, drawdown: PeerRankResult
    ) -> RiskProfileResult:
        """Combine the two ranks."""
        vol = volatility.percentile
        dd = None if drawdown.percentile is None else 1.0 - drawdown.percentile
        known = [p for p in (vol, dd) if p is not None]
        basis = volatility if vol is not None else drawdown
        return RiskProfileResult(
            volatility_pct=vol,
            drawdown_pct=dd,
            level=_level(max(known)) if known else None,  # type: ignore[arg-type]
            peer_count=basis.peer_count,
            peer_set=basis.peer_set,
            fallback=basis.fallback,
        )
