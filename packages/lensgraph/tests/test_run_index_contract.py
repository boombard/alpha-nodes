"""Behaviour every run index backend must share (design/core/artifact-store.md, Artifact store and run index).

`run_index` runs each test against `DuckDBRunIndex` and `PostgresRunIndex`; `reopen` opens a second
instance on the same storage after the first is closed. Tests at the bottom are Postgres-only
(concurrency, readers beside writers, transactions, migration on open).
"""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pytest
from lensgraph.campaign import CandidateDecision, DrawRecord
from lensgraph.campaign.models import CampaignRecord, CampaignRunLink
from lensgraph.db.engine import make_engine
from lensgraph.db.migrate import INDEX_MIGRATIONS, current_revision
from lensgraph.graph import build_plan
from lensgraph.plan import NodeKey, NodeResult
from lensgraph.records import LLMCall, RunInfo
from lensgraph.store.base import CampaignIndex, CampaignReader, RunIndex, RunReader
from lensgraph.store.duckdb_index import DuckDBRunIndex
from lensgraph.store.pg_index import PostgresRunIndex
from lensgraph.types import Failed
from pg_fixtures import create_database, drop_database
from sqlalchemy import text

type IndexBackend = DuckDBRunIndex | PostgresRunIndex


@pytest.fixture(params=["duckdb", "postgres"])
def reopen(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Callable[[], IndexBackend]]:
    """Opens an index on this test's storage; every index it opened is closed at teardown."""
    opened: list[IndexBackend] = []
    if request.param == "duckdb":
        path = tmp_path / "index.duckdb"

        def open_index() -> IndexBackend:
            return DuckDBRunIndex(path)
    else:
        dsn: str = request.getfixturevalue("pg_dsn")

        def open_index() -> IndexBackend:
            return PostgresRunIndex.open(dsn)

    def tracked() -> IndexBackend:
        index = open_index()
        opened.append(index)
        return index

    yield tracked
    for index in opened:
        index.close()  # closing twice is harmless for both backends


@pytest.fixture
def run_index(reopen: Callable[[], IndexBackend]) -> IndexBackend:
    """A fresh index on the backend under test."""
    return reopen()


def _ok(name: str = "a", candidate: str | None = None) -> NodeResult:
    return NodeResult(key=NodeKey(name=name, candidate=candidate), status="ok", output_hash="h")


def test_backend_satisfies_the_protocols(run_index: IndexBackend) -> None:
    index: RunIndex = run_index
    campaigns: CampaignIndex = run_index
    run_reader: RunReader = run_index
    campaign_reader: CampaignReader = run_index
    assert (index, campaigns, run_reader, campaign_reader) == (run_index,) * 4


def test_index_persistence_across_instances(reopen: Callable[[], IndexBackend]) -> None:
    index = reopen()
    index.start_run("r1", {"cfg": 1})
    index.record_node("r1", _ok())
    index.save_memo("k", "h")
    index.finish_run("r1", "ok")
    index.close()

    reopened = reopen()
    assert reopened.node_results("r1") == [_ok()]
    assert reopened.lookup_memo("k") == "h"
    assert reopened.lookup_memo("missing") is None


def test_memo_upsert_latest_wins(run_index: IndexBackend) -> None:
    run_index.save_memo("k", "h1")
    run_index.save_memo("k", "h2")
    assert run_index.lookup_memo("k") == "h2"


def test_node_results_roundtrip(run_index: IndexBackend) -> None:
    run_index.start_run("r1", {})
    failed = NodeResult(
        key=NodeKey(name="b", candidate="S1"),
        status="failed",
        memo_key="mk",
        cache_hit=True,
        error="boom",
        failure=Failed(origin="b", candidate="S1", error="boom"),
        duration_s=1.25,
        meta={"tokens": 12, "nested": {"x": [1, 2]}},
    )
    results = [_ok("a"), failed]
    for r in results:
        run_index.record_node("r1", r)
    assert run_index.node_results("r1") == results
    assert run_index.node_results("other") == []


def test_run_records_status(run_index: IndexBackend) -> None:
    run_index.start_run("r1", {"a": 1})
    run_index.finish_run("r1", "aborted")
    info = run_index.run_info("r1")
    assert info.status == "aborted" and info.finished_at is not None


def test_restarting_run_discards_old_node_results(run_index: IndexBackend) -> None:
    run_index.start_run("r1", {})
    run_index.record_node("r1", _ok("first"))
    run_index.start_run("r1", {})
    run_index.record_node("r1", _ok("second"))
    assert run_index.node_results("r1") == [_ok("second")]


