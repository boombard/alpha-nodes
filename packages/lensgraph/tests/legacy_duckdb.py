"""Builders for legacy DuckDB stores, with the DDL frozen as it was before the Postgres switch.

`DuckDBRunIndex` and `DuckDBSourceStore` are deleted later in milestone m-14, so the migration
tests (`test_migrate_duckdb.py`) cannot use them: this module writes `index.duckdb` and
`sources.duckdb` with the `duckdb` package directly. The data is small but covers every table:
two runs, memo rows, a plan graph, LLM calls and a finished campaign; raw responses, attempts,
coverage and logs, and two fact versions of one key. See documentation/operations.md,
"Migrating the DuckDB store to Postgres".
"""

from datetime import date, datetime
from pathlib import Path
from typing import Any, Final, Literal

import duckdb
import pandas as pd
from lensgraph.store.files import FileBlobStore

INDEX_DDL: Final = [
    """CREATE TABLE runs (
        run_id VARCHAR PRIMARY KEY, config_json VARCHAR,
        started_at TIMESTAMP, finished_at TIMESTAMP, status VARCHAR)""",
    """CREATE TABLE node_results (
        run_id VARCHAR, node VARCHAR, candidate VARCHAR, status VARCHAR,
        output_hash VARCHAR, memo_key VARCHAR, cache_hit BOOLEAN, error VARCHAR,
        failure_json VARCHAR, duration_s DOUBLE, meta_json VARCHAR, seq INTEGER)""",
    """CREATE TABLE llm_calls (
        run_id VARCHAR, candidate VARCHAR, node VARCHAR, model VARCHAR, attempts INTEGER,
        input_tokens BIGINT, output_tokens BIGINT, cost_usd DOUBLE, rejections_json VARCHAR)""",
    """CREATE TABLE plan_nodes (
        run_id VARCHAR, node VARCHAR, candidate VARCHAR, scope VARCHAR, kind VARCHAR)""",
    """CREATE TABLE plan_edges (
        run_id VARCHAR, source_node VARCHAR, source_candidate VARCHAR, target_node VARCHAR,
        target_candidate VARCHAR, kwarg VARCHAR, optional BOOLEAN)""",
    """CREATE TABLE memo (
        memo_key VARCHAR PRIMARY KEY, output_hash VARCHAR, created_at TIMESTAMP)""",
    """CREATE TABLE campaigns (
        campaign_id VARCHAR PRIMARY KEY, config_json VARCHAR, snapshot_hash VARCHAR,
        started_at TIMESTAMP, finished_at TIMESTAMP, status VARCHAR, result_hash VARCHAR)""",
    """CREATE TABLE campaign_runs (
        campaign_id VARCHAR, seq INTEGER, run_id VARCHAR, batch INTEGER, stage VARCHAR)""",
    """CREATE TABLE campaign_draws (
        campaign_id VARCHAR, seq INTEGER, batch INTEGER, stratum VARCHAR, candidate VARCHAR,
        score DOUBLE)""",
    """CREATE TABLE campaign_decisions (
        campaign_id VARCHAR, seq INTEGER, candidate VARCHAR, stratum VARCHAR, batch INTEGER,
        stage VARCHAR, outcome VARCHAR, rule VARCHAR, reason VARCHAR, run_id VARCHAR)""",
]

SOURCES_DDL: Final = [
    "CREATE SEQUENCE fact_version_seq",
    "CREATE SEQUENCE log_seq",
    """CREATE TABLE raw_responses (
        raw_id VARCHAR PRIMARY KEY, provider VARCHAR, dataset VARCHAR, entity VARCHAR,
        params VARCHAR, interval_start DATE, interval_end DATE, settled_through DATE,
        payload_hash VARCHAR, fetched_at TIMESTAMP, library_version VARCHAR,
        seq BIGINT DEFAULT nextval('log_seq'))""",
    """CREATE TABLE attempts (
        provider VARCHAR, dataset VARCHAR, entity VARCHAR, params VARCHAR,
        interval_start DATE, interval_end DATE, kind VARCHAR, attempted_at TIMESTAMP, message VARCHAR,
        seq BIGINT DEFAULT nextval('log_seq'))""",
    """CREATE TABLE coverage (
        dataset VARCHAR, entity VARCHAR, provider VARCHAR, params VARCHAR, state VARCHAR,
        PRIMARY KEY (dataset, entity, provider, params))""",
    """CREATE TABLE renormalisations (
        dataset VARCHAR, provider VARCHAR, normaliser_version VARCHAR, started_at TIMESTAMP,
        finished_at TIMESTAMP, raw_responses_read BIGINT, rows_written BIGINT,
        rows_retracted BIGINT DEFAULT 0, seq BIGINT DEFAULT nextval('log_seq'))""",
    """CREATE TABLE expirations (
        dataset VARCHAR, provider VARCHAR, expired_at TIMESTAMP, expired BIGINT, unknown VARCHAR,
        seq BIGINT DEFAULT nextval('log_seq'))""",
    # The toy datasets' facts tables (ASSAYS: day TIMESTAMP + od600; STRAIN_INFO: label + lab).
    """CREATE TABLE facts_assays (
        day TIMESTAMP, od600 DOUBLE, entity VARCHAR, provider VARCHAR, params VARCHAR,
        fetch_id VARCHAR, first_seen_at TIMESTAMP, known_at TIMESTAMP, normaliser_version VARCHAR,
        repairs VARCHAR[], quality VARCHAR, quality_reasons VARCHAR[],
        version_seq BIGINT DEFAULT nextval('fact_version_seq'))""",
    """CREATE TABLE facts_strain_info (
        label VARCHAR, lab VARCHAR, entity VARCHAR, provider VARCHAR, params VARCHAR,
        fetch_id VARCHAR, first_seen_at TIMESTAMP, known_at TIMESTAMP, normaliser_version VARCHAR,
        repairs VARCHAR[], quality VARCHAR, quality_reasons VARCHAR[],
        version_seq BIGINT DEFAULT nextval('fact_version_seq'))""",
]

