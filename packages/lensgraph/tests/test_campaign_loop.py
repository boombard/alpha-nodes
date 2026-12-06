"""The campaign loop (`acampaign`): staged partial panels, reject-only review, budgets, persistence."""

from pathlib import Path
from typing import Any, ClassVar

import duckdb
import pytest
from lensgraph.campaign import (
    BatchProgress,
    CampaignConfig,
    CampaignRegistry,
    CampaignResult,
    Decision,
    DossierPolicy,
    acampaign,
    default_campaign_registry,
)
from lensgraph.executor.base import RunAborted
from lensgraph.graph import ParamsError
from lensgraph.llm import LLMProfile, ProfileRegistry
from lensgraph.node import CalcNode, NodeContext
from lensgraph.store.duckdb_index import DuckDBRunIndex
from lensgraph.store.files import FileBlobStore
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


def _registry() -> Any:
    registry = build_registry()
    registry.register(IndexStatsNode)
    return registry


METRIC_STAGE = {"nodes": ["index_stats"],
                "gate": {"name": "metric_gate", "params": {"node": "index_stats", "field": "index", "reject_below": 2}}}


class ExplodingPopulation(ToyPopulation):
    """Population whose snapshot must never be reached (setup validation comes first)."""

    name: ClassVar[str] = "exploding"

    async def snapshot(self, services: Any) -> Any:
        raise AssertionError("snapshot called before validation")


@pytest.fixture
def campaigns() -> CampaignRegistry:
    reg = default_campaign_registry()
    reg.register_population(ToyPopulation)
    reg.register_population(ExplodingPopulation)
    reg.register_policy(RejectIds)
    return reg


def _services(flagged: str = "archaeon", model: str = "test") -> dict[str, Any]:
    """Offline services: fake assays plus a profile answering safety and review by schema.

    The reviewer raises `brief_conflict` for candidates whose id contains `flagged`.
    """

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        schema = info.output_tools[0].parameters_json_schema
        if "summary" in schema.get("properties", {}):
            prompt = "".join(str(getattr(p, "content", "")) for m in messages for p in m.parts)
            payload = CONFLICT if f'"candidate": "{flagged}' in prompt else CLEAN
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


async def _run(config: CampaignConfig, campaigns: CampaignRegistry, root: Path,
               services: dict[str, Any] | None = None, **kwargs: Any) -> CampaignResult:
    return await acampaign(config, _registry(), campaigns, store_root=root,
                           services=services or _services(), **kwargs)


def _with(config: CampaignConfig, **change: Any) -> CampaignConfig:
    """Copy of `config` with campaign-spec fields replaced (validated, unlike `model_copy`)."""
    spec = {**config.campaign.model_dump(mode="json"), **change}
    return CampaignConfig.model_validate({**config.model_dump(mode="json"), "campaign": spec})


def _rows(root: Path, sql: str, *params: Any) -> list[tuple[Any, ...]]:
    con = duckdb.connect(str(root / "index.duckdb"), read_only=True)
    try:
        return con.execute(sql, list(params)).fetchall()
    finally:
        con.close()


def _node_rows(root: Path, result: CampaignResult) -> list[tuple[Any, ...]]:
    marks = ",".join("?" * len(result.run_ids))
    return _rows(root, f"SELECT run_id, node, candidate, cache_hit FROM node_results WHERE run_id IN ({marks})",
                 *result.run_ids)