def test_llm_calls_roundtrip(run_index: IndexBackend) -> None:
    a = LLMCall(run_id="r1", candidate="S1", node="x", model="m:n", attempts=2,
                input_tokens=10, output_tokens=5, cost_usd=0.01)
    b = LLMCall(run_id="r1", candidate=None, node="y", model="m:n", attempts=1,
                input_tokens=1, output_tokens=1, cost_usd=None)
    other = a.model_copy(update={"run_id": "r2"})
    for call in (a, b, other):
        run_index.record_llm_call(call)
    assert run_index.llm_calls("r1") == [a, b]
    assert run_index.llm_calls("none") == []


def test_llm_calls_ordered_by_seq(run_index: IndexBackend) -> None:
    calls = [LLMCall(run_id="r1", candidate=None, node=n, model="m:n", attempts=1,
                     input_tokens=1, output_tokens=1, cost_usd=None) for n in ("z", "a", "m", "b")]
    for call in calls:
        run_index.record_llm_call(call)
        run_index.record_llm_call(call.model_copy(update={"run_id": "r2"}))
    assert [c.node for c in run_index.llm_calls("r1")] == ["z", "a", "m", "b"]


def test_llm_calls_index_stores_rejections(run_index: IndexBackend) -> None:
    call = LLMCall(run_id="r1", candidate="S1", node="x", model="m:n", attempts=2,
                   input_tokens=10, output_tokens=5, cost_usd=0.01,
                   rejections=["claims: too long", "Unknown citation ids: ['z']"])
    run_index.record_llm_call(call)
    assert run_index.llm_calls("r1") == [call]


def test_run_config_roundtrip(run_index: IndexBackend) -> None:
    run_index.start_run("r1", {"targets": ["a"], "nested": {"x": [1, 2]}})
    assert run_index.run_config("r1") == {"targets": ["a"], "nested": {"x": [1, 2]}}
    with pytest.raises(KeyError):
        run_index.run_config("missing")


def test_node_result_lookup(run_index: IndexBackend) -> None:
    run_index.start_run("r1", {})
    run_index.record_node("r1", _ok("a", "S1"))
    run_index.record_node("r1", _ok("a", None))
    assert run_index.node_result("r1", "a", "S1") == _ok("a", "S1")
    assert run_index.node_result("r1", "a", None) == _ok("a", None)
    assert run_index.node_result("r1", "a", "S2") is None
    assert run_index.node_result("r2", "a", "S1") is None


def test_run_info_lifecycle(run_index: IndexBackend) -> None:
    run_index.start_run("r1", {})
    running = run_index.run_info("r1")
    assert isinstance(running, RunInfo) and running.status == "running"
    assert running.started_at is not None and running.started_at.utcoffset() is not None
    assert running.finished_at is None
    run_index.finish_run("r1", "ok")
    done = run_index.run_info("r1")
    assert done.status == "ok" and done.started_at == running.started_at
    assert done.finished_at is not None and done.started_at is not None
    assert done.finished_at >= done.started_at
    with pytest.raises(KeyError):
        run_index.run_info("nope")


def test_times_are_aware_utc(run_index: IndexBackend) -> None:
    run_index.start_run("r1", {})
    run_index.start_campaign("c1", {}, "s")
    run_index.finish_run("r1", "ok")
    run_index.finish_campaign("c1", "ok", None)
    info, record = run_index.run_info("r1"), run_index.campaign_record("c1")
    for stamp in (info.started_at, info.finished_at, record.started_at, record.finished_at):
        assert stamp is not None
        assert stamp.utcoffset() == timedelta(0)


def test_list_runs_and_campaigns_in_start_order(run_index: IndexBackend) -> None:
    for rid in ("rb", "ra", "rc"):
        run_index.start_run(rid, {})
    for cid in ("cb", "ca"):
        run_index.start_campaign(cid, {}, "snap")
    assert [r.run_id for r in run_index.list_runs()] == ["rb", "ra", "rc"]
    assert [c.campaign_id for c in run_index.list_campaigns()] == ["cb", "ca"]


def test_node_rows_in_recording_order_and_last(run_index: IndexBackend) -> None:
    run_index.start_run("r1", {})
    run_index.start_run("r2", {})
    for name in ("z", "a", "m"):
        run_index.record_node("r1", _ok(name))
        run_index.record_node("r2", _ok(name + "2"))
    assert [r.key.name for r in run_index.node_results("r1")] == ["z", "a", "m"]
    last = run_index.last_node_result("r1")
    assert last is not None and last.key.name == "m"
    assert run_index.last_node_result("nope") is None


