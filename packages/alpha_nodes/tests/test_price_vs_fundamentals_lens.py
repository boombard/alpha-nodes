"""price_vs_fundamentals AI lens: guard rails, framework-owned flag severity, abstention, prompt."""

from datetime import date
from typing import Any

import pandas as pd
import pytest
from alpha_nodes.lenses.price_vs_fundamentals import FLAG_SEVERITY, PriceVsFundamentals
from alpha_nodes.metrics import (
    FundamentalTrendResult,
    MomentumResult,
    TrendResult,
    ValuationChangeResult,
)
from lensgraph.ai import DATA_LIMIT_RULE
from lensgraph.node import NodeContext
from lensgraph.verdict import LensVerdict
from pydantic_ai.messages import SystemPromptPart, UserPromptPart

from .ai_lens_helpers import Scripted, bound, fundamentals, parts, registry_for, window

GOOD: dict[str, Any] = {
    "status": "ok",
    "stance": -1,
    "conviction": "medium",
    "claims": [
        {
            "text": "Price rose while revenue growth turned negative",
            "direction": -1,
            "cites": ["momentum.total_return", "fundamental_trend.revenue_growth_1y"],
        }
    ],
    "flags": [],
}


def flag(code: str, severity: str) -> dict[str, Any]:
    return {"severity": severity, "code": code, "text": "t", "cites": []}


def _pricewindow() -> dict[str, Any]:
    return {
        "bars": 250,
        "start": date(2025, 6, 30),
        "end": date(2026, 6, 30),
        "suspect_bars": 0,
        "currency": "GBP",
    }


def falling_fundamentals(periods: int) -> pd.DataFrame:
    """Annual fundamentals with falling revenue, matching the scenario's negative growth."""
    return fundamentals(periods, revenue_step=-1.0)


def make_inputs(periods: int = 4, **overrides: Any) -> dict[str, Any]:
    inputs: dict[str, Any] = {
        "momentum": MomentumResult(total_return=0.4, **_pricewindow()),
        "trend": TrendResult(tr_index=50.0, ma=40.0, pct_above_ma=0.25, ma_slope=0.01, **_pricewindow()),
        "fundamental_trend": FundamentalTrendResult(
            revenue_growth_1y=-0.05, revenue_cagr_3y=-0.02, op_margin_change_1y=-0.01,
            eps_growth_1y=-0.1, fcf_growth_1y=-0.2, **window(periods),
        ),
        "valuation_change": ValuationChangeResult(
            date_now=date(2026, 6, 30), date_then=date(2025, 6, 30), pe_now=25.0, pe_then=15.0,
            pe_change=10.0, period_end_now=date(2026, 12, 31), period_end_then=date(2025, 12, 31), earnings_yield_now=0.04, earnings_yield_then=0.067, **window(periods),
        ),
        "annual_fundamentals": falling_fundamentals(periods),
    }
    inputs.update(overrides)
    return inputs


async def run_lens(model: Scripted, **overrides: Any) -> LensVerdict:
    lens = bound(PriceVsFundamentals(profile="test"))
    ctx = NodeContext(run_id="r", candidate=None, services={"profiles": registry_for(model)})
    return await lens.run(ctx, **make_inputs(**overrides))


async def test_ok_verdict_with_valid_cites(make_model):
    v = await run_lens(make_model(GOOD))
    assert v.status == "ok" and v.stance == -1
    assert v.claims[0].cites == ["momentum.total_return", "fundamental_trend.revenue_growth_1y"]


async def test_flag_severity_overridden_from_code(make_model):
    said = {**GOOD, "flags": [flag("price_up_fundamentals_down", "info")]}
    v = await run_lens(make_model(said))
    assert [(f.code, f.severity) for f in v.flags] == [("price_up_fundamentals_down", "warn")]


def test_flag_severity_table_matches_spec():
    assert FLAG_SEVERITY == {
        "price_up_fundamentals_down": "warn",
        "rerating_despite_deterioration": "warn",
        "price_down_fundamentals_up": "info",
        "derating_despite_improvement": "info",
    }
    assert PriceVsFundamentals.flag_codes == frozenset(FLAG_SEVERITY)


