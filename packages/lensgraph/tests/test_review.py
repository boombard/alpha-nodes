"""DossierReviewer: citables, guard rails, brief handling, caching and panel wiring."""

import re
from pathlib import Path
from typing import Annotated, Any, ClassVar

import pytest
from lensgraph import AssessmentBrief, Dossier, DossierReview, Panel, RunSpec, run
from lensgraph.aggregate import ShrunkMeanAggregator
from lensgraph.ai import PROMPT_DUMP_SERVICE
from lensgraph.glossary import GlossaryError
from lensgraph.llm import LLMProfile, ProfileRegistry
from lensgraph.node import CalcNode, NodeContext
from lensgraph.panel import panel_registry
from lensgraph.plan import NodeKey
from lensgraph.review import REVIEW_CITE_RULE, render_review_context, review_citables
from lensgraph.types import CandidateRef
from lensgraph.units import NUMBER
from lensgraph.verdict import Claim, Flag, LensVerdict, Provenance
from pydantic import BaseModel
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelRequest, SystemPromptPart, UserPromptPart
from toy.registry import build_registry, build_services
from toy.reviewer import ToyReviewer

BRIEF = AssessmentBrief(purpose="Pick strains for a pilot", priorities=["speed", "safety"])
GOOD: dict[str, Any] = {
    "summary": "Fast and safe.",
    "fit": [{"text": "fast", "cites": ["verdict.growth"], "priority": "speed"}],
    "gaps": [{"text": "no tox data", "cites": ["verdict.safety.claim[0]"]}],
    "flags": [],
}


def _verdict(lens: str, status: str = "ok") -> LensVerdict:
    ok = status == "ok"
    return LensVerdict(
        lens=lens,
        status=status,  # type: ignore[arg-type]
        stance=1 if ok else None,
        conviction="high" if ok else None,
        stance_mean=1.0 if ok else None,
        coverage=1.0 if ok else 0.0,
        claims=[Claim(text="a", direction=1, cites=["x"]), Claim(text="b", direction=-1, cites=["y"])]
        if ok
        else [],
        flags=[Flag(severity="warn", code="tox_signal", text="t", cites=["x"])] if ok else [],
        error=None if ok else "boom",
        provenance=Provenance(lens_version="v"),
    )


@pytest.fixture
def dossier() -> Dossier:
    return ShrunkMeanAggregator().combine(
        CandidateRef(id="S1"), [_verdict("growth"), _verdict("safety")]
    )


@pytest.fixture
def ctx(scripted_profiles) -> Any:
    def make(*payloads: dict[str, Any]) -> NodeContext:
        return NodeContext(
            run_id="r",
            candidate=CandidateRef(id="S1"),
            services={"profiles": scripted_profiles(*payloads)},
            input_hashes={"dossier": "h"},
        )

    return make


def _review(ctx_, dossier, brief: AssessmentBrief | None = BRIEF, **params) -> DossierReview:
    import asyncio

    node = ToyReviewer(brief=brief, profile="test", **params)
    return asyncio.run(node.run(ctx_, dossier=dossier))


def test_review_citables_from_dossier(dossier):
    assert review_citables(dossier) == {
        "verdict.growth",
        "verdict.growth.claim[0]",
        "verdict.growth.claim[1]",
        "flag.growth.tox_signal",
        "verdict.safety",
        "verdict.safety.claim[0]",
        "verdict.safety.claim[1]",
        "flag.safety.tox_signal",
    }


def test_review_ok_becomes_dossier_review_with_provenance(ctx, dossier):
    review = _review(ctx(GOOD), dossier)
    assert review.summary == "Fast and safe."
    assert review.fit[0].priority == "speed"
    assert review.provenance.lens_version == ToyReviewer.code_version()
    assert review.provenance.input_hashes == {"dossier": "h"}
    assert review.provenance.prompt_hash and review.provenance.model
    assert review.provenance.attempts == 1


def test_unknown_cite_retried_then_ok(scripted_profiles, dossier):
    bad = {**GOOD, "fit": [{"text": "x", "cites": ["verdict.nope"]}]}
    profiles = scripted_profiles(bad, GOOD)
    context = NodeContext(run_id="r", candidate=None, services={"profiles": profiles})
    review = _review(context, dossier)
    assert review.provenance.attempts == 2


