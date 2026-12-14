"""A throwaway Postgres database for the test-support scripts that run outside pytest (`make_ui_fixtures.py`, `serve_orders_demo.py`)."""

import uuid

from lensgraph.db.engine import dsn_for, make_engine
from lensgraph.db.migrate import INDEX_MIGRATIONS, SOURCES_MIGRATIONS, upgrade_set
from sqlalchemy import text


def scratch_dsn(pg_url: str) -> str:
    """A new database on the server `pg_url` names, migrated with the run-index and source-store schemas; return its DSN.

    Not dropped: the scripts are for one-off local use, so clean up with `DROP DATABASE` if it matters.
    """
    name = f"scratch_{uuid.uuid4().hex[:8]}"
    admin = make_engine(dsn_for(pg_url, "postgres")).execution_options(isolation_level="AUTOCOMMIT")
    with admin.connect() as con:
        con.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    engine = make_engine(dsn_for(pg_url, name))
    for migrations in (INDEX_MIGRATIONS, SOURCES_MIGRATIONS):
        upgrade_set(engine, migrations)
    engine.dispose()
    return dsn_for(pg_url, name)