async def test_unknown_flag_code_rejected(make_model):
    bad = {**GOOD, "flags": [flag("bogus", "warn")]}
    v = await run_lens(make_model(bad, GOOD))
    assert v.provenance.attempts == 2


async def test_abstains_with_one_period_and_no_model_call(make_model):
    model = make_model(GOOD)
    v = await run_lens(model, annual_fundamentals=falling_fundamentals(1))
    assert v.status == "abstained"
    assert model.calls == []


async def test_depth_note_rendered(make_model):
    model = make_model(GOOD)
    v = await run_lens(model, annual_fundamentals=falling_fundamentals(2))
    assert v.status == "ok"
    assert "2 of 4" in parts(model, UserPromptPart)


async def test_prompt_states_divergence_framing(make_model):
    model = make_model(GOOD)
    await run_lens(model)
    system = parts(model, SystemPromptPart)
    assert "divergence" in system
    assert "+2" in system and "-2" in system
    assert "not a reason to be bullish" in system  # context for the comparison, never a verdict by itself
    for code in FLAG_SEVERITY:
        assert code in system


async def test_prompt_mentions_field_periods(make_model):
    model = make_model(GOOD)
    await run_lens(model)
    system = parts(model, SystemPromptPart)
    assert "field_periods" in system and "last_period_end" in system and "stale" in system


def test_docstring_records_no_analyst_inputs():
    doc = PriceVsFundamentals.__doc__ or ""
    assert "analyst" in doc and "herding" in doc


def test_depth_requirement_names_the_fundamentals_dataset():
    assert PriceVsFundamentals.depth["annual_fundamentals"].source_dataset == "fundamentals"


@pytest.mark.parametrize("variant", ["default"])
def test_system_prompt_has_data_limit_rule_once(variant):
    prompt = bound(PriceVsFundamentals(profile="test", variant=variant))._system_prompt()
    assert prompt.count(DATA_LIMIT_RULE) == 1
    assert "invite" not in prompt and "say so when history is thin" not in prompt


def test_template_says_not_a_shortfall_note_does_not_lower_conviction():
    prompt = bound(PriceVsFundamentals(profile="test"))._system_prompt()
    assert 'marked "not a shortfall"' in prompt and "does not lower it" in prompt


# --- TASK-108: stance rule, data notes, flag triggers, neutral wording ---------------------------


async def _system(make_model) -> str:
    model = make_model(GOOD)
    await run_lens(model)
    return parts(model, SystemPromptPart)


async def test_prompt_states_stance_rule(make_model):
    system = await _system(make_model)
    assert "fundamental trend sets the stance" in system
    assert "at most one step" in system
    assert "never lowers the stance by itself" in system


async def test_prompt_puts_data_limits_in_data_notes_and_nulls_are_not_evidence(make_model):
    system = await _system(make_model)
    assert "data_notes" in system
    assert "A null growth field is not negative evidence" in system
    assert "same fiscal period" in system  # pe_change None means price only, not a re-rating


async def test_prompt_rules_out_currency_claims_about_momentum(make_model):
    system = await _system(make_model)
    assert "percentages" in system and "no claim about currency" in system


async def test_prompt_states_each_flag_trigger(make_model):
    system = await _system(make_model)
    assert "`momentum.total_return` above 20%" in system
    assert "`pe_change` above 25%" in system
    for code in FLAG_SEVERITY:
        assert f"`{code}`:" in system


async def test_prompt_wording_is_symmetric(make_model):
    system = await _system(make_model)
    assert "is a divergence, not a positive" not in system
    assert "ran well ahead" not in system
    assert "strongly support" in system and "strongly contradict" in system


async def test_user_prompt_evidence_shows_the_gross_profit_row(make_model):
    model = make_model(GOOD)
    frame = falling_fundamentals(4).assign(gross_profit=[40.0, 39.0, 38.0, 37.0])
    await run_lens(model, annual_fundamentals=frame)
    user = parts(model, UserPromptPart)
    assert "annual_fundamentals.gross_profit" in user
