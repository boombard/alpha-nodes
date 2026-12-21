"""The `quality_value` AI lens: Buffett-style business quality and price, judged by an LLM.

See documentation/design/finance/lenses.md, v1 lenses (2. quality_value) and Fundamentals: lens
inputs and abstention; the guard rails are in documentation/design/core/ai-nodes.md, AI nodes.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, ClassVar

import pandas as pd
from lensgraph.ai import _JINJA, CITE_RULE, DATA_LIMIT_RULE, AINode
from lensgraph.context import render_context, unavailable_inputs
from lensgraph.lens import DepthRequirement, LensAssessment
from lensgraph.node import NodeContext
from lensgraph.types import Absent
from lensgraph.units import format_value
from lensgraph.verdict import Flag
from pydantic import BaseModel, Field

from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
from alpha_nodes.peers import (
    FUNDAMENTAL_FIELD_SOURCES,
    FUNDAMENTAL_PEER_FIELDS,
    FundamentalPeerField,
    PeerRankResult,
)
from alpha_nodes.sectors import FINANCIAL_INDUSTRIES

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"

QUALITY_VALUE_FLAGS = frozenset(
    {
        "high_leverage",
        "inconsistent_earnings",
        "accounting_concern",
        "low_cash_conversion",
    }
)
"""The closed list of flag codes the model may raise; `thin_history` is the framework's (AINode._depth_flags)
and `dilution` is computed in code (`QualityValue.computed_flags`)."""

DILUTION = "dilution"
"""Computed flag code: share count growing faster than `DILUTION_THRESHOLD` a year."""

DILUTION_THRESHOLD = 0.03
"""`share_count_cagr` above this (3%/yr, about 10% over three years) raises `dilution`.

