"""AINode: prompt assembly, the citation guard rail, retries, memoization and provenance."""

import json
import shutil
from pathlib import Path
from typing import Annotated, Any, ClassVar

import pandas as pd
import pandera.pandas as pa
import pytest
from lensgraph import RunSpec, run
from lensgraph.ai import (
    CITE_RULE,
    DATA_LIMIT_RULE,
    PROMPT_DUMP_SERVICE,
    AIAssessmentOut,
    AINode,
    _cite_hint,
    data_limit_hit,
    guard_rail,
)
from lensgraph.citations import citable_ids
from lensgraph.glossary import GlossaryError
from lensgraph.graph import build_plan
from lensgraph.lens import DepthRequirement
from lensgraph.llm import DEFAULT_PROFILES, LLMProfile, ProfileRegistry
from lensgraph.node import CalcNode, FetchNode, NodeContext
from lensgraph.plan import NodeKey, RunResult
from lensgraph.sources import DatasetFetch
from lensgraph.units import NUMBER
from lensgraph.verdict import Claim, LensVerdict
from pandera.typing import Series
from pydantic import BaseModel
from pydantic_ai import ModelRetry
from pydantic_ai.messages import ModelRequest, SystemPromptPart, ToolReturnPart, UserPromptPart
from toy.nodes import ToxNote
from toy.registry import build_registry
from toy.safety_lens import SafetyLens

GOOD: dict[str, Any] = {
    "status": "ok",
    "stance": 1,
    "conviction": "medium",
    "claims": [
        {"text": "grows steadily", "direction": 1, "cites": ["growth_rate", "tox_notes[S1-n1]"]}
    ],
    "flags": [],
}


def _with(**changes: Any) -> dict[str, Any]:
    return {**GOOD, **changes}


def _bad_cite(cite: str) -> dict[str, Any]:
    return _with(claims=[{"text": "x", "direction": 1, "cites": [cite]}])


def _run(
    registry, candidates, services, profiles, store, prompt_dump: Path | None = None, **node_params
) -> RunResult:
    spec = RunSpec(
        targets=["safety_lens"],
        candidates=candidates,
        nodes={"safety_lens": {"profile": "test", **node_params}},
    )
    services = {**services, "profiles": profiles}
    if prompt_dump is not None:
        services[PROMPT_DUMP_SERVICE] = prompt_dump
    return run(spec, registry, store=store, services=services)


def _key(candidate: str, name: str = "safety_lens") -> NodeKey:
    return NodeKey(name=name, candidate=candidate)


def _text_parts(messages, part_type) -> list[str]:
    return [
        str(p.content)  # pyright: ignore[reportAttributeAccessIssue]
        for m in messages
        if isinstance(m, ModelRequest)
        for p in m.parts
        if isinstance(p, part_type)
    ]


@pytest.fixture
def s1(toy_candidates):
    return toy_candidates[:1]


