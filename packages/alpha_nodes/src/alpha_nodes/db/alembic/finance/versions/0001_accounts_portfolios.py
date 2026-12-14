"""Finance tables: accounts, holdings snapshots, portfolios, order tickets and notices.

Foreign keys reference the index baseline's `campaigns`; Alembic cannot express a dependency across
version tables, so the index set must be upgraded first. Rows that belong to a campaign cascade when the
campaign is restarted (`start_campaign` deletes its row). See documentation/design/finance/portfolio.md,
Accounts and storage (M14).
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_STATEMENTS = [
    """CREATE TABLE accounts (
        account_id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, broker TEXT NOT NULL,
        settings JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL, updated_at TIMESTAMPTZ NOT NULL)""",
    """CREATE TABLE account_aliases (
        account_id TEXT NOT NULL REFERENCES accounts, name_shown TEXT NOT NULL, symbol TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL, PRIMARY KEY (account_id, name_shown))""",
    """CREATE TABLE holdings_snapshots (
        snapshot_id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts, as_of DATE NOT NULL,
        created_at TIMESTAMPTZ NOT NULL, account_value DOUBLE PRECISION NULL,
        source TEXT NOT NULL CHECK (source IN ('import', 'manual', 'migrated')), provenance JSONB NULL)""",
    "CREATE INDEX holdings_snapshots_account ON holdings_snapshots (account_id, as_of, created_at)",
    """CREATE TABLE holdings_rows (
        snapshot_id TEXT NOT NULL REFERENCES holdings_snapshots ON DELETE CASCADE, symbol TEXT NOT NULL,
        shares DOUBLE PRECISION NOT NULL, PRIMARY KEY (snapshot_id, symbol))""",
    """CREATE TABLE portfolios (
        portfolio_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns ON DELETE CASCADE,
        account_id TEXT NOT NULL REFERENCES accounts, created_at TIMESTAMPTZ NOT NULL,
        formation_date DATE NOT NULL, campaign_config JSONB NOT NULL, result JSONB NOT NULL)""",
    "CREATE INDEX portfolios_campaign ON portfolios (campaign_id, created_at)",
    """CREATE TABLE order_tickets (
        ticket_id TEXT PRIMARY KEY, portfolio_id TEXT NOT NULL REFERENCES portfolios ON DELETE CASCADE,
        snapshot_id TEXT NOT NULL REFERENCES holdings_snapshots, account_id TEXT NOT NULL REFERENCES accounts,
        as_of DATE NOT NULL, created_at TIMESTAMPTZ NOT NULL, account_value DOUBLE PRECISION NOT NULL,
        ticket JSONB NOT NULL)""",
    "CREATE INDEX order_tickets_portfolio ON order_tickets (portfolio_id, created_at)",
    """CREATE TABLE notices (
        seq BIGSERIAL PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns ON DELETE CASCADE,
        kind TEXT NOT NULL, at TIMESTAMPTZ NOT NULL, fields JSONB NOT NULL)""",
    "CREATE INDEX notices_campaign ON notices (campaign_id, seq)",
]


def upgrade() -> None:
    for statement in _STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    for table in ("notices", "order_tickets", "portfolios", "holdings_rows", "holdings_snapshots",
                  "account_aliases", "accounts"):  # fmt: skip
        op.execute(f"DROP TABLE {table}")
