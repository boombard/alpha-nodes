"""Read-only index access and the list/campaign reads (design/core/artifact-store.md, Artifact store and run index)."""

import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb
import pytest
from lensgraph.campaign.models import CampaignRecord, CampaignRunLink, CandidateDecision, DrawRecord
from lensgraph.plan import NodeKey, NodeResult
from lensgraph.store.base import StoreLocked
from lensgraph.store.duckdb_index import DuckDBRunIndex


def _result(name: str) -> NodeResult:
    return NodeResult(key=NodeKey(name=name, candidate="S1"), status="ok", output_hash="h", cache_hit=False)


def test_open_read_only_reads_closed_index(tmp_path: Path) -> None:
    path = tmp_path / "index.duckdb"
    writer = DuckDBRunIndex(path)
    writer.start_run("r1", {"a": 1})
    writer.record_node("r1", _result("n1"))
    writer.record_node("r1", _result("n2"))
    writer.finish_run("r1", "ok")
    expected = (writer.run_info("r1"), writer.node_results("r1"))
    writer.close()

    reader = DuckDBRunIndex.open_read_only(path)
    try:
        assert (reader.run_info("r1"), reader.node_results("r1")) == expected
        assert reader.run_config("r1") == {"a": 1}
    finally:
        reader.close()


def test_open_read_only_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        DuckDBRunIndex.open_read_only(tmp_path / "nope.duckdb")
    assert not (tmp_path / "nope.duckdb").exists()


