"""Generic campaign view builder: equality with the `CampaignResult`, funnel, partial readers."""

from collections import Counter
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

import pytest
from alpha_nodes.web.views import (
    CampaignView,
    SourceNote,
    build_campaign_view,
    campaign_list_item,
)
from lensgraph.campaign import CampaignResult, PopulationSnapshot
from lensgraph.campaign.models import (
    CampaignRecord,
    CampaignRunLink,
    CandidateDecision,
    DrawRecord,
)
from lensgraph.plan import NodeResult
from lensgraph.plangraph import PlanGraph
from lensgraph.records import LLMCall, RunInfo
from lensgraph.store.files import FileBlobStore
from lensgraph.store.pg_index import PostgresRunIndex

if TYPE_CHECKING:
    from ..conftest import ToyStore

SOURCE = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)


class PartialCampaign:
    """A `CampaignReader` double over an index, optionally cut down to a partial campaign.

    `decisions` keeps only the first n decisions, the draws of batch 0 and the first run link;
    `status` makes the record look unfinished (running/aborted) with no result.
    """

    def __init__(
        self, index: PostgresRunIndex, *, decisions: int | None = None, status: str | None = None,
        legacy_report: bool = False,
    ) -> None:
        self._index = index
        self._decisions = decisions
        self._status = status
        self._legacy_report = legacy_report

    def campaign_record(self, campaign_id: str) -> CampaignRecord:
        record = self._index.campaign_record(campaign_id)
        if self._legacy_report:  # a config recorded before TASK-106 removed report writing
            record = record.model_copy(update={"config": {**record.config, "report": {"enabled": True, "max_rows": 200}}})
        if self._status is None:
            return record
        return record.model_copy(update={"status": self._status, "finished_at": None, "result_hash": None})

    def campaign_draws(self, campaign_id: str) -> list[DrawRecord]:
        draws = self._index.campaign_draws(campaign_id)
        return draws if self._decisions is None else [d for d in draws if d.batch == 0]

    def campaign_decisions(self, campaign_id: str) -> list[CandidateDecision]:
        decisions = self._index.campaign_decisions(campaign_id)
        return decisions if self._decisions is None else decisions[: self._decisions]

    def campaign_runs(self, campaign_id: str) -> list[CampaignRunLink]:
        links = self._index.campaign_runs(campaign_id)
        return links if self._decisions is None else links[:1]


class KnownCosts:
    """A `RunReader` double over an index whose LLM calls all have a known (zero) cost."""

    def __init__(self, index: PostgresRunIndex) -> None:
        self._index = index

    def run_info(self, run_id: str) -> RunInfo:
        return self._index.run_info(run_id)

    def run_config(self, run_id: str) -> dict[str, Any]:
        return self._index.run_config(run_id)

    def plan_graph(self, run_id: str) -> PlanGraph:
        return self._index.plan_graph(run_id)

    def node_results(self, run_id: str) -> list[NodeResult]:
        return self._index.node_results(run_id)

    def llm_calls(self, run_id: str) -> list[LLMCall]:
        return [c.model_copy(update={"cost_usd": 0.0}) for c in self._index.llm_calls(run_id)]


@pytest.fixture
def index(toy_campaign_store: "ToyStore") -> Iterator[PostgresRunIndex]:
    idx = PostgresRunIndex.open(toy_campaign_store.location.index_dsn)
    yield idx
    idx.close()


@pytest.fixture
def blobs(toy_campaign_store: "ToyStore") -> FileBlobStore:
    return FileBlobStore(toy_campaign_store.root / "blobs")


@pytest.fixture
def campaign_id(toy_campaign_store: "ToyStore") -> str:
    assert toy_campaign_store.campaign_id is not None
    return toy_campaign_store.campaign_id


@pytest.fixture
def result(index: PostgresRunIndex, blobs: FileBlobStore, campaign_id: str) -> CampaignResult:
    result_hash = index.campaign_record(campaign_id).result_hash
    assert result_hash is not None
    stored = blobs.get(result_hash)
    assert isinstance(stored, CampaignResult)
    return stored


@pytest.fixture
def finished(index: PostgresRunIndex, blobs: FileBlobStore, campaign_id: str) -> CampaignView:
    return build_campaign_view(campaign_id, index, KnownCosts(index), blobs, source=SOURCE)


def test_campaign_view_matches_result(finished: CampaignView, result: CampaignResult) -> None:
    assert finished.status == "ok"
    assert finished.stop_reason == result.stop_reason
    assert finished.evaluated == result.evaluated
    assert finished.accepted == [c.id for c in result.accepted]
    assert finished.shortfall == result.shortfall
    assert finished.llm_cost_usd == result.llm_cost_usd
    assert finished.draws == result.draws
    assert finished.decisions == result.decisions
    assert [r.run_id for r in finished.runs] == result.run_ids
    assert len(finished.strata) == len(result.strata)
    for got, want in zip(finished.strata, result.strata, strict=True):
        assert got.model_dump() == want.model_dump()


def test_shortfall_matches_result_when_quota_unmet(
    index: PostgresRunIndex, blobs: FileBlobStore, campaign_id: str
) -> None:
    """A stopped campaign names strata under target: here by cutting decisions off mid-batch."""
    view = build_campaign_view(campaign_id, PartialCampaign(index, decisions=1, status="running"), index, blobs, source=SOURCE)
    assert {s.stratum for s in view.shortfall} == {s.stratum for s in view.strata if s.accepted < s.target}
    assert view.shortfall


