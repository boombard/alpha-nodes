"""quality_value AI lens: guard rails, abstention, depth, variants and the static rubric."""

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
import yaml
from alpha_nodes.lenses.quality_value import DILUTION_THRESHOLD, QUALITY_VALUE_FLAGS, QualityValue
from alpha_nodes.metrics import (
    BalanceSheetResult,
    CapitalReturnsResult,
    CashGenerationResult,
    ProfitabilityResult,
    ValuationResult,
)
from alpha_nodes.peers import FUNDAMENTAL_PEER_FIELDS, PeerRankResult
from alpha_nodes.universe import ListingScreen
from lensgraph.ai import DATA_LIMIT_RULE
from lensgraph.citations import citable_ids
from lensgraph.node import NodeContext
from lensgraph.types import Absent
from lensgraph.verdict import LensVerdict
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import SystemPromptPart, ToolReturnPart, UserPromptPart

from .ai_lens_helpers import LimitStore, Scripted, bound, fundamentals, parts, registry_for, window

GOOD: dict[str, Any] = {
    "status": "ok",
    "stance": 1,
    "conviction": "medium",
    "claims": [
        {
            "text": "Returns on equity are high and steady",
            "direction": 1,
            "cites": ["profitability.roe_mean", "profitability.roe_min"],
        }
    ],
    "flags": [],
}


def profile_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "name": ["Acme plc"],
            "sector": ["Industrials"],
            "industry": ["Machinery"],
            "country": ["GB"],
            "business_summary": ["Makes widgets."],
            "recommendationKey": ["strong_buy"],
            "targetMeanPrice": [999.0],
            "isin": ["GB0000000001"],
        }
    )


def make_inputs(periods: int = 8, **overrides: Any) -> dict[str, Any]:
    inputs: dict[str, Any] = {
        "annual_fundamentals": fundamentals(periods),
        "profitability": ProfitabilityResult(
            roe_mean=0.18, roe_min=0.1, roe_std=0.03, op_margin_mean=0.2, op_margin_std=0.02,
            net_income_cv=0.15, loss_years=0, **window(periods),
        ),
        "capital_returns": CapitalReturnsResult(
            roic_pretax_mean=0.2, roic_pretax_min=0.15, roic_pretax_std=0.02,
            incremental_roic_pretax=0.25, op_margin_min=0.12, capex_to_revenue_mean=0.04,
            capex_to_da_mean=1.1, **window(periods),
        ),
        "balance_sheet": BalanceSheetResult(
            debt_to_equity=0.3, interest_cover=12.0, net_debt=5.0, **window(periods)
        ),
        "cash_generation": CashGenerationResult(
            owner_earnings=10.0, fcf=9.0, fcf_conversion=0.9, share_count_cagr=0.0, **window(periods)
        ),
        "valuation": ValuationResult(
            price_date=date(2026, 6, 30), close=10.0, trading_currency="USD", fx_rate=1.0,
            market_cap=100.0, earnings_yield=0.07, pe=14.0, owner_earnings_yield=0.08,
            value_low=90.0, value_high=140.0, price_to_value=0.9, **window(periods),
        ),
        "profile": profile_frame(),
    }
    inputs.update(overrides)
    return inputs


async def run_lens(
    model: Scripted, lens: QualityValue | None = None, **overrides: Any
) -> LensVerdict:
    lens = lens or bound(QualityValue(profile="test"))
    ctx = NodeContext(run_id="r", candidate=None, services={"profiles": registry_for(model)})
    return await lens.run(ctx, **make_inputs(**overrides))


async def test_ok_verdict_with_valid_cites(make_model):
    v = await run_lens(make_model(GOOD))
    assert v.status == "ok" and v.stance == 1
    assert v.claims[0].cites == ["profitability.roe_mean", "profitability.roe_min"]
    assert v.provenance.variant == "default"


async def test_unknown_cite_retried_then_fails(make_model):
    bad = {**GOOD, "claims": [{"text": "x", "direction": 1, "cites": ["made_up"]}]}
    with pytest.raises(UnexpectedModelBehavior, match="made_up"):
        await run_lens(make_model(bad))


