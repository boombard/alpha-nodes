"""The campaign loop (`acampaign`): staged partial panels, reject-only review, budgets, persistence."""

import asyncio
from pathlib import Path
from typing import Any, ClassVar

import pytest
from campaign_helpers import (
    ALL_IDS,
    CLEAN,
    DISAGREE,
    METRIC_STAGE,
    SAFE,
    RejectIds,
    _config,
    _registry,
    _services,
)
from lensgraph.campaign import (
    BatchProgress,
    CampaignConfig,
    CampaignRegistry,
    CampaignResult,
    PopulationSnapshot,
    acampaign,
    default_campaign_registry,
    draw_order,
)
from lensgraph.db.engine import make_engine
from lensgraph.executor.base import RunAborted
from lensgraph.graph import ParamsError
from lensgraph.llm import LLMProfile, ProfileRegistry
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex
from lensgraph.types import CandidateRef
from pg_fixtures import copy_store, location_for
from pydantic import BaseModel, ConfigDict
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import text
from toy.population import ToyPopulation


async def _run(config: CampaignConfig, campaigns: CampaignRegistry, store: StoreLocation,
               services: dict[str, Any] | None = None, **kwargs: Any) -> CampaignResult:
    return await acampaign(config, _registry(), campaigns, store=store,
                           services=services or _services(), **kwargs)


def _with(config: CampaignConfig, **change: Any) -> CampaignConfig:
    """Copy of `config` with campaign-spec fields replaced (validated, unlike `model_copy`)."""
    spec = {**config.campaign.model_dump(mode="json"), **change}
    return CampaignConfig.model_validate({**config.model_dump(mode="json"), "campaign": spec})


def _rows(store: StoreLocation, sql: str, *params: Any) -> list[tuple[Any, ...]]:
    """Run `sql` (with `?` placeholders) on the run-index database and return its rows."""
    query = "".join(part + (f":p{i}" if i < len(params) else "") for i, part in enumerate(sql.split("?")))
    engine = make_engine(store.index_dsn)
    try:
        with engine.connect() as con:
            return [tuple(r) for r in con.execute(text(query), {f"p{i}": v for i, v in enumerate(params)})]
    finally:
        engine.dispose()


def _node_rows(store: StoreLocation, result: CampaignResult) -> list[tuple[Any, ...]]:
    marks = ",".join("?" * len(result.run_ids))
    return _rows(store, f"SELECT run_id, node, candidate, cache_hit FROM node_results WHERE run_id IN ({marks})",
                 *result.run_ids)


