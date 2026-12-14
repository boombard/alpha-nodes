"""Baseline run index: the run-index tables (ported from the retired DuckDB schema).

The columns of the retired DuckDB index after its ALTERs, plus `seq` on `llm_calls`, `plan_nodes`
and `plan_edges` (explicit ordering). Timestamps are TIMESTAMPTZ; JSON payloads are JSONB.
See documentation/design/core/artifact-store.md, Run index on Postgres.
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_STATEMENTS = [
    """CREATE TABLE runs (
        run_id TEXT PRIMARY KEY, config_json JSONB,
        started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ, status TEXT)""",
    """CREATE TABLE node_results (
        run_id TEXT, node TEXT, candidate TEXT, status TEXT,
        output_hash TEXT, memo_key TEXT, cache_hit BOOLEAN, error TEXT,
        failure_json JSONB, duration_s DOUBLE PRECISION, meta_json JSONB, seq INTEGER)""",
    """CREATE TABLE llm_calls (
        run_id TEXT, candidate TEXT, node TEXT, model TEXT, attempts INTEGER,
        input_tokens BIGINT, output_tokens BIGINT, cost_usd DOUBLE PRECISION,
        rejections_json JSONB, seq BIGINT NOT NULL)""",
    """CREATE TABLE plan_nodes (
        run_id TEXT, node TEXT, candidate TEXT, scope TEXT, kind TEXT, seq BIGINT NOT NULL)""",
    """CREATE TABLE plan_edges (
        run_id TEXT, source_node TEXT, source_candidate TEXT, target_node TEXT,
        target_candidate TEXT, kwarg TEXT, optional BOOLEAN, seq BIGINT NOT NULL)""",
    """CREATE TABLE memo (
        memo_key TEXT PRIMARY KEY, output_hash TEXT, created_at TIMESTAMPTZ)""",
    """CREATE TABLE campaigns (
        campaign_id TEXT PRIMARY KEY, config_json JSONB, snapshot_hash TEXT,
        started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ, status TEXT, result_hash TEXT)""",
    """CREATE TABLE campaign_runs (
        campaign_id TEXT, seq INTEGER, run_id TEXT, batch INTEGER, stage TEXT)""",
    """CREATE TABLE campaign_draws (
        campaign_id TEXT, seq INTEGER, batch INTEGER, stratum TEXT, candidate TEXT,
        score DOUBLE PRECISION)""",
    """CREATE TABLE campaign_decisions (
        campaign_id TEXT, seq INTEGER, candidate TEXT, stratum TEXT, batch INTEGER,
        stage TEXT, outcome TEXT, rule TEXT, reason TEXT, run_id TEXT)""",
]


def upgrade() -> None:
    for statement in _STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    for table in ("campaign_decisions", "campaign_draws", "campaign_runs", "campaigns", "memo",
                  "plan_edges", "plan_nodes", "llm_calls", "node_results", "runs"):  # fmt: skip
        op.execute(f"DROP TABLE {table}")