async def test_unknown_flag_code_rejected(make_model):
    bad = {**GOOD, "flags": [{"severity": "warn", "code": "bogus", "text": "t", "cites": []}]}
    model = make_model(bad, GOOD)
    v = await run_lens(model)
    assert v.provenance.attempts == 2
    good_flag = {"severity": "warn", "code": "high_leverage", "text": "t", "cites": []}
    assert (await run_lens(make_model({**GOOD, "flags": [good_flag]}))).flags[0].code == "high_leverage"
    assert "high_leverage" in QUALITY_VALUE_FLAGS and "bogus" not in QUALITY_VALUE_FLAGS


async def test_abstains_without_fundamentals_and_no_model_call(make_model):
    model = make_model(GOOD)
    v = await run_lens(model, annual_fundamentals=fundamentals(0))
    assert v.status == "abstained" and "annual_fundamentals" in (v.error or "")
    assert v.abstain_kind == "missing_data"
    assert model.calls == []


async def test_two_periods_below_minimum_abstains(make_model):
    model = make_model(GOOD)
    v = await run_lens(model, annual_fundamentals=fundamentals(2))
    assert v.status == "abstained"
    assert model.calls == []


async def test_four_periods_gives_half_sufficiency_and_depth_note(make_model):
    model = make_model(GOOD)
    v = await run_lens(model, annual_fundamentals=fundamentals(4))
    assert v.status == "ok"
    assert v.input_sufficiency["annual_fundamentals"] == pytest.approx(0.5)
    assert "4 of 8" in parts(model, UserPromptPart)


async def test_share_basis_note_reaches_rendered_context(make_model):
    """The shares-outstanding fallback note in cash_generation.field_notes is shown to the model."""
    note = "basis: shares_outstanding (period-end count); shares_diluted not reported"
    cash = CashGenerationResult(
        owner_earnings=10.0, fcf=9.0, fcf_conversion=0.9, share_count_cagr=0.04,
        field_notes={"share_count_cagr": note}, **window(8),
    )
    model = make_model(GOOD)
    await run_lens(model, cash_generation=cash)
    assert note in parts(model, UserPromptPart)


def _cash(share_count_cagr: float | None) -> CashGenerationResult:
    return CashGenerationResult(
        owner_earnings=10.0, fcf=9.0, fcf_conversion=0.9, share_count_cagr=share_count_cagr, **window(8)
    )


@pytest.mark.parametrize(
    ("cagr", "flagged"), [(0.048, True), (DILUTION_THRESHOLD, False), (0.01, False), (-0.05, False), (None, False)]
)
async def test_dilution_flag_is_computed_from_share_count_cagr(make_model, cagr, flagged):
    """The model's answer has no flags; `dilution` comes from code, above the 3%/yr trigger only."""
    v = await run_lens(make_model(GOOD), cash_generation=_cash(cagr))
    dilution = [f for f in v.flags if f.code == "dilution"]
    assert bool(dilution) == flagged
    if flagged:
        assert dilution[0].severity == "warn"
        assert dilution[0].cites == ["cash_generation.share_count_cagr"]
        assert "4.8%" in dilution[0].text


async def test_model_dilution_flag_is_retried(make_model):
    bad = {**GOOD, "flags": [{"severity": "warn", "code": "dilution", "text": "t", "cites": []}]}
    model = make_model(bad, GOOD)
    v = await run_lens(model, cash_generation=_cash(0.01))
    assert v.provenance.attempts == 2
    assert "computed by the framework" in parts(model, ToolReturnPart, call=1)
    assert not [f for f in v.flags if f.code == "dilution"]


async def test_persona_variant_changes_prompt_hash_and_memo_salt(make_model):
    default = bound(QualityValue(profile="test"))
    persona = bound(QualityValue(profile="test", variant="buffett_persona"))
    services = {"profiles": registry_for(make_model(GOOD))}
    assert default.memo_salt(services) != persona.memo_salt(services)
    v = await run_lens(make_model(GOOD), lens=persona)
    d = await run_lens(make_model(GOOD), lens=default)
    assert v.provenance.variant == "buffett_persona"
    assert v.provenance.prompt_hash != d.provenance.prompt_hash


