"""Finance database objects: the Alembic set `alpha_nodes` owns, applied to the run-index database.

See documentation/design/finance/portfolio.md, Accounts and storage (M14).
"""

from pathlib import Path
from typing import Final

from lensgraph.db.migrate import MigrationSet

FINANCE_MIGRATIONS: Final = MigrationSet(
    name="finance",
    script_location=Path(__file__).parent / "alembic" / "finance",
    version_table="alembic_version_finance",
)
"""Accounts, holdings snapshots, portfolios, order tickets and notices; foreign keys point at the index's
`campaigns`, so apply the index set first (`PortfolioStore.open` and the test template do)."""