def test_plan_graph_ordered_by_seq(run_index: IndexBackend, ai_registry, toy_candidates) -> None:
    from toy.growth_lens import GrowthLens

    ai_registry.register(GrowthLens)
    plan = build_plan(["safety_lens", "growth_lens"], ai_registry, toy_candidates, run_id="r1")
    run_index.record_plan("r1", plan)
    graph = run_index.plan_graph("r1")
    assert [n.key for n in graph.nodes] == list(plan.nodes)
    assert len(graph.edges) == sum(len(p.deps) for p in plan.nodes.values())
    run_index.record_plan("r1", plan)  # replacing keeps the same order, with no duplicates
    assert run_index.plan_graph("r1") == graph
    assert run_index.plan_graph("unknown").nodes == []


def test_campaign_tables_roundtrip(run_index: IndexBackend) -> None:
    assert run_index.campaign_result_hash("c1") is None
    run_index.start_campaign("c1", {"seed": 1}, "snap")
    run_index.record_campaign_run("c1", "r1", 0, "stage[0]")
    run_index.record_campaign_run("c1", "r2", 0, "acceptance")
    run_index.record_draws("c1", [DrawRecord(batch=0, stratum="a", candidate="a-1"),
                                  DrawRecord(batch=0, stratum="b", candidate="b-1")])
    decision = CandidateDecision(candidate="a-1", stratum="a", batch=0, stage="stage[0]",
                                 outcome="reject", rule="r", reason="why", run_id="r1")
    run_index.record_decisions("c1", [decision])
    assert run_index.campaign_result_hash("c1") is None  # not finished yet
    run_index.finish_campaign("c1", "ok", "hash1")
    assert run_index.campaign_result_hash("c1") == "hash1"


def test_restarting_campaign_discards_earlier_rows(run_index: IndexBackend) -> None:
    run_index.start_campaign("c1", {"seed": 1}, "snap")
    run_index.record_campaign_run("c1", "r1", 0, "stage[0]")
    run_index.record_draws("c1", [DrawRecord(batch=0, stratum="a", candidate="a-1")])
    run_index.record_decisions("c1", [CandidateDecision(
        candidate="a-1", stratum="a", batch=0, stage="stage[0]", outcome="pass", rule="r",
        reason="x", run_id="r1")])
    run_index.finish_campaign("c1", "ok", "hash1")
    run_index.start_campaign("c1", {"seed": 2}, "snap2")
    record = run_index.campaign_record("c1")
    assert (record.snapshot_hash, record.status, record.result_hash) == ("snap2", "running", None)
    assert run_index.campaign_result_hash("c1") is None
    assert run_index.campaign_draws("c1") == []
    assert run_index.campaign_decisions("c1") == []
    assert run_index.campaign_runs("c1") == []


def test_campaign_rows_keep_insertion_order(run_index: IndexBackend) -> None:
    run_index.start_campaign("c", {}, "s")
    for i in (3, 1, 2):
        run_index.record_draws("c", [DrawRecord(batch=0, stratum="a", candidate=f"a-{i}")])
    assert [d.candidate for d in run_index.campaign_draws("c")] == ["a-3", "a-1", "a-2"]
    assert [d.candidate for d in run_index.campaign_draws("c", offset=1)] == ["a-1", "a-2"]


def test_campaign_records_accept_empty_sequences(run_index: IndexBackend) -> None:
    run_index.start_campaign("c", {}, "s")
    run_index.record_draws("c", [])
    run_index.record_decisions("c", [])
    assert run_index.campaign_draws("c") == [] and run_index.campaign_decisions("c") == []


def test_draw_score_round_trips_through_the_index(run_index: IndexBackend) -> None:
    draws = [DrawRecord(batch=0, stratum="a", candidate="a-1", score=2.5),
             DrawRecord(batch=0, stratum="a", candidate="a-2", score=None),
             DrawRecord(batch=1, stratum="b", candidate="b-1", score=-1.0)]
    run_index.record_draws("c", draws)
    assert run_index.campaign_draws("c") == draws


