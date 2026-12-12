"""FinanceReviewer: registration, neutral prompt, guard rails and the debug_review run config."""

import asyncio
from pathlib import Path
from typing import Any

import pytest
import yaml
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


def _bound(**params: Any) -> FinanceReviewer:
    """A reviewer bound as `build_plan` would: the dossier only (finance runs have no evidence nodes)."""
    node = FinanceReviewer(**{"brief": BRIEF, "profile": "test", **params})
    node.bind_upstream({"dossier": Dossier})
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
    assert all(code in system for code in ("brief_conflict", "evidence_gap", "lens_disagreement"))
    for name in ("buffett", "graham", "munger", "lynch", "greenblatt", "morningstar", "simply wall"):
        assert name not in system.lower()
    assert system.rstrip().endswith(REVIEW_CITE_RULE)  # no evidence glossary follows the cite rule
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


def test_prompt_is_about_comparing_lenses_not_evidence():
    system = _bound()._system_prompt()
    assert "compare" in system.lower()
    assert "contradict" in system  # the lens_disagreement definition
    assert "not a rejection" in system
    assert "evidence values" not in system and "data dictionary" not in system.lower()


def test_reviewer_prompt_limits_lens_disagreement():
    """The flag needs two different lenses with opposite-sign stances or contradicting claims; two exclusions."""
    system = _bound()._system_prompt()
    bullet = next(line for line in system.splitlines() if "Raise `lens_disagreement`" in line)
    assert "two different lenses" in bullet
    assert "opposite signs" in bullet and "directly contradicts" in bullet
    assert "inside one lens" in bullet  # exclusion 1: within-lens tension
    assert "conviction" in bullet and "emphasis" in bullet  # exclusion 2: agreement in direction
    assert "summary" in bullet  # excluded cases go in the summary
    assert "different ways" not in system


def test_user_message_shows_stances_and_convictions(dossier):
    model = Scripted(GOOD)
    _review(model, dossier)
    user = parts(model, UserPromptPart)
    assert '"stance": 1' in user and '"conviction": "medium"' in user and "overall_stance" in user


def test_debug_review_config_loads():
    config = RunConfig.from_yaml(RUNS / "debug_review.yaml")
    live = CampaignConfig.from_yaml(RUNS / "live_full.yaml")
    assert config.panel is not None
    assert config.panel.reviewer == "finance_reviewer"
    assert config.brief == live.brief and config.brief is not None
    assert config.brief.priorities == []  # no priorities by default (design/finance/lenses.md, reviewer)
    campaign_lenses = {lens for stage in live.campaign.stages for lens in stage.lenses}
    assert set(config.panel.lenses) == campaign_lenses
    assert 4 <= len(config.candidates) <= 5
    assert config.sources == live.sources
    assert {k: v for k, v in live.nodes.items() if k != "review"} == config.nodes


@pytest.mark.parametrize("name", ["debug_review", "live_full", "m8_demo", "m7_universe"])
def test_finance_configs_have_no_reviewer_evidence_and_show_stances(name):
    raw = yaml.safe_load((RUNS / f"{name}.yaml").read_text())
    assert "show_stances" not in raw.get("nodes", {}).get("review", {})
    assert "reviewer_evidence" not in raw.get("panel", {})
    review = raw.get("campaign", {}).get("review")
    if review is not None:
        assert "evidence" not in review
        assert review["reject_on_flags"] == ["brief_conflict"]  # only brief_conflict rejects


def test_prompt_without_priorities_only_compares_lenses():
    """A brief with no priorities (the shipped default) drops fit, priority wording and brief_conflict."""
    system = _bound(brief=BRIEF.model_copy(update={"priorities": []}))._system_prompt()
    assert BRIEF.purpose in system and "3-5 years" in system
    assert "Priorities:" not in system and "priority" not in system
    assert "brief_conflict" not in system
    assert "Leave `fit` empty" in system
    assert "evidence_gap" in system and "lens_disagreement" in system