async def test_cross_statement_variant_changes_prompt_hash_and_memo_salt(make_model):
    default = bound(QualityValue(profile="test"))
    cross = bound(QualityValue(profile="test", variant="cross_statement"))
    services = {"profiles": registry_for(make_model(GOOD))}
    assert default.memo_salt(services) != cross.memo_salt(services)
    v = await run_lens(make_model(GOOD), lens=cross)
    d = await run_lens(make_model(GOOD), lens=default)
    assert v.provenance.variant == "cross_statement"
    assert v.provenance.prompt_hash != d.provenance.prompt_hash


def _section(text: str, heading: str) -> str:
    """The text of a `## heading` section, up to the next `## ` heading."""
    return text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]


def test_cross_statement_prompt_asks_for_cross_statement_reading():
    system = system_prompt("cross_statement")
    assert "before the summary calcs" in system.lower()
    assert "income statement" in system and "cash flow statement" in system and "balance sheet" in system
    assert "at least two claims" in system.lower()
    assert "statements agree" in system
    assert "never compute" in system
    # data errors go to data_notes, accounting_concern is company-level
    assert "Data errors" in system and "`data_notes`, not `accounting_concern`" in system
    assert "company-level" in system
    assert "divergence" in system and "lower the stance" in system
    assert "cross-statement" not in system_prompt("default")


def test_cross_statement_shares_the_default_principles_and_flag_list():
    default = system_prompt("default")
    cross = system_prompt("cross_statement")
    assert _section(default, "Principles") == _section(cross, "Principles")
    for code in QUALITY_VALUE_FLAGS:
        assert f"`{code}`" in cross


def test_unknown_variant_rejected():
    with pytest.raises(ValueError, match="unknown variant"):
        QualityValue(variant="graham")


PRINCIPLE_HEADINGS = [
    "Consistent earning power",
    "Good returns on equity, with debt the business can carry",
    "Management in place",
    "A simple, understandable business",
    "A durable competitive advantage",
    "Earnings after the reinvestment",
    "A price that leaves a margin of safety",
]
EVIDENCE_ONLY = "Judge only from the evidence given"


@pytest.mark.parametrize("variant", ["default", "cross_statement"])
async def test_rubric_is_static_and_names_no_investor(make_model, variant):
    model = make_model(GOOD)
    await run_lens(model, lens=bound(QualityValue(profile="test", variant=variant)))
    system = parts(model, SystemPromptPart)
    for heading in PRINCIPLE_HEADINGS:
        assert heading in system
    for banned in ("Buffett", "Berkshire", "letter", "Graham", "Munger"):
        assert banned not in system
    for code in QUALITY_VALUE_FLAGS:
        assert code in system
    assert EVIDENCE_ONLY in system
    assert "Acme" not in system and "Makes widgets" not in system and "n1" not in system


async def test_persona_prompt_has_guardrails(make_model):
    model = make_model(GOOD)
    await run_lens(model, lens=bound(QualityValue(profile="test", variant="buffett_persona")))
    system = parts(model, SystemPromptPart)
    assert "Warren Buffett" in system and "holdings" in system and "folksy" in system
    assert "The Intelligent Investor" in system  # same rubric underneath
    assert EVIDENCE_ONLY in system


async def test_context_has_no_analyst_fields(make_model):
    model = make_model(GOOD)
    await run_lens(model)
    user = parts(model, UserPromptPart)
    assert "Acme plc" in user and "Makes widgets." in user
    for banned in ("recommendation", "targetMeanPrice", "strong_buy", "999.0", "isin", "GB0000000001"):
        assert banned not in user


async def test_profile_absent_is_tolerated(make_model):
    v = await run_lens(make_model(GOOD), profile=Absent(reason="no profile"))
    assert v.status == "ok"


def test_class_docstring_lists_rubric_sources():
    doc = QualityValue.__doc__ or ""
    assert "Rubric sources" in doc and "deliberately not in the default prompt" in doc
    for source in ("2014 letter", "1996 letter", "2007 letter", "1986 letter", "1992 letter", "Intelligent Investor"):
        assert source in doc


@pytest.mark.parametrize("variant", ["default", "buffett_persona", "cross_statement"])
async def test_prompt_mentions_field_periods(make_model, variant):
    model = make_model(GOOD)
    await run_lens(model, lens=bound(QualityValue(profile="test", variant=variant)))
    assert "field_periods" in parts(model, SystemPromptPart)


