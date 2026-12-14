"""The observer hook: callbacks fire after index writes and pass what the index stored."""

import logging
from pathlib import Path
from typing import Any

import pytest
from campaign_helpers import _config, _registry, _services
from lensgraph import RunSpec, arun
from lensgraph.campaign import CampaignRegistry, acampaign
from lensgraph.campaign.models import CampaignRecord, CampaignRunLink, CandidateDecision, DrawRecord
from lensgraph.executor.base import RunAborted
from lensgraph.observe import Observer, guarded
from lensgraph.plan import NodeResult
from lensgraph.plangraph import PlanGraph
from lensgraph.records import LLMCall, RunInfo
from lensgraph.registry import NodeRegistry
from lensgraph.store.pg_index import PostgresRunIndex
from toy.sources import FakeAssaySource

GROWTH = ["growth_rate", "tox_notes"]


class Recorder(Observer):
    """Observer that logs every callback as (name, args)."""

    def __init__(self) -> None:
        self.events: list[tuple[str, tuple[Any, ...]]] = []

    def run_started(self, info: RunInfo, config: dict[str, Any], plan: PlanGraph) -> None:
        self.events.append(("run_started", (info, config, plan)))

    def node_finished(self, run_id: str, result: NodeResult) -> None:
        self.events.append(("node_finished", (run_id, result)))

    def run_finished(self, info: RunInfo, llm_calls: list[LLMCall]) -> None:
        self.events.append(("run_finished", (info, llm_calls)))

    def campaign_started(self, record: CampaignRecord) -> None:
        self.events.append(("campaign_started", (record,)))

    def draws_recorded(self, campaign_id: str, draws: list[DrawRecord]) -> None:
        self.events.append(("draws_recorded", (campaign_id, draws)))

    def run_linked(self, campaign_id: str, link: CampaignRunLink) -> None:
        self.events.append(("run_linked", (campaign_id, link)))

    def decisions_recorded(self, campaign_id: str, decisions: list[CandidateDecision]) -> None:
        self.events.append(("decisions_recorded", (campaign_id, decisions)))

    def campaign_finished(self, record: CampaignRecord) -> None:
        self.events.append(("campaign_finished", (record,)))

    def names(self) -> list[str]:
        return [n for n, _ in self.events]


class Exploding(Observer):
    """Observer whose every callback raises."""

    def __getattribute__(self, name: str) -> Any:
        if name in {n for n in dir(Observer) if not n.startswith("_")}:
            def boom(*a: Any, **k: Any) -> None:
                raise RuntimeError(f"observer {name} failed")
            return boom
        return super().__getattribute__(name)


def _spec(candidates: list[Any]) -> RunSpec:
    return RunSpec(targets=GROWTH, candidates=candidates)


async def test_observer_sees_run_in_order(toy_registry: NodeRegistry, toy_candidates, toy_services, tmp_path: Path, store_location) -> None:
    rec = Recorder()
    result = await arun(_spec(toy_candidates), toy_registry, store=store_location,
                        services=toy_services, observer=rec)
    index = PostgresRunIndex.open(store_location.index_dsn)
    rid = result.run_id
    nodes = index.node_results(rid)
    names = rec.names()
    assert names[0] == "run_started" and names[-1] == "run_finished"
    assert [e[1][1] for e in rec.events if e[0] == "node_finished"] == nodes
    assert len(nodes) > 0 and names.count("node_finished") == len(nodes)
    started, finished = rec.events[0][1], rec.events[-1][1]
    assert started[0].status == "running" and started[0].run_id == rid
    assert started[1] == index.run_config(rid) and started[2] == index.plan_graph(rid)
    assert finished == (index.run_info(rid), index.llm_calls(rid))
    assert finished[0].status == "ok"
    index.close()


