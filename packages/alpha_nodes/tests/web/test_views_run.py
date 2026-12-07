"""Generic run view builder: parity with lensgraph's, reader-only access, glossary terms."""

from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
from alpha_nodes.web.views import (
    SourceNote,
    build_run_view,
    candidate_view,
    cited_view,
    field_names,
    field_terms,
    run_list_item,
)
from lensgraph.glossary import Glossary
from lensgraph.lineage import CitedValue
from lensgraph.plan import NodeResult
from lensgraph.plangraph import PlanGraph
from lensgraph.records import LLMCall, RunInfo
from lensgraph.store.duckdb_index import DuckDBRunIndex
from lensgraph.store.files import FileBlobStore
from lensgraph.view.build import build_run_view as lensgraph_build_run_view
from pydantic import BaseModel

TOY_GLOSSARY = Path(__file__).parents[3] / "lensgraph" / "tests" / "toy" / "glossary"
if TYPE_CHECKING:
    from .conftest import ToyStore

SOURCE = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)


class GrowthResult(BaseModel):
    """Stand-in for the toy node output the toy glossary documents (`GrowthResult.rate`)."""

    rate: float
    unclaimed: float


class ReaderOnly:
    """A `RunReader` double exposing exactly the protocol's methods, delegating to an index."""

    def __init__(self, index: DuckDBRunIndex) -> None:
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
        return self._index.llm_calls(run_id)


@pytest.fixture
def index(toy_run_store: "ToyStore") -> Iterator[DuckDBRunIndex]:
    idx = DuckDBRunIndex.open_read_only(toy_run_store.root / "index.duckdb")
    yield idx
    idx.close()


@pytest.fixture
def blobs(toy_run_store: "ToyStore") -> FileBlobStore:
    return FileBlobStore(toy_run_store.root / "blobs")


def _strip(dump: dict[str, Any]) -> dict[str, Any]:
    """A run view dump without the two fields the moved builder adds."""
    dump = {k: v for k, v in dump.items() if k != "source"}
    dump["cited"] = {
        k: {f: v for f, v in c.items() if f != "terms"} for k, c in dump["cited"].items()
    }
    return dump


def test_run_view_matches_lensgraph_builder(
    toy_run_store: "ToyStore", index: DuckDBRunIndex, blobs: FileBlobStore
) -> None:
    assert toy_run_store.run_id is not None
    ours = build_run_view(toy_run_store.run_id, index, blobs, source=SOURCE)
    theirs = lensgraph_build_run_view(toy_run_store.run_id, index, blobs)
    assert ours.candidates
    assert _strip(ours.model_dump(mode="json")) == theirs.model_dump(mode="json")
    assert ours.source == SOURCE


def test_run_view_reads_only_through_reader(
    toy_run_store: "ToyStore", index: DuckDBRunIndex, blobs: FileBlobStore
) -> None:
    assert toy_run_store.run_id is not None
    view = build_run_view(toy_run_store.run_id, ReaderOnly(index), blobs, source=SOURCE)
    assert [c.id for c in view.candidates]


def test_field_terms_maps_entry_fields() -> None:
    terms = field_terms(Glossary.load(TOY_GLOSSARY).export())
    assert terms["GrowthResult.rate"] == "growth-rate"
    assert terms["GrowthResult.doubling_hours"] == "doubling-time"
    assert "GrowthResult.unclaimed" not in terms


def test_field_names_maps_single_field_entries_only() -> None:
    names = field_names(Glossary.load(FINANCE_GLOSSARY_DIR).export())
    assert names["VolatilityResult.annualised"] == "Realised volatility"
    assert "DrawdownResult.peak_date" not in names  # its entry covers peak and trough dates


def test_cited_terms_from_toy_glossary() -> None:
    terms = field_terms(Glossary.load(TOY_GLOSSARY).export())
    parent = GrowthResult(rate=0.1, unclaimed=2.0)
    field = CitedValue(cite="growth.rate", source_hash="h" * 64, value=0.1, kind="field")
    unclaimed = CitedValue(cite="growth.unclaimed", source_hash="h" * 64, value=2.0, kind="field")
    model = CitedValue(cite="growth", source_hash="h" * 64, value=parent, kind="model")
    rows = CitedValue(cite="runs", source_hash="h" * 64, value=[parent, parent], kind="model")
    kw: dict[str, Any] = {"max_rows": 10, "field_terms": terms}
    assert cited_view(field, parent_model="GrowthResult", **kw).terms == {"rate": "growth-rate"}
    assert cited_view(unclaimed, parent_model="GrowthResult", **kw).terms == {}
    assert cited_view(model, **kw).terms == {"rate": "growth-rate"}
    assert cited_view(rows, **kw).terms == {"rate": "growth-rate"}
    assert cited_view(field, parent_model="GrowthResult", max_rows=10).terms == {}


def test_running_run_view(toy_run_store: "ToyStore", index: DuckDBRunIndex, blobs: FileBlobStore) -> None:
    """A run still going: some node results, no dossier yet, so no candidates."""
    run_id = toy_run_store.run_id
    assert run_id is not None

    class Running(ReaderOnly):
        def run_info(self, run_id: str) -> RunInfo:
            return super().run_info(run_id).model_copy(update={"status": "running", "finished_at": None})

        def node_results(self, run_id: str) -> list[NodeResult]:
            return [r for r in super().node_results(run_id) if r.key.name not in {"dossier", "review"}]

    view = build_run_view(run_id, Running(index), blobs, source=SOURCE)
    assert view.summary.status == "running"
    assert view.summary.finished_at is None
    assert view.candidates == []
    assert sum(view.summary.node_counts.values()) == len(Running(index).node_results(run_id))
    assert candidate_view(run_id, "S1", Running(index), blobs) is None


def test_candidate_view_matches_run_view(
    toy_run_store: "ToyStore", index: DuckDBRunIndex, blobs: FileBlobStore
) -> None:
    assert toy_run_store.run_id is not None
    view = build_run_view(toy_run_store.run_id, index, blobs, source=SOURCE)
    first = view.candidates[0]
    got = candidate_view(toy_run_store.run_id, first.id, index, blobs)
    assert got is not None
    candidate, cited = got
    assert candidate == first
    assert all(view.cited[k] == v for k, v in cited.items())


def test_run_list_item_derives_from_view(
    toy_run_store: "ToyStore", index: DuckDBRunIndex, blobs: FileBlobStore
) -> None:
    assert toy_run_store.run_id is not None
    view = build_run_view(toy_run_store.run_id, index, blobs, source=SOURCE)
    item = run_list_item(toy_run_store.run_id, index, campaign_id="c-1", source=SOURCE)
    assert item.run_id == view.summary.run_id
    assert item.status == view.summary.status
    assert (item.started_at, item.finished_at) == (view.summary.started_at, view.summary.finished_at)
    assert item.candidates == len(view.candidates)
    assert item.llm_cost_usd == view.summary.llm_cost_usd
    assert item.campaign_id == "c-1"
    assert item.source == SOURCE

