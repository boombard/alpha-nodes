from pathlib import Path

import pytest
from lensgraph.plan import NodeKey, NodeResult
from lensgraph.records import LLMCall
from lensgraph.store.duckdb_index import DuckDBRunIndex
from lensgraph.types import Failed


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "index.duckdb"


def _ok(name: str = "a", candidate: str | None = None) -> NodeResult:
    return NodeResult(key=NodeKey(name=name, candidate=candidate), status="ok", output_hash="h")


def test_index_persistence_across_instances(db_path: Path) -> None:
    index = DuckDBRunIndex(db_path)
    index.start_run("r1", {"cfg": 1})
    index.record_node("r1", _ok())
    index.save_memo("k", "h")
    index.finish_run("r1", "ok")
    index.close()

    reopened = DuckDBRunIndex(db_path)
    assert reopened.node_results("r1") == [_ok()]
    assert reopened.lookup_memo("k") == "h"
    assert reopened.lookup_memo("missing") is None


def test_memo_upsert_latest_wins(db_path: Path) -> None:
    index = DuckDBRunIndex(db_path)
    index.save_memo("k", "h1")
    index.save_memo("k", "h2")
    assert index.lookup_memo("k") == "h2"


def test_node_results_roundtrip(db_path: Path) -> None:
    index = DuckDBRunIndex(db_path)
    index.start_run("r1", {})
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
        index.record_node("r1", r)
    assert index.node_results("r1") == results
    assert index.node_results("other") == []


def test_run_records_status(db_path: Path) -> None:
    index = DuckDBRunIndex(db_path)
    index.start_run("r1", {"a": 1})
    index.finish_run("r1", "aborted")
    row = index._con.execute("select status, finished_at is not null from runs").fetchone()  # pyright: ignore[reportPrivateUsage]
    assert row == ("aborted", True)


def test_restarting_run_discards_old_node_results(db_path: Path) -> None:
    index = DuckDBRunIndex(db_path)
    index.start_run("r1", {})
    index.record_node("r1", _ok("first"))
    index.start_run("r1", {})
    index.record_node("r1", _ok("second"))
    assert index.node_results("r1") == [_ok("second")]


def test_llm_calls_roundtrip(db_path: Path) -> None:
    index = DuckDBRunIndex(db_path)
    a = LLMCall(run_id="r1", candidate="S1", node="x", model="m:n", attempts=2,
                input_tokens=10, output_tokens=5, cost_usd=0.01)
    b = LLMCall(run_id="r1", candidate=None, node="y", model="m:n", attempts=1,
                input_tokens=1, output_tokens=1, cost_usd=None)
    other = a.model_copy(update={"run_id": "r2"})
    for call in (a, b, other):
        index.record_llm_call(call)
    assert index.llm_calls("r1") == [a, b]
    assert index.llm_calls("none") == []


def test_run_config_roundtrip(db_path: Path) -> None:
    index = DuckDBRunIndex(db_path)
    index.start_run("r1", {"targets": ["a"], "nested": {"x": [1, 2]}})
    assert index.run_config("r1") == {"targets": ["a"], "nested": {"x": [1, 2]}}
    with pytest.raises(KeyError):
        index.run_config("missing")


def test_node_result_lookup(db_path: Path) -> None:
    index = DuckDBRunIndex(db_path)
    index.start_run("r1", {})
    index.record_node("r1", _ok("a", "S1"))
    index.record_node("r1", _ok("a", None))
    assert index.node_result("r1", "a", "S1") == _ok("a", "S1")
    assert index.node_result("r1", "a", None) == _ok("a", None)
    assert index.node_result("r1", "a", "S2") is None
    assert index.node_result("r2", "a", "S1") is None


def test_run_info_lifecycle(db_path: Path) -> None:
    from lensgraph.records import RunInfo

    index = DuckDBRunIndex(db_path)
    index.start_run("r1", {})
    running = index.run_info("r1")
    assert isinstance(running, RunInfo) and running.status == "running"
    assert running.started_at is not None and running.started_at.utcoffset() is not None
    assert running.finished_at is None
    index.finish_run("r1", "ok")
    done = index.run_info("r1")
    assert done.status == "ok" and done.started_at == running.started_at
    assert done.finished_at is not None and done.started_at is not None
    assert done.finished_at >= done.started_at
    with pytest.raises(KeyError):
        index.run_info("nope")


def test_llm_calls_index_stores_rejections(db_path: Path) -> None:
    index = DuckDBRunIndex(db_path)
    call = LLMCall(run_id="r1", candidate="S1", node="x", model="m:n", attempts=2,
                   input_tokens=10, output_tokens=5, cost_usd=0.01,
                   rejections=["claims: too long", "Unknown citation ids: ['z']"])
    index.record_llm_call(call)
    assert index.llm_calls("r1") == [call]