async def test_campaign_meets_quotas_and_stops(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    seen: list[BatchProgress] = []
    result = await _run(_config(total_min=6), campaigns, store_location, on_batch=seen.append)
    assert result.stop_reason == "quotas_met"
    assert result.shortfall == []
    assert all(s.accepted >= s.target == 2 for s in result.strata)  # a batch may overshoot a target
    assert len(result.accepted) >= 6
    assert seen and seen[-1].accepted_total == len(result.accepted) and seen[-1].total_min == 6
    assert seen[-1].evaluated == result.evaluated and seen[0].batch == 0


async def test_small_stratum_shortfall_exhausted(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    result = await _run(_config(total_min=9), campaigns, store_location)
    assert result.stop_reason == "exhausted"
    assert [(s.stratum, s.target, s.accepted, s.reason) for s in result.shortfall] == [
        ("archaeon", 3, 2, "exhausted")
    ]
    assert len(result.accepted) == 8  # the target was not relaxed and not borrowed from others


async def test_stage_gate_rejects_before_later_lenses_run(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    bacteria = [i for i in ALL_IDS if i.startswith("bacterium")]
    result = await _run(_config(reject_at_gate=bacteria), campaigns, store_location)
    gated = {d.candidate for d in result.decisions if d.stage == "stage[0]" and d.outcome == "reject"}
    assert gated and all(c.startswith("bacterium") for c in gated)
    by_candidate: dict[str, set[str]] = {}
    for _run_id, node, candidate, _hit in _node_rows(store_location, result):
        by_candidate.setdefault(str(candidate), set()).add(node)
    for cand in gated:
        assert "growth_lens" in by_candidate[cand]
        assert "safety_lens" not in by_candidate[cand]
        assert not {d.stage for d in result.decisions if d.candidate == cand} - {"stage[0]"}
    assert any("safety_lens" in nodes for c, nodes in by_candidate.items() if c.startswith("yeast"))


async def test_review_flag_rejects_accepted_only(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    yeasts = [i for i in ALL_IDS if i.startswith("yeast")]
    result = await _run(_config(reject_at_gate=yeasts, review=True), campaigns, store_location)
    review = [d for d in result.decisions if d.stage == "review"]
    rejected = [d for d in review if d.outcome == "reject"]
    assert rejected and all(d.candidate.startswith("archaeon") for d in rejected)
    assert all(d.rule == "review" and "brief_conflict" in d.reason and "off brief" in d.reason
               for d in rejected)
    assert not any(d.candidate.startswith("yeast") for d in review)  # gated candidates never reviewed
    assert not any(c.id.startswith("archaeon") for c in result.accepted)
    reviewed = {c for _r, node, c, _h in _node_rows(store_location, result) if node == "review"}
    assert reviewed == {d.candidate for d in review}
    assert all(c.id.startswith("bacterium") for c in result.accepted)


async def test_lens_disagreement_passes_and_is_recorded(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    """A review raising only `lens_disagreement` does not reject; the pass decision's reason names it."""
    yeasts = [i for i in ALL_IDS if i.startswith("yeast")]
    services = _services(flagged_payload=DISAGREE)
    result = await _run(_config(reject_at_gate=yeasts, review=True), campaigns, store_location, services)
    review = [d for d in result.decisions if d.stage == "review"]
    flagged = [d for d in review if d.candidate.startswith("archaeon")]
    assert flagged and all(d.outcome == "pass" and d.rule == "review" for d in flagged)
    assert all("lens_disagreement: growth up, safety down" in d.reason for d in flagged)
    assert {d.reason for d in review if not d.candidate.startswith("archaeon")} == {"no rejecting flags"}
    assert any(c.id.startswith("archaeon") for c in result.accepted)


async def test_reject_on_lens_disagreement_is_a_valid_config(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    review = {"reviewer": "toy_reviewer", "reject_on_flags": ["lens_disagreement"]}
    result = await _run(_with(_config(review=True), review=review), campaigns, store_location,
                        _services(flagged_payload=DISAGREE))
    rejected = [d for d in result.decisions if d.stage == "review" and d.outcome == "reject"]
    assert rejected and all("lens_disagreement" in d.reason for d in rejected)


async def test_last_stage_gate_rejecting_a_whole_batch_completes(
    campaigns: CampaignRegistry, tmp_path: Path, store_location
) -> None:
    config = _with(
        _config(total_min=3),
        stages=[{"lenses": ["growth_lens"]},
                {"lenses": ["safety_lens"], "gate": {"name": "reject_ids", "params": {"ids": ALL_IDS}}}],
    )
    result = await _run(config, campaigns, store_location)
    assert result.accepted == []
    assert result.stop_reason == "exhausted"
    assert not any(d.stage == "acceptance" for d in result.decisions)
    assert {d.stage for d in result.decisions if d.outcome == "reject"} == {"stage[1]"}


async def test_review_never_promotes(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    ids = [i for i in ALL_IDS if i.startswith("bacterium")]
    result = await _run(_config(reject_at_acceptance=ids, review=True), campaigns, store_location)
    assert not any(c.id.startswith("bacterium") for c in result.accepted)
    assert not any(d.stage == "review" and d.candidate.startswith("bacterium") for d in result.decisions)


async def test_failed_review_rejects(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    def bad(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        schema = info.output_tools[0].parameters_json_schema
        payload = {**CLEAN, "flags": [{"severity": "warn", "code": "nope", "text": "x", "cites": ["verdict.growth"]}]} \
            if "summary" in schema.get("properties", {}) else SAFE
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, payload)])

    services = _services()
    services["profiles"] = ProfileRegistry({"test": LLMProfile(name="test", model="test", max_retries=0)},
                                           model_overrides={"test": FunctionModel(bad)})
    result = await _run(_config(review=True, total_min=1), campaigns, store_location, services)
    assert result.accepted == []
    assert {d.rule for d in result.decisions if d.stage == "review"} == {"review_failed"}


async def test_budget_evaluated_stops(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    result = await _run(_config(total_min=9, budget={"max_evaluated": 5}), campaigns, store_location)
    assert result.stop_reason == "budget_evaluated"
    assert result.evaluated == 5 == len(result.draws)
    reasons = {s.stratum: s.reason for s in result.shortfall}
    assert "stopped" in reasons.values()
    assert reasons.get("archaeon", "exhausted") == "exhausted"  # its 2 members were all drawn


async def test_budget_cost_stops(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    config = _config(total_min=9, budget={"max_evaluated": 100, "max_llm_cost_usd": 1e-9})
    result = await _run(config, campaigns, store_location, _services(model="anthropic:claude-haiku-5-5"))
    assert result.stop_reason == "budget_cost"
    assert result.llm_cost_usd >= 1e-9
    assert result.evaluated == 4  # one batch overshoots, then the check stops the next


async def test_cost_unknown_stops(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    config = _config(total_min=9, budget={"max_evaluated": 100, "max_llm_cost_usd": 5.0})
    result = await _run(config, campaigns, store_location)  # model "test" has no price
    assert result.stop_reason == "cost_unknown"
    assert result.evaluated == 4


async def test_unknown_cost_ignored_without_cost_cap(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    result = await _run(_config(), campaigns, store_location)
    assert result.stop_reason == "quotas_met"
    assert result.llm_cost_usd == 0.0


async def test_wall_time_stops(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    now = {"t": 0.0}

    def tick(_p: BatchProgress) -> None:
        now["t"] += 100

    config = _config(total_min=9, budget={"max_evaluated": 100, "max_wall_s": 50})
    result = await _run(config, campaigns, store_location, clock=lambda: now["t"], on_batch=tick)
    assert result.stop_reason == "budget_wall_time"
    assert result.evaluated == 4


async def test_wall_time_counts_the_snapshot(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    now = {"t": 0.0}

    class Slow(ToyPopulation):
        name: ClassVar[str] = "slow"

        async def snapshot(self, services: Any) -> Any:
            now["t"] += 100  # a slow listing
            return await super().snapshot(services)

    campaigns.register_population(Slow)
    config = _with(_config(total_min=9, budget={"max_evaluated": 100, "max_wall_s": 50}),
                   population={"name": "slow"})
    result = await _run(config, campaigns, store_location, clock=lambda: now["t"])
    assert result.stop_reason == "budget_wall_time"
    assert result.evaluated == 0


@pytest.mark.parametrize("per", [{"bacterium": 1, "yeast": 1}, {"bacterium": 2}])
async def test_explicit_quotas_below_total_min_rejected(
    per: dict[str, int], campaigns: CampaignRegistry, tmp_path: Path, store_location
) -> None:
    config = _with(_config(), quotas={"total_min": 5, "mode": "explicit", "per_stratum_min": per})
    with pytest.raises(ParamsError, match=rf"\({sum(per.values())}\).*\(5\)"):
        await _run(config, campaigns, store_location)
    assert _rows(store_location, "SELECT count(*) FROM campaigns") == [(0,)]


async def test_draws_and_decisions_persisted(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    result = await _run(_config(review=True, total_min=6), campaigns, store_location)
    cid = result.campaign_id
    assert _rows(store_location, "SELECT status, snapshot_hash FROM campaigns WHERE campaign_id = ?", cid) == [
        ("ok", result.snapshot_hash)
    ]
    draws = _rows(store_location, "SELECT batch, stratum, candidate FROM campaign_draws"
                  " WHERE campaign_id = ? ORDER BY seq", cid)
    assert draws == [(d.batch, d.stratum, d.candidate) for d in result.draws]
    decisions = _rows(store_location, "SELECT candidate, stratum, batch, stage, outcome, rule, reason, run_id"
                      " FROM campaign_decisions WHERE campaign_id = ? ORDER BY seq", cid)
    assert decisions == [(d.candidate, d.stratum, d.batch, d.stage, d.outcome, d.rule, d.reason, d.run_id)
                         for d in result.decisions]
    runs = _rows(store_location, "SELECT run_id FROM campaign_runs WHERE campaign_id = ? ORDER BY seq", cid)
    assert [r[0] for r in runs] == result.run_ids
    # one decision per drawn candidate per stage reached
    for d in result.draws:
        stages = [x.stage for x in result.decisions if x.candidate == d.candidate]
        assert len(stages) == len(set(stages))
        assert stages[0] == "stage[0]"
    assert sum(x.stage == "stage[0]" for x in result.decisions) == len(result.draws)
    index = PostgresRunIndex.open(store_location.index_dsn)
    h = index.campaign_result_hash(cid)
    index.close()
    assert h is not None
    assert FileBlobStore(tmp_path / "blobs").get(h) == result


async def test_same_seed_same_draws(campaigns: CampaignRegistry, store_factory) -> None:
    a = await _run(_config(seed=3), campaigns, store_factory("a"))
    b = await _run(_config(seed=3), campaigns, store_factory("b"))
    c = await _run(_config(seed=4), campaigns, store_factory("c"))
    assert a.draws == b.draws
    assert a.draws != c.draws


async def test_rerun_with_bigger_quota_reuses_cache(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    first = await _run(_config(total_min=3), campaigns, store_location)
    second = await _run(_config(total_min=6), campaigns, store_location)
    assert second.campaign_id != first.campaign_id
    old = {d.candidate for d in first.draws}
    assert old <= {d.candidate for d in second.draws}
    fetches = {"assay_raw", "tox_notes", "reference_panel"}  # fetch nodes are not memoized (layer 1 caches them)
    rows = [r for r in _node_rows(store_location, second) if r[2] in old and r[1] not in fetches]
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
        {"review": {"reviewer": "toy_reviewer", "reject_on_flags": ["brief_conflict"], "evidence": ["no_such_node"]}},
    ],
)
async def test_unknown_policy_name_fails_before_snapshot(
    change: dict[str, Any], campaigns: CampaignRegistry, tmp_path: Path, store_location
) -> None:
    with pytest.raises(ParamsError):
        await _run(_with(_config(), **change), campaigns, store_location)
    assert _rows(store_location, "SELECT count(*) FROM campaigns") == [(0,)]


async def test_error_names_the_bad_registered_name(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    with pytest.raises(ParamsError, match="nope"):
        await _run(_with(_config(), acceptance={"name": "nope"}), campaigns, store_location)


async def test_exploding_population_is_reached_only_after_validation(
    campaigns: CampaignRegistry, tmp_path: Path, store_location
) -> None:
    with pytest.raises(AssertionError):
        await _run(_with(_config(), population={"name": "exploding"}), campaigns, store_location)


async def test_members_without_stratum_attr_are_excluded(tmp_path: Path, store_location) -> None:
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
    result = await _run(_with(_config(total_min=3), population={"name": "partial"}), reg, store_location)
    assert all(d.candidate != "zz-nokind" for d in result.draws)
    snap = FileBlobStore(tmp_path / "blobs").get(result.snapshot_hash)
    assert [(e.id, e.reason) for e in snap.excluded] == [("zz-nokind", "no kind")]
    original = await Partial().snapshot({})
    stored = {k: v for k, v in snap.model_dump().items() if k not in ("members", "excluded")}
    assert stored == {k: v for k, v in original.model_dump().items() if k not in ("members", "excluded")}
    assert [m.id for m in snap.members] == [m.id for m in original.members if m.id != "zz-nokind"]


async def test_abort_marks_campaign_aborted(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    services = _services()
    services["assays"].fail_for = set(ALL_IDS)
    config = _config()
    with pytest.raises(RunAborted):
        await _run(config, campaigns, store_location, services)
    rows = _rows(store_location, "SELECT status, result_hash FROM campaigns")
    assert rows == [("aborted", None)]
    # the draws made before the abort stay recorded, so a rerun can resume from the cache
    assert _rows(store_location, "SELECT count(*) FROM campaign_draws")[0][0] > 0


def _with_metric_stage(config: CampaignConfig, stage: dict[str, Any] = METRIC_STAGE) -> CampaignConfig:
    stages = config.campaign.model_dump(mode="json")["stages"]
    return _with(config, stages=[stages[0], stage, stages[1]])


class FinishedCampaign(BaseModel):
    """A finished campaign and the store it wrote, for read-only assertions in a shared fixture."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    store: StoreLocation
    result: CampaignResult


def _run_once(config: CampaignConfig, store: StoreLocation) -> FinishedCampaign:
    """Run `config` to completion into `store` (toy population, `reject_ids` policy) for a module fixture."""
    campaigns = default_campaign_registry()
    campaigns.register_population(ToyPopulation)
    campaigns.register_policy(RejectIds)
    return FinishedCampaign(store=store, result=asyncio.run(_run(config, campaigns, store)))


@pytest.fixture(scope="module")
def metric_stage_run(tmp_path_factory: pytest.TempPathFactory, pg_session_dsn_factory) -> FinishedCampaign:
    """`_with_metric_stage(_config(total_min=9, batch_size=11))` run once for the two tests below."""
    return _run_once(_with_metric_stage(_config(total_min=9, batch_size=11)), location_for(tmp_path_factory.mktemp("metric_stage"), pg_session_dsn_factory()))


def test_metric_stage_rejects_without_running_later_lenses(metric_stage_run: FinishedCampaign) -> None:
    result = metric_stage_run.result
    metric = {d.candidate: d for d in result.decisions if d.stage == "stage[1]"}
    rejected = {c for c, d in metric.items() if d.outcome == "reject"}
    assert rejected == {c for c in metric if c.endswith("-1")}  # -1 < 2 rejects; -3 (None) passes
    assert metric["bacterium-3"].outcome == "pass"
    assert all(d.rule == "metric_gate" for d in metric.values())
    nodes: dict[str, set[str]] = {}
    for _run_id, node, candidate, _hit in _node_rows(metric_stage_run.store, result):
        nodes.setdefault(str(candidate), set()).add(node)
    for cand in rejected:
        assert "growth_lens" in nodes[cand]
        assert "safety_lens" not in nodes[cand]
    assert all("safety_lens" in nodes[c] for c in metric if c not in rejected)


def test_node_stage_nodes_are_computed_once_and_reused_by_later_stages(metric_stage_run: FinishedCampaign) -> None:
    result = metric_stage_run.result
    passed = {d.candidate for d in result.decisions if d.stage == "stage[1]" and d.outcome == "pass"}
    assert passed
    for cand in passed:
        rows = _rows(
            metric_stage_run.store,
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
async def test_bad_metric_stage_fails_before_snapshot(stage: dict[str, Any], campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    with pytest.raises(ParamsError):
        await _run(_with_metric_stage(_config(), stage), campaigns, store_location)
    assert _rows(store_location, "SELECT count(*) FROM campaigns") == [(0,)]


async def test_metric_gate_on_a_lens_stage_is_a_setup_error(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    config = _config()
    stages = config.campaign.model_dump(mode="json")["stages"]
    stages[0]["gate"] = METRIC_STAGE["gate"]
    with pytest.raises(ParamsError, match="node stage"):
        await _run(_with(config, stages=stages), campaigns, store_location)


def test_last_stage_cannot_be_a_node_stage() -> None:
    with pytest.raises(ValueError, match="last stage"):
        _with(_config(), stages=[{"lenses": ["growth_lens"]}, METRIC_STAGE])


async def test_review_evidence_is_wired_into_the_review_run(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    """A known evidence node becomes an optional input of the review node of the review run."""
    review = {"reviewer": "toy_reviewer", "reject_on_flags": ["brief_conflict"], "evidence": ["growth_rate"]}
    outcome = await _run(_with(_config(), review=review), campaigns, store_location)
    assert outcome.decisions


async def test_metric_stage_override_reaches_the_gate_through_candidate_attrs(
        campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    params = {**METRIC_STAGE["gate"]["params"], "by_attr": "kind", "overrides": {"bacterium": {"reject_below": -5}}}
    stage = {**METRIC_STAGE, "gate": {"name": "metric_gate", "params": params}}
    result = await _run(_with_metric_stage(_config(total_min=9, batch_size=11), stage), campaigns, store_location)
    metric = {d.candidate: d for d in result.decisions if d.stage == "stage[1]"}
    assert metric["bacterium-1"].outcome == "pass" and "kind=bacterium" in metric["bacterium-1"].reason
    assert all(d.outcome == "reject" for c, d in metric.items() if c.endswith("-1") and not c.startswith("bacterium"))


# -- ranked draw (design/core/campaigns.md, Loop: the draw step) -----------------------------


def _ranked(**kw: Any) -> CampaignConfig:
    """A pass-all, one-per-stratum config drawing one candidate per batch, ranked by `toy_score`."""
    return _with(_config(total_min=3, batch_size=1, **kw), draw={"node": "toy_score"})


@pytest.fixture(scope="module")
def ranked_run(tmp_path_factory: pytest.TempPathFactory, pg_session_dsn_factory) -> FinishedCampaign:
    """The `_ranked()` campaign run once for the four read-only tests below."""
    return _run_once(_ranked(), location_for(tmp_path_factory.mktemp("ranked"), pg_session_dsn_factory()))


def test_ranked_draw_takes_best_first(ranked_run: FinishedCampaign) -> None:
    result = ranked_run.result
    assert result.stop_reason == "quotas_met"
    assert sorted(c.id for c in result.accepted) == ["archaeon-2", "bacterium-5", "yeast-4"]
    assert [d.candidate for d in result.draws if d.stratum == "bacterium"] == ["bacterium-5"]


def test_draw_run_linked_with_batch_number_0_stage_draw(ranked_run: FinishedCampaign) -> None:
    result = ranked_run.result
    runs = _rows(ranked_run.store, "SELECT run_id, batch, stage FROM campaign_runs WHERE campaign_id = ? ORDER BY seq",
                 result.campaign_id)
    assert runs[0][1:] == (0, "draw") and runs[0][0] == result.run_ids[0]
    assert sum(r[2] == "draw" for r in runs) == 1  # scored once, not per batch
    assert {r[1] for r in _node_rows(ranked_run.store, result) if r[0] == result.run_ids[0]} == {"toy_score"}


async def test_draw_records_carry_score(ranked_run: FinishedCampaign, campaigns: CampaignRegistry, store_factory) -> None:
    assert {d.candidate: d.score for d in ranked_run.result.draws}["bacterium-5"] == 5.0
    unranked = await _run(_config(total_min=3, batch_size=1), campaigns, store_factory("plain"))
    assert all(d.score is None for d in unranked.draws)


def test_ranked_campaign_index_reads_carry_score(ranked_run: FinishedCampaign) -> None:
    result = ranked_run.result
    index = PostgresRunIndex.open(ranked_run.store.index_dsn)
    try:
        stored = index.campaign_draws(result.campaign_id)
    finally:
        index.close()
    assert stored == result.draws
    assert {d.candidate: d.score for d in stored}["bacterium-5"] == 5.0


async def test_unscored_members_are_drawn_last(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    result = await _run(_with(_config(total_min=5, batch_size=20, reject_at_acceptance=ALL_IDS),
                              draw={"node": "toy_score"}), campaigns, store_location)
    order = [d.candidate for d in result.draws if d.stratum == "bacterium"]
    assert order == ["bacterium-5", "bacterium-4", "bacterium-2", "bacterium-1", "bacterium-3"]
    assert next(d for d in result.draws if d.candidate == "bacterium-3").score is None


@pytest.mark.parametrize("node", ["no_such_node", "growth_rate", "no_score"])
async def test_draw_node_not_shared_or_unknown_raises_params_error(
        node: str, campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    config = _with(_config(), draw={"node": node})
    with pytest.raises(ParamsError, match=node):
        await _run(config, campaigns, store_location)


async def test_draw_output_without_score_raises_params_error(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    with pytest.raises(ParamsError, match="score"):
        await _run(_with(_config(), draw={"node": "no_score"}), campaigns, store_location)
    assert _rows(store_location, "SELECT count(*) FROM campaigns") == [(0,)]  # failed in setup, before any run


async def test_no_draw_spec_keeps_seeded_shuffle(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    result = await _run(_config(total_min=9, seed=3), campaigns, store_location)
    for stratum in ("bacterium", "yeast", "archaeon"):
        members = [i for i in ALL_IDS if i.startswith(stratum)]
        drawn = [d.candidate for d in result.draws if d.stratum == stratum]
        assert drawn == draw_order(members, seed=3, stratum=stratum)[:len(drawn)]
    assert all(r[2] != "draw" for r in _rows(
        store_location, "SELECT run_id, batch, stage FROM campaign_runs WHERE campaign_id = ?", result.campaign_id))


def _resume_config() -> CampaignConfig:
    """A multi-batch ranked campaign (two batches of two per stratum round)."""
    return _with(_config(total_min=6, batch_size=2), draw={"node": "toy_score"})


@pytest.fixture(scope="module")
def resume_run(tmp_path_factory: pytest.TempPathFactory, pg_session_dsn_factory) -> FinishedCampaign:
    """`_resume_config()` run once; the resume test resumes a copy of its store."""
    return _run_once(_resume_config(), location_for(tmp_path_factory.mktemp("resume"), pg_session_dsn_factory()))


async def test_ranked_campaign_resumes_with_same_order(
    resume_run: FinishedCampaign, campaigns: CampaignRegistry, tmp_path: Path, store_location
) -> None:
    copy = copy_store(resume_run.store, tmp_path / "copy")  # resume on a copy: the fixture stays read-only
    second = await _run(_resume_config(), campaigns, copy)
    assert resume_run.result.draws == second.draws
    assert len({d.batch for d in second.draws}) > 1  # it really spans several batches
    assert all(r[3] for r in _node_rows(copy, second) if r[1] == "toy_score")  # score node: cache hit


class RegionPopulation(ToyPopulation):
    """Toy strains with a second attr: even-numbered ones are "EU", odd ones "US"."""

    name: ClassVar[str] = "region_population"

    async def snapshot(self, services: Any) -> PopulationSnapshot:
        base = await super().snapshot(services)
        members = [
            CandidateRef(id=m.id, attrs={**m.attrs, "region": "EU" if int(m.id.rsplit("-", 1)[1]) % 2 == 0 else "US"})
            for m in base.members
        ]
        return PopulationSnapshot(members=members)


def _cross(campaigns: CampaignRegistry, **kw: Any) -> CampaignConfig:
    campaigns.register_population(RegionPopulation)
    quotas = {"total_min": 4, "mode": "nested", "levels": [
        {"attr": "region", "mode": "explicit", "per_value": {"EU": 2, "US": 2}},
        {"attr": "kind", "mode": "proportional"},
    ]}
    return _with(_config(), population={"name": "region_population"}, strata=["region", "kind"], quotas=quotas, **kw)


async def test_cross_strata_campaign_meets_nested_targets(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    result = await _run(_cross(campaigns), campaigns, store_location)
    assert result.stop_reason == "quotas_met" and result.shortfall == []
    by_name = {s.stratum: s for s in result.strata}
    assert all(" / " in name for name in by_name)
    for region in ("EU", "US"):
        assert sum(s.target for n, s in by_name.items() if n.startswith(region)) == 2
    assert all(s.accepted >= s.target for s in result.strata)


async def test_cross_strata_exhausted_cell_is_shortfall_not_moved(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    quotas = {"total_min": 12, "mode": "nested", "levels": [
        {"attr": "region", "mode": "equal"}, {"attr": "kind", "mode": "equal"},
    ]}
    campaigns.register_population(RegionPopulation)
    cfg = _with(_config(), population={"name": "region_population"}, strata=["region", "kind"], quotas=quotas)
    result = await _run(cfg, campaigns, store_location)
    # each region has one archaeon: its cell wants 2 and cannot get them; the deficit stays there
    assert result.stop_reason == "exhausted"
    assert {s.stratum: (s.target, s.accepted, s.reason) for s in result.shortfall} == {
        "EU / archaeon": (2, 1, "exhausted"), "US / archaeon": (2, 1, "exhausted"),
    }
    assert {s.stratum: s.target for s in result.strata} == {
        "EU / archaeon": 2, "EU / bacterium": 2, "EU / yeast": 2,
        "US / archaeon": 2, "US / bacterium": 2, "US / yeast": 2,
    }


async def test_member_missing_one_attr_excluded(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    class Partial(RegionPopulation):
        name: ClassVar[str] = "partial_region"

        async def snapshot(self, services: Any) -> PopulationSnapshot:
            base = await super().snapshot(services)
            extra = CandidateRef(id="zz-noregion", attrs={"kind": "yeast"})
            return PopulationSnapshot(members=[*base.members, extra])

    campaigns.register_population(Partial)
    cfg = _cross(campaigns)
    cfg = _with(cfg, population={"name": "partial_region"})
    result = await _run(cfg, campaigns, store_location)
    snap = FileBlobStore(tmp_path / "blobs").get(result.snapshot_hash)
    assert [(e.id, e.reason) for e in snap.excluded] == [("zz-noregion", "no region")]
