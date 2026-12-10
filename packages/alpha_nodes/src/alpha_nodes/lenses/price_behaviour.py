"""The `price_behaviour` deterministic lens: ranked 12-1 momentum.

Stance comes from the candidate's 12-1 momentum quartile among its peers (the `momentum_rank`
node), not from an absolute return band. See documentation/design/finance/lenses.md, v1 lenses
(price_behaviour) and Peer ranking (M10.2), and documentation/design/core/verdicts.md,
Deterministic lenses.
"""

from typing import Any, ClassVar

from lensgraph.deterministic import Component, DeterministicLens, LinearScorer
from lensgraph.lens import LensAssessment
from lensgraph.node import NodeContext
from lensgraph.verdict import Flag

from alpha_nodes.peers import PeerRankResult


def ordinal(n: int) -> str:
    """`n` with its English ordinal suffix: 1st, 2nd, 3rd, 4th, 11th, 12th, 13th, 21st."""
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class PriceBehaviour(DeterministicLens):
    """Ranked momentum lens: the 12-1 momentum quartile among listing-country peers.

    One scored component, `momentum`, reads `momentum_rank.quartile` through
    `LinearScorer(lo=1, hi=4)`, so Q1 scores -1, Q2 -1/3, Q3 +1/3, Q4 +1. With the default
    `thresholds = (-1.5, -0.5, 0.5, 1.5)` the stances are Q1 -1, Q2 0, Q3 0, Q4 +1, never +-2: the
    signal lab supports only an exploratory long-only top-quartile reading
    (documentation/research/signal-lab-gb-costs.md, Verdict). The default
    `conviction_margins = (1.0, 2.0)` exceed the largest distance of any quartile score from a
    threshold (0.5), so conviction is always `low`. Both stay params.

    The lens keeps its name so stored runs, the web app and configs keep working. The raw
    `momentum` result and `price_chart` are evidence (weight 0); `risk_profile` is optional
    evidence. Volatility and drawdown are not inputs (the risk profile carries them). With no
    percentile the lens abstains with the rank's note. A `data_quality` warn flag is raised when
    the momentum window had suspect bars.
    """

    name: ClassVar[str] = "price_behaviour"
    lens_name: ClassVar[str] = "price_behaviour"
    inputs: ClassVar[dict[str, str]] = {"momentum_rank": "momentum_rank", "momentum": "momentum"}
    optional_inputs: ClassVar[dict[str, str]] = {
        "price_chart": "price_chart",
        "risk_profile": "risk_profile",
    }
    input_weights: ClassVar[dict[str, float]] = {
        "price_chart": 0.0,
        "risk_profile": 0.0,
    }  # evidence only
    components: ClassVar[list[Component]] = [
        Component(
            name="momentum",
            source="momentum_rank.quartile",
            scorer=LinearScorer(lo=1, hi=4),
            weight=1.0,
            evidence=(
                "momentum_rank.percentile",
                "momentum_rank.peer_count",
                "momentum_rank.peer_set",
                "momentum.total_return",
                "price_chart",
            ),
        ),
    ]

    thresholds: tuple[float, float, float, float] = (-1.5, -0.5, 0.5, 1.5)
    conviction_margins: tuple[float, float] = (1.0, 2.0)

    def _claim_text(self, c: Component, value: float, inputs: dict[str, Any]) -> str:
        """`12-1 momentum: 81st percentile (Q4) of 212 GB peers`, plus `, pool fallback` when used."""
        rank: PeerRankResult = inputs["momentum_rank"]
        pct = round(100 * (rank.percentile or 0.0))
        text = (
            f"12-1 momentum: {ordinal(pct)} percentile (Q{rank.quartile}) "
            f"of {rank.peer_count} {rank.peer_set} peers"
        )
        return text + (", pool fallback" if rank.fallback else "")

    def assess(self, ctx: NodeContext, citables: frozenset[str], **inputs: Any) -> LensAssessment:
        """Score the quartile (abstaining with the rank's note without one), then flag suspect bars."""
        rank = inputs["momentum_rank"]
        if rank.percentile is None or rank.quartile is None:
            return LensAssessment(status="abstained", abstain_reason=rank.note or "no peer rank")
        assessment = super().assess(ctx, citables, **inputs)
        count = getattr(inputs.get("momentum"), "suspect_bars", 0)
        if count > 0:
            assessment.flags.append(
                Flag(
                    severity="warn",
                    code="data_quality",
                    text=f"Suspect price bars used in: momentum ({count} suspect bars)",
                    cites=["momentum.suspect_bars"],
                )
            )
        return assessment