def test_ok_answer_becomes_verdict_with_provenance(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    profiles = scripted_profiles(GOOD, settings={"thinking": "low"})
    result = _run(ai_registry, s1, toy_services, profiles, store_location)
    verdict = result.values[_key("S1")]
    assert isinstance(verdict, LensVerdict) and verdict.status == "ok"
    assert (verdict.stance, verdict.conviction, verdict.stance_mean) == (1, "medium", 1.0)
    assert verdict.stance_spread is None
    prov = verdict.provenance
    assert prov.model  # the model label is recorded
    assert prov.model_settings == {"thinking": "low"}
    assert prov.variant == "default" and prov.prompt_hash
    assert prov.attempts == 1
    assert prov.input_tokens > 0 and prov.output_tokens > 0


def test_system_prompt_is_static_and_user_prompt_carries_context(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    profiles = scripted_profiles(GOOD)
    _run(ai_registry, s1, toy_services, profiles, store_location)
    messages = profiles.model_for("test").calls[0]
    system = "\n".join(_text_parts(messages, SystemPromptPart))
    user = "\n".join(_text_parts(messages, UserPromptPart))
    assert "tox_signal" in system and "safety" in system
    assert "S1" not in system  # candidate-specific content stays out of the cacheable prefix
    assert "### [growth_rate]" in user and "### [tox_notes[S1-n1]]" in user
    assert "tox_notes: 1 of 3 desired items" in user


def test_prompt_dump_writes_exactly_what_the_model_saw(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    profiles = scripted_profiles(GOOD)
    dump_dir = tmp_path / "dump"
    _run(ai_registry, s1, toy_services, profiles, store_location, prompt_dump=dump_dir)
    messages = profiles.model_for("test").calls[0]
    stem = dump_dir / "safety_lens"
    assert (stem / "S1.system.md").read_text() == "\n".join(_text_parts(messages, SystemPromptPart))
    assert (stem / "S1.user.md").read_text() == "\n".join(_text_parts(messages, UserPromptPart))
    schema = json.loads((stem / "S1.schema.json").read_text())
    assert {"status", "claims"} <= set(schema["properties"])
    assert json.loads((stem / "S1.output.json").read_text())["stance"] == GOOD["stance"]


def test_prompt_dump_changes_no_cache_key(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    _run(ai_registry, s1, toy_services, scripted_profiles(GOOD), store_location)
    result = _run(
        ai_registry, s1, toy_services, scripted_profiles(GOOD), store_location, prompt_dump=tmp_path / "d"
    )
    assert result.results[_key("S1")].cache_hit
    assert not (tmp_path / "d").exists()  # a memo hit makes no call, so dumps nothing


def test_no_prompt_dump_by_default(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    _run(ai_registry, s1, toy_services, scripted_profiles(GOOD), store_location)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["blobs"]


def test_first_answer_bad_citation_retried_then_ok(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    profiles = scripted_profiles(_bad_cite("made_up"), GOOD)
    result = _run(ai_registry, s1, toy_services, profiles, store_location)
    verdict = result.values[_key("S1")]
    assert verdict.provenance.attempts == 2
    valid = {"growth_rate", "tox_notes", "tox_notes[S1-n1]"}
    assert {c for claim in verdict.claims for c in claim.cites} <= valid


def test_retries_exhausted_fails_node(ai_registry, toy_candidates, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(_bad_cite("made_up"))
    result = _run(ai_registry, toy_candidates[:1], toy_services, profiles, store_location)
    node_result = result.results[_key("S1")]
    assert result.status == "ok"  # the run completes; the failure is data
    assert node_result.status == "failed"
    assert node_result.error is not None and "citation" in node_result.error.lower()


def test_citation_case_variant_rejected(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(_bad_cite("Growth_Rate"), GOOD)
    result = _run(ai_registry, s1, toy_services, profiles, store_location)
    assert result.values[_key("S1")].provenance.attempts == 2
    retry_text = "\n".join(_text_parts(profiles.model_for("test").calls[1], ToolReturnPart))
    assert "Unknown citation ids: ['Growth_Rate']" in retry_text
    assert "Valid ids:" in retry_text and "growth_rate" in retry_text


def test_unknown_flag_code_rejected(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    bad_flag = _with(flags=[{"severity": "warn", "code": "bogus", "text": "t", "cites": []}])
    ok_flag = _with(flags=[{"severity": "warn", "code": "tox_signal", "text": "t", "cites": ["growth_rate"]}])
    profiles = scripted_profiles(bad_flag, ok_flag)
    result = _run(ai_registry, s1, toy_services, profiles, store_location)
    verdict = result.values[_key("S1")]
    assert verdict.provenance.attempts == 2
    assert [f.code for f in verdict.flags if f.code != "thin_history"] == ["tox_signal"]


def test_ok_without_stance_or_conviction_retried(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    profiles = scripted_profiles(_with(stance=None), _with(conviction=None), GOOD)
    result = _run(ai_registry, s1, toy_services, profiles, store_location)
    assert result.values[_key("S1")].provenance.attempts == 3


def test_claim_without_cites_retried(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    no_cites = _with(claims=[{"text": "x", "direction": 1, "cites": []}])
    result = _run(ai_registry, s1, toy_services, scripted_profiles(no_cites, GOOD), store_location)
    assert result.values[_key("S1")].provenance.attempts == 2


def test_abstain_allowed_maps_to_abstained_verdict(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    abstain = {"status": "abstained", "abstain_reason": "too little evidence"}
    result = _run(ai_registry, s1, toy_services, scripted_profiles(abstain), store_location)
    verdict = result.values[_key("S1")]
    assert verdict.status == "abstained" and verdict.error == "too little evidence"
    assert verdict.stance is None and verdict.provenance.attempts == 1


def test_absent_optional_input_rendered_not_available_and_not_citable(
    ai_registry, toy_candidates, toy_services, scripted_profiles, tmp_path, store_location
):
    s2 = toy_candidates[1:2]  # S2 has no tox notes
    cites_empty = _bad_cite("tox_notes")
    cites_ok = _with(claims=[{"text": "x", "direction": 1, "cites": ["growth_rate"]}])
    profiles = scripted_profiles(cites_empty, cites_ok)
    result = _run(ai_registry, s2, toy_services, profiles, store_location, critical_inputs=[])
    verdict = result.values[_key("S2")]
    assert verdict.provenance.attempts == 2  # citing the unavailable input was rejected
    assert verdict.coverage < 1
    user = "\n".join(_text_parts(profiles.model_for("test").calls[0], UserPromptPart))
    assert "tox_notes: NOT AVAILABLE" in user


def test_profile_change_invalidates_ai_memo_only(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    _run(ai_registry, s1, toy_services, scripted_profiles(GOOD, settings={"a": 1}), store_location)
    again = _run(ai_registry, s1, toy_services, scripted_profiles(GOOD, settings={"a": 1}), store_location)
    assert again.results[_key("S1")].cache_hit
    changed = _run(ai_registry, s1, toy_services, scripted_profiles(GOOD, settings={"a": 2}), store_location)
    assert not changed.results[_key("S1")].cache_hit
    assert changed.results[_key("S1", "growth_rate")].cache_hit


def test_variant_changes_prompt_hash(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    default = _run(ai_registry, s1, toy_services, scripted_profiles(GOOD), store_location)
    strict = _run(ai_registry, s1, toy_services, scripted_profiles(GOOD), store_location, variant="strict")
    d, s = default.values[_key("S1")].provenance, strict.values[_key("S1")].provenance
    assert (d.variant, s.variant) == ("default", "strict")
    assert d.prompt_hash != s.prompt_hash
    assert not strict.results[_key("S1")].cache_hit


def test_prompted_output_mode_works(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(GOOD, output_mode="prompted")
    result = _run(ai_registry, s1, toy_services, profiles, store_location)
    assert result.values[_key("S1")].status == "ok"


def test_no_real_model_requests_allowed(
    ai_registry, s1, toy_services, tmp_path, monkeypatch: pytest.MonkeyPatch, store_location
):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    spec = RunSpec(targets=["safety_lens"], candidates=s1)  # default `dev` profile, no override
    result = run(spec, ai_registry, store=store_location, services=toy_services)
    node_result = result.results[_key("S1")]
    assert node_result.status == "failed"
    assert node_result.error is not None and "not allowed" in node_result.error.lower()


def test_output_schema_is_subset_of_verdict():
    assert set(AIAssessmentOut.model_fields) == {
        "status", "stance", "conviction", "claims", "flags", "data_notes", "abstain_reason"
    }


def test_unknown_variant_rejected_at_build_plan(ai_registry, s1):
    from lensgraph.graph import ParamsError, build_plan

    with pytest.raises(ParamsError, match="safety_lens"):
        build_plan(["safety_lens"], ai_registry, s1, node_params={"safety_lens": {"variant": "strcit"}})
    build_plan(["safety_lens"], ai_registry, s1, node_params={"safety_lens": {"variant": "strict"}})


def test_request_limit_below_retries_fails_node_with_usage_limit_error(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    from lensgraph.llm import UsageCaps

    profiles = scripted_profiles(
        _bad_cite("made_up"), max_retries=5, usage_limits=UsageCaps(request_limit=2)
    )
    result = _run(ai_registry, s1, toy_services, profiles, store_location)
    node_result = result.results[_key("S1")]
    assert result.status == "ok"
    assert node_result.status == "failed"
    assert node_result.error is not None and "request_limit" in node_result.error
    assert len(profiles.model_for("test").calls) == 2  # stopped by the ceiling, not retries


def test_ai_lens_abstains_without_model_call(ai_registry, toy_candidates, toy_services, tmp_path, store_location):
    from lensgraph.llm import LLMProfile, ProfileRegistry
    from pydantic_ai.models.function import FunctionModel

    def boom(messages, info):
        pytest.fail("model must not be called when a critical input is absent")

    profile = LLMProfile(name="test", model="test")
    profiles = ProfileRegistry({"test": profile}, model_overrides={"test": FunctionModel(boom)})
    result = _run(ai_registry, toy_candidates[1:2], toy_services, profiles, store_location)  # S2: no tox notes
    verdict = result.values[_key("S2")]
    assert isinstance(verdict, LensVerdict)
    assert verdict.status == "abstained"
    assert verdict.error == "critical input 'tox_notes' unavailable"
    assert verdict.provenance.model is None


TOY_GLOSSARY = Path(__file__).parent / "toy" / "glossary"


class GrowthResult(BaseModel):
    """Output contract of the test calc node; the toy glossary claims both fields."""

    rate: Annotated[float, NUMBER]
    doubling_hours: Annotated[float | None, NUMBER] = None


class GrowthResultNode(CalcNode):
    """Test node producing a `GrowthResult` (a model contract, unlike the toy float)."""

    name: ClassVar[str] = "growth_result"
    output: ClassVar[Any] = GrowthResult

    def run(self, ctx: NodeContext) -> GrowthResult:
        return GrowthResult(rate=0.2, doubling_hours=3.5)


class TypedNotes(FetchNode):
    """Test node whose contract is `list[ToxNote]` (the item model carries the fields)."""

    name: ClassVar[str] = "typed_notes"
    output: ClassVar[Any] = list[ToxNote]

    def run(self, ctx: NodeContext) -> list[ToxNote]:
        return [ToxNote(id="n", text="t")]


class OtherResult(BaseModel):
    """A replacement contract with a field the toy glossary does not claim."""

    zzz: Annotated[float, NUMBER]


class OtherResultNode(GrowthResultNode):
    """Replacement of `growth_result` with a different contract."""

    output: ClassVar[Any] = OtherResult


class ObsFrame(pa.DataFrameModel):
    """Canonical columns of the toy observation dataset."""

    temp: Series[float] = pa.Field(metadata={"unit": NUMBER})
    od: Series[float] = pa.Field(metadata={"unit": NUMBER})


class ObsFetch(DatasetFetch):
    """Toy dataset fetch declaring its frame schema."""

    name: ClassVar[str] = "obs"
    dataset: ClassVar[str] = "obs"
    frame_schema: ClassVar = ObsFrame


class BareObsFetch(DatasetFetch):
    """Toy dataset fetch without a frame schema: contributes no fields."""

    name: ClassVar[str] = "obs"
    dataset: ClassVar[str] = "obs"


def _plan(registry, candidates, **kwargs):
    return build_plan(["safety_lens"], registry, candidates, node_params={"safety_lens": {"profile": "test"}}, **kwargs)


@pytest.fixture
def glossary_registry(tmp_path):
    """Factory: registry whose AI lens reads a `GrowthResult` input and has a toy glossary copy.

    `edit(entry, old, new)` rewrites one entry of the copy first. `optional` moves the result
    to an optional input; `concepts` sets `glossary_concepts`; `typed` adds a `list[ToxNote]` input;
    `critical` keeps the toy lens's critical `tox_notes` input.
    """

    def make(
        edit: tuple[str, str, str] | None = None,
        *,
        optional: bool = False,
        concepts: frozenset[str] = frozenset(),
        typed: bool = False,
        critical: bool = True,
        obs: type | None = None,
    ):
        directory = tmp_path / f"glossary-{len(list(tmp_path.glob('glossary-*')))}"
        shutil.copytree(TOY_GLOSSARY, directory)
        if edit:
            path = directory / f"{edit[0]}.md"
            path.write_text(path.read_text().replace(edit[1], edit[2], 1))
        required_in = {"growth_rate": "growth_rate"}
        optional_in = {"tox_notes": "tox_notes"}
        (optional_in if optional else required_in)["result"] = "growth_result"
        if typed:
            required_in["notes"] = "typed_notes"
        if obs is not None:
            required_in["observations"] = "obs"

        class GlossarySafety(SafetyLens):
            """SafetyLens with a toy glossary directory."""

            glossary: ClassVar[Path | None] = directory
            glossary_concepts: ClassVar[frozenset[str]] = concepts
            inputs: ClassVar[dict[str, str]] = required_in
            optional_inputs: ClassVar[dict[str, str]] = optional_in
            critical_inputs: frozenset[str] = frozenset({"tox_notes"}) if critical else frozenset()

        registry = build_registry(lenses=(GlossarySafety,))
        registry.register(GrowthResultNode)
        registry.register(TypedNotes)
        if obs is not None:
            registry.register(obs)
        return registry

    return make


def _system(profiles, call: int = 0) -> str:
    return "\n".join(_text_parts(profiles.model_for("test").calls[call], SystemPromptPart))


def test_dictionary_on_by_default_for_every_profile(
    glossary_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    assert all(not hasattr(p, "glossary") for p in DEFAULT_PROFILES.values())
    for kwargs in ({}, {"output_mode": "prompted"}, {"settings": {"thinking": "low"}}):
        profiles = scripted_profiles(GOOD, **kwargs)
        _run(glossary_registry(), s1, toy_services, profiles, store_location)
        system = _system(profiles)
        assert system.index("Raise flags only") < system.index("## Data dictionary")
        assert "- result.rate (ratio): **Growth rate (GR)**: A per-hour fractional growth." in system
        assert "result.doubling_hours (duration): **Doubling time**" in system
        assert "Toxicity note" not in system  # no input reaches it, not a declared concept


def test_profile_has_no_glossary_setting():
    assert "glossary" not in LLMProfile.model_fields


def test_uncovered_field_fails_plan_build(glossary_registry, s1):
    registry = glossary_registry(("growth-rate", "fields: [GrowthResult.rate]", "fields: []"))
    with pytest.raises(GlossaryError) as exc:
        _plan(registry, s1)
    message = str(exc.value)
    assert "safety_lens" in message and "'result'" in message and "'rate'" in message


def test_uncovered_field_fails_the_run_before_any_model_call(
    glossary_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    registry = glossary_registry(("growth-rate", "fields: [GrowthResult.rate]", "fields: []"))
    profiles = scripted_profiles(GOOD)
    with pytest.raises(GlossaryError):
        _run(registry, s1, toy_services, profiles, store_location)
    assert profiles.model_for("test").calls == []


def test_optional_input_fields_are_covered(glossary_registry, s1):
    registry = glossary_registry(("growth-rate", "fields: [GrowthResult.rate]", "fields: []"), optional=True)
    with pytest.raises(GlossaryError, match="rate"):
        _plan(registry, s1)


def test_list_of_models_contract_resolves_item_model(glossary_registry, s1):
    registry = glossary_registry(typed=True)
    with pytest.raises(GlossaryError, match=r"'notes'.*'id'"):  # ToxNote is unclaimed
        _plan(registry, s1)
    covered = glossary_registry(("toxicity-note", "fields: []", "fields: [ToxNote]"), typed=True)
    _plan(covered, s1)


def test_bare_contracts_contribute_no_fields(
    s1, toy_services, scripted_profiles, tmp_path, store_location
):
    class BareSafety(SafetyLens):
        """The toy lens: a float and a bare list input, so nothing needs a claim."""

        glossary: ClassVar[Path | None] = TOY_GLOSSARY

    profiles = scripted_profiles(GOOD)
    result = _run(build_registry(lenses=(BareSafety,)), s1, toy_services, profiles, store_location)
    assert "## Data dictionary" not in _system(profiles)
    assert result.values[_key("S1")].provenance.glossary_terms == []


def test_bind_uses_replacement_output(glossary_registry, s1):
    registry = glossary_registry()
    _plan(registry, s1)
    with pytest.raises(GlossaryError, match="zzz"):
        _plan(registry, s1, replacements={"growth_result": OtherResultNode})


def test_unknown_concept_fails_plan_build(glossary_registry, s1):
    with pytest.raises(GlossaryError, match=r"safety_lens.*nope"):
        _plan(glossary_registry(concepts=frozenset({"nope"})), s1)


def test_concept_ids_listed_without_paths(
    glossary_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    profiles = scripted_profiles(GOOD)
    registry = glossary_registry(concepts=frozenset({"toxicity-note"}))
    result = _run(registry, s1, toy_services, profiles, store_location)
    assert "- (count): **Toxicity note (TN)**: A single observation" in _system(profiles)
    assert result.values[_key("S1")].provenance.glossary_terms == [
        "doubling-time", "growth-rate", "toxicity-note",
    ]


def test_broken_entry_fails_only_plans_with_that_ai_lens(glossary_registry, s1):
    registry = glossary_registry(("growth-rate", "## Why it matters", "## Provider notes"))
    with pytest.raises(GlossaryError, match=r"growth-rate\.md"):
        _plan(registry, s1)
    build_plan(["growth_rate"], registry, s1)  # no AI lens: the glossary is never loaded


def test_use_glossary_false_omits_block_but_still_checks_coverage(
    glossary_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    profiles = scripted_profiles(GOOD)
    result = _run(glossary_registry(), s1, toy_services, profiles, store_location, use_glossary=False)
    assert "## Data dictionary" not in _system(profiles)
    assert result.values[_key("S1")].provenance.glossary_terms == []
    broken = glossary_registry(("growth-rate", "fields: [GrowthResult.rate]", "fields: []"))
    with pytest.raises(GlossaryError, match="rate"):
        _run(broken, s1, toy_services, scripted_profiles(GOOD), store_location, use_glossary=False)


def test_block_is_static_when_an_input_is_absent(
    glossary_registry, toy_candidates, toy_services, scripted_profiles, tmp_path, store_location
):
    profiles = scripted_profiles(GOOD)
    registry = glossary_registry(critical=False)
    _run(registry, toy_candidates[:2], toy_services, profiles, store_location)  # S2 has no tox notes
    systems = {_system(profiles, i) for i in range(len(profiles.model_for("test").calls))}
    assert len(systems) == 1 and "## Data dictionary" in systems.pop()


def test_used_note_edit_changes_memo_salt(
    glossary_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    first = _run(glossary_registry(), s1, toy_services, scripted_profiles(GOOD), store_location)
    edited = ("growth-rate", "Larger means faster", "Bigger means quicker")
    second = _run(glossary_registry(edited), s1, toy_services, scripted_profiles(GOOD), store_location)
    assert not second.results[_key("S1")].cache_hit
    assert (
        first.values[_key("S1")].provenance.prompt_hash
        != second.values[_key("S1")].provenance.prompt_hash
    )


def test_unused_section_edit_keeps_memo_salt(
    glossary_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    first = _run(glossary_registry(), s1, toy_services, scripted_profiles(GOOD), store_location)
    edited = ("doubling-time", "Only valid inside", "Only trustworthy inside")  # a used entry, other section
    second = _run(glossary_registry(edited), s1, toy_services, scripted_profiles(GOOD), store_location)
    assert second.results[_key("S1")].cache_hit
    assert (
        first.values[_key("S1")].provenance.prompt_hash
        == second.values[_key("S1")].provenance.prompt_hash
    )


def test_unused_entry_edit_keeps_memo_salt(
    glossary_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    _run(glossary_registry(), s1, toy_services, scripted_profiles(GOOD), store_location)
    edited = ("toxicity-note", "Weigh the wording", "Judge the wording")
    second = _run(glossary_registry(edited), s1, toy_services, scripted_profiles(GOOD), store_location)
    assert second.results[_key("S1")].cache_hit


def test_provenance_records_glossary_terms(
    glossary_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    result = _run(glossary_registry(), s1, toy_services, scripted_profiles(GOOD), store_location)
    assert result.values[_key("S1")].provenance.glossary_terms == ["doubling-time", "growth-rate"]


def test_unbound_ai_node_with_glossary_raises(glossary_registry, scripted_profiles):
    lens = glossary_registry().get("safety_lens")(profile="test")
    with pytest.raises(GlossaryError, match="not bound"):
        lens.memo_salt({"profiles": scripted_profiles(GOOD)})


def test_fetch_frame_schema_columns_reach_the_glossary_check(glossary_registry, s1):
    with pytest.raises(GlossaryError, match=r"'observations'.*'od'"):  # ObsFrame is unclaimed
        _plan(glossary_registry(obs=ObsFetch), s1)


def test_fetch_frame_schema_columns_appear_in_the_dictionary(glossary_registry, s1):
    registry = glossary_registry(("toxicity-note", "fields: []", "fields: [ObsFrame]"), obs=ObsFetch)
    plan = _plan(registry, s1)
    lens = next(p.node for k, p in plan.nodes.items() if k.name == "safety_lens")
    assert isinstance(lens, AINode)
    assert "observations.{od, temp}" in lens._system_prompt()


def test_fetch_without_frame_schema_contributes_nothing(glossary_registry, s1):
    _plan(glossary_registry(obs=BareObsFetch), s1)  # no error: no fields to claim


def test_ai_evidence_shows_formatted_units(scripted_model, s1, toy_services, tmp_path, store_location):
    """The user message the model sees carries the unit-formatted values (design/core/glossary-units.md, Units)."""
    from toy.unit_models import CultureNode

    class CultureSafety(SafetyLens):
        """SafetyLens reading a unit-annotated `culture` input."""

        inputs: ClassVar[dict[str, str]] = {"growth_rate": "growth_rate", "culture": "culture"}

    registry = build_registry(lenses=(CultureSafety,))
    registry.register(CultureNode)
    model = scripted_model(GOOD)
    profiles = ProfileRegistry(
        {"test": LLMProfile(name="test", model="test")}, model_overrides={"test": model}
    )
    result = _run(registry, s1, toy_services, profiles, store_location)
    assert result.values[_key("S1")].status == "ok"
    user = next(
        p.content for m in model.calls[0] for p in m.parts if isinstance(p, UserPromptPart)
    )
    assert '### [culture.yield_frac]\n"15.3%"' in user and "0.153" not in user


def _many_claims(n: int) -> dict[str, Any]:
    return _with(claims=[{"text": f"c{i}", "direction": 1, "cites": ["growth_rate"]} for i in range(n)])


def test_output_tokens_limit_fails_the_node(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    from lensgraph.llm import UsageCaps

    profiles = scripted_profiles(
        _bad_cite("made_up"), GOOD, usage_limits=UsageCaps(output_tokens_limit=1)
    )
    node_result = _run(ai_registry, s1, toy_services, profiles, store_location).results[_key("S1")]
    assert node_result.status == "failed"  # no verdict, no fallback
    assert node_result.error is not None and "output_tokens_limit" in node_result.error


def test_truncated_answer_fails_the_node(ai_registry, s1, toy_services, tmp_path, store_location):
    from lensgraph.llm import LLMProfile, ProfileRegistry
    from pydantic_ai.messages import ModelResponse, ToolCallPart
    from pydantic_ai.models.function import FunctionModel

    def cut_off(messages, info):
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, '{"status": "ok", "stance": 1, "claims": [{"te')],
            finish_reason="length",
        )

    profiles = ProfileRegistry(
        {"test": LLMProfile(name="test", model="test")}, model_overrides={"test": FunctionModel(cut_off)}
    )
    node_result = _run(ai_registry, s1, toy_services, profiles, store_location).results[_key("S1")]
    assert node_result.status == "failed"


def test_too_many_claims_fails_schema(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location, store_factory):
    profiles = scripted_profiles(_many_claims(6))
    node_result = _run(ai_registry, s1, toy_services, profiles, store_location).results[_key("S1")]
    assert node_result.status == "failed"
    ok = _run(ai_registry, s1, toy_services, scripted_profiles(_many_claims(5)), store_factory("ok"))
    assert ok.values[_key("S1")].status == "ok"


def test_overlong_claim_text_fails_schema(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    long = _with(claims=[{"text": "x" * 301, "direction": 1, "cites": ["growth_rate"]}])
    node_result = _run(ai_registry, s1, toy_services, scripted_profiles(long), store_location).results[_key("S1")]
    assert node_result.status == "failed"


def test_output_schema_states_claim_bounds(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    from lensgraph.ai import assessment_schema

    schema = assessment_schema(max_claims=4, max_claim_chars=120).model_json_schema()
    claims = schema["properties"]["claims"]
    assert claims["maxItems"] == 4
    assert schema["$defs"][claims["items"]["$ref"].split("/")[-1]]["properties"]["text"]["maxLength"] == 120
    # the same numbers reach the model: in the tool schema and in the system prompt
    profiles = scripted_profiles(GOOD)
    _run(ai_registry, s1, toy_services, profiles, store_location, max_claims=4, max_claim_chars=120)
    system = "\n".join(_text_parts(profiles.model_for("test").calls[0], SystemPromptPart))
    assert "at most 4 claims" in system and "120 characters" in system


def test_rejections_recorded_for_schema_retry(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    claim = {"text": "grows", "direction": 1, "cites": ["growth_rate"]}
    profiles = scripted_profiles(_with(claims=[claim] * 6), _with(claims=[claim] * 5))
    verdict = _run(ai_registry, s1, toy_services, profiles, store_location).values[_key("S1")]
    assert verdict.provenance.attempts == 2
    assert len(verdict.provenance.rejections) == 1
    assert "claims" in verdict.provenance.rejections[0]  # names the offending field


def test_rejections_recorded_for_guard_rail_retry(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    profiles = scripted_profiles(_bad_cite("made_up"), GOOD)
    verdict = _run(ai_registry, s1, toy_services, profiles, store_location).values[_key("S1")]
    assert len(verdict.provenance.rejections) == 1
    assert verdict.provenance.rejections[0].startswith("Unknown citation ids: ['made_up']")


def test_rejections_text_is_bounded(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(_bad_cite("x" * 2000), GOOD)
    verdict = _run(ai_registry, s1, toy_services, profiles, store_location).values[_key("S1")]
    assert 0 < len(verdict.provenance.rejections[0]) <= 300


def test_no_rejections_on_first_pass(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    verdict = _run(ai_registry, s1, toy_services, scripted_profiles(GOOD), store_location).values[_key("S1")]
    assert verdict.provenance.rejections == []


def _retry_text(profiles) -> str:
    return "\n".join(_text_parts(profiles.model_for("test").calls[1], ToolReturnPart))


def test_bracketed_valid_id_rejected_with_hint(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(_bad_cite("[growth_rate]"), GOOD)
    verdict = _run(ai_registry, s1, toy_services, profiles, store_location).values[_key("S1")]
    assert verdict.provenance.attempts == 2  # still rejected, never normalised
    text = _retry_text(profiles)
    assert "Unknown citation ids: ['[growth_rate]']" in text
    assert "cite 'growth_rate', without brackets" in text
    assert "Valid ids:" in text  # the full list stays


def test_plain_invented_id_gets_no_bracket_hint(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(_bad_cite("made_up"), GOOD)
    _run(ai_registry, s1, toy_services, profiles, store_location)
    assert "without brackets" not in _retry_text(profiles)


def test_bracketed_invented_id_gets_no_bracket_hint(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(_bad_cite("[made_up]"), GOOD)
    _run(ai_registry, s1, toy_services, profiles, store_location)
    assert "without brackets" not in _retry_text(profiles)


def test_system_prompt_carries_shared_cite_rule(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(GOOD)
    _run(ai_registry, s1, toy_services, profiles, store_location)
    system = "\n".join(_text_parts(profiles.model_for("test").calls[0], SystemPromptPart))
    assert "### [id]" in system
    assert "growth_rate, not [growth_rate]" in system
    assert "at least one citation" in system


def test_suffixed_valid_id_rejected_with_prefix_hint(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(_bad_cite("growth_rate.made_up"), GOOD)
    verdict = _run(ai_registry, s1, toy_services, profiles, store_location).values[_key("S1")]
    assert verdict.provenance.attempts == 2  # still rejected, never normalised
    text = _retry_text(profiles)
    assert "Unknown citation ids: ['growth_rate.made_up']" in text
    assert "cite 'growth_rate'" in text


def test_longest_valid_prefix_wins_in_hint(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(_bad_cite("tox_notes[S1-n1].made_up"), GOOD)
    _run(ai_registry, s1, toy_services, profiles, store_location)
    assert "cite 'tox_notes[S1-n1]'" in _retry_text(profiles)


def test_no_prefix_hint_when_no_prefix_is_valid(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(_bad_cite("nothing.made_up"), GOOD)
    _run(ai_registry, s1, toy_services, profiles, store_location)
    assert "Hint" not in _retry_text(profiles)


def test_cite_hint_names_the_bare_rank_id_when_citable():
    citables = frozenset({"profitability", "op_margin_mean_rank"})
    hint = _cite_hint("profitability.op_margin_mean_rank", citables)
    assert hint is not None and "cite 'op_margin_mean_rank'" in hint and "no heading prefix" in hint


def test_cite_hint_for_rank_whose_bare_id_is_not_citable_falls_back_to_prefix():
    hint = _cite_hint("profitability.op_margin_mean_rank", frozenset({"profitability"}))
    assert hint is not None and "cite 'profitability'" in hint


def test_system_prompt_carries_suffix_and_direction_rules(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    profiles = scripted_profiles(GOOD)
    _run(ai_registry, s1, toy_services, profiles, store_location)
    system = "\n".join(_text_parts(profiles.model_for("test").calls[0], SystemPromptPart))
    assert "never add a field or column suffix" in system
    assert "never 0" in system and "left out" in system


def test_claim_direction_schema_has_description():
    from lensgraph.ai import assessment_schema

    schema = assessment_schema(5, 300).model_json_schema()
    direction = schema["$defs"]["Claim"]["properties"]["direction"]
    assert "never 0" in direction["description"]


class _LimitStore:
    """Stands in for the `sources` service: declares a fixed history limit per dataset."""

    def __init__(self, limits: dict[str, int]) -> None:
        self.limits = limits

    def history_limit(self, dataset: str) -> int | None:
        return self.limits.get(dataset)


class _SourcedSafety(SafetyLens):
    """SafetyLens whose depth requirement names the dataset its input is drawn from."""

    depth: ClassVar[dict[str, DepthRequirement]] = {
        "tox_notes": DepthRequirement(desired=8, minimum=1, source_dataset="notes")
    }


def _tox_inputs(n: int) -> dict[str, Any]:
    return {"tox_notes": [f"n{i}" for i in range(n)]}


def test_depth_note_at_provider_limit_is_not_a_shortfall():
    services = {"sources": _LimitStore({"notes": 4})}
    notes = _SourcedSafety(profile="dev")._depth_notes(_tox_inputs(4), services)
    assert notes["tox_notes"] == "tox_notes: 4 items, the most the data source supplies (8 desired); not a shortfall"


def test_depth_note_below_provider_limit_keeps_shortfall_text():
    services = {"sources": _LimitStore({"notes": 4})}
    notes = _SourcedSafety(profile="dev")._depth_notes(_tox_inputs(3), services)
    assert notes["tox_notes"] == "tox_notes: 3 of 8 desired items; the data source supplies at most 4"


def test_depth_note_unchanged_without_limit():
    plain = _SourcedSafety(profile="dev")
    expected = "tox_notes: 4 of 8 desired items"
    assert plain._depth_notes(_tox_inputs(4), {"sources": _LimitStore({})}) == {"tox_notes": expected}
    assert plain._depth_notes(_tox_inputs(4), {}) == {"tox_notes": expected}  # no sources service
    assert SafetyLens(profile="test")._depth_notes(_tox_inputs(2), {}) == {
        "tox_notes": "tox_notes: 2 of 3 desired items"
    }


def test_declared_limit_enters_memo_salt():
    lens = _SourcedSafety(profile="dev")
    salts = {
        lens.memo_salt({"sources": _LimitStore(limits)}) for limits in ({}, {"notes": 4}, {"notes": 5})
    }
    assert len(salts) == 3


def test_template_renders_configured_max_claims(tmp_path):
    """A prompt template may use `{{ max_claims }}`; it renders the node's configured limit."""
    template = tmp_path / "limit.md.j2"
    template.write_text("Write at most {{ max_claims }} claims.")

    class LimitLens(SafetyLens):
        prompt: ClassVar[Path] = template
        variants: ClassVar[dict[str, Path]] = {}

    assert "Write at most 2 claims." in LimitLens(profile="test", max_claims=2)._system_prompt()
    assert "Write at most 5 claims." in LimitLens(profile="test")._system_prompt()


def test_data_limit_rule_appears_once_in_every_system_prompt():
    for variant in ("default", "strict"):
        prompt = SafetyLens(profile="test", variant=variant)._system_prompt()
        assert prompt.count(DATA_LIMIT_RULE) == 1
    assert "never a claim" in DATA_LIMIT_RULE and "never move the stance" in DATA_LIMIT_RULE


# --- data notes, the data-limit guard-rail ---------------------------------------------------

DATA_LIMIT_CLAIM = {
    "text": "Only four annual periods against eight wanted",
    "direction": -1,
    "cites": ["growth_rate"],
}


def test_data_notes_reach_the_verdict_without_changing_stance(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location, store_factory
):
    notes = ["history is short", "price date is after the latest period"]
    with_notes = _run(ai_registry, s1, toy_services, scripted_profiles(_with(data_notes=notes)), store_location)
    plain = _run(ai_registry, s1, toy_services, scripted_profiles(GOOD), store_factory("plain"))
    v, p = with_notes.values[_key("S1")], plain.values[_key("S1")]
    assert v.data_notes == notes and p.data_notes == []
    assert (v.stance, v.stance_mean, v.conviction, v.coverage) == (p.stance, p.stance_mean, p.conviction, p.coverage)
    assert LensVerdict.model_validate_json(v.model_dump_json()).data_notes == notes


def test_data_notes_are_bounded(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    too_many = _with(data_notes=[f"n{i}" for i in range(4)])
    profiles = scripted_profiles(too_many, _with(data_notes=["ok"]))
    result = _run(ai_registry, s1, toy_services, profiles, store_location, max_data_notes=3)
    assert result.values[_key("S1")].provenance.attempts == 2


def test_data_limit_claim_retried_then_passes_once_moved(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    bad = _with(claims=[*GOOD["claims"], DATA_LIMIT_CLAIM])
    moved = _with(data_notes=[DATA_LIMIT_CLAIM["text"]])
    profiles = scripted_profiles(bad, moved)
    verdict = _run(ai_registry, s1, toy_services, profiles, store_location).values[_key("S1")]
    assert verdict.provenance.attempts == 2
    assert verdict.data_notes == [DATA_LIMIT_CLAIM["text"]]
    assert [c.text for c in verdict.claims] == ["grows steadily"]
    retry_text = "\n".join(_text_parts(profiles.model_for("test").calls[1], ToolReturnPart))
    assert "data_notes" in retry_text and "Only four annual periods" in retry_text


def test_exhausted_data_limit_retries_fail_the_node(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    bad = _with(claims=[DATA_LIMIT_CLAIM])
    result = _run(ai_registry, s1, toy_services, scripted_profiles(bad), store_location)
    node_result = result.results[_key("S1")]
    assert node_result.status == "failed" and "data_notes" in (node_result.error or "")


def test_factual_multi_year_claim_passes(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    fact = {"text": "Revenue fell in each of the last four years", "direction": -1, "cites": ["growth_rate"]}
    verdict = _run(ai_registry, s1, toy_services, scripted_profiles(_with(claims=[fact])), store_location).values[_key("S1")]
    assert verdict.provenance.attempts == 1


def test_lens_can_extend_data_limit_patterns(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, monkeypatch, store_location, store_factory
):
    claim = {"text": "Assay coverage is patchy", "direction": -1, "cites": ["growth_rate"]}
    ok = _run(ai_registry, s1, toy_services, scripted_profiles(_with(claims=[claim])), store_location)
    assert ok.values[_key("S1")].provenance.attempts == 1
    monkeypatch.setattr(SafetyLens, "data_limit_patterns", (*SafetyLens.data_limit_patterns, r"\bpatchy\b"))
    profiles = scripted_profiles(_with(claims=[claim]), GOOD)
    result = _run(ai_registry, s1, toy_services, profiles, store_factory("ext"))
    assert result.values[_key("S1")].provenance.attempts == 2


@pytest.mark.parametrize(
    "text",
    [
        "Only four annual periods against eight wanted",
        "Valuation price date is after the latest fundamentals",
        "ROIC is null so returns cannot be judged",
        "Financial history is short, so the trend is unreliable",
        "Net debt is missing",
        "4 of 8 desired periods are available",
        "The data are stale",
    ],
)
def test_default_patterns_flag_data_limits(text):
    assert data_limit_hit(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        "Revenue fell in each of the last four years",
        "Returns on equity are high and steady",
        "Only two loss years in the decade",
        "Debt rose over the past four annual periods",
        "Margins held above 20% for eight years",
        "The company has a limited operating history as a listed business",
        "Its products risk becoming outdated as rivals iterate",
        "Top client is absent from the list",
    ],
)
def test_default_patterns_pass_facts_about_the_candidate(text):
    assert data_limit_hit(text) is None


def test_framework_rejects_model_thin_history_flag_even_without_flag_codes():
    from lensgraph.ai import guard_rail

    out = AIAssessmentOut.model_validate(
        _with(flags=[{"severity": "info", "code": "thin_history", "text": "t", "cites": []}])
    )
    with pytest.raises(ModelRetry, match="thin_history"):
        guard_rail(out, frozenset({"growth_rate", "tox_notes[S1-n1]"}), None)


def test_guard_rail_rejects_computed_flag_codes_from_the_model():
    from lensgraph.ai import guard_rail

    out = AIAssessmentOut.model_validate(
        _with(flags=[{"severity": "warn", "code": "tox_spike", "text": "t", "cites": []}])
    )
    with pytest.raises(ModelRetry, match="computed by the framework"):
        guard_rail(out, frozenset({"growth_rate", "tox_notes[S1-n1]"}), None, computed_flag_codes=frozenset({"tox_spike"}))


def test_computed_flag_code_may_not_also_be_a_model_code():
    class Clash(SafetyLens):
        computed_flag_codes: ClassVar[frozenset[str]] = frozenset({"tox_signal"})

    with pytest.raises(ValueError, match="both model and computed codes"):
        Clash()


def test_cite_rule_allows_field_headings_but_not_invented_suffixes():
    assert "a heading shown as `input.field` is its own id and may be cited" in CITE_RULE
    assert "never add a field or column suffix to a heading that does not show one" in CITE_RULE


def test_guard_rail_messages_differ_for_data_limits_and_computed_numbers():
    out = AIAssessmentOut(
        status="ok", stance=0, conviction="low",
        claims=[Claim(text="Debt is about 3.4x net income", direction=-1, cites=["x"])],
    )
    citables = frozenset({"x"})
    guard_rail(out, citables, None)  # no computed patterns by default: passes
    with pytest.raises(ModelRetry, match=r"states a number you computed.*quote the cited field's value.*or drop the number"):
        guard_rail(out, citables, None, computed_number_patterns=(r"\babout\s+\d",))
    with pytest.raises(ModelRetry, match=r"states a data limit.*Move it to `data_notes`"):
        guard_rail(out, citables, None, data_limit_patterns=(r"\babout\b",))


def test_frame_column_cite_passes_guard_rail_and_unknown_column_names_valid_ids():
    """The common pilot pattern `<frame>.<column>` is accepted; a wrong column lists the valid ids."""
    frame = pd.DataFrame({"net_income": [1.0], "cash": [2.0]})
    citables = citable_ids({"annual_fundamentals": frame})
    ok = AIAssessmentOut(status="ok", stance=1, conviction="low", claims=[
        Claim(text="x", direction=1, cites=["annual_fundamentals.net_income"])])
    assert guard_rail(ok, citables, None) is ok
    bad = ok.model_copy(update={"claims": [Claim(text="x", direction=1, cites=["annual_fundamentals.nope"])]})
    with pytest.raises(ModelRetry, match=r"Valid ids: .*annual_fundamentals\.cash"):
        guard_rail(bad, citables, None)


def test_unknown_column_hint_names_valid_columns_not_no_suffix():
    frame = pd.DataFrame({"net_income": [1.0], "cash": [2.0]})
    citables = citable_ids({"fund": frame})
    bad = AIAssessmentOut(status="ok", stance=1, conviction="low", claims=[
        Claim(text="x", direction=1, cites=["fund.nope"])])
    with pytest.raises(ModelRetry) as exc:
        guard_rail(bad, citables, None)
    text = str(exc.value)
    assert "cite 'fund' or one of its columns/fields: fund.cash, fund.net_income" in text
    assert "no suffix" not in text


def test_depth_note_is_plain_when_desired_depth_is_met_or_exceeded():
    services = {"sources": _LimitStore({"notes": 20})}
    lens = _SourcedSafety(profile="dev")
    for n in (8, 10):
        assert lens._depth_notes(_tox_inputs(n), services) == {"tox_notes": f"tox_notes: {n} items"}


# --- repeated sampling (samples = N); design/core/ai-nodes.md, Repeated sampling ---

ABSTAIN: dict[str, Any] = {"status": "abstained", "abstain_reason": "unclear", "claims": [], "flags": []}


def _stance(stance: int, text: str | None = None, conviction: str = "medium") -> dict[str, Any]:
    """A GOOD-shaped answer with the given stance (claim text and conviction vary per sample)."""
    claim = {"text": text or f"claim for {stance}", "direction": 1, "cites": ["growth_rate"]}
    return _with(stance=stance, conviction=conviction, claims=[claim])


def _sampled(ai_registry, s1, toy_services, scripted_profiles, store_location, *payloads, samples):
    profiles = scripted_profiles(*payloads)
    result = _run(ai_registry, s1, toy_services, profiles, store_location, samples=samples)
    return result.values[_key("S1")], profiles


def test_samples_mode_mean_spread(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    answers = [_stance(s) for s in (-2, -2, -1, -2, -1)]
    verdict, profiles = _sampled(
        ai_registry, s1, toy_services, scripted_profiles, store_location, *answers, samples=5
    )
    assert verdict.status == "ok"
    assert verdict.stance == -2
    assert verdict.stance_mean == pytest.approx(-1.6)
    assert verdict.stance_spread == pytest.approx(0.4899, abs=1e-3)
    # Samples run concurrently, so which sample got which payload is arbitrary.
    assert sorted(verdict.provenance.stance_samples) == [-2, -2, -2, -1, -1]
    assert len(profiles.model_for("test").calls) == 5


def test_samples_tie_toward_median(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location, store_factory):
    # Three-way tie (-2, 2, 0 twice each); the median of all samples is 0, so 0 wins.
    answers = [_stance(s) for s in (-2, 2, -2, 2, 0, 0)]
    verdict, _ = _sampled(ai_registry, s1, toy_services, scripted_profiles, store_location, *answers, samples=6)
    assert verdict.stance == 0
    tie = [_stance(s) for s in (1, -1)]  # two-way tie, median 0: equidistant, lower stance wins
    verdict2, _ = _sampled(
        ai_registry, s1, toy_services, scripted_profiles, store_factory("b"), *tie, samples=2
    )
    assert verdict2.stance == -1


def test_majority_abstain(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    verdict, _ = _sampled(
        ai_registry, s1, toy_services, scripted_profiles, store_location,
        _stance(1), ABSTAIN, ABSTAIN, samples=3,
    )  # fmt: skip
    assert verdict.status == "abstained"
    assert verdict.stance is None and verdict.stance_mean is None and verdict.stance_spread is None
    assert verdict.error == "unclear"


def test_minority_abstain_uses_ok_samples(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    verdict, _ = _sampled(
        ai_registry, s1, toy_services, scripted_profiles, store_location,
        _stance(1), ABSTAIN, _stance(1), samples=3,
    )  # fmt: skip
    assert verdict.status == "ok" and verdict.stance == 1
    assert verdict.provenance.stance_samples == [1, 1]


def test_claims_come_from_one_mode_sample(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    answers = [
        _stance(1, "minority", "low"),
        _stance(2, "first mode", "high"),
        _stance(2, "second mode", "low"),
    ]
    verdict, _ = _sampled(
        ai_registry, s1, toy_services, scripted_profiles, store_location, *answers, samples=3
    )
    # Either stance-2 sample may come first; claims and conviction come from the same one.
    assert verdict.stance == 2
    assert ([c.text for c in verdict.claims], verdict.conviction) in (
        (["first mode"], "high"),
        (["second mode"], "low"),
    )


def test_tokens_summed(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    single, _ = _sampled(ai_registry, s1, toy_services, scripted_profiles, store_location, GOOD, samples=1)
    triple, _ = _sampled(ai_registry, s1, toy_services, scripted_profiles, store_location, GOOD, samples=3)
    assert triple.provenance.input_tokens == 3 * single.provenance.input_tokens
    assert triple.provenance.output_tokens == 3 * single.provenance.output_tokens
    assert triple.provenance.attempts == 3 * single.provenance.attempts


def test_samples_in_memo_key(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    _run(ai_registry, s1, toy_services, scripted_profiles(GOOD), store_location, samples=1)
    again = _run(ai_registry, s1, toy_services, scripted_profiles(GOOD), store_location, samples=1)
    assert again.results[_key("S1")].cache_hit
    more = _run(ai_registry, s1, toy_services, scripted_profiles(GOOD), store_location, samples=2)
    assert not more.results[_key("S1")].cache_hit


def test_one_sample_unchanged(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    verdict, profiles = _sampled(
        ai_registry, s1, toy_services, scripted_profiles, store_location, GOOD, samples=1
    )
    assert len(profiles.model_for("test").calls) == 1
    assert verdict.stance_spread is None and verdict.stance_mean == 1.0
    assert verdict.provenance.stance_samples == []


def test_samples_must_be_positive():
    with pytest.raises(ValueError):
        SafetyLens(samples=0)


# --- failure detail, data-notes limit (TASK-192) ---


def _notes(n: int) -> dict[str, Any]:
    return _with(data_notes=[f"note {i}" for i in range(n)])


def test_answer_limits_state_data_notes(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(GOOD)
    _run(ai_registry, s1, toy_services, profiles, store_location, max_data_notes=2)
    assert "at most 2 data notes" in _system(profiles)


def test_too_many_data_notes_retry_hint(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    profiles = scripted_profiles(_notes(4), GOOD)
    result = _run(ai_registry, s1, toy_services, profiles, store_location)
    verdict = result.values[_key("S1")]
    assert verdict.provenance.attempts == 2
    rejection = verdict.provenance.rejections[0]
    assert "data_notes" in rejection and "merge" in rejection.lower() and "3 or fewer" in rejection


def test_failed_call_records_usage(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    from lensgraph.cost import llm_calls_from_result

    profiles = scripted_profiles(_bad_cite("made_up"))
    result = _run(ai_registry, s1, toy_services, profiles, store_location)
    node_result = result.results[_key("S1")]
    assert node_result.status == "failed"
    meta = node_result.meta
    assert meta["attempts"] == 3 and meta["reason"] == "retries_exhausted"
    assert len(meta["rejections"]) == 2 and "made_up" in meta["rejections"][0]
    assert meta["input_tokens"] > 0 and meta["output_tokens"] > 0
    calls = [c for c in llm_calls_from_result(result.run_id, result) if c.node == "safety_lens"]
    assert len(calls) == 1 and calls[0].attempts == 3
    assert calls[0].input_tokens == meta["input_tokens"]


def test_usage_limit_failure_records_usage(ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location):
    from lensgraph.llm import UsageCaps

    profiles = scripted_profiles(
        _bad_cite("made_up"), max_retries=5, usage_limits=UsageCaps(request_limit=2)
    )
    result = _run(ai_registry, s1, toy_services, profiles, store_location)
    node_result = result.results[_key("S1")]
    assert node_result.status == "failed"
    assert node_result.meta["reason"] == "usage_limit"
    assert node_result.meta["attempts"] == 2
    assert node_result.meta["rejections"]


# --- render_inputs hook (TASK-190) ---


def test_render_inputs_default_equals_render_context(
    ai_registry, s1, toy_services, scripted_profiles, tmp_path, store_location
):
    from lensgraph.context import render_context

    profiles = scripted_profiles(GOOD)
    _run(ai_registry, s1, toy_services, profiles, store_location)
    user = "\n".join(_text_parts(profiles.model_for("test").calls[0], UserPromptPart))
    lens = SafetyLens()
    inputs = {"growth_rate": 1.5}
    assert lens.render_inputs(inputs, {"growth_rate": "note"}) == render_context(
        inputs, {"growth_rate": "note"}, units=lens._units, frame_index=lens._frame_index
    )
    assert "### [growth_rate]" in user  # the default path still feeds the model


def test_render_inputs_override_is_what_the_model_sees(
    s1, toy_services, scripted_profiles, tmp_path, store_location
):
    class Custom(SafetyLens):
        def render_inputs(self, inputs, depth_notes):
            return "CUSTOM EVIDENCE " + ",".join(sorted(inputs))

    registry = build_registry(lenses=(Custom,))
    profiles = scripted_profiles(GOOD)
    spec = RunSpec(
        targets=["safety_lens"], candidates=s1, nodes={"safety_lens": {"profile": "test"}}
    )
    run(spec, registry, store=store_location, services={**toy_services, "profiles": profiles})
    user = "\n".join(_text_parts(profiles.model_for("test").calls[0], UserPromptPart))
    assert user.startswith("CUSTOM EVIDENCE growth_rate")


async def test_call_structured_sends_images() -> None:
    """`images` reach the model as `BinaryContent` parts after the text message."""
    from lensgraph.ai import call_structured
    from lensgraph.llm import LLMProfile, ProfileRegistry
    from pydantic_ai.messages import BinaryContent, ModelResponse, ToolCallPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel

    seen: list[Any] = []

    def answer(messages: list[Any], info: AgentInfo) -> ModelResponse:
        seen.extend(messages[0].parts[-1].content)
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"stance": 1, "conviction": "low", "claims": [], "flags": [], "status": "ok"})])

    registry = ProfileRegistry(
        {"t": LLMProfile(name="t", model="test")}, model_overrides={"t": FunctionModel(answer)}
    )
    await call_structured(
        registry=registry, profile_name="t", output_type=AIAssessmentOut, system_prompt="s",
        user_message="read these", validate=lambda o: o, images=[(b"\x89PNGdata", "image/png")],
    )
    assert seen[0] == "read these"
    assert isinstance(seen[1], BinaryContent)
    assert seen[1].data == b"\x89PNGdata" and seen[1].media_type == "image/png"
