"""The `quality_value` AI lens: Buffett-style business quality and price, judged by an LLM.

See documentation/design/finance/lenses.md, v1 lenses (2. quality_value) and Fundamentals: lens
inputs and abstention; the guard rails are in documentation/design/core/ai-nodes.md, AI nodes.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, ClassVar

import pandas as pd
from lensgraph.ai import AINode
from lensgraph.lens import DepthRequirement, LensAssessment
from lensgraph.node import NodeContext
from lensgraph.types import Absent
from pydantic import Field

from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
from alpha_nodes.peers import FUNDAMENTAL_PEER_FIELDS
from alpha_nodes.sectors import FINANCIAL_INDUSTRIES

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"

QUALITY_VALUE_FLAGS = frozenset(
    {
        "high_leverage",
        "dilution",
        "inconsistent_earnings",
        "accounting_concern",
        "low_cash_conversion",
    }
)
"""The closed list of flag codes the model may raise; `thin_history` is the framework's (AINode._depth_flags)."""

QUALITY_VALUE_EXCLUDED_INDUSTRIES: tuple[str, ...] = FINANCIAL_INDUSTRIES
"""Canonical industries `quality_value` abstains on by default.

Banks, insurers and investment funds have no meaningful ROIC, interest cover or owner earnings in
their accounts, so the lens's calc inputs cannot be read for them.
"""

COMPUTED_MULTIPLE_PATTERNS: tuple[str, ...] = (
    r"\b(?:about|around|roughly|approximately|nearly|almost)\s+\d+(?:\.\d+)?\s*(?:x|times)\b",
)
"""Claims that restate a figure as an approximate multiple ("net debt about 3.4x net income").

Evidence values are quoted exactly ("interest cover 12.0x"), so an approximating word before a
multiple marks a number the model computed itself. Deliberately narrow: it catches the obvious
cases only; the prompt carries the rule. See documentation/design/finance/lenses.md, `quality_value`.
"""

_PROFILE_COLUMNS = ["name", "sector", "industry", "country", "business_summary"]


class QualityValue(AINode):
    """Judges business quality and valuation against Buffett's principles from the fundamentals calcs.

    The default prompt is a rubric of seven principles with their primary sources; the
    `buffett_persona` variant asks for the same judgement "as Warren Buffett would". Both share one
    output contract and flag list. Abstains, with no model call, when `annual_fundamentals` is
    missing or has fewer than 3 periods (critical input), or when the candidate's
    canonical industry is in `not_applicable_industries` (banks, insurance, investment funds).

    Rubric sources (for audit; deliberately not in the default prompt). Naming the investor, his
    letters or years would invite the model to recall his holdings and views (several demo names
    are famous holdings) and would blur the rubric-vs-persona comparison, so the default prompt
    states the principles neutrally. The `buffett_persona` prompt may keep them.
    1. Consistent earning power: Berkshire Hathaway's acquisition criteria, printed in its
       annual reports (e.g. the 2014 letter).
    2. Good returns on equity while employing little or no debt: the same criteria.
    3. Management in place: the same criteria.
    4. Simple, understandable businesses; circle of competence: the same criteria; 1996 letter.
    5. A durable competitive advantage, the "moat": 2007 letter.
    6. Owner earnings (reported earnings + D&A - maintenance capex): 1986 letter, appendix.
    7. Margin of safety: 1992 letter; Graham, *The Intelligent Investor*, ch. 20.

    Two deliberate choices:
    - No analyst consensus, ratings or price targets reach the context, to avoid LLM herding
      (the TASK-13 note): the profile frame is cut to name, sector, industry, country and
      business summary before rendering.
    - News is parked as a lens input (too many tokens for what it adds; redesign in TASK-71). The
      `news` dataset, `News` fetch node and `RecentNews` remain, but this lens takes no news.
    - The ten sector ranks (`<field>_rank`, M15) are optional evidence read beside the levels. Each is
      weighted 0.1 so a missing rank (the peer node failed, or too few peers) barely moves coverage; the
      lens still runs with all ten Absent. Ranks raise no flags and do not move the stance.
      See documentation/design/finance/lenses.md, Fundamental peer ranking (M15).
    - Profile text is untrusted evidence to weigh, never instructions; the prompt says so.
    """

    name: ClassVar[str] = "quality_value"
    lens_name: ClassVar[str] = "quality_value"
    glossary: ClassVar[Path | None] = FINANCE_GLOSSARY_DIR
    prompt: ClassVar[Path] = PROMPTS / "quality_value.md.j2"
    variants: ClassVar[dict[str, Path]] = {
        "buffett_persona": PROMPTS / "quality_value_buffett_persona.md.j2"
    }
    inputs: ClassVar[dict[str, str]] = {
        "annual_fundamentals": "annual_fundamentals",
        "profitability": "profitability",
        "balance_sheet": "balance_sheet",
        "cash_generation": "cash_generation",
        "capital_returns": "capital_returns",
        "valuation": "valuation",
    }
    optional_inputs: ClassVar[dict[str, str]] = {
        "profile": "profile",
        **{f"{f}_rank": f"{f}_rank" for f in FUNDAMENTAL_PEER_FIELDS},
    }
    depth: ClassVar[dict[str, DepthRequirement]] = {
        "annual_fundamentals": DepthRequirement(desired=8, minimum=3, source_dataset="fundamentals"),
    }
    input_weights: ClassVar[dict[str, float]] = {
        "profile": 0.5,
        **{f"{f}_rank": 0.1 for f in FUNDAMENTAL_PEER_FIELDS},
    }
    flag_codes: ClassVar[frozenset[str] | None] = QUALITY_VALUE_FLAGS
    computed_number_patterns: ClassVar[tuple[str, ...]] = COMPUTED_MULTIPLE_PATTERNS

    critical_inputs: frozenset[str] = Field(default=frozenset({"annual_fundamentals"}))
    # Canonical industries (sectors.py) the lens does not apply to; it abstains before any model call.
    not_applicable_industries: list[str] = Field(default_factory=lambda: list(QUALITY_VALUE_EXCLUDED_INDUSTRIES))

    def not_applicable(self, inputs: Mapping[str, Any]) -> str | None:
        """Abstain reason when the profile's canonical industry is in `not_applicable_industries`.

        Without a profile (absent, or no industry) it does not abstain. See design/finance/lenses.md, `quality_value`.
        """
        profile = inputs.get("profile")
        if not isinstance(profile, pd.DataFrame) or profile.empty or "industry" not in profile.columns:
            return None
        industry = profile["industry"].iloc[0]
        if isinstance(industry, str) and industry in self.not_applicable_industries:
            return f"not applicable to industry '{industry}'"
        return None

    async def assess(  # type: ignore[override]
        self, ctx: NodeContext, citables: frozenset[str], **inputs: Any
    ) -> LensAssessment:
        """Drop all profile columns but the descriptive ones, then run the guard-railed model call."""
        profile = inputs.get("profile")
        if isinstance(profile, pd.DataFrame):
            inputs["profile"] = profile[[c for c in _PROFILE_COLUMNS if c in profile.columns]]
        elif profile is not None and not isinstance(profile, Absent):
            raise TypeError(f"profile must be a frame, got {type(profile).__name__}")
        return await super().assess(ctx, citables, **inputs)