D1 = datetime(2026, 3, 3, 12)
D2 = datetime(2026, 3, 10, 12)
"""Known-at times of the two versions of the S1 reading for 2026-03-02 (naive, as DuckDB stored them)."""


def _insert(con: duckdb.DuckDBPyConnection, table: str, rows: list[tuple[Any, ...]], columns: str) -> None:
    """Insert `rows` into `table` for the column list `columns` (`"a, b"`)."""
    marks = ", ".join("?" * (columns.count(",") + 1))
    con.executemany(f"INSERT INTO {table} ({columns}) VALUES ({marks})", rows)


LegacySchema = Literal["new", "old"]
"""`"old"` files predate `llm_calls.rejections_json`, `campaign_draws.score`, `renormalisations.rows_retracted`
and `node_results.seq` (whose rows read NULL). Built by dropping those from the current DDL after loading."""


def _age_index(con: duckdb.DuckDBPyConnection) -> None:
    """Make the loaded index look like an old file (see `LegacySchema`)."""
    con.execute("ALTER TABLE llm_calls DROP COLUMN rejections_json")
    con.execute("ALTER TABLE campaign_draws DROP COLUMN score")
    con.execute("UPDATE node_results SET seq = NULL")


def build_legacy_index(path: Path, legacy_schema: LegacySchema = "new") -> None:
    """Write a legacy `index.duckdb`: two runs, memo rows, a plan graph, LLM calls, a finished campaign.

    Rows of different runs are interleaved so `rowid` order, not run order, decides each run's `seq`.
    """
    con = duckdb.connect(str(path))
    for statement in INDEX_DDL:
        con.execute(statement)
    _insert(
        con, "runs",
        [("r1", '{"panel": "a"}', datetime(2026, 3, 1, 9), datetime(2026, 3, 1, 10), "ok"),
         ("r2", '{"panel": "b"}', datetime(2026, 3, 2, 9), None, "running")],
        "run_id, config_json, started_at, finished_at, status",
    )  # fmt: skip
    _insert(
        con, "node_results",
        [("r1", "growth", "S1", "ok", "oh1", "mk1", False, None, None, 0.5, "{}", 0),
         ("r1", "safety", "S1", "failed", None, "mk2", False, "boom", '{"origin": "safety", "candidate": "S1", "error": "boom"}', 0.1, "{}", 1),
         ("r2", "growth", "S2", "ok", "oh2", "mk3", True, None, None, 0.0, "{}", 0)],
        "run_id, node, candidate, status, output_hash, memo_key, cache_hit, error, failure_json,"
        " duration_s, meta_json, seq",
    )  # fmt: skip
    _insert(
        con, "memo",
        [("mk1", "oh1", datetime(2026, 3, 1, 9, 30)), ("mk3", "oh2", datetime(2026, 3, 2, 9, 30))],
        "memo_key, output_hash, created_at",
    )  # fmt: skip
    _insert(
        con, "plan_nodes",
        [("r1", "growth", "S1", "candidate", "fetch"), ("r2", "growth", "S2", "candidate", "fetch"),
         ("r1", "safety", "S1", "candidate", "lens")],
        "run_id, node, candidate, scope, kind",
    )  # fmt: skip
    _insert(
        con, "plan_edges",
        [("r1", "growth", "S1", "safety", "S1", "growth", False),
         ("r2", "a", "S2", "b", "S2", "x", True),
         ("r1", "safety", "S1", "verdict", "S1", "safety", False)],
        "run_id, source_node, source_candidate, target_node, target_candidate, kwarg, optional",
    )  # fmt: skip
    _insert(
        con, "llm_calls",
        [("r1", "S1", "safety", "model-a", 1, 100, 10, 0.01, "[]"),
         ("r2", "S2", "safety", "model-b", 2, 200, 20, 0.02, None),
         ("r1", "S1", "safety", "model-c", 1, 300, 30, 0.03, '["bad cite"]')],
        "run_id, candidate, node, model, attempts, input_tokens, output_tokens, cost_usd,"
        " rejections_json",
    )  # fmt: skip
    _insert(
        con, "campaigns",
        [("c1", '{"name": "c"}', "snap", datetime(2026, 3, 1, 8), datetime(2026, 3, 1, 11), "done", "rh")],
        "campaign_id, config_json, snapshot_hash, started_at, finished_at, status, result_hash",
    )  # fmt: skip
    _insert(con, "campaign_runs", [("c1", 0, "r1", 0, "screen")], "campaign_id, seq, run_id, batch, stage")
    _insert(
        con, "campaign_draws", [("c1", 0, 0, "all", "S1", 0.7), ("c1", 1, 0, "all", "S2", None)],
        "campaign_id, seq, batch, stratum, candidate, score",
    )  # fmt: skip
    _insert(
        con, "campaign_decisions",
        [("c1", 0, "S1", "all", 0, "screen", "advance", "rule", "good", "r1")],
        "campaign_id, seq, candidate, stratum, batch, stage, outcome, rule, reason, run_id",
    )  # fmt: skip
    if legacy_schema == "old":
        _age_index(con)
    con.close()


