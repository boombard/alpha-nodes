"""DuckDB run index: runs, per-node results and the memo table in one local file.

See documentation/design/core/artifact-store.md, Artifact store and run index.
"""

import json
import time
from collections.abc import Mapping, Sequence
from datetime import UTC
from pathlib import Path
from typing import TYPE_CHECKING, Any

import duckdb

from ..plan import ExecutionPlan, NodeKey, NodeResult
from ..plangraph import PlanEdge, PlanGraph, PlanNode
from ..records import LLMCall, RunInfo
from ..types import Failed
from .base import CampaignIndex, RunIndex, StoreLocked

if TYPE_CHECKING:  # campaign.config imports run, which imports this module
    from ..campaign.models import CampaignRecord, CampaignRunLink, CandidateDecision, DrawRecord

_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS runs (
        run_id VARCHAR PRIMARY KEY, config_json VARCHAR,
        started_at TIMESTAMP, finished_at TIMESTAMP, status VARCHAR)""",
    """CREATE TABLE IF NOT EXISTS node_results (
        run_id VARCHAR, node VARCHAR, candidate VARCHAR, status VARCHAR,
        output_hash VARCHAR, memo_key VARCHAR, cache_hit BOOLEAN, error VARCHAR,
        failure_json VARCHAR, duration_s DOUBLE, meta_json VARCHAR)""",
    # `seq` orders a run's node rows (portable: no DuckDB rowid). Files from before it lack the column
    # (added below) and a read-write open numbers their rows (`_backfill_node_seq`).
    "ALTER TABLE node_results ADD COLUMN IF NOT EXISTS seq INTEGER",
    """CREATE TABLE IF NOT EXISTS llm_calls (
        run_id VARCHAR, candidate VARCHAR, node VARCHAR, model VARCHAR, attempts INTEGER,
        input_tokens BIGINT, output_tokens BIGINT, cost_usd DOUBLE,
        rejections_json VARCHAR)""",
    # Index files from before TASK-72 lack the column; portable (Postgres has the same syntax).
    "ALTER TABLE llm_calls ADD COLUMN IF NOT EXISTS rejections_json VARCHAR",
    """CREATE TABLE IF NOT EXISTS plan_nodes (
        run_id VARCHAR, node VARCHAR, candidate VARCHAR, scope VARCHAR, kind VARCHAR)""",
    """CREATE TABLE IF NOT EXISTS plan_edges (
        run_id VARCHAR, source_node VARCHAR, source_candidate VARCHAR, target_node VARCHAR,
        target_candidate VARCHAR, kwarg VARCHAR, optional BOOLEAN)""",
    """CREATE TABLE IF NOT EXISTS memo (
        memo_key VARCHAR PRIMARY KEY, output_hash VARCHAR, created_at TIMESTAMP)""",
    # Campaign tables (see design/core/artifact-store.md, Artifact store and run index). Portable SQL: ordering is an
    # explicit `seq` column, never a DuckDB rowid.
    """CREATE TABLE IF NOT EXISTS campaigns (
        campaign_id VARCHAR PRIMARY KEY, config_json VARCHAR, snapshot_hash VARCHAR,
        started_at TIMESTAMP, finished_at TIMESTAMP, status VARCHAR, result_hash VARCHAR)""",
    """CREATE TABLE IF NOT EXISTS campaign_runs (
        campaign_id VARCHAR, seq INTEGER, run_id VARCHAR, batch INTEGER, stage VARCHAR)""",
    """CREATE TABLE IF NOT EXISTS campaign_draws (
        campaign_id VARCHAR, seq INTEGER, batch INTEGER, stratum VARCHAR, candidate VARCHAR,
        score DOUBLE)""",
    # `score` is the ranked draw's score (NULL when unranked or unscored); stores from before TASK-216 lack it.
    "ALTER TABLE campaign_draws ADD COLUMN IF NOT EXISTS score DOUBLE",
    """CREATE TABLE IF NOT EXISTS campaign_decisions (
        campaign_id VARCHAR, seq INTEGER, candidate VARCHAR, stratum VARCHAR, batch INTEGER,
        stage VARCHAR, outcome VARCHAR, rule VARCHAR, reason VARCHAR, run_id VARCHAR)""",
]

_CAMPAIGN_CHILDREN = ("campaign_runs", "campaign_draws", "campaign_decisions")


WRITE_LOCK_WAIT_S = 10.0
"""Default time a read-write open waits for another process (normally a viewer) to let go."""
_LOCK_POLL_S = 0.05


def _is_lock_error(exc: duckdb.IOException) -> bool:
    return "lock" in str(exc).lower()


def _connect_waiting(path: Path, wait_s: float) -> duckdb.DuckDBPyConnection:
    """A read-write connection to `path`, retrying lock conflicts for up to `wait_s` seconds."""
    deadline = time.monotonic() + wait_s
    while True:
        try:
            return duckdb.connect(str(path))
        except duckdb.IOException as exc:
            if not _is_lock_error(exc):
                raise
            if time.monotonic() >= deadline:
                raise StoreLocked(f"{path}: {exc}") from exc
            time.sleep(_LOCK_POLL_S)


class DuckDBRunIndex(RunIndex, CampaignIndex):
    """RunIndex backed by a DuckDB file; also a `RunReader` and `CampaignReader`.

    Holds one connection, so call it from the event-loop thread only. Call `close()` to
    release the file lock before another instance opens the same path.

    Args:
        path: the index file, created with its schema if missing.
        lock_wait_s: how long to keep retrying while another process holds the file. Viewers
            (the web server) open it read-only for a moment between a campaign's runs; waiting
            them out keeps a viewer from breaking a running campaign (frontend.md, Constraints).
            `StoreLocked` once it runs out.
    """

    def __init__(self, path: Path, *, lock_wait_s: float = WRITE_LOCK_WAIT_S) -> None:
        self._con = _connect_waiting(Path(path), lock_wait_s)
        for stmt in _SCHEMA:
            self._con.execute(stmt)
        self._backfill_node_seq()
        self._seq: bool | None = True  # the column exists, and no row has a NULL seq

    def _backfill_node_seq(self) -> None:
        """Number legacy `node_results` rows (seq NULL) per run, in their stored order.

        Migration only: files from before `seq` are DuckDB files, so the one-off `rowid` ordering
        here is DuckDB-specific on purpose. Afterwards a read-write index never holds NULL seq.
        """
        row = self._con.execute("SELECT count(*) FROM node_results WHERE seq IS NULL").fetchone()
        if not (row and row[0]):
            return
        self._con.execute(
            "UPDATE node_results SET seq = t.n FROM ("
            " SELECT rowid AS rid, ROW_NUMBER() OVER (PARTITION BY run_id ORDER BY rowid) - 1 AS n"
            " FROM node_results) t WHERE node_results.rowid = t.rid AND node_results.seq IS NULL"
        )

    @classmethod
    def open_read_only(cls, path: Path) -> "DuckDBRunIndex":
        """Open an existing index file for reading only, running no schema statements.

        Writing methods fail on such an instance. Reads of tables an older file lacks (the
        campaign tables) return empty / KeyError rather than a schema error.

        Raises `FileNotFoundError` if `path` does not exist and `StoreLocked` if another
        process holds the file (an expected state for viewers; see design/core/artifact-store.md, Artifact store and run index).
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(path)
        self = cls.__new__(cls)
        self._seq = None  # unknown until first read: an old file may lack the column
        try:
            self._con = duckdb.connect(str(path), read_only=True)
        except duckdb.IOException as exc:
            if _is_lock_error(exc):
                raise StoreLocked(str(path)) from exc
            raise
        return self

    def _has_table(self, name: str) -> bool:
        """Whether the file has table `name` (read-only opens of old files may lack some)."""
        row = self._con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_name = ?", [name]
        ).fetchone()
        return bool(row and row[0])

    def close(self) -> None:
        """Close the connection (flushes to disk)."""
        self._con.close()

    def start_run(self, run_id: str, config: Mapping[str, Any]) -> None:
        """Record a new run as "running"; restarting an id discards its old run row and node results."""
        self._con.execute("DELETE FROM runs WHERE run_id = ?", [run_id])
        self._con.execute("DELETE FROM node_results WHERE run_id = ?", [run_id])
        self._con.execute(
            "INSERT INTO runs VALUES (?, ?, now() AT TIME ZONE 'UTC', NULL, 'running')",
            [run_id, json.dumps(dict(config), default=str)],
        )

    def finish_run(self, run_id: str, status: str) -> None:
        """Stamp the run's finish time and final status."""
        self._con.execute(
            "UPDATE runs SET finished_at = now() AT TIME ZONE 'UTC', status = ? WHERE run_id = ?",
            [status, run_id],
        )

    def record_node(self, run_id: str, result: NodeResult) -> None:
        """Append one node instance's outcome to the run's audit trail, numbered after the run's last row."""
        self._con.execute(
            "INSERT INTO node_results (run_id, node, candidate, status, output_hash, memo_key, cache_hit,"
            " error, failure_json, duration_s, meta_json, seq)"
            " SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(MAX(seq) + 1, 0)"
            " FROM node_results WHERE run_id = ?",
            [
                run_id,
                result.key.name,
                result.key.candidate,
                result.status,
                result.output_hash,
                result.memo_key,
                result.cache_hit,
                result.error,
                result.failure.model_dump_json() if result.failure else None,
                result.duration_s,
                json.dumps(result.meta),
                run_id,
            ],
        )

    def lookup_memo(self, memo_key: str) -> str | None:
        """Output hash last saved for `memo_key`, or None."""
        row = self._con.execute(
            "SELECT output_hash FROM memo WHERE memo_key = ?", [memo_key]
        ).fetchone()
        return row[0] if row else None

    def save_memo(self, memo_key: str, output_hash: str) -> None:
        """Upsert the memo entry; the latest write wins."""
        self._con.execute(
            "INSERT OR REPLACE INTO memo VALUES (?, ?, now()::TIMESTAMP)", [memo_key, output_hash]
        )

    def node_results(self, run_id: str) -> list[NodeResult]:
        """The run's node results in the order they were recorded."""
        if not self._has_seq():
            return self._legacy_scan_rows(run_id)
        return self._node_rows(run_id, "ORDER BY seq")

    def last_node_result(self, run_id: str) -> NodeResult | None:
        """The most recently recorded node result of the run (one row read), or None."""
        if not self._has_seq():
            rows = self._legacy_scan_rows(run_id)
            return rows[-1] if rows else None
        rows = self._node_rows(run_id, "ORDER BY seq DESC LIMIT 1")
        return rows[0] if rows else None

    def _legacy_scan_rows(self, run_id: str) -> list[NodeResult]:
        """The run's node rows in DuckDB scan order, for legacy files opened read-only only.

        Such a file has no `seq` column and a read-only open cannot add one, so there is nothing
        to sort by: the order is the scan order (usually insertion order, but not guaranteed by
        SQL). It goes away once the file is opened read-write, which numbers the rows.
        """
        return self._node_rows(run_id, "")

    def _has_seq(self) -> bool:
        """Whether `node_results` has its `seq` column (a read-only open of an old file may not)."""
        if self._seq is None:
            row = self._con.execute(
                "SELECT count(*) FROM information_schema.columns"
                " WHERE table_name = 'node_results' AND column_name = 'seq'"
            ).fetchone()
            self._seq = bool(row and row[0])
        return self._seq

    def _node_rows(self, run_id: str, tail: str) -> list[NodeResult]:
        """The run's `node_results` rows (with the given ORDER/LIMIT `tail`) as `NodeResult`s."""
        rows = self._con.execute(
            "SELECT node, candidate, status, output_hash, memo_key, cache_hit, error,"
            " failure_json, duration_s, meta_json FROM node_results"
            f" WHERE run_id = ? {tail}",
            [run_id],
        ).fetchall()
        return [
            NodeResult(
                key=NodeKey(name=node, candidate=candidate),
                status=status,
                output_hash=output_hash,
                memo_key=memo_key,
                cache_hit=cache_hit,
                error=error,
                failure=Failed.model_validate_json(failure_json) if failure_json else None,
                duration_s=duration_s,
                meta=json.loads(meta_json),
            )
            for (node, candidate, status, output_hash, memo_key, cache_hit, error,
                 failure_json, duration_s, meta_json) in rows
        ]

    def record_llm_call(self, call: LLMCall) -> None:
        """Append one model call to the run's cost ledger."""
        self._con.execute(
            "INSERT INTO llm_calls VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [call.run_id, call.candidate, call.node, call.model, call.attempts,
             call.input_tokens, call.output_tokens, call.cost_usd, json.dumps(call.rejections)],
        )

    def llm_calls(self, run_id: str) -> list[LLMCall]:
        """The run's recorded model calls in insertion order."""
        rows = self._con.execute(
            "SELECT run_id, candidate, node, model, attempts, input_tokens, output_tokens,"
            " cost_usd, rejections_json FROM llm_calls WHERE run_id = ? ORDER BY rowid",
            [run_id],
        ).fetchall()
        return [
            LLMCall(run_id=r[0], candidate=r[1], node=r[2], model=r[3], attempts=r[4],
                    input_tokens=r[5], output_tokens=r[6], cost_usd=r[7],
                    rejections=json.loads(r[8]) if r[8] else [])
            for r in rows
        ]

    def run_config(self, run_id: str) -> dict[str, Any]:
        """The config the run was started with; KeyError for an unknown run."""
        row = self._con.execute(
            "SELECT config_json FROM runs WHERE run_id = ?", [run_id]
        ).fetchone()
        if row is None:
            raise KeyError(run_id)
        return json.loads(row[0])

    def run_info(self, run_id: str) -> RunInfo:
        """The run's status and UTC start/finish times; KeyError for an unknown run."""
        row = self._con.execute(
            "SELECT run_id, status, started_at, finished_at FROM runs WHERE run_id = ?", [run_id]
        ).fetchone()
        if row is None:
            raise KeyError(run_id)
        return _run_info(row)

    def list_runs(self) -> list[RunInfo]:
        """Every run in the index, ordered by (started_at, run_id)."""
        rows = self._con.execute(
            "SELECT run_id, status, started_at, finished_at FROM runs ORDER BY started_at, run_id"
        ).fetchall()
        return [_run_info(r) for r in rows]

    def node_result(self, run_id: str, node: str, candidate: str | None) -> NodeResult | None:
        """The first recorded result for a node instance in the run, or None."""
        match = [r for r in self.node_results(run_id)
                 if r.key.name == node and r.key.candidate == candidate]
        return match[0] if match else None

    def record_plan(self, run_id: str, plan: ExecutionPlan) -> None:
        """Persist the plan's nodes and edges (replacing any earlier plan for the run id)."""
        graph = PlanGraph.from_plan(plan)
        self._con.execute("DELETE FROM plan_nodes WHERE run_id = ?", [run_id])
        self._con.execute("DELETE FROM plan_edges WHERE run_id = ?", [run_id])
        for n in graph.nodes:
            self._con.execute(
                "INSERT INTO plan_nodes VALUES (?, ?, ?, ?, ?)",
                [run_id, n.key.name, n.key.candidate, n.scope, n.kind],
            )
        for e in graph.edges:
            self._con.execute(
                "INSERT INTO plan_edges VALUES (?, ?, ?, ?, ?, ?, ?)",
                [run_id, e.source.name, e.source.candidate, e.target.name, e.target.candidate,
                 e.kwarg, e.optional],
            )

    def plan_graph(self, run_id: str) -> PlanGraph:
        """The plan recorded for the run, in plan order (empty graph if none was recorded)."""
        nodes = self._con.execute(
            "SELECT node, candidate, scope, kind FROM plan_nodes WHERE run_id = ? ORDER BY rowid",
            [run_id],
        ).fetchall()
        edges = self._con.execute(
            "SELECT source_node, source_candidate, target_node, target_candidate, kwarg, optional"
            " FROM plan_edges WHERE run_id = ? ORDER BY rowid",
            [run_id],
        ).fetchall()
        return PlanGraph(
            nodes=[PlanNode(key=NodeKey(name=n, candidate=c), scope=s, kind=k)
                   for n, c, s, k in nodes],
            edges=[PlanEdge(source=NodeKey(name=sn, candidate=sc),
                            target=NodeKey(name=tn, candidate=tc), kwarg=kw, optional=o)
                   for sn, sc, tn, tc, kw, o in edges],
        )

    # -- campaigns (see design/core/campaigns.md, Campaigns and Artifact store and run index) -----------------

    def start_campaign(self, campaign_id: str, config: Mapping[str, Any], snapshot_hash: str) -> None:
        """Record a new campaign as "running"; restarting an id discards its old rows."""
        for table in _CAMPAIGN_CHILDREN:
            self._con.execute(f"DELETE FROM {table} WHERE campaign_id = ?", [campaign_id])
        self._con.execute("DELETE FROM campaigns WHERE campaign_id = ?", [campaign_id])
        self._con.execute(
            "INSERT INTO campaigns VALUES (?, ?, ?, now() AT TIME ZONE 'UTC', NULL, 'running', NULL)",
            [campaign_id, json.dumps(dict(config), default=str), snapshot_hash],
        )

    def _next_seq(self, table: str, campaign_id: str) -> int:
        """The next insertion-order number in `table` for the campaign (0 for the first row)."""
        row = self._con.execute(
            f"SELECT COALESCE(MAX(seq) + 1, 0) FROM {table} WHERE campaign_id = ?",
            [campaign_id],
        ).fetchone()
        return int(row[0]) if row else 0

    def record_campaign_run(self, campaign_id: str, run_id: str, batch: int, stage: str) -> None:
        """Link a per-candidate-set run to the campaign batch and stage ("stage[k]" or "review") it served."""
        seq = self._next_seq("campaign_runs", campaign_id)
        self._con.execute(
            "INSERT INTO campaign_runs VALUES (?, ?, ?, ?, ?)", [campaign_id, seq, run_id, batch, stage]
        )

    def record_draws(self, campaign_id: str, draws: Sequence["DrawRecord"]) -> None:
        """Append the candidates drawn into a batch, in draw order."""
        if not draws:  # executemany rejects an empty list
            return
        seq = self._next_seq("campaign_draws", campaign_id)
        self._con.executemany(
            "INSERT INTO campaign_draws (campaign_id, seq, batch, stratum, candidate, score)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [[campaign_id, seq + i, d.batch, d.stratum, d.candidate, d.score] for i, d in enumerate(draws)],
        )

    def record_decisions(self, campaign_id: str, decisions: Sequence["CandidateDecision"]) -> None:
        """Append gate, acceptance and review decisions, in decision order."""
        if not decisions:  # executemany rejects an empty list
            return
        seq = self._next_seq("campaign_decisions", campaign_id)
        self._con.executemany(
            "INSERT INTO campaign_decisions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [[campaign_id, seq + i, d.candidate, d.stratum, d.batch, d.stage, d.outcome,
              d.rule, d.reason, d.run_id] for i, d in enumerate(decisions)],
        )

    def finish_campaign(self, campaign_id: str, status: str, result_hash: str | None) -> None:
        """Stamp the campaign's finish time, final status ("ok", "aborted", "failed") and result blob hash."""
        self._con.execute(
            "UPDATE campaigns SET finished_at = now() AT TIME ZONE 'UTC', status = ?, result_hash = ?"
            " WHERE campaign_id = ?",
            [status, result_hash, campaign_id],
        )

    def campaign_result_hash(self, campaign_id: str) -> str | None:
        """Blob hash of the campaign's `CampaignResult`, or None if unknown or unfinished."""
        row = self._con.execute(
            "SELECT result_hash FROM campaigns WHERE campaign_id = ?", [campaign_id]
        ).fetchone()
        return row[0] if row else None

    def list_campaigns(self) -> list["CampaignRecord"]:
        """Every campaign, ordered by (started_at, campaign_id); empty when the table is absent."""
        if not self._has_table("campaigns"):
            return []
        rows = self._con.execute(
            f"{_CAMPAIGN_SELECT} ORDER BY started_at, campaign_id"
        ).fetchall()
        return [_campaign_record(r) for r in rows]

    def campaign_record(self, campaign_id: str) -> "CampaignRecord":
        """The campaign's row with UTC times; KeyError for an unknown campaign (or an index without campaigns)."""
        if not self._has_table("campaigns"):
            raise KeyError(campaign_id)
        row = self._con.execute(f"{_CAMPAIGN_SELECT} WHERE campaign_id = ?", [campaign_id]).fetchone()
        if row is None:
            raise KeyError(campaign_id)
        return _campaign_record(row)

    def campaign_draws(self, campaign_id: str, offset: int = 0) -> list["DrawRecord"]:
        """The campaign's draws in draw (seq) order, from the `offset`-th on (a tail read)."""
        from ..campaign.models import DrawRecord

        if not self._has_table("campaign_draws"):
            return []
        rows = self._con.execute(
            "SELECT batch, stratum, candidate, score FROM campaign_draws"
            " WHERE campaign_id = ? AND seq >= ? ORDER BY seq",
            [campaign_id, offset],
        ).fetchall()
        return [DrawRecord(batch=b, stratum=s, candidate=c, score=sc) for b, s, c, sc in rows]

    def campaign_decisions(self, campaign_id: str, offset: int = 0) -> list["CandidateDecision"]:
        """The campaign's gate, acceptance and review decisions in decision (seq) order, from the `offset`-th on."""
        from ..campaign.models import CandidateDecision

        if not self._has_table("campaign_decisions"):
            return []
        rows = self._con.execute(
            "SELECT candidate, stratum, batch, stage, outcome, rule, reason, run_id"
            " FROM campaign_decisions WHERE campaign_id = ? AND seq >= ? ORDER BY seq",
            [campaign_id, offset],
        ).fetchall()
        return [
            CandidateDecision(candidate=c, stratum=s, batch=b, stage=st, outcome=o, rule=r,
                              reason=re, run_id=rid)
            for c, s, b, st, o, r, re, rid in rows
        ]

    def campaign_runs(self, campaign_id: str, offset: int = 0) -> list["CampaignRunLink"]:
        """The runs the campaign used, in link (seq) order, from the `offset`-th on."""
        from ..campaign.models import CampaignRunLink

        if not self._has_table("campaign_runs"):
            return []
        rows = self._con.execute(
            "SELECT run_id, batch, stage FROM campaign_runs WHERE campaign_id = ? AND seq >= ? ORDER BY seq",
            [campaign_id, offset],
        ).fetchall()
        return [CampaignRunLink(run_id=r, batch=b, stage=s) for r, b, s in rows]


_CAMPAIGN_SELECT = (
    "SELECT campaign_id, config_json, snapshot_hash, started_at, finished_at, status, result_hash"
    " FROM campaigns"
)


def _run_info(row: tuple[Any, ...]) -> RunInfo:
    """A `RunInfo` from a (run_id, status, started_at, finished_at) row; naive UTC times become aware."""
    run_id, status, started, finished = row
    return RunInfo(
        run_id=run_id,
        status=status,
        started_at=started.replace(tzinfo=UTC) if started else None,
        finished_at=finished.replace(tzinfo=UTC) if finished else None,
    )


def _campaign_record(row: tuple[Any, ...]) -> "CampaignRecord":
    """A `CampaignRecord` from a `_CAMPAIGN_SELECT` row; naive UTC times become aware."""
    from ..campaign.models import CampaignRecord

    cid, config_json, snapshot_hash, started, finished, status, result_hash = row
    return CampaignRecord(
        campaign_id=cid, config=json.loads(config_json), snapshot_hash=snapshot_hash,
        started_at=started.replace(tzinfo=UTC),
        finished_at=finished.replace(tzinfo=UTC) if finished else None,
        status=status, result_hash=result_hash,
    )