async def test_observer_on_aborted_run(toy_registry, toy_candidates, toy_services, tmp_path: Path,
                                       monkeypatch: pytest.MonkeyPatch, store_location) -> None:
    from lensgraph.types import GlobalFailure

    def boom(self: Any, strain: str) -> None:
        raise GlobalFailure("source down")

    monkeypatch.setattr(FakeAssaySource, "assays", boom)
    rec = Recorder()
    with pytest.raises(RunAborted):
        await arun(_spec(toy_candidates), toy_registry, store=store_location,
                   services=toy_services, observer=rec)
    assert rec.names()[0] == "run_started" and rec.names()[-1] == "run_finished"
    assert rec.events[-1][1][0].status == "aborted"


async def test_observer_error_does_not_break_run(toy_registry, toy_candidates, toy_services, tmp_path: Path,
                                                 caplog: pytest.LogCaptureFixture, store_location) -> None:
    caplog.set_level(logging.ERROR, logger="lensgraph.observe")
    result = await arun(_spec(toy_candidates), toy_registry, store=store_location,
                        services=toy_services, observer=Exploding())
    assert result.status == "ok"
    messages = [r.getMessage() for r in caplog.records if r.name == "lensgraph.observe"]
    assert any("run_started" in m for m in messages) and any("run_finished" in m for m in messages)
    assert any("node_finished" in m for m in messages)


def test_guarded_none_is_noop_observer() -> None:
    obs = guarded(None)
    assert isinstance(obs, Observer)
    obs.node_finished("r", None)  # type: ignore[arg-type]


async def test_campaign_observer_matches_index(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    rec = Recorder()
    result = await acampaign(_config(total_min=3, reject_at_gate=["bacterium-1"]), _registry(), campaigns,
                             store=store_location, services=_services(), observer=rec)
    cid = result.campaign_id
    index = PostgresRunIndex.open(store_location.index_dsn)
    ev = rec.events
    assert ev[0] == ("campaign_started", (index.campaign_record(cid).model_copy(
        update={"status": "running", "finished_at": None, "result_hash": None}),))
    assert ev[-1] == ("campaign_finished", (index.campaign_record(cid),))
    assert index.campaign_record(cid).status == "ok"
    assert [d for n, a in ev if n == "draws_recorded" for d in a[1]] == index.campaign_draws(cid)
    assert [d for n, a in ev if n == "decisions_recorded" for d in a[1]] == index.campaign_decisions(cid)
    assert [a[1] for n, a in ev if n == "run_linked"] == index.campaign_runs(cid)
    # every campaign run also reports its run lifecycle through the same observer
    assert rec.names().count("run_started") == rec.names().count("run_finished") == len(result.run_ids)
    index.close()


async def test_campaign_observer_error_does_not_break_campaign(campaigns: CampaignRegistry, tmp_path: Path, store_location) -> None:
    result = await acampaign(_config(total_min=3), _registry(), campaigns, store=store_location,
                             services=_services(), observer=Exploding())
    assert result.stop_reason == "quotas_met"


async def test_failed_finish_readback_keeps_run_ok(toy_registry, toy_candidates, toy_services, tmp_path: Path,
                                                   monkeypatch: pytest.MonkeyPatch,
                                                   caplog: pytest.LogCaptureFixture, store_location) -> None:
    real = PostgresRunIndex.llm_calls
    ended = False

    def flaky(self: PostgresRunIndex, run_id: str) -> list[LLMCall]:
        if ended:
            raise RuntimeError("read-back failed")
        return real(self, run_id)

    class Mark(Observer):
        def run_started(self, info: RunInfo, config: dict[str, Any], plan: PlanGraph) -> None:
            nonlocal ended
            ended = True  # from here on the index's llm_calls read raises

    monkeypatch.setattr(PostgresRunIndex, "llm_calls", flaky)
    caplog.set_level(logging.ERROR, logger="lensgraph.observe")
    result = await arun(_spec(toy_candidates), toy_registry, store=store_location,
                        services=toy_services, observer=Mark())
    monkeypatch.undo()
    assert result.status == "ok"
    index = PostgresRunIndex.open(store_location.index_dsn)
    assert index.run_info(result.run_id).status == "ok"
    index.close()
    assert any("run_finished" in r.getMessage() for r in caplog.records)