def build_legacy_sources(root: Path, legacy_schema: LegacySchema = "new") -> dict[str, str]:
    """Write a legacy `sources.duckdb` and its blobs under `root`; return the blob hashes.

    Facts: `assays` for S1 on 2026-03-02 has two versions (od600 1.0 known 3 Mar, 1.2 known 10 Mar,
    `version_seq` 5 and 9) and one for S2; `strain_info` has one row. Blobs under `root / "blobs"`:
    a raw payload frame (referenced by `raw_responses`) and a run-output JSON blob (not referenced).
    Returns `{"raw": <payload hash>, "output": <run-output hash>}`.
    """
    blobs = FileBlobStore(root / "blobs")
    raw = blobs.put(pd.DataFrame({"t": ["2026-03-02"], "value": [1.0]}))
    output = blobs.put({"verdict": "kept"})
    con = duckdb.connect(str(root / "sources.duckdb"))
    for statement in SOURCES_DDL:
        con.execute(statement)
    _insert(
        con, "raw_responses",
        [("raw-1", "fake", "assays", "S1", "{}", date(2026, 3, 2), date(2026, 3, 2), date(2026, 3, 2),
          raw, datetime(2026, 3, 3, 12), "toy-1", 1)],
        "raw_id, provider, dataset, entity, params, interval_start, interval_end, settled_through,"
        " payload_hash, fetched_at, library_version, seq",
    )  # fmt: skip
    _insert(
        con, "attempts",
        [("fake", "assays", "S3", "{}", date(2026, 3, 2), date(2026, 3, 2), "error",
          datetime(2026, 3, 3, 12), "scripted error", 2)],
        "provider, dataset, entity, params, interval_start, interval_end, kind, attempted_at,"
        " message, seq",
    )  # fmt: skip
    _insert(
        con, "coverage",
        [("assays", "S1", "fake", "{}", '{"intervals": [["2026-03-02", "2026-03-02"]]}')],
        "dataset, entity, provider, params, state",
    )  # fmt: skip
    _insert(
        con, "renormalisations",
        [("assays", "fake", "2", datetime(2026, 3, 11), datetime(2026, 3, 11, 0, 1), 1, 1, 0, 7)],
        "dataset, provider, normaliser_version, started_at, finished_at, raw_responses_read,"
        " rows_written, rows_retracted, seq",
    )  # fmt: skip
    _insert(
        con, "expirations",
        [("assays", "fake", datetime(2026, 3, 12), 1, "[]", 11)],
        "dataset, provider, expired_at, expired, unknown, seq",
    )  # fmt: skip
    facts = (
        "day, od600, entity, provider, params, fetch_id, first_seen_at, known_at, normaliser_version,"
        " repairs, quality, quality_reasons, version_seq"
    )
    day = datetime(2026, 3, 2)
    _insert(
        con, "facts_assays",
        [(day, 1.0, "S1", "fake", "{}", "raw-1", D1, D1, "1", [], "ok", [], 5),
         (day, 1.2, "S1", "fake", "{}", "raw-1", D1, D2, "2", ["fix"], "suspect", ["jump"], 9),
         (day, 1.1, "S2", "fake", "{}", "raw-1", D1, D1, "1", [], "ok", [], 6)],
        facts,
    )  # fmt: skip
    _insert(
        con, "facts_strain_info",
        [("strain S1", "lab-a", "S1", "fake", "{}", "raw-1", D1, D1, "1", [], "ok", [], 7)],
        "label, lab, entity, provider, params, fetch_id, first_seen_at, known_at,"
        " normaliser_version, repairs, quality, quality_reasons, version_seq",
    )  # fmt: skip
    if legacy_schema == "old":
        con.execute("ALTER TABLE renormalisations DROP COLUMN rows_retracted")
    con.close()
    return {"raw": raw, "output": output}