async def test_field_periods_rendered_in_context(make_model):
    model = make_model(GOOD)
    stale = BalanceSheetResult(
        debt_to_equity=0.3, interest_cover=12.0, net_debt=5.0,
        field_periods={"interest_cover": date(2024, 12, 31)}, **window(8),
    )
    await run_lens(model, balance_sheet=stale)
    assert "2024-12-31" in parts(model, UserPromptPart)


async def test_field_depth_rendered_and_mentioned_in_prompt(make_model):
    model = make_model(GOOD)
    thin = CapitalReturnsResult(
        roic_pretax_mean=0.2, roic_pretax_min=0.15, roic_pretax_std=None,
        incremental_roic_pretax=0.25, op_margin_min=0.12, capex_to_revenue_mean=0.04,
        capex_to_da_mean=1.1, field_depth={"roic_pretax_mean": 2}, **window(8),
    )
    await run_lens(model, capital_returns=thin)
    assert "field_depth" in parts(model, SystemPromptPart)
    assert "field_depth" in parts(model, UserPromptPart)


async def test_capital_returns_is_an_input_and_citable(make_model):
    assert QualityValue.inputs["capital_returns"] == "capital_returns"
    cites = ["capital_returns.roic_pretax_mean", "capital_returns.incremental_roic_pretax"]
    good = {**GOOD, "claims": [{**GOOD["claims"][0], "cites": cites}]}
    v = await run_lens(make_model(good))
    assert v.status == "ok"
    assert v.claims[0].cites == cites


@pytest.mark.parametrize("variant", ["default", "buffett_persona", "cross_statement"])
async def test_prompt_points_advantage_at_capital_returns(make_model, variant):
    model = make_model(GOOD)
    await run_lens(model, lens=bound(QualityValue(profile="test", variant=variant)))
    system = parts(model, SystemPromptPart)
    assert "`capital_returns`" in system
    assert "signs, not proof" in system
    assert "judge the advantage itself from the business description" in system


def test_quality_value_takes_no_news():
    assert "recent_news" not in QualityValue.all_inputs()
    assert "recent_news" not in QualityValue.depth and "recent_news" not in QualityValue.input_weights
    for path in (QualityValue.prompt, *QualityValue.variants.values()):
        assert "news" not in path.read_text().lower(), path.name


async def _run_with_store(model: Scripted, store: LimitStore | None, periods: int = 4):
    lens = bound(QualityValue(profile="test"))
    services: dict[str, Any] = {"profiles": registry_for(model)}
    if store is not None:
        services["sources"] = store
    ctx = NodeContext(run_id="r", candidate=None, services=services)
    return await lens.run(ctx, **make_inputs(periods=periods))


async def test_depth_note_names_provider_limit_and_coverage_is_unchanged(make_model):
    with_limit, without = make_model(GOOD), make_model(GOOD)
    v1 = await _run_with_store(with_limit, LimitStore(fundamentals=4))
    v2 = await _run_with_store(without, None)
    assert "4 items, the most the data source supplies (8 desired); not a shortfall" in parts(with_limit, UserPromptPart)
    assert "supplies at most" not in parts(without, UserPromptPart)
    assert v1.input_sufficiency == v2.input_sufficiency
    assert v1.input_sufficiency["annual_fundamentals"] == pytest.approx(0.5)
    assert v1.coverage == v2.coverage


def test_provider_limit_changes_memo_salt(make_model):
    lens = bound(QualityValue(profile="test"))
    registry = registry_for(make_model(GOOD))
    salts = {
        lens.memo_salt({"profiles": registry, "sources": LimitStore(**limits)})
        for limits in ({}, {"fundamentals": 4}, {"fundamentals": 5})
    }
    assert len(salts) == 3


@pytest.mark.parametrize("variant", ["default", "buffett_persona", "cross_statement"])
def test_system_prompt_has_data_limit_rule_once(variant):
    prompt = bound(QualityValue(profile="test", variant=variant))._system_prompt()
    assert prompt.count(DATA_LIMIT_RULE) == 1
    assert "say so when history is thin" not in prompt


def test_depth_requirement_names_the_fundamentals_dataset():
    assert QualityValue.depth["annual_fundamentals"].source_dataset == "fundamentals"


