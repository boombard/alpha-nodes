"""FinanceReviewer: registration, neutral prompt, guard rails and the debug_review run config."""

import asyncio
from pathlib import Path
from typing import Any

import pytest
from alpha_nodes.metrics import CashGenerationResult
from alpha_nodes.registry import build_registry
from alpha_nodes.review import FinanceReviewer
from lensgraph import AssessmentBrief, Dossier, DossierReview
from lensgraph.aggregate import ShrunkMeanAggregator
from lensgraph.campaign import CampaignConfig
from lensgraph.config import RunConfig
from lensgraph.node import NodeContext
from lensgraph.review import REVIEW_CITE_RULE
from lensgraph.types import CandidateRef
from lensgraph.verdict import Claim, Flag, LensVerdict, Provenance
from pydantic_ai.messages import SystemPromptPart, UserPromptPart

from .ai_lens_helpers import Scripted, parts, registry_for, window

pytestmark = pytest.mark.usefixtures("forbid_real_model_requests")

RUNS = Path(__file__).resolve().parents[3] / "runs"
BRIEF = AssessmentBrief(
    purpose="Screen listed equities for a long-only private portfolio",
    horizon="3-5 years",
    priorities=["capital preservation", "balance-sheet resilience"],
    out_of_scope=["short-term trading signals"],
)
GOOD: dict[str, Any] = {
    "summary": "Solid balance sheet; valuation evidence is thin.",
    "fit": [
        {
            "text": "Debt is low",
            "cites": ["verdict.quality_value.claim[0]"],
            "priority": "balance-sheet resilience",
        }
    ],
    "gaps": [{"text": "No view on downside risk", "cites": ["verdict.price_behaviour"]}],
    "flags": [],
}


def _verdict(lens: str) -> LensVerdict:
    return LensVerdict(
        lens=lens,
        status="ok",
        stance=1,
        conviction="medium",
        stance_mean=1.0,
        coverage=1.0,
        claims=[Claim(text="Debt is low", direction=1, cites=["balance_sheet.debt_to_equity"])],
        flags=[Flag(severity="info", code="thin_history", text="t", cites=["balance_sheet.debt_to_equity"])],
        provenance=Provenance(lens_version="v"),
    )


@pytest.fixture
def dossier() -> Dossier:
    lenses = ["quality_value", "price_vs_fundamentals", "price_behaviour"]
    return ShrunkMeanAggregator().combine(CandidateRef(id="AAPL"), [_verdict(n) for n in lenses])


def _bound(**params: Any) -> FinanceReviewer:
    """A reviewer bound as `build_plan` would: dossier plus the cash-generation evidence."""
    node = FinanceReviewer(**{"brief": BRIEF, "profile": "test", **params})
    node.bind_upstream({"dossier": Dossier, "cash_generation": CashGenerationResult})
    return node


def _review(model: Scripted, dossier: Dossier, **params: Any) -> DossierReview:
    node = _bound(**params)
    ctx = NodeContext(
        run_id="r",
        candidate=CandidateRef(id="AAPL"),
        services={"profiles": registry_for(model)},
        input_hashes={"dossier": "h"},
    )
    return asyncio.run(node.run(ctx, dossier=dossier))


def test_finance_reviewer_registered():
    assert build_registry().get("finance_reviewer") is FinanceReviewer


def test_finance_reviewer_prompt_is_neutral():
    system = _bound()._system_prompt()
    for priority in BRIEF.priorities:
        assert priority in system
    assert "brief_conflict" in system and "evidence_gap" in system
    for name in ("buffett", "graham", "munger", "lynch", "greenblatt", "morningstar", "simply wall"):
        assert name not in system.lower()
    assert system.index(REVIEW_CITE_RULE) < system.index("## Data dictionary")  # evidence glossary follows the rule
    template = FinanceReviewer.prompt.read_text()
    assert "square brackets" not in template and "[verdict" not in template


def test_finance_reviewer_ok_with_brief(dossier):
    model = Scripted(GOOD)
    review = _review(model, dossier)
    assert review.provenance.attempts == 1
    assert review.fit[0].cites == ["verdict.quality_value.claim[0]"]
    system = parts(model, SystemPromptPart)
    assert BRIEF.purpose in system
    assert "stance" in parts(model, UserPromptPart)


def test_finance_reviewer_bracket_id_retried(dossier):
    bad = {**GOOD, "fit": [{"text": "x", "cites": ["[verdict.quality_value]"]}]}
    review = _review(Scripted(bad, GOOD), dossier)
    assert review.provenance.attempts == 2
    assert len(review.provenance.rejections) == 1
    assert "[verdict.quality_value]" in review.provenance.rejections[0]


def test_debug_review_config_loads():
    config = RunConfig.from_yaml(RUNS / "debug_review.yaml")
    assert config.panel is not None
    assert config.panel.reviewer == "finance_reviewer"
    assert config.brief is not None and config.brief.priorities
    assert config.nodes["review"]["show_stances"] is False
    debug_ai = RunConfig.from_yaml(RUNS / "debug_ai.yaml")
    assert debug_ai.panel is not None
    assert config.candidates == debug_ai.candidates
    assert config.panel.lenses == debug_ai.panel.lenses


def _cash_generation() -> CashGenerationResult:
    return CashGenerationResult(
        **window(6), owner_earnings=1.0e9, fcf=9.0e8, fcf_conversion=0.9, share_count_cagr=0.045
    )


def test_review_cites_evidence_for_the_dilution_priority(dossier):
    """The reviewer sees `cash_generation.share_count_cagr` and may cite it in a `fit` point."""
    brief = BRIEF.model_copy(update={"priorities": [*BRIEF.priorities, "avoid heavy dilution"]})
    answer = {
        **GOOD,
        "fit": [
            {
                "text": "Share count grows 4.5%/yr",
                "cites": ["cash_generation.share_count_cagr"],
                "priority": "avoid heavy dilution",
            }
        ],
    }
    model = Scripted(answer)
    node = _bound(brief=brief)
    ctx = NodeContext(
        run_id="r",
        candidate=CandidateRef(id="AAPL"),
        services={"profiles": registry_for(model)},
        input_hashes={"dossier": "h"},
    )
    review = asyncio.run(node.run(ctx, dossier=dossier, cash_generation=_cash_generation()))
    assert review.fit[0].cites == ["cash_generation.share_count_cagr"]
    assert review.provenance.attempts == 1
    user = parts(model, UserPromptPart)
    assert "### [cash_generation.share_count_cagr]" in user and "4.5%" in user
    assert "share_count_cagr" in parts(model, SystemPromptPart)  # the data dictionary


def test_run_configs_give_the_reviewer_cash_generation():
    debug = RunConfig.from_yaml(RUNS / "debug_review.yaml")
    assert debug.panel is not None and "cash_generation" in debug.panel.reviewer_evidence
    demo = CampaignConfig.from_yaml(RUNS / "m8_demo.yaml")
    assert demo.campaign.review is not None
    assert "cash_generation" in demo.campaign.review.evidence