def test_unknown_flag_code_rejected(ctx, dossier):
    bad = {**GOOD, "flags": [{"severity": "warn", "code": "made_up", "text": "t"}]}
    with pytest.raises(UnexpectedModelBehavior):
        _review(ctx(bad), dossier)


def test_lens_disagreement_is_a_core_flag_code(ctx, dossier):
    assert "lens_disagreement" in ToyReviewer.flag_codes
    flag = {"severity": "warn", "code": "lens_disagreement", "text": "differ", "cites": ["verdict.growth"]}
    assert _review(ctx({**GOOD, "flags": [flag]}), dossier).flags[0].code == "lens_disagreement"


def test_unknown_priority_retried(ctx, dossier):
    bad = {**GOOD, "fit": [{"text": "x", "cites": ["verdict.growth"], "priority": "cost"}]}
    with pytest.raises(UnexpectedModelBehavior, match="priority"):
        _review(ctx(bad), dossier)


def test_fit_without_brief_rejected(ctx, dossier):
    with pytest.raises(UnexpectedModelBehavior, match="no brief"):
        _review(ctx(GOOD), dossier, brief=None)


def test_no_brief_summary_only_ok(ctx, dossier):
    review = _review(ctx({**GOOD, "fit": []}), dossier, brief=None)
    assert review.fit == []


def test_show_stances_false_hides_stances(dossier):
    shown = render_review_context(dossier)
    hidden = render_review_context(dossier, show_stances=False)
    assert "stance" in shown
    assert "stance" not in hidden and "direction" not in hidden
    assert "claim[0]" in hidden and "tox_signal" in hidden and "coverage" in hidden


def test_brief_in_system_prompt_dossier_in_user_message(scripted_model, dossier):
    model = scripted_model(GOOD)
    profiles = ProfileRegistry(
        {"test": LLMProfile(name="test", model="test")}, model_overrides={"test": model}
    )
    context = NodeContext(run_id="r", candidate=None, services={"profiles": profiles})
    _review(context, dossier)
    parts = [p for m in model.calls[0] if isinstance(m, ModelRequest) for p in m.parts]
    system = next(str(p.content) for p in parts if isinstance(p, SystemPromptPart))
    user = next(str(p.content) for p in parts if isinstance(p, UserPromptPart))
    assert "Pick strains for a pilot" in system and "Pick strains" not in user
    assert "verdict.growth" in user


def test_review_prompt_dump_per_candidate(scripted_profiles, dossier, tmp_path):
    context = NodeContext(
        run_id="r",
        candidate=CandidateRef(id="S1"),
        services={"profiles": scripted_profiles(GOOD), PROMPT_DUMP_SERVICE: tmp_path},
    )
    _review(context, dossier)
    stem = tmp_path / ToyReviewer.name
    assert "Pick strains for a pilot" in (stem / "S1.system.md").read_text()
    assert "verdict.growth" in (stem / "S1.user.md").read_text()
    assert {p.name for p in stem.iterdir()} == {
        f"S1.{s}" for s in ("system.md", "user.md", "schema.json", "output.json")
    }


def test_no_stance_or_score_in_output_schema():
    assert {"stance", "score", "overall_stance"}.isdisjoint(DossierReview.model_fields)


PANEL = Panel(lenses=["growth_lens", "safety_lens"], reviewer="toy_reviewer")


@pytest.fixture
def wired():
    return panel_registry(PANEL, build_registry())


def _run_panel(wired, candidates, store, brief: dict[str, Any] | None) -> Any:
    spec = RunSpec(
        panel=PANEL,
        candidates=candidates,
        targets=PANEL.targets(),
        nodes={
            "safety_lens": {"profile": "test"},
            "review": {"profile": "test", "brief": brief},
        },
    )
    return run(spec, wired, store=store, services=build_services())


def test_reviewer_wired_by_panel(wired, toy_candidates, store_location):
    assert PANEL.targets() == ["dossier", "review"]
    result = _run_panel(wired, toy_candidates, store_location, BRIEF.model_dump())
    for cand in ("S1", "S2", "S3"):
        review = result.values[NodeKey(name="review", candidate=cand)]
        assert isinstance(review, DossierReview)