# --- framework thin_history, not-applicable abstain ------------------------------------------


def thin_flags(v: LensVerdict) -> list[Any]:
    return [f for f in v.flags if f.code == "thin_history"]


async def test_model_cannot_emit_thin_history(make_model):
    flag = {"severity": "warn", "code": "thin_history", "text": "t", "cites": []}
    assert "thin_history" not in QUALITY_VALUE_FLAGS
    with pytest.raises(UnexpectedModelBehavior, match="thin_history"):
        await run_lens(make_model({**GOOD, "flags": [flag]}))


async def test_thin_history_fires_below_provider_limit_and_not_at_it(make_model):
    below = await _run_with_store(make_model(GOOD), LimitStore(fundamentals=6), periods=4)
    at = await _run_with_store(make_model(GOOD), LimitStore(fundamentals=4), periods=4)
    assert [f.severity for f in thin_flags(below)] == ["info"]
    assert thin_flags(at) == []


async def test_thin_history_falls_back_to_desired_when_limit_unknown(make_model):
    v = await _run_with_store(make_model(GOOD), None, periods=4)
    assert len(thin_flags(v)) == 1
    full = await _run_with_store(make_model(GOOD), None, periods=8)
    assert thin_flags(full) == []


async def test_thin_history_is_warn_at_the_minimum(make_model):
    v = await _run_with_store(make_model(GOOD), None, periods=3)
    assert [f.severity for f in thin_flags(v)] == ["warn"]
    assert thin_flags(v)[0].cites == []


def with_industry(industry: str | None) -> pd.DataFrame:
    frame = profile_frame()
    frame["industry"] = industry
    return frame


@pytest.mark.parametrize("industry", ["Banks", "Insurance", "Investment Funds"])
async def test_not_applicable_industry_abstains_without_model_call(make_model, industry):
    model = make_model(GOOD)
    v = await run_lens(model, profile=with_industry(industry))
    assert v.status == "abstained" and industry in (v.error or "")
    assert v.abstain_kind == "not_applicable"
    assert model.calls == []


async def test_other_industry_and_missing_profile_do_not_abstain(make_model):
    assert (await run_lens(make_model(GOOD), profile=with_industry("Machinery"))).status == "ok"
    assert (await run_lens(make_model(GOOD), profile=with_industry(None))).status == "ok"
    assert (await run_lens(make_model(GOOD), profile=Absent(reason="no profile"))).status == "ok"


async def test_not_applicable_industries_is_a_param(make_model):
    lens = bound(QualityValue(profile="test", not_applicable_industries=["Machinery"]))
    model = make_model(GOOD)
    assert (await run_lens(model, lens, profile=with_industry("Machinery"))).status == "abstained"
    assert (await run_lens(make_model(GOOD), lens, profile=with_industry("Banks"))).status == "ok"


# --- TASK-92: stance rule, flag triggers, inputs, no data-limit invitations ------------------

VARIANTS = ["default", "buffett_persona", "cross_statement"]


def system_prompt(variant: str) -> str:
    return bound(QualityValue(profile="test", variant=variant))._system_prompt()


@pytest.mark.parametrize("variant", VARIANTS)
def test_prompt_states_stance_rule(variant):
    system = system_prompt(variant)
    assert "Quality sets the stance" in system
    assert "Valuation does not move the stance" in system
    assert "no-growth floor" in system
    assert "strong buy at this price" not in system
    assert "adds a step" not in system and "at most one step" not in system
    assert "never grounds" not in system


@pytest.mark.parametrize("variant", VARIANTS)
def test_prompt_states_claim_limit_beside_the_claims_rule(variant):
    system = system_prompt(variant)
    assert "at most 5 claims" in system.split("## Instructions")[1].split("Answer limits")[0]


@pytest.mark.parametrize("variant", VARIANTS)
def test_prompt_says_rank_ids_are_bare(variant):
    assert "never prefix it with a block name" in system_prompt(variant)


@pytest.mark.parametrize("variant", VARIANTS)
def test_prompt_never_invites_data_limit_claims(variant):
    system = system_prompt(variant)
    assert "say so" not in system
    assert "data_notes" in system
    assert "little or no debt" not in system and "clear discount" not in system