def test_campaign_rows_roundtrip(run_index: IndexBackend) -> None:
    run_index.start_campaign("c1", {"k": "v"}, "snap")
    running = run_index.campaign_record("c1")
    assert (running.status, running.finished_at, running.result_hash) == ("running", None, None)
    assert running.config == {"k": "v"} and running.snapshot_hash == "snap"
    assert running.started_at.tzinfo is not None

    draws = [DrawRecord(batch=0, stratum="s", candidate=c) for c in ("b", "a", "c")]
    run_index.record_draws("c1", draws[:2])
    run_index.record_draws("c1", draws[2:])
    decisions = [CandidateDecision(candidate=c, stratum="s", batch=0, stage="stage[0]", outcome="pass",
                                   rule="r", reason="x", run_id="r1") for c in ("b", "a")]
    run_index.record_decisions("c1", decisions)
    run_index.record_campaign_run("c1", "r2", 1, "review")
    run_index.record_campaign_run("c1", "r1", 0, "stage[0]")
    run_index.finish_campaign("c1", "ok", "hash")

    assert run_index.campaign_draws("c1") == draws
    assert run_index.campaign_decisions("c1") == decisions
    assert run_index.campaign_runs("c1") == [
        CampaignRunLink(run_id="r2", batch=1, stage="review"),
        CampaignRunLink(run_id="r1", batch=0, stage="stage[0]"),
    ]
    done = run_index.campaign_record("c1")
    assert isinstance(done, CampaignRecord)
    assert (done.status, done.result_hash) == ("ok", "hash") and done.finished_at is not None
    with pytest.raises(KeyError):
        run_index.campaign_record("nope")


# -- Postgres only: concurrency, visibility, transactions, migration on open ------------------------


def _raw(dsn: str, sql: str, **params: object) -> list[tuple]:
    """Rows of a raw query on `dsn` (peeking at columns the index does not expose)."""
    engine = make_engine(dsn)
    try:
        with engine.connect() as con:
            return [tuple(r) for r in con.execute(text(sql), params).all()]
    finally:
        engine.dispose()


def test_reader_sees_rows_while_writer_open(pg_dsn: str) -> None:
    writer, reader = PostgresRunIndex.open(pg_dsn), PostgresRunIndex.open(pg_dsn)
    try:
        writer.start_run("r1", {"a": 1})
        writer.record_node("r1", _ok("n1"))
        writer.record_node("r1", _ok("n2"))
        assert reader.run_info("r1").status == "running"
        assert [r.key.name for r in reader.node_results("r1")] == ["n1", "n2"]
        last = reader.last_node_result("r1")
        assert last is not None and last.key.name == "n2"
    finally:
        writer.close()
        reader.close()


def test_concurrent_node_records_get_distinct_seq(pg_dsn: str) -> None:
    per_writer = 10
    indexes = [PostgresRunIndex.open(pg_dsn) for _ in range(2)]
    try:
        indexes[0].start_run("r1", {})

        def write(args: tuple[int, PostgresRunIndex]) -> None:
            n, index = args
            for i in range(per_writer):
                index.record_node("r1", _ok(f"w{n}-{i}"))

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(write, enumerate(indexes)))
    finally:
        for index in indexes:
            index.close()
    seqs = [r[0] for r in _raw(pg_dsn, "SELECT seq FROM node_results WHERE run_id = 'r1' ORDER BY seq")]
    assert seqs == list(range(2 * per_writer))


def test_restart_campaign_discards_rows_atomically(pg_dsn: str) -> None:
    index = PostgresRunIndex.open(pg_dsn)
    try:
        index.start_campaign("c", {"seed": 1}, "snap")
        index.record_campaign_run("c", "r1", 0, "stage[0]")
        index.record_draws("c", [DrawRecord(batch=0, stratum="a", candidate="a-1")])
        # NaN is not valid JSONB: the new campaign row fails to insert after the old rows were deleted
        with pytest.raises(Exception):  # noqa: B017 - the driver's error type is not ours
            index.start_campaign("c", {"seed": float("nan")}, "snap2")
        assert index.campaign_record("c").snapshot_hash == "snap"
        assert [d.candidate for d in index.campaign_draws("c")] == ["a-1"]
        assert len(index.campaign_runs("c")) == 1
    finally:
        index.close()


def test_restart_run_discards_rows_atomically(pg_dsn: str) -> None:
    index = PostgresRunIndex.open(pg_dsn)
    try:
        index.start_run("r1", {"a": 1})
        index.record_node("r1", _ok("kept"))
        with pytest.raises(Exception):  # noqa: B017
            index.start_run("r1", {"a": float("nan")})
        assert index.run_config("r1") == {"a": 1}
        assert [r.key.name for r in index.node_results("r1")] == ["kept"]
    finally:
        index.close()


def test_open_upgrades_empty_database(pg_server: str) -> None:
    from lensgraph.db.engine import dsn_for

    name = create_database(pg_server, "template0")
    dsn = dsn_for(pg_server, name)
    try:
        engine = make_engine(dsn)
        assert current_revision(engine, INDEX_MIGRATIONS) is None
        index = PostgresRunIndex.open(dsn)
        try:
            assert current_revision(engine, INDEX_MIGRATIONS) == "0001"
            index.start_run("r1", {})
            assert index.run_info("r1").status == "running"
        finally:
            index.close()
            engine.dispose()
    finally:
        drop_database(pg_server, name)
