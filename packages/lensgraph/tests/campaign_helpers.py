"""Shared campaign test helpers: offline services, configs and test policies/populations.

Used by `test_campaign_loop.py` and `test_observe.py`; the `campaigns` fixture is in conftest.py.
"""

from typing import Any, ClassVar

from lensgraph.campaign import CampaignConfig, Decision, DossierPolicy
from lensgraph.llm import LLMProfile, ProfileRegistry
from lensgraph.node import CalcNode, NodeContext
from lensgraph.verdict import Dossier
from pydantic import BaseModel, Field
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from toy.population import ToyPopulation
from toy.registry import build_registry
from toy.sources import FakeAssaySource

SAFE = {
    "status": "ok", "stance": 1, "conviction": "high", "flags": [],
    "claims": [{"text": "grows", "direction": 1, "cites": ["growth_rate"]}],
}
CONFLICT = {
    "summary": "Conflicts with the brief.", "fit": [], "gaps": [],
    "flags": [{"severity": "warn", "code": "brief_conflict", "text": "off brief",
               "cites": ["verdict.growth"]}],
}
DISAGREE = {
    "summary": "Lenses point different ways.", "fit": [], "gaps": [],
    "flags": [{"severity": "warn", "code": "lens_disagreement", "text": "growth up, safety down",
               "cites": ["verdict.growth"]}],
}
CLEAN = {"summary": "Fine.", "fit": [], "gaps": [], "flags": []}
ALL_IDS = [f"{k}-{i}" for k, n in {"bacterium": 5, "yeast": 4, "archaeon": 2}.items()
           for i in range(1, n + 1)]


class RejectIds(DossierPolicy):
    """Test policy: reject the listed candidate ids, pass everything else."""

    name: ClassVar[str] = "reject_ids"
    ids: list[str] = Field(default_factory=list)

    def decide(self, dossier: Dossier) -> Decision:
        if dossier.candidate.id in self.ids:
            return Decision(outcome="reject", rule=self.name, reason="listed")
        return Decision(outcome="pass", rule=self.name, reason="not listed")


class IndexStats(BaseModel):
    """Output of `IndexStats`: the candidate's trailing number, None for the "-3" ones."""

    index: int | None


class IndexStatsNode(CalcNode):
    """Test calc node: a deterministic per-candidate metric a `metric_gate` can threshold."""

    name: ClassVar[str] = "index_stats"
    inputs: ClassVar[dict[str, str]] = {"rate": "growth_rate"}
    output: ClassVar[Any] = IndexStats

    def run(self, ctx: NodeContext, rate: float) -> IndexStats:
        assert ctx.candidate is not None
        n = int(ctx.candidate.id.rsplit("-", 1)[1])
        return IndexStats(index=None if n == 3 else n)


class ToyScores(BaseModel):
    """Output of `ToyScoreNode`; satisfies `DrawScores` (score = the id's trailing number, None for "-3")."""

    sign: int = 1

    def score(self, candidate_id: str) -> float | None:
        n = int(candidate_id.rsplit("-", 1)[1])
        return None if n == 3 else float(self.sign * n)


class ToyScoreNode(CalcNode):
    """Test shared node whose output scores every candidate id (the draw node of a ranked campaign)."""

    name: ClassVar[str] = "toy_score"
    scope: ClassVar = "shared"
    output: ClassVar[Any] = ToyScores

    def run(self, ctx: NodeContext) -> ToyScores:
        return ToyScores()


class NoScoreNode(CalcNode):
    """Test shared node whose output has no `score()`."""

    name: ClassVar[str] = "no_score"
    scope: ClassVar = "shared"
    output: ClassVar[Any] = IndexStats

    def run(self, ctx: NodeContext) -> IndexStats:
        return IndexStats(index=1)


def _registry() -> Any:
    registry = build_registry()
    for cls in (IndexStatsNode, ToyScoreNode, NoScoreNode):
        registry.register(cls)
    return registry


METRIC_STAGE = {"nodes": ["index_stats"],
                "gate": {"name": "metric_gate", "params": {"node": "index_stats", "field": "index", "reject_below": 2}}}


class ExplodingPopulation(ToyPopulation):
    """Population whose snapshot must never be reached (setup validation comes first)."""

    name: ClassVar[str] = "exploding"

    async def snapshot(self, services: Any) -> Any:
        raise AssertionError("snapshot called before validation")


def _services(flagged: str = "archaeon", model: str = "test", flagged_payload: dict[str, Any] = CONFLICT
              ) -> dict[str, Any]:
    """Offline services: fake assays plus a profile answering safety and review by schema.

    The reviewer answers `flagged_payload` (default `brief_conflict`) for candidates whose id contains `flagged`.
    """

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        schema = info.output_tools[0].parameters_json_schema
        if "summary" in schema.get("properties", {}):
            prompt = "".join(str(getattr(p, "content", "")) for m in messages for p in m.parts)
            payload = flagged_payload if f'"candidate": "{flagged}' in prompt else CLEAN
        else:
            payload = SAFE
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, payload)])

    profiles = ProfileRegistry(
        {"test": LLMProfile(name="test", model=model)},
        model_overrides={"test": FunctionModel(answer, model_name=model)},
    )
    return {"assays": FakeAssaySource(), "profiles": profiles}


def _config(*, reject_at_gate: list[str] = (), reject_at_acceptance: list[str] = (),  # type: ignore[assignment]
            review: bool = False, total_min: int = 3, batch_size: int = 4, seed: int = 1,
            budget: dict[str, Any] | None = None, **quota: Any) -> CampaignConfig:
    spec = {
        "population": {"name": "toy_population"},
        "strata": "kind",
        "quotas": {"total_min": total_min, **quota},
        "stages": [
            {"lenses": ["growth_lens"],
             "gate": {"name": "reject_ids", "params": {"ids": list(reject_at_gate)}}},
            {"lenses": ["safety_lens"]},
        ],
        "acceptance": {"name": "reject_ids", "params": {"ids": list(reject_at_acceptance)}},
        "review": {"reviewer": "toy_reviewer", "reject_on_flags": ["brief_conflict"]} if review else None,
        "budget": budget or {"max_evaluated": 100},
        "batch_size": batch_size,
        "seed": seed,
    }
    return CampaignConfig.model_validate({
        "registry": "toy.registry:build_registry",
        "nodes": {"safety_lens": {"profile": "test"}, "review": {"profile": "test"}},
        "campaign": spec,
    })