@pytest.mark.parametrize("variant", VARIANTS)
def test_prompt_states_each_flag_trigger_and_no_thin_history(variant):
    system = system_prompt(variant)
    assert "thin_history" not in system
    assert "Do not raise `dilution`: it is computed from `share_count_cagr` (above 3%/yr)." in system
    for trigger in (
        "`high_leverage`: `interest_cover` below 3 (operating income over interest expense, an EBIT basis;",
        "`inconsistent_earnings`: `loss_years` of 1 or more.",
        "`accounting_concern`: figures that contradict each other across inputs.",
        "`low_cash_conversion`: `fcf_conversion` below 0.5 with positive earnings.",
    ):
        assert trigger in system, trigger


@pytest.mark.parametrize("variant", VARIANTS)
def test_prompt_has_no_trigger_on_unanchored_cuts(variant):
    """D/E, earnings CV and price/value cuts have no external anchor (research/sector-relative-quality.md)."""
    system = system_prompt(variant)
    for gone in ("`debt_to_equity` above 2", "`net_income_cv` above 0.5", "`price_to_value` above 2", "stretched_valuation"):
        assert gone not in system, gone
    assert "have no flag trigger" in system


def test_flag_codes_follow_the_flag_review():
    assert QUALITY_VALUE_FLAGS == {
        "high_leverage", "inconsistent_earnings", "accounting_concern", "low_cash_conversion"
    }


@pytest.mark.parametrize("variant", VARIANTS)
def test_prompt_lists_every_lens_input_to_interpret(variant):
    system = system_prompt(variant)
    bullet = next(line for line in system.splitlines() if line.startswith("- Interpret the numbers"))
    for name in QualityValue.inputs:
        assert f"`{name}`" in bullet, name
    assert "Claims quote evidence values only" in system


@pytest.mark.parametrize(
    "text",
    [
        "Net debt is about 3.4x net income",
        "Net debt is about 3.4 times net income",
        "Debt is nearly 9.2x",  # a hedged quote is rejected on purpose: hedging marks a computed number
        "Debt is roughly 4 times earnings",
        "Leverage sits at approximately 2.5x cash flow",
    ],
)
async def test_guard_rail_rejects_computed_multiples(make_model, text):
    bad = {**GOOD, "claims": [{**GOOD["claims"][0], "text": text}]}
    with pytest.raises(UnexpectedModelBehavior):
        await run_lens(make_model(bad))


@pytest.mark.parametrize(
    "text",
    ["Interest cover is 12.0x", "interest cover 9.2x", "P/E 14.1x", "capex to D&A 0.45x", "Debt to equity is 0.3 and interest cover 12", "Returns held above 15% for 8 years"],
)
async def test_guard_rail_passes_quoted_evidence(make_model, text):
    good = {**GOOD, "claims": [{**GOOD["claims"][0], "text": text}]}
    assert (await run_lens(make_model(good))).status == "ok"


@pytest.mark.parametrize("variant", VARIANTS)
async def test_field_level_cites_are_allowed_by_the_rule(make_model, variant):
    model = make_model(GOOD)
    await run_lens(model, lens=bound(QualityValue(profile="test", variant=variant)))
    system = parts(model, SystemPromptPart)
    assert "never add a `.field`" not in system
    assert "a heading shown as `input.field`" in system


# --- M15.4: sector ranks as evidence (TASK-184) ---

RUNS = Path(__file__).resolve().parents[3] / "runs"


def rank_result(field: str, percentile: float | None = 0.8) -> PeerRankResult:
    """A hand-built sector rank for `field` (percentile None gives the unranked shape)."""
    return PeerRankResult(
        field=field, percentile=percentile, quartile=None if percentile is None else 4,
        peer_count=12, peer_set="Industrials/Europe", fallback=False,
        note="no peers" if percentile is None else None,
    )


def rank_inputs() -> dict[str, Any]:
    return {f"{f}_rank": rank_result(f) for f in FUNDAMENTAL_PEER_FIELDS}


def test_rank_inputs_optional_and_citable():
    assert {f"{f}_rank" for f in FUNDAMENTAL_PEER_FIELDS} <= set(QualityValue.optional_inputs)
    assert QualityValue.optional_inputs["profile"] == "profile"
    assert all(QualityValue.input_weights[f"{f}_rank"] == 0.1 for f in FUNDAMENTAL_PEER_FIELDS)
    citables = citable_ids(rank_inputs())
    assert "op_margin_mean_rank.percentile" in citables
    assert "debt_to_equity_rank.peer_set" in citables