def test_brief_change_invalidates_review_only(wired, toy_candidates, store_location):
    s1 = toy_candidates[:1]
    _run_panel(wired, s1, store_location, BRIEF.model_dump())
    second = _run_panel(wired, s1, store_location, {**BRIEF.model_dump(), "purpose": "Another aim"})
    hit = {k.name: r.cache_hit for k, r in second.results.items() if r.status == "ok"}
    assert hit["review"] is False
    assert hit["dossier"] and hit["growth_lens"] and hit["safety_lens"]


def test_panel_without_reviewer_has_only_aggregator_target():
    assert Panel(lenses=["a"]).targets() == ["dossier"]


def test_panel_reviewer_must_be_a_dossier_reviewer():
    from lensgraph.graph import GraphError

    panel = Panel(lenses=["growth_lens", "safety_lens"], reviewer="growth_lens")
    with pytest.raises(GraphError, match="growth_lens.*GrowthLens"):
        panel_registry(panel, build_registry())


def test_review_cite_rule_in_system_prompt():
    system = ToyReviewer(brief=BRIEF)._system_prompt()
    assert system.endswith(REVIEW_CITE_RULE)
    for needle in ("verdict.<lens>", "claim[<i>]", "flag.<lens>.<code>", "never invent"):
        assert needle in REVIEW_CITE_RULE


def test_review_context_shows_ids_as_cited(dossier):
    """Each block heading is `### [id]`, with the id exactly as `review_citables` lists it."""
    headings = set(re.findall(r"^### \[(.+)\]$", render_review_context(dossier), flags=re.MULTILINE))
    assert headings == review_citables(dossier)


# --- reviewer evidence: configured nodes read next to the dossier (design/core/review.md, post-panel review) ---

TOY_GLOSSARY = Path(__file__).parent / "toy" / "glossary"


class GrowthResult(BaseModel):
    """Evidence contract; the toy glossary claims both fields."""

    rate: Annotated[float, NUMBER]
    doubling_hours: Annotated[float | None, NUMBER] = None


class GrowthResultNode(CalcNode):
    """Evidence node; `fail` makes it raise, `rate` is a param so a run can change its value."""

    name: ClassVar[str] = "growth_result"
    output: ClassVar[Any] = GrowthResult
    rate: float = 0.2
    fail: bool = False

    def run(self, ctx: NodeContext) -> GrowthResult:
        if self.fail:
            raise RuntimeError("calc failed")
        return GrowthResult(rate=self.rate, doubling_hours=3.5)


class EvidenceReviewer(ToyReviewer):
    """Toy reviewer with a glossary; the panel supplies the evidence inputs."""

    name: ClassVar[str] = "evidence_reviewer"
    glossary: ClassVar[Path | None] = TOY_GLOSSARY


EVIDENCE_PANEL = Panel(
    lenses=["growth_lens", "safety_lens"], reviewer="evidence_reviewer", reviewer_evidence=["growth_result"]
)
CITES_EVIDENCE = {**GOOD, "fit": [{"text": "r", "cites": ["growth_result.rate"], "priority": "speed"}]}


@pytest.fixture
def evidence_registry():
    registry = build_registry()
    registry.register(GrowthResultNode)
    registry.register(EvidenceReviewer)
    return panel_registry(EVIDENCE_PANEL, registry)


def _bound_reviewer(evidence_registry) -> Any:
    node = evidence_registry.get("review")(brief=BRIEF, profile="test")
    node.bind_upstream({"dossier": Dossier, "growth_result": GrowthResult})
    return node


def _evidence_run(evidence_registry, store, candidates, **params) -> Any:
    spec = RunSpec(
        panel=EVIDENCE_PANEL,
        candidates=candidates,
        targets=EVIDENCE_PANEL.targets(),
        nodes={
            "safety_lens": {"profile": "test"},
            "review": {"profile": "test", "brief": BRIEF.model_dump()},
            "growth_result": params,
        },
    )
    return run(spec, evidence_registry, store=store, services=build_services())


def test_panel_wires_evidence_as_optional_inputs_of_review(evidence_registry):
    review = evidence_registry.get("review")
    assert review.optional_inputs == {"growth_result": "growth_result"}
    assert review.inputs == {"dossier": "dossier"}
    assert Panel(lenses=["a"]).reviewer_evidence == []