async def test_campaign_meets_quotas_and_stops(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    seen: list[BatchProgress] = []
    result = await _run(_config(total_min=6), campaigns, tmp_path, on_batch=seen.append)
    assert result.stop_reason == "quotas_met"
    assert result.shortfall == []
    assert all(s.accepted >= s.target == 2 for s in result.strata)  # a batch may overshoot a target
    assert len(result.accepted) >= 6
    assert seen and seen[-1].accepted_total == len(result.accepted) and seen[-1].total_min == 6
    assert seen[-1].evaluated == result.evaluated and seen[0].batch == 0


async def test_small_stratum_shortfall_exhausted(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    result = await _run(_config(total_min=9), campaigns, tmp_path)
    assert result.stop_reason == "exhausted"
    assert [(s.stratum, s.target, s.accepted, s.reason) for s in result.shortfall] == [
        ("archaeon", 3, 2, "exhausted")
    ]
    assert len(result.accepted) == 8  # the target was not relaxed and not borrowed from others


async def test_stage_gate_rejects_before_later_lenses_run(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    bacteria = [i for i in ALL_IDS if i.startswith("bacterium")]
    result = await _run(_config(reject_at_gate=bacteria), campaigns, tmp_path)
    gated = {d.candidate for d in result.decisions if d.stage == "stage[0]" and d.outcome == "reject"}
    assert gated and all(c.startswith("bacterium") for c in gated)
    by_candidate: dict[str, set[str]] = {}
    for _run_id, node, candidate, _hit in _node_rows(tmp_path, result):
        by_candidate.setdefault(str(candidate), set()).add(node)
    for cand in gated:
        assert "growth_lens" in by_candidate[cand]
        assert "safety_lens" not in by_candidate[cand]
        assert not {d.stage for d in result.decisions if d.candidate == cand} - {"stage[0]"}
    assert any("safety_lens" in nodes for c, nodes in by_candidate.items() if c.startswith("yeast"))


async def test_review_flag_rejects_accepted_only(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    yeasts = [i for i in ALL_IDS if i.startswith("yeast")]
    result = await _run(_config(reject_at_gate=yeasts, review=True), campaigns, tmp_path)
    review = [d for d in result.decisions if d.stage == "review"]
    rejected = [d for d in review if d.outcome == "reject"]
    assert rejected and all(d.candidate.startswith("archaeon") for d in rejected)
    assert all(d.rule == "review" and "brief_conflict" in d.reason and "off brief" in d.reason
               for d in rejected)
    assert not any(d.candidate.startswith("yeast") for d in review)  # gated candidates never reviewed
    assert not any(c.id.startswith("archaeon") for c in result.accepted)
    reviewed = {c for _r, node, c, _h in _node_rows(tmp_path, result) if node == "review"}
    assert reviewed == {d.candidate for d in review}
    assert all(c.id.startswith("bacterium") for c in result.accepted)


async def test_last_stage_gate_rejecting_a_whole_batch_completes(
    campaigns: CampaignRegistry, tmp_path: Path
) -> None:
    config = _with(
        _config(total_min=3),
        stages=[{"lenses": ["growth_lens"]},
                {"lenses": ["safety_lens"], "gate": {"name": "reject_ids", "params": {"ids": ALL_IDS}}}],
    )
    result = await _run(config, campaigns, tmp_path)
    assert result.accepted == []
    assert result.stop_reason == "exhausted"
    assert not any(d.stage == "acceptance" for d in result.decisions)
    assert {d.stage for d in result.decisions if d.outcome == "reject"} == {"stage[1]"}


async def test_review_never_promotes(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    ids = [i for i in ALL_IDS if i.startswith("bacterium")]
    result = await _run(_config(reject_at_acceptance=ids, review=True), campaigns, tmp_path)
    assert not any(c.id.startswith("bacterium") for c in result.accepted)
    assert not any(d.stage == "review" and d.candidate.startswith("bacterium") for d in result.decisions)


async def test_failed_review_rejects(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    def bad(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        schema = info.output_tools[0].parameters_json_schema
        payload = {**CLEAN, "flags": [{"severity": "warn", "code": "nope", "text": "x", "cites": ["verdict.growth"]}]} \
            if "summary" in schema.get("properties", {}) else SAFE
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, payload)])

    services = _services()
    services["profiles"] = ProfileRegistry({"test": LLMProfile(name="test", model="test", max_retries=0)},
                                           model_overrides={"test": FunctionModel(bad)})
    result = await _run(_config(review=True, total_min=1), campaigns, tmp_path, services)
    assert result.accepted == []
    assert {d.rule for d in result.decisions if d.stage == "review"} == {"review_failed"}


async def test_budget_evaluated_stops(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    result = await _run(_config(total_min=9, budget={"max_evaluated": 5}), campaigns, tmp_path)
    assert result.stop_reason == "budget_evaluated"
    assert result.evaluated == 5 == len(result.draws)
    reasons = {s.stratum: s.reason for s in result.shortfall}
    assert "stopped" in reasons.values()
    assert reasons.get("archaeon", "exhausted") == "exhausted"  # its 2 members were all drawn


async def test_budget_cost_stops(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    config = _config(total_min=9, budget={"max_evaluated": 100, "max_llm_cost_usd": 1e-9})
    result = await _run(config, campaigns, tmp_path, _services(model="anthropic:claude-haiku-5-5"))
    assert result.stop_reason == "budget_cost"
    assert result.llm_cost_usd >= 1e-9
    assert result.evaluated == 4  # one batch overshoots, then the check stops the next


async def test_cost_unknown_stops(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    config = _config(total_min=9, budget={"max_evaluated": 100, "max_llm_cost_usd": 5.0})
    result = await _run(config, campaigns, tmp_path)  # model "test" has no price
    assert result.stop_reason == "cost_unknown"
    assert result.evaluated == 4


async def test_unknown_cost_ignored_without_cost_cap(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    result = await _run(_config(), campaigns, tmp_path)
    assert result.stop_reason == "quotas_met"
    assert result.llm_cost_usd == 0.0


async def test_wall_time_stops(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    now = {"t": 0.0}

    def tick(_p: BatchProgress) -> None:
        now["t"] += 100

    config = _config(total_min=9, budget={"max_evaluated": 100, "max_wall_s": 50})
    result = await _run(config, campaigns, tmp_path, clock=lambda: now["t"], on_batch=tick)
    assert result.stop_reason == "budget_wall_time"
    assert result.evaluated == 4


async def test_wall_time_counts_the_snapshot(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    now = {"t": 0.0}

    class Slow(ToyPopulation):
        name: ClassVar[str] = "slow"

        async def snapshot(self, services: Any) -> Any:
            now["t"] += 100  # a slow listing
            return await super().snapshot(services)

    campaigns.register_population(Slow)
    config = _with(_config(total_min=9, budget={"max_evaluated": 100, "max_wall_s": 50}),
                   population={"name": "slow"})
    result = await _run(config, campaigns, tmp_path, clock=lambda: now["t"])
    assert result.stop_reason == "budget_wall_time"
    assert result.evaluated == 0


@pytest.mark.parametrize("per", [{"bacterium": 1, "yeast": 1}, {"bacterium": 2}])
async def test_explicit_quotas_below_total_min_rejected(
    per: dict[str, int], campaigns: CampaignRegistry, tmp_path: Path
) -> None:
    config = _with(_config(), quotas={"total_min": 5, "mode": "explicit", "per_stratum_min": per})
    with pytest.raises(ParamsError, match=rf"\({sum(per.values())}\).*\(5\)"):
        await _run(config, campaigns, tmp_path)
    assert not (tmp_path / "index.duckdb").exists()


async def test_draws_and_decisions_persisted(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    result = await _run(_config(review=True, total_min=6), campaigns, tmp_path)
    cid = result.campaign_id
    assert _rows(tmp_path, "SELECT status, snapshot_hash FROM campaigns WHERE campaign_id = ?", cid) == [
        ("ok", result.snapshot_hash)
    ]
    draws = _rows(tmp_path, "SELECT batch, stratum, candidate FROM campaign_draws"
                  " WHERE campaign_id = ? ORDER BY seq", cid)
    assert draws == [(d.batch, d.stratum, d.candidate) for d in result.draws]
    decisions = _rows(tmp_path, "SELECT candidate, stratum, batch, stage, outcome, rule, reason, run_id"
                      " FROM campaign_decisions WHERE campaign_id = ? ORDER BY seq", cid)
    assert decisions == [(d.candidate, d.stratum, d.batch, d.stage, d.outcome, d.rule, d.reason, d.run_id)
                         for d in result.decisions]
    runs = _rows(tmp_path, "SELECT run_id FROM campaign_runs WHERE campaign_id = ? ORDER BY seq", cid)
    assert [r[0] for r in runs] == result.run_ids
    # one decision per drawn candidate per stage reached
    for d in result.draws:
        stages = [x.stage for x in result.decisions if x.candidate == d.candidate]
        assert len(stages) == len(set(stages))
        assert stages[0] == "stage[0]"
    assert sum(x.stage == "stage[0]" for x in result.decisions) == len(result.draws)
    index = DuckDBRunIndex(tmp_path / "index.duckdb")
    h = index.campaign_result_hash(cid)
    index.close()
    assert h is not None
    assert FileBlobStore(tmp_path / "blobs").get(h) == result


async def test_same_seed_same_draws(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    a = await _run(_config(seed=3), campaigns, tmp_path / "a")
    b = await _run(_config(seed=3), campaigns, tmp_path / "b")
    c = await _run(_config(seed=4), campaigns, tmp_path / "c")
    assert a.draws == b.draws
    assert a.draws != c.draws


async def test_rerun_with_bigger_quota_reuses_cache(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    first = await _run(_config(total_min=3), campaigns, tmp_path)
    second = await _run(_config(total_min=6), campaigns, tmp_path)
    assert second.campaign_id != first.campaign_id
    old = {d.candidate for d in first.draws}
    assert old <= {d.candidate for d in second.draws}
    fetches = {"assay_raw", "tox_notes", "reference_panel"}  # fetch nodes are not memoized (layer 1 caches them)
    rows = [r for r in _node_rows(tmp_path, second) if r[2] in old and r[1] not in fetches]
    assert rows and all(r[3] for r in rows)


@pytest.mark.parametrize(
    "change",
    [
        {"acceptance": {"name": "nope"}},
        {"population": {"name": "exploding", "params": {"x": 1}}},
        {"stages": [{"lenses": ["no_such_lens"]}]},
        {"stages": [{"lenses": ["growth_lens"], "gate": {"name": "no_gate"}}]},
        {"review": {"reviewer": "growth_lens", "reject_on_flags": ["brief_conflict"]}},
        {"review": {"reviewer": "toy_reviewer", "reject_on_flags": ["not_a_flag"]}},
    ],
)
async def test_unknown_policy_name_fails_before_snapshot(
    change: dict[str, Any], campaigns: CampaignRegistry, tmp_path: Path
) -> None:
    with pytest.raises(ParamsError):
        await _run(_with(_config(), **change), campaigns, tmp_path)
    assert not (tmp_path / "index.duckdb").exists()


async def test_error_names_the_bad_registered_name(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    with pytest.raises(ParamsError, match="nope"):
        await _run(_with(_config(), acceptance={"name": "nope"}), campaigns, tmp_path)


async def test_exploding_population_is_reached_only_after_validation(
    campaigns: CampaignRegistry, tmp_path: Path
) -> None:
    with pytest.raises(AssertionError):
        await _run(_with(_config(), population={"name": "exploding"}), campaigns, tmp_path)


async def test_members_without_stratum_attr_are_excluded(tmp_path: Path) -> None:
    from lensgraph.campaign import PopulationSnapshot
    from lensgraph.types import CandidateRef

    class Partial(ToyPopulation):
        name: ClassVar[str] = "partial"

        async def snapshot(self, services: Any) -> PopulationSnapshot:
            base = await super().snapshot(services)
            extra = CandidateRef(id="zz-nokind")
            return PopulationSnapshot(members=[*base.members, extra])

    reg = default_campaign_registry()
    reg.register_population(Partial)
    reg.register_policy(RejectIds)
    result = await _run(_with(_config(total_min=3), population={"name": "partial"}), reg, tmp_path)
    assert all(d.candidate != "zz-nokind" for d in result.draws)
    snap = FileBlobStore(tmp_path / "blobs").get(result.snapshot_hash)
    assert [(e.id, e.reason) for e in snap.excluded] == [("zz-nokind", "no kind")]
    original = await Partial().snapshot({})
    stored = {k: v for k, v in snap.model_dump().items() if k not in ("members", "excluded")}
    assert stored == {k: v for k, v in original.model_dump().items() if k not in ("members", "excluded")}
    assert [m.id for m in snap.members] == [m.id for m in original.members if m.id != "zz-nokind"]


async def test_abort_marks_campaign_aborted(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    services = _services()
    services["assays"].fail_for = set(ALL_IDS)
    config = _config()
    with pytest.raises(RunAborted):
        await _run(config, campaigns, tmp_path, services)
    rows = _rows(tmp_path, "SELECT status, result_hash FROM campaigns")
    assert rows == [("aborted", None)]
    # the draws made before the abort stay recorded, so a rerun can resume from the cache
    assert _rows(tmp_path, "SELECT count(*) FROM campaign_draws")[0][0] > 0


def _with_metric_stage(config: CampaignConfig, stage: dict[str, Any] = METRIC_STAGE) -> CampaignConfig:
    stages = config.campaign.model_dump(mode="json")["stages"]
    return _with(config, stages=[stages[0], stage, stages[1]])


async def test_metric_stage_rejects_without_running_later_lenses(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    result = await _run(_with_metric_stage(_config(total_min=9, batch_size=11)), campaigns, tmp_path)
    metric = {d.candidate: d for d in result.decisions if d.stage == "stage[1]"}
    rejected = {c for c, d in metric.items() if d.outcome == "reject"}
    assert rejected == {c for c in metric if c.endswith("-1")}  # -1 < 2 rejects; -3 (None) passes
    assert metric["bacterium-3"].outcome == "pass"
    assert all(d.rule == "metric_gate" for d in metric.values())
    nodes: dict[str, set[str]] = {}
    for _run_id, node, candidate, _hit in _node_rows(tmp_path, result):
        nodes.setdefault(str(candidate), set()).add(node)
    for cand in rejected:
        assert "growth_lens" in nodes[cand]
        assert "safety_lens" not in nodes[cand]
    assert all("safety_lens" in nodes[c] for c in metric if c not in rejected)


async def test_node_stage_nodes_are_computed_once_and_reused_by_later_stages(
    campaigns: CampaignRegistry, tmp_path: Path
) -> None:
    result = await _run(_with_metric_stage(_config(total_min=9, batch_size=11)), campaigns, tmp_path)
    passed = {d.candidate for d in result.decisions if d.stage == "stage[1]" and d.outcome == "pass"}
    assert passed
    for cand in passed:
        rows = _rows(
            tmp_path,
            "SELECT r.stage, n.cache_hit FROM node_results n JOIN campaign_runs r ON r.run_id = n.run_id "
            "WHERE r.campaign_id = ? AND n.node = 'index_stats' AND n.candidate = ? ORDER BY r.seq",
            result.campaign_id, cand,
        )
        assert rows[0] == ("stage[1]", False), (cand, rows)
        assert [r for r in rows[1:] if not r[1]] == [], (cand, rows)  # later runs only hit the cache


@pytest.mark.parametrize(
    "stage",
    [
        {**METRIC_STAGE, "gate": {"name": "metric_gate", "params": {"node": "index_stats", "field": "nope", "reject_below": 2}}},
        {**METRIC_STAGE, "gate": {"name": "metric_gate", "params": {"node": "growth_rate", "field": "index", "reject_below": 2}}},
        {**METRIC_STAGE, "nodes": ["not_a_node"]},
        {**METRIC_STAGE, "gate": {"name": "evidence_floor", "params": {"min_direction": 0, "min_evidence_share": 0}}},
    ],
)
async def test_bad_metric_stage_fails_before_snapshot(stage: dict[str, Any], campaigns: CampaignRegistry, tmp_path: Path) -> None:
    with pytest.raises(ParamsError):
        await _run(_with_metric_stage(_config(), stage), campaigns, tmp_path)
    assert not (tmp_path / "index.duckdb").exists()


async def test_metric_gate_on_a_lens_stage_is_a_setup_error(campaigns: CampaignRegistry, tmp_path: Path) -> None:
    config = _config()
    stages = config.campaign.model_dump(mode="json")["stages"]
    stages[0]["gate"] = METRIC_STAGE["gate"]
    with pytest.raises(ParamsError, match="node stage"):
        await _run(_with(config, stages=stages), campaigns, tmp_path)


def test_last_stage_cannot_be_a_node_stage() -> None:
    with pytest.raises(ValueError, match="last stage"):
        _with(_config(), stages=[{"lenses": ["growth_lens"]}, METRIC_STAGE])
