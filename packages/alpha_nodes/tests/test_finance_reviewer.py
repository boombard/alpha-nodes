"""FinanceReviewer: registration, neutral prompt, guard rails and the debug_review run config."""

import asyncio
from pathlib import Path
from typing import Any

import pytest
from alpha_nodes.registry import build_registry
from alpha_nodes.review import FinanceReviewer
from lensgraph import AssessmentBrief, Dossier, DossierReview
from lensgraph.aggregate import ShrunkMeanAggregator
from lensgraph.config import RunConfig
from lensgraph.node import NodeContext
from lensgraph.review import REVIEW_CITE_RULE
from lensgraph.types import CandidateRef
from lensgraph.verdict import Claim, Flag, LensVerdict, Provenance
from pydantic_ai.messages import SystemPromptPart, UserPromptPart

from .ai_lens_helpers import Scripted, parts, registry_for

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


def _review(model: Scripted, dossier: Dossier, **params: Any) -> DossierReview:
    node = FinanceReviewer(brief=BRIEF, profile="test", **params)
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
    system = FinanceReviewer(brief=BRIEF)._system_prompt()
    for priority in BRIEF.priorities:
        assert priority in system
    assert "brief_conflict" in system and "evidence_gap" in system
    for name in ("buffett", "graham", "munger", "lynch", "greenblatt", "morningstar", "simply wall"):
        assert name not in system.lower()
    assert system.endswith(REVIEW_CITE_RULE)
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
