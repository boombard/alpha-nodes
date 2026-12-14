"""Postgres run index: the same records as `DuckDBRunIndex`, in a server database.

Tables come from the `index` Alembic set (`lensgraph.db.migrate`). Every ordered read sorts by an
explicit `seq` column. See documentation/design/core/artifact-store.md, Run index on Postgres.
"""

import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Connection, Engine, Row, text

from ..db.engine import check_server, make_engine
from ..db.migrate import upgrade
from ..plan import ExecutionPlan, NodeKey, NodeResult
from ..plangraph import PlanEdge, PlanGraph, PlanNode
from ..records import LLMCall, RunInfo
from ..types import Failed
from .base import CampaignIndex, RunIndex

if TYPE_CHECKING:  # campaign.config imports run, which imports this module
    from ..campaign.models import CampaignRecord, CampaignRunLink, CandidateDecision, DrawRecord

_CAMPAIGN_CHILDREN = ("campaign_runs", "campaign_draws", "campaign_decisions")

_CAMPAIGN_SELECT = (
    "SELECT campaign_id, config_json, snapshot_hash, started_at, finished_at, status, result_hash"
    " FROM campaigns"
)


def _lock(con: Connection, scope: str, key: str) -> None:
    """Take a transaction-scoped advisory lock on (`scope`, `key`), serialising writers of one run or campaign.

    `scope` keeps run ids and campaign ids from sharing a lock. Released at commit or rollback.
    """
    con.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"{scope}:{key}"})


def _utc(value: datetime | None) -> datetime | None:
    """`value` as an aware UTC datetime (None stays None)."""
    return value.astimezone(UTC) if value else None


def _json(value: Any) -> str:
    """JSON text for a JSONB parameter (non-JSON values are stringified, as `DuckDBRunIndex` does)."""
    return json.dumps(value, default=str)


