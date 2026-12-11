"""Candidate-scope fundamental rank nodes (M15.3): the ten `<field>_rank` nodes.

Each node places one fundamentals field of the candidate among its sector peers in the stored
`fundamental_peer_distribution`: the sector within the candidate's UN region, widening to the
sector across the whole screen. The group choice and notes are `rank_in_chain` (M10). See
documentation/design/finance/lenses.md, Fundamental peer ranking (M15). Like the other calc nodes
these are not memoized (Calculation layers).
"""

from typing import Any, ClassVar

import pandas as pd
from lensgraph.node import CalcNode, NodeContext

from alpha_nodes.geography import countries, mic_country
from alpha_nodes.kernels.cross_section import percentile_among, quartile_of
from alpha_nodes.metrics import PeriodWindow
from alpha_nodes.nodes.peer_rank import _none_result, rank_in_chain
from alpha_nodes.peers import (
    FUNDAMENTAL_FIELD_SOURCES,
    FUNDAMENTAL_PEER_FIELDS,
    MAX_PEER_PERIOD_AGE_MONTHS,
    SCREEN_WIDE,
    FundamentalPeerField,
    PeerDistribution,
    PeerRankResult,
    period_older_than,
    sector_group_key,
)
from alpha_nodes.sectors import FINANCIAL_INDUSTRIES


def _text(profile: pd.DataFrame, column: str) -> str | None:
    """The profile's first-row `column` as text, None when absent or empty."""
    if not len(profile) or column not in profile.columns:
        return None
    value = profile[column].iloc[0]
    return None if pd.isna(value) or str(value) == "" else str(value)


class FundamentalRank(CalcNode):
    """Abstract base: the candidate's `field` among its sector peers, screen-wide sector as fallback.

    Reads the source calc node's result (`FUNDAMENTAL_FIELD_SOURCES[field]`), the shared
    `fundamental_peer_distribution` and the profile (sector, industry, exchange MIC). Subclasses
    set `name`, `field` and `inputs` (see `_make_node`). The rank rule is pinned in
    design/finance/lenses.md, Fundamental peer ranking (M15); every unranked case is a result
    with no percentile and a note.

    Attributes:
        max_period_age_months: a candidate whose latest period is older is not ranked.
    """

    field: ClassVar[FundamentalPeerField]
    inputs: ClassVar[dict[str, str]]
    output: ClassVar = PeerRankResult
    memoize: ClassVar[bool] = False  # calc-node rule
    code_deps: ClassVar = (
        rank_in_chain, _none_result, _text, percentile_among, quartile_of, period_older_than,
        sector_group_key, mic_country,
    )  # fmt: skip

    max_period_age_months: int = MAX_PEER_PERIOD_AGE_MONTHS

    def run(  # type: ignore[override]
        self, ctx: NodeContext, metric: PeriodWindow, peers: PeerDistribution, profile: pd.DataFrame
    ) -> PeerRankResult:
        """Rank the candidate on `field`; the unranked cases and their notes are listed in the design."""
        field = self.field
        industry = _text(profile, "industry")
        if industry in FINANCIAL_INDUSTRIES:
            return _none_result(field, f"financial industry {industry}: not ranked")
        value: float | None = getattr(metric, field)
        if value is None:
            note = metric.field_notes.get(field)
            return _none_result(field, f"no value: {note}" if note else "no value")
        last = metric.last_period_end
        if last is None or period_older_than(last, peers.effective_date, self.max_period_age_months):
            return _none_result(field, f"latest period older than {self.max_period_age_months} months")
        sector = _text(profile, "sector")
        if sector is None:
            return _none_result(field, "no sector")
        mic = _text(profile, "exchange") or ""
        country = mic_country(mic) if mic else None
        known = countries().get(country) if country else None
        region = known.un_region if known else None
        if region is None:
            return _none_result(field, f"region unknown for exchange {mic or '(none)'}")
        symbol = ctx.candidate.id if ctx.candidate else ""
        chain = [sector_group_key(sector, region), sector_group_key(sector, SCREEN_WIDE)]
        return rank_in_chain(value, symbol, field, chain, peers, group_label="sector")


def _make_node(field: FundamentalPeerField) -> type[FundamentalRank]:
    """The concrete rank node of one field, named `<field>_rank` and wired to its source calc node."""
    attrs: dict[str, Any] = {
        "__doc__": f"Rank of `{field}` among sector peers (source node `{FUNDAMENTAL_FIELD_SOURCES[field]}`).",
        "__module__": __name__,
        "name": f"{field}_rank",
        "field": field,
        "inputs": {
            "metric": FUNDAMENTAL_FIELD_SOURCES[field],
            "peers": "fundamental_peer_distribution",
            "profile": "profile",
        },
    }
    return type(f"{''.join(p.title() for p in field.split('_'))}Rank", (FundamentalRank,), attrs)


FUNDAMENTAL_RANK_NODES: tuple[type[FundamentalRank], ...] = tuple(_make_node(f) for f in FUNDAMENTAL_PEER_FIELDS)
"""The ten rank nodes, in `FUNDAMENTAL_PEER_FIELDS` order."""
