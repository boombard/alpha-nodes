"""Baseline source store bookkeeping: the raw log, attempts, coverage, logs and dataset schemas.

The columns of the retired DuckDB source store after its ALTERs, plus `dataset_schemas`. The facts
tables are created at runtime per dataset, not here. See documentation/design/core/source-store.md, Storage.
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_STATEMENTS = [
    "CREATE SEQUENCE fact_version_seq",
    "CREATE SEQUENCE log_seq",
    """CREATE TABLE raw_responses (
        raw_id TEXT PRIMARY KEY, provider TEXT, dataset TEXT, entity TEXT,
        params TEXT, interval_start DATE, interval_end DATE, settled_through DATE,
        payload_hash TEXT, fetched_at TIMESTAMPTZ, library_version TEXT,
        seq BIGINT DEFAULT nextval('log_seq'))""",
    """CREATE TABLE attempts (
        provider TEXT, dataset TEXT, entity TEXT, params TEXT,
        interval_start DATE, interval_end DATE, kind TEXT, attempted_at TIMESTAMPTZ, message TEXT,
        seq BIGINT DEFAULT nextval('log_seq'))""",
    """CREATE TABLE coverage (
        dataset TEXT, entity TEXT, provider TEXT, params TEXT, state JSONB,
        PRIMARY KEY (dataset, entity, provider, params))""",
    """CREATE TABLE renormalisations (
        dataset TEXT, provider TEXT, normaliser_version TEXT, started_at TIMESTAMPTZ,
        finished_at TIMESTAMPTZ, raw_responses_read BIGINT, rows_written BIGINT,
        rows_retracted BIGINT DEFAULT 0, seq BIGINT DEFAULT nextval('log_seq'))""",
    """CREATE TABLE expirations (
        dataset TEXT, provider TEXT, expired_at TIMESTAMPTZ, expired BIGINT, unknown JSONB,
        seq BIGINT DEFAULT nextval('log_seq'))""",
    """CREATE TABLE dataset_schemas (
        dataset TEXT PRIMARY KEY, schema_hash TEXT NOT NULL, columns JSONB NOT NULL,
        updated_at TIMESTAMPTZ NOT NULL)""",
]


def upgrade() -> None:
    for statement in _STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    for table in ("dataset_schemas", "expirations", "renormalisations", "coverage", "attempts",
                  "raw_responses"):  # fmt: skip
        op.execute(f"DROP TABLE {table}")
    op.execute("DROP SEQUENCE log_seq")
    op.execute("DROP SEQUENCE fact_version_seq")