class PostgresRunIndex(RunIndex, CampaignIndex):
    """RunIndex and CampaignIndex backed by a Postgres database; also a `RunReader` and `CampaignReader`.

    Every method runs in its own transaction, so another instance (a viewer, a second process)
    sees a running run's rows as they are recorded. Unlike `DuckDBRunIndex` there is no file lock,
    so no read-only open and no lock wait.

    Args:
        engine: SQLAlchemy engine on a database already migrated with the `index` set; this
            constructor runs no schema statements. Use `open` to migrate from a DSN.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @classmethod
    def open(cls, dsn: str) -> "PostgresRunIndex":
        """Connect to `dsn`, check the server version, upgrade the `index` schema, and return an index."""
        engine = make_engine(dsn)
        try:
            check_server(engine)
            upgrade(engine, "index")
        except BaseException:
            engine.dispose()
            raise
        return cls(engine)

    def close(self) -> None:
        """Dispose the engine, closing its pooled connections."""
        self._engine.dispose()

    # -- runs ----------------------------------------------------------------------------------------

    def start_run(self, run_id: str, config: Mapping[str, Any]) -> None:
        """Record a new run as "running"; restarting an id discards its old run row and node results."""
        with self._engine.begin() as con:
            _lock(con, "run", run_id)
            con.execute(text("DELETE FROM runs WHERE run_id = :r"), {"r": run_id})
            con.execute(text("DELETE FROM node_results WHERE run_id = :r"), {"r": run_id})
            con.execute(
                text(
                    "INSERT INTO runs (run_id, config_json, started_at, finished_at, status)"
                    " VALUES (:r, CAST(:cfg AS JSONB), now(), NULL, 'running')"
                ),
                {"r": run_id, "cfg": _json(dict(config))},
            )

    def finish_run(self, run_id: str, status: str) -> None:
        """Stamp the run's finish time and final status."""
        with self._engine.begin() as con:
            con.execute(
                text("UPDATE runs SET finished_at = now(), status = :s WHERE run_id = :r"),
                {"s": status, "r": run_id},
            )

    def record_node(self, run_id: str, result: NodeResult) -> None:
        """Append one node instance's outcome to the run's audit trail, numbered after the run's last row."""
        with self._engine.begin() as con:
            _lock(con, "run", run_id)
            con.execute(
                text(
                    "INSERT INTO node_results (run_id, node, candidate, status, output_hash, memo_key,"
                    " cache_hit, error, failure_json, duration_s, meta_json, seq)"
                    " SELECT :r, :node, :cand, :status, :oh, :mk, :hit, :err,"
                    " CAST(:failure AS JSONB), :dur, CAST(:meta AS JSONB), COALESCE(MAX(seq) + 1, 0)"
                    " FROM node_results WHERE run_id = :r"
                ),
                {
                    "r": run_id,
                    "node": result.key.name,
                    "cand": result.key.candidate,
                    "status": result.status,
                    "oh": result.output_hash,
                    "mk": result.memo_key,
                    "hit": result.cache_hit,
                    "err": result.error,
                    "failure": result.failure.model_dump_json() if result.failure else None,
                    "dur": result.duration_s,
                    "meta": json.dumps(result.meta),
                },
            )

    def lookup_memo(self, memo_key: str) -> str | None:
        """Output hash last saved for `memo_key`, or None."""
        with self._engine.connect() as con:
            return con.execute(
                text("SELECT output_hash FROM memo WHERE memo_key = :k"), {"k": memo_key}
            ).scalar_one_or_none()

    def save_memo(self, memo_key: str, output_hash: str) -> None:
        """Upsert the memo entry; the latest write wins."""
        with self._engine.begin() as con:
            con.execute(
                text(
                    "INSERT INTO memo (memo_key, output_hash, created_at) VALUES (:k, :h, now())"
                    " ON CONFLICT (memo_key) DO UPDATE"
                    " SET output_hash = EXCLUDED.output_hash, created_at = EXCLUDED.created_at"
                ),
                {"k": memo_key, "h": output_hash},
            )

    def _node_rows(self, run_id: str, tail: str, **params: Any) -> list[NodeResult]:
        """The run's `node_results` rows (plus an `ORDER BY`/`LIMIT` `tail`) as `NodeResult`s."""
        with self._engine.connect() as con:
            rows = con.execute(
                text(
                    "SELECT node, candidate, status, output_hash, memo_key, cache_hit, error,"
                    " failure_json, duration_s, meta_json FROM node_results"
                    f" WHERE run_id = :r {tail}"
                ),
                {"r": run_id, **params},
            ).all()
        return [
            NodeResult(
                key=NodeKey(name=node, candidate=candidate),
                status=status,
                output_hash=output_hash,
                memo_key=memo_key,
                cache_hit=cache_hit,
                error=error,
                failure=Failed.model_validate(failure) if failure else None,
                duration_s=duration_s,
                meta=meta,
            )
            for (node, candidate, status, output_hash, memo_key, cache_hit, error,
                 failure, duration_s, meta) in rows
        ]

    def node_results(self, run_id: str) -> list[NodeResult]:
        """The run's node results in the order they were recorded."""
        return self._node_rows(run_id, "ORDER BY seq")

    def last_node_result(self, run_id: str) -> NodeResult | None:
        """The most recently recorded node result of the run (one row read), or None."""
        rows = self._node_rows(run_id, "ORDER BY seq DESC LIMIT 1")
        return rows[0] if rows else None

    def node_result(self, run_id: str, node: str, candidate: str | None) -> NodeResult | None:
        """The first recorded result for a node instance in the run, or None."""
        rows = self._node_rows(
            run_id,
            "AND node = :node AND candidate IS NOT DISTINCT FROM :cand ORDER BY seq LIMIT 1",
            node=node,
            cand=candidate,
        )
        return rows[0] if rows else None

    def record_llm_call(self, call: LLMCall) -> None:
        """Append one model call to the run's cost ledger."""
        with self._engine.begin() as con:
            _lock(con, "run", call.run_id)
            con.execute(
                text(
                    "INSERT INTO llm_calls (run_id, candidate, node, model, attempts, input_tokens,"
                    " output_tokens, cost_usd, rejections_json, seq)"
                    " SELECT :r, :cand, :node, :model, :attempts, :inp, :out, :cost,"
                    " CAST(:rej AS JSONB), COALESCE(MAX(seq) + 1, 0)"
                    " FROM llm_calls WHERE run_id = :r"
                ),
                {
                    "r": call.run_id, "cand": call.candidate, "node": call.node, "model": call.model,
                    "attempts": call.attempts, "inp": call.input_tokens, "out": call.output_tokens,
                    "cost": call.cost_usd, "rej": json.dumps(call.rejections),
                },
            )

    def llm_calls(self, run_id: str) -> list[LLMCall]:
        """The run's recorded model calls in the order they were recorded."""
        with self._engine.connect() as con:
            rows = con.execute(
                text(
                    "SELECT run_id, candidate, node, model, attempts, input_tokens, output_tokens,"
                    " cost_usd, rejections_json FROM llm_calls WHERE run_id = :r ORDER BY seq"
                ),
                {"r": run_id},
            ).all()
        return [
            LLMCall(run_id=r[0], candidate=r[1], node=r[2], model=r[3], attempts=r[4],
                    input_tokens=r[5], output_tokens=r[6], cost_usd=r[7], rejections=r[8] or [])
            for r in rows
        ]

    def run_config(self, run_id: str) -> dict[str, Any]:
        """The config the run was started with; KeyError for an unknown run."""
        with self._engine.connect() as con:
            row = con.execute(
                text("SELECT config_json FROM runs WHERE run_id = :r"), {"r": run_id}
            ).one_or_none()
        if row is None:
            raise KeyError(run_id)
        return row[0]

    def run_info(self, run_id: str) -> RunInfo:
        """The run's status and UTC start/finish times; KeyError for an unknown run."""
        with self._engine.connect() as con:
            row = con.execute(
                text("SELECT run_id, status, started_at, finished_at FROM runs WHERE run_id = :r"),
                {"r": run_id},
            ).one_or_none()
        if row is None:
            raise KeyError(run_id)
        return _run_info(row)

    def list_runs(self) -> list[RunInfo]:
        """Every run in the index, ordered by (started_at, run_id)."""
        with self._engine.connect() as con:
            rows = con.execute(
                text("SELECT run_id, status, started_at, finished_at FROM runs"
                     " ORDER BY started_at, run_id")
            ).all()
        return [_run_info(r) for r in rows]

    # -- plan graph ----------------------------------------------------------------------------------

    def record_plan(self, run_id: str, plan: ExecutionPlan) -> None:
        """Persist the plan's nodes and edges (replacing any earlier plan for the run id) in one transaction."""
        graph = PlanGraph.from_plan(plan)
        with self._engine.begin() as con:
            _lock(con, "run", run_id)
            con.execute(text("DELETE FROM plan_nodes WHERE run_id = :r"), {"r": run_id})
            con.execute(text("DELETE FROM plan_edges WHERE run_id = :r"), {"r": run_id})
            if graph.nodes:
                con.execute(
                    text("INSERT INTO plan_nodes (run_id, node, candidate, scope, kind, seq)"
                         " VALUES (:r, :node, :cand, :scope, :kind, :seq)"),
                    [{"r": run_id, "node": n.key.name, "cand": n.key.candidate, "scope": n.scope,
                      "kind": n.kind, "seq": i} for i, n in enumerate(graph.nodes)],
                )
            if graph.edges:
                con.execute(
                    text("INSERT INTO plan_edges (run_id, source_node, source_candidate, target_node,"
                         " target_candidate, kwarg, optional, seq)"
                         " VALUES (:r, :sn, :sc, :tn, :tc, :kw, :opt, :seq)"),
                    [{"r": run_id, "sn": e.source.name, "sc": e.source.candidate, "tn": e.target.name,
                      "tc": e.target.candidate, "kw": e.kwarg, "opt": e.optional, "seq": i}
                     for i, e in enumerate(graph.edges)],
                )

    def plan_graph(self, run_id: str) -> PlanGraph:
        """The plan recorded for the run, in plan order (empty graph if none was recorded)."""
        with self._engine.connect() as con:
            nodes = con.execute(
                text("SELECT node, candidate, scope, kind FROM plan_nodes WHERE run_id = :r ORDER BY seq"),
                {"r": run_id},
            ).all()
            edges = con.execute(
                text("SELECT source_node, source_candidate, target_node, target_candidate, kwarg,"
                     " optional FROM plan_edges WHERE run_id = :r ORDER BY seq"),
                {"r": run_id},
            ).all()
        return PlanGraph(
            nodes=[PlanNode(key=NodeKey(name=n, candidate=c), scope=s, kind=k)
                   for n, c, s, k in nodes],
            edges=[PlanEdge(source=NodeKey(name=sn, candidate=sc),
                            target=NodeKey(name=tn, candidate=tc), kwarg=kw, optional=o)
                   for sn, sc, tn, tc, kw, o in edges],
        )

    # -- campaigns (see design/core/campaigns.md, Campaigns and Artifact store and run index) -------------

    def start_campaign(self, campaign_id: str, config: Mapping[str, Any], snapshot_hash: str) -> None:
        """Record a new campaign as "running"; restarting an id discards its old rows, atomically."""
        with self._engine.begin() as con:
            _lock(con, "campaign", campaign_id)
            for table in _CAMPAIGN_CHILDREN:
                con.execute(text(f"DELETE FROM {table} WHERE campaign_id = :c"), {"c": campaign_id})
            con.execute(text("DELETE FROM campaigns WHERE campaign_id = :c"), {"c": campaign_id})
            con.execute(
                text(
                    "INSERT INTO campaigns (campaign_id, config_json, snapshot_hash, started_at,"
                    " finished_at, status, result_hash)"
                    " VALUES (:c, CAST(:cfg AS JSONB), :snap, now(), NULL, 'running', NULL)"
                ),
                {"c": campaign_id, "cfg": _json(dict(config)), "snap": snapshot_hash},
            )

    @staticmethod
    def _next_seq(con: Connection, table: str, campaign_id: str) -> int:
        """The next insertion-order number in `table` for the campaign (0 for the first row).

        Call after taking the campaign's lock so concurrent writers cannot read the same maximum.
        """
        return int(con.execute(
            text(f"SELECT COALESCE(MAX(seq) + 1, 0) FROM {table} WHERE campaign_id = :c"),
            {"c": campaign_id},
        ).scalar_one())

    def record_campaign_run(self, campaign_id: str, run_id: str, batch: int, stage: str) -> None:
        """Link a per-candidate-set run to the campaign batch and stage ("stage[k]" or "review") it served."""
        with self._engine.begin() as con:
            _lock(con, "campaign", campaign_id)
            con.execute(
                text("INSERT INTO campaign_runs (campaign_id, seq, run_id, batch, stage)"
                     " VALUES (:c, :seq, :r, :b, :s)"),
                {"c": campaign_id, "seq": self._next_seq(con, "campaign_runs", campaign_id),
                 "r": run_id, "b": batch, "s": stage},
            )

    def record_draws(self, campaign_id: str, draws: Sequence["DrawRecord"]) -> None:
        """Append the candidates drawn into a batch, in draw order."""
        if not draws:
            return
        with self._engine.begin() as con:
            _lock(con, "campaign", campaign_id)
            seq = self._next_seq(con, "campaign_draws", campaign_id)
            con.execute(
                text("INSERT INTO campaign_draws (campaign_id, seq, batch, stratum, candidate, score)"
                     " VALUES (:c, :seq, :b, :st, :cand, :score)"),
                [{"c": campaign_id, "seq": seq + i, "b": d.batch, "st": d.stratum,
                  "cand": d.candidate, "score": d.score} for i, d in enumerate(draws)],
            )

    def record_decisions(self, campaign_id: str, decisions: Sequence["CandidateDecision"]) -> None:
        """Append gate, acceptance and review decisions, in decision order."""
        if not decisions:
            return
        with self._engine.begin() as con:
            _lock(con, "campaign", campaign_id)
            seq = self._next_seq(con, "campaign_decisions", campaign_id)
            con.execute(
                text("INSERT INTO campaign_decisions (campaign_id, seq, candidate, stratum, batch,"
                     " stage, outcome, rule, reason, run_id)"
                     " VALUES (:c, :seq, :cand, :st, :b, :stage, :out, :rule, :reason, :r)"),
                [{"c": campaign_id, "seq": seq + i, "cand": d.candidate, "st": d.stratum,
                  "b": d.batch, "stage": d.stage, "out": d.outcome, "rule": d.rule,
                  "reason": d.reason, "r": d.run_id} for i, d in enumerate(decisions)],
            )

    def finish_campaign(self, campaign_id: str, status: str, result_hash: str | None) -> None:
        """Stamp the campaign's finish time, final status ("ok", "aborted", "failed") and result blob hash."""
        with self._engine.begin() as con:
            con.execute(
                text("UPDATE campaigns SET finished_at = now(), status = :s, result_hash = :h"
                     " WHERE campaign_id = :c"),
                {"s": status, "h": result_hash, "c": campaign_id},
            )

    def campaign_result_hash(self, campaign_id: str) -> str | None:
        """Blob hash of the campaign's `CampaignResult`, or None if unknown or unfinished."""
        with self._engine.connect() as con:
            return con.execute(
                text("SELECT result_hash FROM campaigns WHERE campaign_id = :c"), {"c": campaign_id}
            ).scalar_one_or_none()

    def list_campaigns(self) -> list["CampaignRecord"]:
        """Every campaign, ordered by (started_at, campaign_id)."""
        with self._engine.connect() as con:
            rows = con.execute(text(f"{_CAMPAIGN_SELECT} ORDER BY started_at, campaign_id")).all()
        return [_campaign_record(r) for r in rows]

    def campaign_record(self, campaign_id: str) -> "CampaignRecord":
        """The campaign's row with UTC times; KeyError for an unknown campaign."""
        with self._engine.connect() as con:
            row = con.execute(
                text(f"{_CAMPAIGN_SELECT} WHERE campaign_id = :c"), {"c": campaign_id}
            ).one_or_none()
        if row is None:
            raise KeyError(campaign_id)
        return _campaign_record(row)

    def campaign_draws(self, campaign_id: str, offset: int = 0) -> list["DrawRecord"]:
        """The campaign's draws in draw (seq) order, from the `offset`-th on (a tail read)."""
        from ..campaign.models import DrawRecord

        with self._engine.connect() as con:
            rows = con.execute(
                text("SELECT batch, stratum, candidate, score FROM campaign_draws"
                     " WHERE campaign_id = :c AND seq >= :o ORDER BY seq"),
                {"c": campaign_id, "o": offset},
            ).all()
        return [DrawRecord(batch=b, stratum=s, candidate=c, score=sc) for b, s, c, sc in rows]

    def campaign_decisions(self, campaign_id: str, offset: int = 0) -> list["CandidateDecision"]:
        """The campaign's gate, acceptance and review decisions in decision (seq) order, from the `offset`-th on."""
        from ..campaign.models import CandidateDecision

        with self._engine.connect() as con:
            rows = con.execute(
                text("SELECT candidate, stratum, batch, stage, outcome, rule, reason, run_id"
                     " FROM campaign_decisions WHERE campaign_id = :c AND seq >= :o ORDER BY seq"),
                {"c": campaign_id, "o": offset},
            ).all()
        return [
            CandidateDecision(candidate=c, stratum=s, batch=b, stage=st, outcome=o, rule=r,
                              reason=re, run_id=rid)
            for c, s, b, st, o, r, re, rid in rows
        ]

    def campaign_runs(self, campaign_id: str, offset: int = 0) -> list["CampaignRunLink"]:
        """The runs the campaign used, in link (seq) order, from the `offset`-th on."""
        from ..campaign.models import CampaignRunLink

        with self._engine.connect() as con:
            rows = con.execute(
                text("SELECT run_id, batch, stage FROM campaign_runs"
                     " WHERE campaign_id = :c AND seq >= :o ORDER BY seq"),
                {"c": campaign_id, "o": offset},
            ).all()
        return [CampaignRunLink(run_id=r, batch=b, stage=s) for r, b, s in rows]


def _run_info(row: Row[Any] | tuple[Any, ...]) -> RunInfo:
    """A `RunInfo` from a (run_id, status, started_at, finished_at) row, times as aware UTC."""
    run_id, status, started, finished = tuple(row)
    return RunInfo(run_id=run_id, status=status, started_at=_utc(started), finished_at=_utc(finished))


def _campaign_record(row: Row[Any] | tuple[Any, ...]) -> "CampaignRecord":
    """A `CampaignRecord` from a `_CAMPAIGN_SELECT` row, times as aware UTC."""
    from ..campaign.models import CampaignRecord

    cid, config, snapshot_hash, started, finished, status, result_hash = tuple(row)
    return CampaignRecord(
        campaign_id=cid, config=config, snapshot_hash=snapshot_hash,
        started_at=_utc(started) or datetime.min.replace(tzinfo=UTC), finished_at=_utc(finished),
        status=status, result_hash=result_hash,
    )
