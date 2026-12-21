"""The deterministic quality screen and its agreement statistics (design/finance/lenses.md, Deterministic quality screen)."""

from typing import Any

import pytest
from alpha_nodes.lenses.quality_value import (
    DILUTION_THRESHOLD,
    FCF_CONVERSION_MIN,
    INTEREST_COVER_MIN,
    LOSS_YEARS_MAX,
)
from alpha_nodes.metrics import (
    BalanceSheetResult,
    CapitalReturnsResult,
    CashGenerationResult,
    ProfitabilityResult,
)
from alpha_nodes.quality_screen import (
    QualityScreenParams,
    agreement,
    gate_threshold,
    quality_screen,
)

from .ai_lens_helpers import window


def metrics(**overrides: Any) -> dict[str, Any]:
    """Four clean high-quality metric models; `overrides` set fields by name across all four."""
    fields: dict[str, Any] = {
        "interest_cover": 12.0, "loss_years": 0, "fcf_conversion": 0.9, "share_count_cagr": 0.0,
        "roic_pretax_min": 0.2, "roe_min": 0.15,
    } | overrides
    w = window(8)
    return {
        "profitability": ProfitabilityResult(
            roe_mean=0.18, roe_min=fields["roe_min"], roe_std=0.03, op_margin_mean=0.2, op_margin_std=0.02,
            net_income_cv=0.15, loss_years=fields["loss_years"], **w,
        ),
        "balance_sheet": BalanceSheetResult(
            debt_to_equity=0.3, interest_cover=fields["interest_cover"], net_debt=5.0, **w
        ),
        "cash_generation": CashGenerationResult(
            owner_earnings=10.0, fcf=9.0, fcf_conversion=fields["fcf_conversion"],
            share_count_cagr=fields["share_count_cagr"], **w,
        ),
        "capital_returns": CapitalReturnsResult(
            roic_pretax_mean=0.2, roic_pretax_min=fields["roic_pretax_min"], roic_pretax_std=0.02,
            incremental_roic_pretax=0.25, op_margin_min=0.12, capex_to_revenue_mean=0.04,
            capex_to_da_mean=1.1, **w,
        ),
    }


def test_clean_inputs_pass() -> None:
    result = quality_screen(**metrics())
    assert result.passed and result.vetoes == [] and result.below_floor == [] and result.missing == []


@pytest.mark.parametrize(
    ("override", "code"),
    [
        ({"interest_cover": 2.9}, "high_leverage"),
        ({"loss_years": 1}, "inconsistent_earnings"),
        ({"fcf_conversion": 0.4}, "low_cash_conversion"),
        ({"share_count_cagr": 0.04}, "dilution"),
    ],
)
def test_each_veto_alone_fails(override: dict[str, Any], code: str) -> None:
    result = quality_screen(**metrics(**override))
    assert not result.passed
    assert result.vetoes == [code]


@pytest.mark.parametrize(
    "boundary",
    [{"interest_cover": 3.0}, {"loss_years": 0}, {"fcf_conversion": 0.5}, {"share_count_cagr": 0.03}],
)
def test_boundary_values_do_not_veto(boundary: dict[str, Any]) -> None:
    assert quality_screen(**metrics(**boundary)).passed


def test_defaults_are_the_lens_constants() -> None:
    p = QualityScreenParams()
    assert (p.interest_cover_min, p.loss_years_max, p.fcf_conversion_min, p.share_count_cagr_max) == (
        INTEREST_COVER_MIN, LOSS_YEARS_MAX, FCF_CONVERSION_MIN, DILUTION_THRESHOLD,
    )


@pytest.mark.parametrize("override", [{"roic_pretax_min": 0.149}, {"roe_min": 0.119}])
def test_below_floor_fails_and_names_the_field(override: dict[str, Any]) -> None:
    result = quality_screen(**metrics(**override))
    assert not result.passed
    assert result.below_floor == list(override)
    assert result.vetoes == []


def test_floor_boundaries_pass() -> None:
    assert quality_screen(**metrics(roic_pretax_min=0.15, roe_min=0.12)).passed


def test_missing_floor_field_fails_and_is_listed() -> None:
    result = quality_screen(**metrics(roe_min=None))
    assert not result.passed
    assert result.missing == ["roe_min"]
    assert result.below_floor == []


def test_missing_veto_field_does_not_veto() -> None:
    result = quality_screen(**metrics(interest_cover=None))
    assert result.passed
    assert result.vetoes == []
    assert result.missing == ["interest_cover"]


def test_custom_params_change_the_outcome() -> None:
    inputs = metrics(interest_cover=2.9)
    assert not quality_screen(**inputs).passed
    assert quality_screen(**inputs, params=QualityScreenParams(interest_cover_min=2.0)).passed
    assert not quality_screen(**metrics(), params=QualityScreenParams(roe_min_floor=0.2)).passed


def test_agreement_confusion_and_kappa() -> None:
    screen = [True, True, True, False, False, False, False, False]
    gate = [True, True, False, False, False, False, False, True]
    a = agreement(screen, gate)
    assert (a.both, a.screen_only, a.gate_only, a.neither) == (2, 1, 1, 4)
    # po = 6/8; pe = (3/8)(3/8) + (5/8)(5/8) = 34/64 -> kappa = (0.75 - 0.53125) / (1 - 0.53125)
    assert a.kappa == pytest.approx(0.21875 / 0.46875)


def test_agreement_perfect_and_degenerate() -> None:
    assert agreement([True, False], [True, False]).kappa == 1.0
    assert agreement([True, True], [True, True]).kappa is None  # no variation: kappa undefined
    assert agreement([], []).kappa is None


def test_agreement_rejects_unequal_lengths() -> None:
    with pytest.raises(ValueError, match="same length"):
        agreement([True], [True, False])


def test_gate_threshold_from_config_else_default() -> None:
    config = {"campaign": {"stages": [{"lenses": ["quality_value"], "gate": {
        "name": "lens_gate", "params": {"lens": "quality_value", "reject_at_or_below": 1}}}]}}
    assert gate_threshold(config, "quality_value", default=5) == 2
    assert gate_threshold(config, "price_vs_fundamentals", default=5) == 5
    assert gate_threshold({}, "quality_value", default=2) == 2