@contextmanager
def _held(path: Path, *, read_only: bool = False, for_s: float = 60) -> Iterator[None]:
    """Another process holds `path` (as a viewer would with `read_only`) for `for_s` seconds."""
    holder = subprocess.Popen(
        [sys.executable, "-c",
         ("import duckdb, sys, time; c = duckdb.connect(sys.argv[1], read_only=sys.argv[2] == '1');"
          " print('ready', flush=True); time.sleep(float(sys.argv[3])); c.close()"),
         str(path), "1" if read_only else "0", str(for_s)],
        stdout=subprocess.PIPE, text=True,
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "ready"
        yield
    finally:
        holder.kill()
        holder.wait()


def test_open_read_only_locked_raises_index_locked(tmp_path: Path) -> None:
    path = tmp_path / "index.duckdb"
    DuckDBRunIndex(path).close()
    with _held(path), pytest.raises(StoreLocked):
        DuckDBRunIndex.open_read_only(path)


def test_writer_open_waits_out_a_brief_viewer(tmp_path: Path) -> None:
    """A viewer's short read-only open between runs must not break the campaign's next write open."""
    path = tmp_path / "index.duckdb"
    DuckDBRunIndex(path).close()
    with _held(path, read_only=True, for_s=0.5):
        index = DuckDBRunIndex(path)
        index.close()


def test_writer_open_gives_up_with_store_locked(tmp_path: Path) -> None:
    path = tmp_path / "index.duckdb"
    DuckDBRunIndex(path).close()
    with _held(path, read_only=True), pytest.raises(StoreLocked, match="lock"):
        DuckDBRunIndex(path, lock_wait_s=0.2)


def test_read_only_old_index_without_campaign_tables(tmp_path: Path) -> None:
    path = tmp_path / "index.duckdb"
    con = duckdb.connect(str(path))
    con.execute("CREATE TABLE runs (run_id VARCHAR PRIMARY KEY, config_json VARCHAR,"
                " started_at TIMESTAMP, finished_at TIMESTAMP, status VARCHAR)")
    con.execute("INSERT INTO runs VALUES ('r1', '{}', now()::TIMESTAMP, NULL, 'ok')")
    con.close()
    reader = DuckDBRunIndex.open_read_only(path)
    try:
        assert reader.list_campaigns() == []
        assert [r.run_id for r in reader.list_runs()] == ["r1"]
        with pytest.raises(KeyError):
            reader.campaign_record("c1")
        assert reader.campaign_draws("c1") == []
        assert reader.campaign_decisions("c1") == []
        assert reader.campaign_runs("c1") == []
    finally:
        reader.close()


def test_list_runs_and_campaigns_ordered(tmp_path: Path) -> None:
    index = DuckDBRunIndex(tmp_path / "index.duckdb")
    for rid in ("rb", "ra", "rc"):
        index.start_run(rid, {})
    index._con.execute("UPDATE runs SET started_at = TIMESTAMP '2026-01-01 00:00:00'"
                       " WHERE run_id IN ('rb', 'ra')")
    for cid in ("cb", "ca"):
        index.start_campaign(cid, {}, "snap")
    index._con.execute("UPDATE campaigns SET started_at = TIMESTAMP '2026-01-01 00:00:00'")
    assert [r.run_id for r in index.list_runs()] == ["ra", "rb", "rc"]
    assert [c.campaign_id for c in index.list_campaigns()] == ["ca", "cb"]
    index.close()


def test_campaign_rows_roundtrip(tmp_path: Path) -> None:
    index = DuckDBRunIndex(tmp_path / "index.duckdb")
    index.start_campaign("c1", {"k": "v"}, "snap")
    running = index.campaign_record("c1")
    assert (running.status, running.finished_at, running.result_hash) == ("running", None, None)
    assert running.config == {"k": "v"} and running.snapshot_hash == "snap"
    assert running.started_at.tzinfo is not None

    draws = [DrawRecord(batch=0, stratum="s", candidate=c) for c in ("b", "a", "c")]
    index.record_draws("c1", draws[:2])
    index.record_draws("c1", draws[2:])
    decisions = [CandidateDecision(candidate=c, stratum="s", batch=0, stage="stage[0]", outcome="pass",
                                   rule="r", reason="x", run_id="r1") for c in ("b", "a")]
    index.record_decisions("c1", decisions)
    index.record_campaign_run("c1", "r2", 1, "review")
    index.record_campaign_run("c1", "r1", 0, "stage[0]")
    index.finish_campaign("c1", "ok", "hash")

    assert index.campaign_draws("c1") == draws
    assert index.campaign_decisions("c1") == decisions
    assert index.campaign_runs("c1") == [
        CampaignRunLink(run_id="r2", batch=1, stage="review"),
        CampaignRunLink(run_id="r1", batch=0, stage="stage[0]"),
    ]
    done = index.campaign_record("c1")
    assert isinstance(done, CampaignRecord)
    assert (done.status, done.result_hash) == ("ok", "hash") and done.finished_at is not None
    with pytest.raises(KeyError):
        index.campaign_record("nope")
    index.close()


def _node(name: str) -> NodeResult:
    return NodeResult(key=NodeKey(name=name, candidate=None), status="ok", output_hash="h")


def test_node_rows_in_recording_order_and_last(tmp_path: Path) -> None:
    index = DuckDBRunIndex(tmp_path / "index.duckdb")
    index.start_run("r1", {})
    index.start_run("r2", {})
    for name in ("z", "a", "m"):
        index.record_node("r1", _node(name))
        index.record_node("r2", _node(name + "2"))
    assert [r.key.name for r in index.node_results("r1")] == ["z", "a", "m"]
    last = index.last_node_result("r1")
    assert last is not None and last.key.name == "m"
    assert index.last_node_result("nope") is None
    index.close()


def _write_old_index(path: Path) -> None:
    """An index file from before `node_results.seq`: the column is absent."""
    con = duckdb.connect(str(path))
    con.execute("CREATE TABLE runs (run_id VARCHAR PRIMARY KEY, config_json VARCHAR,"
                " started_at TIMESTAMP, finished_at TIMESTAMP, status VARCHAR)")
    con.execute("INSERT INTO runs VALUES ('r1', '{}', now()::TIMESTAMP, NULL, 'ok')")
    con.execute("CREATE TABLE node_results (run_id VARCHAR, node VARCHAR, candidate VARCHAR, status VARCHAR,"
                " output_hash VARCHAR, memo_key VARCHAR, cache_hit BOOLEAN, error VARCHAR,"
                " failure_json VARCHAR, duration_s DOUBLE, meta_json VARCHAR)")
    for name in ("z", "a"):
        con.execute("INSERT INTO node_results VALUES ('r1', ?, NULL, 'ok', 'h', NULL, false, NULL, NULL, 0.0, '{}')",
                    [name])
    con.close()


def test_read_only_on_unmigrated_index_reads_nodes(tmp_path: Path) -> None:
    path = tmp_path / "index.duckdb"
    _write_old_index(path)
    reader = DuckDBRunIndex.open_read_only(path)
    try:
        assert [r.key.name for r in reader.node_results("r1")] == ["z", "a"]
        last = reader.last_node_result("r1")
        assert last is not None and last.key.name == "a"
    finally:
        reader.close()


def test_read_write_open_migrates_and_appends_after_old_rows(tmp_path: Path) -> None:
    path = tmp_path / "index.duckdb"
    _write_old_index(path)
    index = DuckDBRunIndex(path)
    index.record_node("r1", _node("new"))
    assert [r.key.name for r in index.node_results("r1")] == ["z", "a", "new"]
    last = index.last_node_result("r1")
    assert last is not None and last.key.name == "new"
    index.close()


def test_migrated_old_index_keeps_legacy_order_and_last_row(tmp_path: Path) -> None:
    path = tmp_path / "index.duckdb"
    _write_old_index(path)
    index = DuckDBRunIndex(path)  # records nothing: the migration alone must number the legacy rows
    assert [r.key.name for r in index.node_results("r1")] == ["z", "a"]
    last = index.last_node_result("r1")
    assert last is not None and last.key.name == "a"
    index.close()