def test_old_index_without_rejections_column_opens(db_path: Path) -> None:
    import duckdb

    con = duckdb.connect(str(db_path))
    con.execute(
        "CREATE TABLE llm_calls (run_id VARCHAR, candidate VARCHAR, node VARCHAR, model VARCHAR,"
        " attempts INTEGER, input_tokens BIGINT, output_tokens BIGINT, cost_usd DOUBLE)"
    )
    con.execute("INSERT INTO llm_calls VALUES ('r0', 'S1', 'x', 'm:n', 1, 1, 1, NULL)")
    con.close()
    index = DuckDBRunIndex(db_path)
    assert index.llm_calls("r0")[0].rejections == []
    new = LLMCall(run_id="r1", candidate=None, node="y", model="m:n", attempts=2,
                  input_tokens=1, output_tokens=1, cost_usd=None, rejections=["bad"])
    index.record_llm_call(new)
    assert index.llm_calls("r1") == [new]


def test_campaign_tables_roundtrip(db_path: Path) -> None:
    import duckdb
    from lensgraph.campaign import CandidateDecision, DrawRecord

    index = DuckDBRunIndex(db_path)
    assert index.campaign_result_hash("c1") is None
    index.start_campaign("c1", {"seed": 1}, "snap")
    index.record_campaign_run("c1", "r1", 0, "stage[0]")
    index.record_campaign_run("c1", "r2", 0, "acceptance")
    index.record_draws("c1", [DrawRecord(batch=0, stratum="a", candidate="a-1"),
                              DrawRecord(batch=0, stratum="b", candidate="b-1")])
    decision = CandidateDecision(candidate="a-1", stratum="a", batch=0, stage="stage[0]",
                                 outcome="reject", rule="r", reason="why", run_id="r1")
    index.record_decisions("c1", [decision])
    assert index.campaign_result_hash("c1") is None  # not finished yet
    index.finish_campaign("c1", "ok", "hash1")
    assert index.campaign_result_hash("c1") == "hash1"
    # restarting a campaign id discards its earlier rows
    index.start_campaign("c1", {"seed": 1}, "snap2")
    assert index.campaign_result_hash("c1") is None
    index.close()

    con = duckdb.connect(str(db_path), read_only=True)
    assert con.execute("SELECT count(*) FROM campaign_draws").fetchone() == (0,)
    assert con.execute("SELECT snapshot_hash, status FROM campaigns").fetchall() == [("snap2", "running")]
    con.close()


def test_campaign_rows_keep_insertion_order(db_path: Path) -> None:
    import duckdb
    from lensgraph.campaign import DrawRecord

    index = DuckDBRunIndex(db_path)
    index.start_campaign("c", {}, "s")
    for i in (3, 1, 2):
        index.record_draws("c", [DrawRecord(batch=0, stratum="a", candidate=f"a-{i}")])
    index.close()
    con = duckdb.connect(str(db_path), read_only=True)
    rows = con.execute("SELECT candidate FROM campaign_draws ORDER BY seq").fetchall()
    con.close()
    assert [r[0] for r in rows] == ["a-3", "a-1", "a-2"]


def test_campaign_records_accept_empty_sequences(db_path: Path) -> None:
    index = DuckDBRunIndex(db_path)
    index.start_campaign("c", {}, "s")
    index.record_draws("c", [])
    index.record_decisions("c", [])
    index.close()


def test_draw_score_round_trips_through_the_index(db_path: Path) -> None:
    from lensgraph.campaign.models import DrawRecord

    index = DuckDBRunIndex(db_path)
    draws = [DrawRecord(batch=0, stratum="a", candidate="a-1", score=2.5),
             DrawRecord(batch=0, stratum="a", candidate="a-2", score=None),
             DrawRecord(batch=1, stratum="b", candidate="b-1", score=-1.0)]
    index.record_draws("c", draws)
    assert index.campaign_draws("c") == draws


def test_old_campaign_draws_table_migrates_with_null_score(db_path: Path) -> None:
    import duckdb
    from lensgraph.campaign.models import DrawRecord

    con = duckdb.connect(str(db_path))
    con.execute("CREATE TABLE campaign_draws (campaign_id VARCHAR, seq INTEGER, batch INTEGER,"
                " stratum VARCHAR, candidate VARCHAR)")
    con.execute("INSERT INTO campaign_draws VALUES ('c', 0, 0, 'a', 'a-1')")
    con.close()
    index = DuckDBRunIndex(db_path)
    assert index.campaign_draws("c") == [DrawRecord(batch=0, stratum="a", candidate="a-1", score=None)]
    index.record_draws("c", [DrawRecord(batch=1, stratum="a", candidate="a-2", score=3.0)])
    assert [d.score for d in index.campaign_draws("c")] == [None, 3.0]