async def test_rank_cites_are_accepted(make_model):
    cites = ["op_margin_mean_rank.percentile", "debt_to_equity_rank.peer_set"]
    good = {**GOOD, "claims": [{**GOOD["claims"][0], "cites": cites}]}
    v = await run_lens(make_model(good), **rank_inputs())
    assert v.status == "ok" and v.claims[0].cites == cites


async def test_lens_runs_with_ranks_absent(make_model):
    absent: dict[str, Any] = {f"{f}_rank": Absent(reason="peer node failed") for f in FUNDAMENTAL_PEER_FIELDS}
    v = await run_lens(make_model(GOOD), **absent)
    assert v.status == "ok"
    assert (await run_lens(make_model(GOOD))).status == "ok"


@pytest.mark.parametrize("variant", VARIANTS)
def test_prompt_reads_ranks_as_position_not_grade(variant):
    system = system_prompt(variant)
    assert "`peer_set`" in system
    assert "a position, not a grade" in system
    assert "Ranks raise no flags" in system
    assert "not evidence" in system
    if variant != "buffett_persona":  # the default-derived prompts point at the table; the persona variant lists the inputs
        assert "`### Sector ranks` table" in system and "`<field>_rank`" in system
    else:
        assert "`op_margin_mean_rank`" in system and "`debt_to_equity_rank`" in system
    assert "Quality sets the stance" in system and "Valuation does not move the stance" in system


@pytest.mark.parametrize("variant", VARIANTS)
def test_interest_cover_basis_in_prompt(variant):
    system = system_prompt(variant)
    assert "EBIT basis" in system and "EBITDA" in system


def _quality_value_configs() -> list[Path]:
    out = []
    for p in sorted(RUNS.glob("*.yaml")):
        doc = yaml.safe_load(p.read_text())
        stages = doc.get("campaign", {}).get("stages", [])
        lenses = list(doc.get("panel", {}).get("lenses", [])) + [x for s in stages for x in s.get("lenses", [])]
        if "quality_value" in lenses:
            out.append(p)
    return out


@pytest.mark.parametrize("path", _quality_value_configs(), ids=lambda p: p.name)
def test_configs_set_fundamental_peer_screen(path):
    doc = yaml.safe_load(path.read_text())
    screen = doc["nodes"]["fundamental_peer_distribution"]["screen"]
    parsed = ListingScreen.model_validate(screen)  # YAML reads 3.0e8 as a string; pydantic coerces it
    assert parsed.countries and parsed.min_mcap_usd > 0 and parsed.min_adv_usd > 0
    if "campaign" in doc:
        assert screen == doc["campaign"]["population"]["params"]


# --- sector ranks rendered as one table beside the levels (TASK-190) ---


def _user_message(model: Scripted) -> str:
    return parts(model, UserPromptPart)


async def test_ranks_render_as_one_table_after_the_level_blocks(make_model):
    model = make_model(GOOD)
    await run_lens(model, **rank_inputs())
    user = _user_message(model)
    assert user.count("### Sector ranks") == 1
    assert user.index("### [valuation]") < user.index("### Sector ranks")
    assert "### [op_margin_mean_rank" not in user and "### [debt_to_equity_rank" not in user
    row = next(line for line in user.splitlines() if line.startswith("| op_margin_mean |"))
    assert "`profitability.op_margin_mean`" in row and "`op_margin_mean_rank`" in row
    assert "| 20% | 80% | 4 | 12 |" in row and "Industrials/Europe" in row
    assert sum(line.startswith("| ") for line in user.splitlines()) >= len(FUNDAMENTAL_PEER_FIELDS)


async def test_rank_row_for_a_non_input_level_and_a_null_percentile(make_model):
    model = make_model(GOOD)
    ranks = {**rank_inputs(), "revenue_cagr_3y_rank": rank_result("revenue_cagr_3y", None)}
    await run_lens(model, **ranks)
    row = next(l for l in _user_message(model).splitlines() if l.startswith("| revenue_cagr_3y |"))
    assert "not an input" in row and "n/a" in row and "no peers" in row and "`revenue_cagr_3y_rank`" in row