def test_evidence_blocks_rendered_with_ids_and_citable(evidence_registry, dossier, scripted_profiles):
    node = _bound_reviewer(evidence_registry)
    profiles = scripted_profiles(CITES_EVIDENCE)
    context = NodeContext(run_id="r", candidate=None, services={"profiles": profiles})
    import asyncio

    review = asyncio.run(node.run(context, dossier=dossier, growth_result=GrowthResult(rate=0.2)))
    assert review.fit[0].cites == ["growth_result.rate"]
    parts = [p for m in profiles.model_for("test").calls[0] if isinstance(m, ModelRequest) for p in m.parts]
    user = next(str(p.content) for p in parts if isinstance(p, UserPromptPart))
    assert "### [growth_result.rate]" in user and "### [verdict.growth]" in user


def test_unknown_evidence_cite_retried(evidence_registry, dossier, scripted_profiles):
    node = _bound_reviewer(evidence_registry)
    bad = {**GOOD, "fit": [{"text": "x", "cites": ["growth_result.nope"]}]}
    context = NodeContext(run_id="r", candidate=None, services={"profiles": scripted_profiles(bad, GOOD)})
    import asyncio

    review = asyncio.run(node.run(context, dossier=dossier, growth_result=GrowthResult(rate=0.2)))
    assert review.provenance.attempts == 2


def test_cite_rule_names_evidence_ids():
    assert "<input>.<field>" in REVIEW_CITE_RULE


def test_absent_evidence_is_unavailable_and_not_citable(evidence_registry, dossier, scripted_profiles):
    from lensgraph.types import Absent

    node = _bound_reviewer(evidence_registry)
    profiles = scripted_profiles(CITES_EVIDENCE, GOOD)
    context = NodeContext(run_id="r", candidate=None, services={"profiles": profiles})
    import asyncio

    review = asyncio.run(node.run(context, dossier=dossier, growth_result=Absent(reason="boom")))
    assert review.provenance.attempts == 2  # the first answer cited the unavailable evidence
    parts = [p for m in profiles.model_for("test").calls[0] if isinstance(m, ModelRequest) for p in m.parts]
    user = next(str(p.content) for p in parts if isinstance(p, UserPromptPart))
    assert "growth_result: NOT AVAILABLE" in user


def test_failed_evidence_node_leaves_review_running(evidence_registry, toy_candidates, tmp_path, store_location):
    result = _evidence_run(evidence_registry, store_location, toy_candidates[:1], fail=True)
    assert isinstance(result.values[NodeKey(name="review", candidate="S1")], DossierReview)


def test_evidence_value_is_in_the_review_memo_key(evidence_registry, toy_candidates, tmp_path, store_location):
    s1 = toy_candidates[:1]
    _evidence_run(evidence_registry, store_location, s1, rate=0.2)
    same = _evidence_run(evidence_registry, store_location, s1, rate=0.2)
    changed = _evidence_run(evidence_registry, store_location, s1, rate=0.3)
    assert {k.name: r.cache_hit for k, r in same.results.items() if r.status == "ok"}["review"] is True
    hit = {k.name: r.cache_hit for k, r in changed.results.items() if r.status == "ok"}
    assert hit["review"] is False and hit["dossier"] is True


def test_dictionary_lists_evidence_glossary_terms(evidence_registry):
    system = _bound_reviewer(evidence_registry)._system_prompt()
    assert "## Data dictionary" in system
    assert "growth_result.rate" in system and "Growth rate" in system
    assert system.index("## Data dictionary") > system.index("Rules:")


def test_uncovered_evidence_field_fails_binding(evidence_registry):
    class Other(BaseModel):
        zzz: Annotated[float, NUMBER]

    node = evidence_registry.get("review")(brief=BRIEF, profile="test")
    with pytest.raises(GlossaryError, match="zzz"):
        node.bind_upstream({"dossier": Dossier, "growth_result": Other})


def test_unbound_glossary_reviewer_refuses_to_run(dossier, scripted_profiles):
    node = EvidenceReviewer(brief=BRIEF, profile="test")
    with pytest.raises(GlossaryError, match="not bound"):
        node._system_prompt()
