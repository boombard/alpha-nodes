"""Shared fixtures: the toy strain domain (S1 fine, S2 no tox notes, S3 missing od600)."""

import json
import threading
from collections.abc import Callable
from typing import Any

import pydantic_ai.models
import pytest
from campaign_helpers import ExplodingPopulation, RejectIds
from lensgraph.campaign import CampaignRegistry, default_campaign_registry
from lensgraph.llm import LLMProfile, ProfileRegistry
from lensgraph.registry import NodeRegistry
from lensgraph.types import CandidateRef
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from toy.population import ToyPopulation
from toy.registry import build_registry
from toy.safety_lens import SafetyLens
from toy.sources import FakeAssaySource


@pytest.fixture(autouse=True)
def _forbid_real_model_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test may reach a real model; only FunctionModel/TestModel instances can answer."""
    monkeypatch.setattr(pydantic_ai.models, "ALLOW_MODEL_REQUESTS", False)


class ScriptedModel(FunctionModel):
    """A `FunctionModel` that replays canned answers and records every request it received.

    pydantic-ai runs a sync function in a worker thread, so concurrent calls (repeated sampling)
    reach `_answer` from several threads. The payload index and the call record are taken under
    a lock: each payload is handed out exactly once (the last repeats), but *which* concurrent
    call gets which payload is arbitrary. Tests must not depend on that order.
    """

    def __init__(self, payloads: tuple[dict[str, Any], ...]) -> None:
        self.calls: list[list[ModelMessage]] = []
        self._payloads = payloads
        self._lock = threading.Lock()
        super().__init__(self._answer)

    def _answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        with self._lock:
            payload = self._payloads[min(len(self.calls), len(self._payloads) - 1)]
            self.calls.append(messages)
        if info.output_tools:  # tool output mode
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, payload)])
        return ModelResponse(parts=[TextPart(json.dumps(payload))])  # prompted/native mode


@pytest.fixture
def scripted_model() -> Callable[..., ScriptedModel]:
    """Factory: `scripted_model(p1, p2, ...)` answers call i with payload i (last one repeats).

    Each payload is a dict shaped like `AIAssessmentOut`.
    """
    return lambda *payloads: ScriptedModel(payloads)


@pytest.fixture
def scripted_profiles(scripted_model: Callable[..., ScriptedModel]) -> Callable[..., ProfileRegistry]:
    """Factory: registry whose `test` profile is backed by a scripted model."""

    def make(*payloads: dict[str, Any], **profile_kwargs: Any) -> ProfileRegistry:
        profile = LLMProfile(name="test", model="test", **profile_kwargs)
        return ProfileRegistry(
            {"test": profile}, model_overrides={"test": scripted_model(*payloads)}
        )

    return make


@pytest.fixture
def toy_source() -> FakeAssaySource:
    return FakeAssaySource()


@pytest.fixture
def toy_candidates() -> list[CandidateRef]:
    return [CandidateRef(id=s) for s in ("S1", "S2", "S3")]


@pytest.fixture
def toy_services(toy_source: FakeAssaySource) -> dict[str, FakeAssaySource]:
    return {"assays": toy_source}


@pytest.fixture
def toy_registry() -> NodeRegistry:
    """Registry holding every toy data node (tests register the lenses they need)."""
    return build_registry(lenses=())


@pytest.fixture
def ai_registry() -> NodeRegistry:
    """Toy data nodes plus the AI `SafetyLens`."""
    return build_registry(lenses=(SafetyLens,))


SAFETY_OK = {
    "status": "ok",
    "stance": 1,
    "conviction": "high",
    "claims": [
        {"text": "grows", "direction": 1, "cites": ["growth_rate"]},
        {"text": "benign note", "direction": 1, "cites": ["tox_notes[S1-n1]"]},
    ],
    "flags": [],
}


@pytest.fixture
def toy_panel_runner(
    ai_registry: NodeRegistry,
    toy_candidates: list[CandidateRef],
    toy_services: dict[str, Any],
    scripted_profiles: Callable[..., ProfileRegistry],
    tmp_path: Any,
) -> Callable[..., Any]:
    """Factory: run the toy growth+safety panel into `tmp_path`; repeat calls share the store.

    Safety answers cite `growth_rate` and `tox_notes[S1-n1]` (the latter only valid for S1;
    other candidates simply fail their safety lens on citation validation).
    """
    from lensgraph import RunSpec, run
    from lensgraph.panel import Panel, panel_registry
    from toy.growth_lens import GrowthLens

    ai_registry.register(GrowthLens)
    panel = Panel(lenses=["growth_lens", "safety_lens"])
    registry = panel_registry(panel, ai_registry)

    def go(candidates: list[CandidateRef] | None = None, **kwargs: Any) -> Any:
        spec = RunSpec(
            panel=panel,
            candidates=candidates or toy_candidates,
            nodes={"safety_lens": {"profile": "test"}},
        )
        services = {**toy_services, "profiles": scripted_profiles(SAFETY_OK)}
        return run(spec, registry, store_root=tmp_path, services=services, **kwargs)

    return go


@pytest.fixture
def campaigns() -> CampaignRegistry:
    """Campaign registry with the toy population, the exploding one and the `reject_ids` policy."""
    reg = default_campaign_registry()
    reg.register_population(ToyPopulation)
    reg.register_population(ExplodingPopulation)
    reg.register_policy(RejectIds)
    return reg
