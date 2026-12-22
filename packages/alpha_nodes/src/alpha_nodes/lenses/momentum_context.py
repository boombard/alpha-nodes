"""The `momentum_context` AI lens: price-based return signals judged in context, from blinded numbers.

See documentation/design/finance/lenses.md, momentum_context; the guard rails are in
documentation/design/core/ai-nodes.md, AI nodes.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, ClassVar

from lensgraph.ai import AINode
from lensgraph.lens import LensAssessment
from lensgraph.node import NodeContext
from lensgraph.types import Absent
from pydantic import Field

from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
from alpha_nodes.peers import PeerRankResult

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"

MOMENTUM_CONTEXT_FLAGS = frozenset({"crash_conditions", "signals_disagree", "thin_peers"})
"""The closed list of flag codes the model may raise; `thin_history` is the framework's (AINode._depth_flags)."""


class MomentumContext(AINode):
    """Judges the 12-1, 6-1, 1-month-reversal and lag-12 seasonal peer percentiles in their market state.

    The M10 `price_behaviour` lens stays the deterministic baseline; this lens adds context
    (agreement between windows, crash conditions, peer-set reliability) without ever seeing prices.

    Blinded by construction: the inputs are only the four `PeerRankResult`s and the
    `MarketStateResult`, all date-free (M10.2, M11.2); there is no profile, price, chart, news or
    candidate id, and the prompt asks the model not to guess the company, market period or dates,
    so it cannot recall what happened next. Abstains, with no model call, when the 12-1
    percentile is missing, with the rank's own note as the reason. That is a `missing_data`
    abstention (the anchor signal is absent, not inapplicable), so it still counts in the evidence share
    and a `reject_abstained` gate on this lens would reject it (the live gate is on `quality_value` only; design/core/campaigns.md).

    The seasonal rank is filtered in code, not left to the prompt: outside `season_markets` it
    is replaced by an `Absent` input before the model call, so the model neither sees nor can
    cite it, and the lens does not abstain (it is not a critical input).
    """

    name: ClassVar[str] = "momentum_context"
    lens_name: ClassVar[str] = "momentum_context"
    glossary: ClassVar[Path | None] = FINANCE_GLOSSARY_DIR
    prompt: ClassVar[Path] = PROMPTS / "momentum_context.md.j2"
    inputs: ClassVar[dict[str, str]] = {
        "momentum_rank": "momentum_rank",
        "momentum_6_1_rank": "momentum_6_1_rank",
        "reversal_1m_rank": "reversal_1m_rank",
        "season_1y_rank": "season_1y_rank",
        "market_state": "market_state",
    }
    flag_codes: ClassVar[frozenset[str] | None] = MOMENTUM_CONTEXT_FLAGS

    season_markets: frozenset[str] = Field(default=frozenset({"GB"}))
    """Peer-set codes where the lag-12 seasonal rank (`season_1y_rank`) has evidence.

    Default GB only: research/signal-lab-candidates-run.md (section 4 and summary table) rules
    "no lens weight beyond GB" (Holm passes in GB, nulls in DE and US_broad). The pooled
    fallback (`POOL_KEY`, market unknown) and "none" are never in the set unless listed.
    """

    def missing_data(self, inputs: Mapping[str, Any]) -> str | None:
        """The 12-1 rank's note when it has no percentile (the anchor signal is missing), else None."""
        rank = inputs.get("momentum_rank")
        if isinstance(rank, PeerRankResult) and rank.percentile is None:
            return rank.note or "no 12-1 momentum rank"
        return None

    async def assess(  # type: ignore[override]
        self, ctx: NodeContext, citables: frozenset[str], **inputs: Any
    ) -> LensAssessment:
        """Hide `season_1y_rank` when its peer set is not in `season_markets`, then run the guard-railed call."""
        season = inputs.get("season_1y_rank")
        if isinstance(season, PeerRankResult) and season.peer_set not in self.season_markets:
            inputs["season_1y_rank"] = Absent(reason="not given for this market")
            # `run` computed `citables` from the real input; drop its `season_1y_rank.<field>` ids too
            citables = frozenset(c for c in citables if c.partition(".")[0] != "season_1y_rank")
        return await super().assess(ctx, citables, **inputs)