async def test_unavailable_rank_is_a_not_available_row_and_not_citable(make_model):
    model = make_model(GOOD)
    ranks = {**rank_inputs(), "roe_mean_rank": Absent(reason="peer node failed")}
    await run_lens(model, **ranks)
    row = next(l for l in _user_message(model).splitlines() if l.startswith("| roe_mean |"))
    assert "NOT AVAILABLE (peer node failed)" in row and "not citable" in row
    assert "`roe_mean_rank`" not in row


async def test_no_rank_inputs_means_no_table_and_depth_note_stays_last(make_model):
    model = make_model(GOOD)
    await run_lens(model, periods=4)
    user = _user_message(model)
    assert "### Sector ranks" not in user
    assert user.rindex("## Input depth") > user.rindex("### [")


async def test_depth_note_follows_the_rank_table(make_model):
    model = make_model(GOOD)
    await run_lens(model, **rank_inputs())
    user = _user_message(model)
    assert user.index("### Sector ranks") < user.index("## Input depth")


async def test_rank_cite_suffix_still_hinted_by_the_guard_rail(make_model):
    bad = {**GOOD, "claims": [{**GOOD["claims"][0], "cites": ["op_margin_mean_rank.percentile.x"]}]}
    model = make_model(bad, GOOD)
    v = await run_lens(model, **rank_inputs())
    assert v.status == "ok"
    retry = "\n".join(
        str(p.content) for m in model.calls[1] for p in m.parts if hasattr(p, "content")  # pyright: ignore[reportAttributeAccessIssue]
    )
    assert "cite 'op_margin_mean_rank.percentile'" in retry


@pytest.mark.parametrize("variant", ["default", "buffett_persona", "cross_statement"])
def test_template_says_not_a_shortfall_note_does_not_lower_conviction(variant):
    prompt = bound(QualityValue(profile="test", variant=variant))._system_prompt()
    assert 'marked "not a shortfall"' in prompt and "does not lower it" in prompt


PROMPT_SHA256 = {
    "default": "e7aaba66c230313e0bb420d04645e7d799e9578e562da54bc01ac41fc4f203c3",
    "buffett_persona": "0392dc8346a8dc8ade42a218fe5c6d84a4c24c1b9b83fd5a7b557a3ffafd545f",
    "cross_statement": "6f5fc87004f5e01a2e99c40498a46fdc2246fd4f65f70b02088e86e9305d7919",
}


@pytest.mark.parametrize("variant", VARIANTS)
def test_rendered_prompt_is_unchanged_by_threshold_constants(variant):
    """Rendering the flag cut-offs from constants keeps the prompt byte-identical, so memo keys do not move."""
    import hashlib

    assert hashlib.sha256(system_prompt(variant).encode()).hexdigest() == PROMPT_SHA256[variant]


@pytest.mark.parametrize("variant", VARIANTS)
def test_system_prompt_override_matches_base_assembly(variant, tmp_path, monkeypatch):
    """Drift guard: the override's copied assembly equals the base `AINode._system_prompt` on the same template.

    The template's cut-off placeholders are replaced by the constants as text, so the base can render it
    unaided; if the base gains a rule the override misses, the two differ.
    """
    from alpha_nodes.lenses import quality_value as qv
    from lensgraph.ai import AINode

    lens = bound(QualityValue(profile="test", variant=variant))
    text = lens._template_path().read_text()
    for name, value in {
        "interest_cover_min": f"{qv.INTEREST_COVER_MIN:g}",
        "loss_years_min": f"{qv.LOSS_YEARS_MAX + 1:g}",
        "fcf_conversion_min": f"{qv.FCF_CONVERSION_MIN:g}",
        "dilution_max_pct": f"{qv.DILUTION_THRESHOLD:.0%}",
    }.items():
        text = text.replace("{{ " + name + " }}", value)
    assert "{{ interest_cover_min" not in text
    path = tmp_path / "template.md.j2"
    path.write_text(text)
    monkeypatch.setattr(QualityValue, "_template_path", lambda self: path)
    assert AINode._system_prompt(lens) == lens._system_prompt()
