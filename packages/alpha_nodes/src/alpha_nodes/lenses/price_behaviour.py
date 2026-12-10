"""The `price_behaviour` deterministic lens.

Scores 12-1 momentum; volatility and drawdown are cited as evidence only (weight 0).
See documentation/design/finance/lenses.md, v1 lenses (price_behaviour and Pinned conventions)
and documentation/design/core/verdicts.md, Deterministic lenses.
"""

from typing import Any, ClassVar

from lensgraph.deterministic import Component, DeterministicLens, LinearScorer
from lensgraph.lens import LensAssessment
from lensgraph.node import NodeContext
from lensgraph.verdict import Flag

_CALC_INPUTS = ("momentum", "volatility", "drawdown")


class PriceBehaviour(DeterministicLens):
    """Absolute, price-only lens whose stance comes from 12-1 momentum alone.

    Trimmed to the M9 signal-lab findings (documentation/research/signal-lab-momentum.md, sections 3-5;
    signal-lab-gb-costs.md, Verdict): momentum is the only signal the lab supports, so it carries all
    the weight. Volatility and drawdown stay as zero-weight components: they still produce cited
    claims but do not move the score, pending the M10 risk profile (design/finance/evaluation.md,
    volatility is a risk input). Trend left the lens (the Trend calc node remains for the company
    page and chart). Without momentum the lens abstains: zero-weight evidence never gives a stance.

    Reads the calc nodes' result models (design/finance/lenses.md, Calculation layers); the optional
    `price_chart` is cited as evidence but carries no coverage weight. Defaults are a starting
    point for the M8 backtest to calibrate; `thresholds`, `weight_overrides` and
    `scorer_overrides` tune them per run. Raises a `data_quality` warn flag when any input's
    window contained suspect bars.
    """

    name: ClassVar[str] = "price_behaviour"
    lens_name: ClassVar[str] = "price_behaviour"
    inputs: ClassVar[dict[str, str]] = {n: n for n in _CALC_INPUTS}
    optional_inputs: ClassVar[dict[str, str]] = {"price_chart": "price_chart"}
    input_weights: ClassVar[dict[str, float]] = {"price_chart": 0.0}  # evidence only
    components: ClassVar[list[Component]] = [
        Component(
            name="momentum",
            source="momentum.total_return",
            scorer=LinearScorer(lo=-0.20, hi=0.40),
            weight=1.0,
            claim_template="12-1 month total return {signed}",
            evidence=("price_chart",),
        ),
        Component(
            name="volatility",
            source="volatility.annualised",
            scorer=LinearScorer(lo=0.15, hi=0.45, higher_is_better=False),
            weight=0.0,  # evidence only until the M10 risk profile
            claim_template="Realised volatility {value}",
        ),
        Component(
            name="drawdown",
            source="drawdown.max_drawdown",
            scorer=LinearScorer(lo=-0.60, hi=-0.15),
            weight=0.0,  # evidence only until the M10 risk profile
            claim_template="Max drawdown {value} over the window",
        ),
    ]

    def assess(self, ctx: NodeContext, citables: frozenset[str], **inputs: Any) -> LensAssessment:
        """Score momentum (abstaining without it), then add `data_quality` if suspect bars were used."""
        momentum = getattr(inputs.get("momentum"), "total_return", None)
        if momentum is None:
            return LensAssessment(status="abstained", abstain_reason="momentum unavailable")
        assessment = super().assess(ctx, citables, **inputs)
        suspect = {
            n: count
            for n in _CALC_INPUTS
            if (count := getattr(inputs.get(n), "suspect_bars", 0)) > 0
        }
        if suspect:
            detail = ", ".join(f"{n} ({c} suspect bars)" for n, c in suspect.items())
            assessment.flags.append(
                Flag(
                    severity="warn",
                    code="data_quality",
                    text=f"Suspect price bars used in: {detail}",
                    cites=[f"{n}.suspect_bars" for n in suspect],
                )
            )
        return assessment
