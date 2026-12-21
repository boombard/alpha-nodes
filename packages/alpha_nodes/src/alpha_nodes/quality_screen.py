"""Deterministic replica of the `quality_value` gate, and the statistics that compare the two.

A measurement aid, not a lens: the screen never enters `mu` or any score (it is a gate, like the AI gate it
copies). It gives a standing, cheap check of how much the AI gate adds, and later a backtest arm once
point-in-time fundamentals exist. See design/finance/lenses.md, Deterministic quality screen, and
documentation/research/quality-value-claims-audit.md, Gate distillation.
"""

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict

from .lenses.quality_value import (
    DILUTION_THRESHOLD,
    FCF_CONVERSION_MIN,
    INTEREST_COVER_MIN,
    LOSS_YEARS_MAX,
)
from .metrics import (
    BalanceSheetResult,
    CapitalReturnsResult,
    CashGenerationResult,
    ProfitabilityResult,
)


class QualityScreenParams(BaseModel):
    """Thresholds of the screen.

    The first four mirror the `quality_value` flag triggers (design/finance/lenses.md, Flag triggers); the two floors
    were fitted to the lens's gate (kappa 0.70 in the audit), not to returns.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    interest_cover_min: float = INTEREST_COVER_MIN  # `high_leverage` when interest cover is below this
    loss_years_max: int = LOSS_YEARS_MAX  # `inconsistent_earnings` when more loss years than this
    fcf_conversion_min: float = FCF_CONVERSION_MIN  # `low_cash_conversion` when below this
    share_count_cagr_max: float = DILUTION_THRESHOLD  # `dilution` when above this (one definition, shared with the lens)
    roic_pretax_min_floor: float = 0.15  # worst-year pre-tax ROIC must reach this
    roe_min_floor: float = 0.12  # worst-year ROE must reach this


class QualityScreenResult(BaseModel):
    """The screen's verdict and why.

    Attributes:
        passed: no veto, no floor missed and no floor field missing.
        vetoes: triggered flag-mirroring codes (`high_leverage`, `inconsistent_earnings`, `low_cash_conversion`, `dilution`).
        below_floor: floor fields (by name) under their floor.
        missing: screen fields that were None. A None veto field never vetoes; a None floor field fails the screen.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    passed: bool
    vetoes: list[str]
    below_floor: list[str]
    missing: list[str]


def quality_screen(
    profitability: ProfitabilityResult,
    balance_sheet: BalanceSheetResult,
    cash_generation: CashGenerationResult,
    capital_returns: CapitalReturnsResult,
    params: QualityScreenParams | None = None,
) -> QualityScreenResult:
    """Apply the four vetoes and two floors to the `quality_value` calc inputs; boundary values pass."""
    p = params or QualityScreenParams()
    interest_cover = balance_sheet.interest_cover
    loss_years = profitability.loss_years
    fcf_conversion = cash_generation.fcf_conversion
    share_cagr = cash_generation.share_count_cagr
    vetoes = [
        code
        for code, triggered in (
            ("high_leverage", interest_cover is not None and interest_cover < p.interest_cover_min),
            ("inconsistent_earnings", loss_years is not None and loss_years > p.loss_years_max),
            ("low_cash_conversion", fcf_conversion is not None and fcf_conversion < p.fcf_conversion_min),
            ("dilution", share_cagr is not None and share_cagr > p.share_count_cagr_max),
        )
        if triggered
    ]
    floors = {
        "roic_pretax_min": (capital_returns.roic_pretax_min, p.roic_pretax_min_floor),
        "roe_min": (profitability.roe_min, p.roe_min_floor),
    }
    below_floor = [name for name, (value, floor) in floors.items() if value is not None and value < floor]
    missing = [
        name
        for name, value in (
            ("interest_cover", interest_cover),
            ("loss_years", loss_years),
            ("fcf_conversion", fcf_conversion),
            ("share_count_cagr", share_cagr),
            *((name, value) for name, (value, _) in floors.items()),
        )
        if value is None
    ]
    floor_missing = any(name in missing for name in floors)
    return QualityScreenResult(
        passed=not vetoes and not below_floor and not floor_missing,
        vetoes=vetoes,
        below_floor=below_floor,
        missing=missing,
    )


class Agreement(BaseModel):
    """Confusion matrix of the screen against the AI gate, with Cohen's kappa.

    Attributes:
        both, screen_only, gate_only, neither: counts of candidates passed by both, only the screen, only the gate, neither.
        kappa: chance-corrected agreement in [-1, 1]; None when it is undefined (no candidates, or chance agreement is 1).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    both: int
    screen_only: int
    gate_only: int
    neither: int
    kappa: float | None


def agreement(screen: Sequence[bool], gate: Sequence[bool]) -> Agreement:
    """Confusion matrix and Cohen's kappa of two equal-length pass/fail sequences."""
    if len(screen) != len(gate):
        raise ValueError("screen and gate must have the same length")
    pairs = list(zip(screen, gate, strict=True))
    both = sum(s and g for s, g in pairs)
    screen_only = sum(s and not g for s, g in pairs)
    gate_only = sum(g and not s for s, g in pairs)
    neither = len(pairs) - both - screen_only - gate_only
    n = len(pairs)
    kappa: float | None = None
    if n:
        observed = (both + neither) / n
        chance = ((both + screen_only) * (both + gate_only) + (gate_only + neither) * (screen_only + neither)) / n**2
        if chance < 1:
            kappa = (observed - chance) / (1 - chance)
    return Agreement(both=both, screen_only=screen_only, gate_only=gate_only, neither=neither, kappa=kappa)


def gate_threshold(config: dict[str, Any], lens: str, default: int = 2) -> int:
    """The stance a candidate needs to pass `lens`'s `lens_gate` in a stored campaign config.

    That is the gate's `reject_at_or_below` + 1, found by searching the config for a `lens_gate` of `lens`;
    `default` when there is none.
    """
    def walk(node: Any) -> int | None:
        if isinstance(node, dict):
            params = node.get("params")
            if node.get("name") == "lens_gate" and isinstance(params, dict) and params.get("lens") == lens:
                return int(params.get("reject_at_or_below", -1)) + 1
            children = list(node.values())
        elif isinstance(node, list):
            children = node
        else:
            return None
        return next((found for c in children if (found := walk(c)) is not None), None)

    found = walk(config)
    return default if found is None else found