See design/finance/lenses.md, `quality_value`, Flag triggers."""

INTEREST_COVER_MIN = 3.0
"""`interest_cover` below this raises `high_leverage` (rendered into the prompts; the quality screen reuses it)."""

LOSS_YEARS_MAX = 0
"""More loss years than this raises `inconsistent_earnings` (the prompts say "`LOSS_YEARS_MAX` + 1 or more")."""

FCF_CONVERSION_MIN = 0.5
"""`fcf_conversion` below this (with positive earnings) raises `low_cash_conversion`."""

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

_RANK_SUFFIX = "_rank"
_RANK_TABLE_HEADER = (
    "### Sector ranks\n"
    "Each row places a level among companies in the same sector and region. Cite the level id "
    "(first id) for the level and the `<field>_rank` id (second id) for the rank.\n"
    "| field | level | sector percentile | quartile | peers | peer set / note | cite |\n"
    "|---|---|---|---|---|---|---|"
)

_PROFILE_COLUMNS = ["name", "sector", "industry", "country", "business_summary"]


class QualityValue(AINode):
    """Judges business quality and valuation against Buffett's principles from the fundamentals calcs.

    The default prompt is a rubric of seven principles with their primary sources; the
    `buffett_persona` variant asks for the same judgement "as Warren Buffett would"; the `cross_statement`
    variant (under evaluation) keeps the default's principles and adds a reading of `annual_fundamentals`
    across the income statement, cash flow statement and balance sheet, with data errors kept out of
    `accounting_concern`. All share one output contract and flag list. Abstains, with no model call, when `annual_fundamentals` is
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
        "buffett_persona": PROMPTS / "quality_value_buffett_persona.md.j2",
        "cross_statement": PROMPTS / "quality_value_cross_statement.md.j2",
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
    computed_flag_codes: ClassVar[frozenset[str]] = frozenset({DILUTION})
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

    def render_inputs(self, inputs: Mapping[str, Any], depth_notes: Mapping[str, str]) -> str:
        """Generic evidence blocks for everything but the ten sector ranks, then one `### Sector ranks` table.

        The table sits right after the level blocks so each level is read beside its rank
        (design/finance/lenses.md, Fundamental peer ranking, Lens use). Citable ids are unchanged.
        """
        rank_names = {f"{f}{_RANK_SUFFIX}" for f in FUNDAMENTAL_PEER_FIELDS}
        rest = {k: v for k, v in inputs.items() if k not in rank_names}
        parts = [render_context(rest, None, units=self._units, frame_index=self._frame_index)]
        rows = [self._rank_row(f, inputs) for f in FUNDAMENTAL_PEER_FIELDS if f"{f}{_RANK_SUFFIX}" in inputs]
        if rows:
            parts.append("\n".join([_RANK_TABLE_HEADER, *rows]))
        if depth_notes:
            parts.append(render_context({}, depth_notes))
        return "\n\n".join(p for p in parts if p)

    def _fmt(self, path: str, value: Any, row: Mapping[str, Any]) -> str:
        """`value` by the bound unit at `path` (`input.field`), else plain; None is `n/a`."""
        if value is None:
            return "n/a"
        unit = self._units.get(path)
        return (format_value(value, unit, row) if unit else None) or str(value)

    def _rank_row(self, field: FundamentalPeerField, inputs: Mapping[str, Any]) -> str:
        """One table row: level beside rank, both ids, or a NOT AVAILABLE row for an unavailable rank."""
        name = f"{field}{_RANK_SUFFIX}"
        rank = inputs[name]
        if name in unavailable_inputs(inputs):
            reason = getattr(rank, "reason", None) or "no data"
            return f"| {field} | | NOT AVAILABLE ({reason}) | | | | not citable |"
        assert isinstance(rank, PeerRankResult), f"{name} must be a PeerRankResult"
        source = FUNDAMENTAL_FIELD_SOURCES[field]
        level_model = inputs.get(source)
        if source not in self.inputs.values():
            level, level_id = "not an input", ""
        elif isinstance(level_model, BaseModel):
            level = self._fmt(f"{source}.{field}", getattr(level_model, field, None), level_model.model_dump(mode="json"))
            level_id = f"`{source}.{field}`, "
        else:
            level, level_id = "n/a", ""
        row = rank.model_dump(mode="json")
        place = rank.peer_set if rank.note is None else f"{rank.peer_set}; {rank.note}"
        return (
            f"| {field} | {level} | {self._fmt(f'{name}.percentile', rank.percentile, row)} "
            f"| {self._fmt(f'{name}.quartile', rank.quartile, row)} "
            f"| {self._fmt(f'{name}.peer_count', rank.peer_count, row)} | {place} | {level_id}`{name}` |"
        )

    def computed_flags(self, inputs: Mapping[str, Any]) -> list[Flag]:
        """`dilution` (warn) when `cash_generation.share_count_cagr` is above `DILUTION_THRESHOLD`.

        Computed, not left to the model, so the trigger cannot be missed (pilot 3 missed it on a name
        at 4.8%/yr). No flag when the field is None or the input is unavailable.
        """
        cash = inputs.get("cash_generation")
        cagr = getattr(cash, "share_count_cagr", None) if isinstance(cash, BaseModel) else None
        if cagr is None or cagr <= DILUTION_THRESHOLD:
            return []
        return [
            Flag(
                severity="warn",
                code=DILUTION,
                text=f"share count grew {cagr:.1%} a year, above the {DILUTION_THRESHOLD:.0%} trigger",
                cites=["cash_generation.share_count_cagr"],
            )
        ]

    def _system_prompt(self) -> str:
        """The base system prompt with the flag cut-offs rendered into the template from the module constants.

        The templates print each cut-off as a variable (`interest_cover_min`, `loss_years_min`, `fcf_conversion_min`,
        `dilution_max_pct`), so every figure has one definition; the base node's own render does not know them.
        The rendered text is what the prompt hash and memo key see, so changing a constant changes both.
        """
        self._check_bound()
        cutoffs = {
            "interest_cover_min": f"{INTEREST_COVER_MIN:g}",
            "loss_years_min": f"{LOSS_YEARS_MAX + 1:g}",
            "fcf_conversion_min": f"{FCF_CONVERSION_MIN:g}",
            "dilution_max_pct": f"{DILUTION_THRESHOLD:.0%}",
        }
        codes = sorted(self.flag_codes) if self.flag_codes is not None else None
        template = _JINJA.from_string(self._template_path().read_text())
        prompt = template.render(lens=self.lens_name, flag_codes=codes, max_claims=self.max_claims, **cutoffs)
        prompt = (
            f"{prompt.rstrip()}\n\n{CITE_RULE}\n\n{DATA_LIMIT_RULE}\n\nAnswer limits: at most {self.max_claims} claims, each claim text "
            f"at most {self.max_claim_chars} characters, at most "
            f"{self.max_data_notes} data notes."
        )
        if self.use_glossary and self._dictionary:
            prompt = f"{prompt.rstrip()}\n\n{self._dictionary}"
        return prompt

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
