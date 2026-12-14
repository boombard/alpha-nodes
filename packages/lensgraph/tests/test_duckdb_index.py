from pathlib import Path

import pytest
from lensgraph.plan import NodeKey, NodeResult
from lensgraph.records import LLMCall
from lensgraph.store.duckdb_index import DuckDBRunIndex


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "index.duckdb"


def _ok(name: str = "a", candidate: str | None = None) -> NodeResult:
    return NodeResult(key=NodeKey(name=name, candidate=candidate), status="ok", output_hash="h")


def test_run_records_status(db_path: Path) -> None:
    index = DuckDBRunIndex(db_path)
    index.start_run("r1", {"a": 1})
    index.finish_run("r1", "aborted")
    row = index._con.execute("select status, finished_at is not null from runs").fetchone()  # pyright: ignore[reportPrivateUsage]
    assert row == ("aborted", True)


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