def test_unknown_cost_is_none(
    index: PostgresRunIndex, blobs: FileBlobStore, campaign_id: str
) -> None:
    """The toy model has no price: cost stays unknown, never guessed as zero."""
    view = build_campaign_view(campaign_id, index, index, blobs, source=SOURCE)
    assert view.llm_cost_usd is None
    assert all(r.llm_cost_usd is None for r in view.runs if r.stage == "stage[1]")


def test_view_of_a_config_recorded_with_the_removed_report_key(
    index: PostgresRunIndex, blobs: FileBlobStore, campaign_id: str, finished: CampaignView
) -> None:
    """Campaigns recorded before TASK-106 carry `report` in their stored config; they still open."""
    view = build_campaign_view(campaign_id, PartialCampaign(index, legacy_report=True), index, blobs, source=SOURCE)
    assert view.accepted == finished.accepted


def test_campaign_funnel_counts(finished: CampaignView, result: CampaignResult) -> None:
    by_stage = {s.stage: s for s in finished.funnel}
    assert list(by_stage) == ["stage[0]", "stage[1]", "acceptance"]
    for stage, count in by_stage.items():
        outcomes = Counter(d.outcome for d in result.decisions if d.stage == stage)
        assert (count.entered, count.passed, count.rejected) == (
            sum(outcomes.values()), outcomes["pass"], outcomes["reject"],
        )
    assert by_stage["stage[0]"].rejected == 1


def test_running_campaign_view_partial(
    index: PostgresRunIndex, blobs: FileBlobStore, campaign_id: str
) -> None:
    reader = PartialCampaign(index, decisions=2, status="running")
    view = build_campaign_view(campaign_id, reader, index, blobs, source=SOURCE)
    assert view.status == "running"
    assert view.stop_reason is None
    assert view.finished_at is None
    assert view.evaluated == len(reader.campaign_draws(campaign_id))
    assert sum(s.drawn for s in view.strata) == view.evaluated
    assert view.accepted == []
    assert len(view.decisions) == 2
    assert view.funnel[0].entered == 2


def test_aborted_campaign_view(
    index: PostgresRunIndex, blobs: FileBlobStore, campaign_id: str, result: CampaignResult
) -> None:
    reader = PartialCampaign(index, status="aborted")
    view = build_campaign_view(campaign_id, reader, KnownCosts(index), blobs, source=SOURCE)
    assert view.status == "aborted"
    assert view.stop_reason is None
    assert [s.model_dump() for s in view.strata] == [s.model_dump() for s in result.strata]
    assert view.shortfall == result.shortfall
    assert view.accepted == [c.id for c in result.accepted]


def test_view_carries_snapshot_and_config(
    finished: CampaignView, index: PostgresRunIndex, blobs: FileBlobStore, campaign_id: str
) -> None:
    record = index.campaign_record(campaign_id)
    snapshot = blobs.get(record.snapshot_hash)
    assert isinstance(snapshot, PopulationSnapshot)
    assert finished.snapshot_hash == record.snapshot_hash
    assert (finished.members, finished.excluded) == (len(snapshot.members), len(snapshot.excluded))
    assert finished.config == record.config
    assert finished.strata_attr == "kind"
    assert [r.status for r in finished.runs] == ["ok", "ok"]


def test_list_items(finished: CampaignView) -> None:
    item = campaign_list_item(finished)
    assert item.campaign_id == finished.campaign_id
    assert item.status == finished.status
    assert (item.started_at, item.finished_at) == (finished.started_at, finished.finished_at)
    assert item.strata_attr == finished.strata_attr
    assert item.strata == [s.stratum for s in finished.strata]
    assert item.target_total == finished.config["campaign"]["quotas"]["total_min"]
    assert item.accepted == len(finished.accepted)
    assert item.evaluated == finished.evaluated
    assert item.llm_cost_usd == finished.llm_cost_usd
    assert item.brief == finished.brief
    assert item.source == SOURCE


def test_view_recomputes_nested_cross_strata_targets() -> None:
    """The view derives a cross-strata campaign's targets the way the loop does (via `parts`)."""
    from alpha_nodes.web.views.campaign import _strata
    from lensgraph.campaign import CampaignSpec
    from lensgraph.types import CandidateRef

    spec = CampaignSpec.model_validate({
        "population": {"name": "p"}, "strata": ["region", "sector"],
        "quotas": {"total_min": 8, "mode": "nested", "levels": [
            {"attr": "region", "mode": "explicit", "per_value": {"EU": 4, "US": 4}},
            {"attr": "sector", "mode": "proportional"},
        ]},
        "stages": [{"lenses": ["l"]}], "acceptance": {"name": "a"}, "budget": {"max_evaluated": 10}, "seed": 1,
    })
    cells = [("EU", "tech", 3), ("EU", "health", 1), ("US", "tech", 1), ("US", "health", 1)]
    members = sorted(
        (CandidateRef(id=f"{r}-{s}-{i}", attrs={"region": r, "sector": s}) for r, s, n in cells for i in range(n)),
        key=lambda m: m.id,
    )
    strata, shortfall = _strata(spec, PopulationSnapshot(members=members), [], [], {})
    assert {s.stratum: s.target for s in strata} == {
        "EU / health": 1, "EU / tech": 3, "US / health": 2, "US / tech": 2,
    }
    assert {s.stratum for s in shortfall} == {s.stratum for s in strata}
