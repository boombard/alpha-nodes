"""Alembic migrations, run programmatically against an engine.

A `MigrationSet` is one independent Alembic history with its own version table, so the run index
and the source store (and a domain's own tables, added by the domain) can live in one database
without knowing each other. See documentation/design/core/artifact-store.md, Run index on Postgres.
"""

from functools import cache
from pathlib import Path
from typing import Final, Literal

from alembic import command, context
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Connection, Engine, text

_ALEMBIC_DIR: Final[Path] = Path(__file__).parent / "alembic"


class MigrationSet(BaseModel):
    """One Alembic history: where its scripts live and which table records its revision.

    Args:
        name: short label (also the schema-set name accepted by `upgrade`).
        script_location: directory holding `env.py` and `versions/`.
        version_table: Alembic's revision table for this set; unique per set within a database.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    script_location: Path
    version_table: str


INDEX_MIGRATIONS: Final = MigrationSet(
    name="index", script_location=_ALEMBIC_DIR / "index", version_table="alembic_version_index"
)
"""The run index: runs, node results, memo, campaigns (artifact-store.md)."""

SOURCES_MIGRATIONS: Final = MigrationSet(
    name="sources", script_location=_ALEMBIC_DIR / "sources", version_table="alembic_version_sources"
)
"""The source store's bookkeeping tables; its fact tables are created at runtime (source-store.md)."""

_CORE_SETS: Final = {"index": INDEX_MIGRATIONS, "sources": SOURCES_MIGRATIONS}


def _config(migrations: MigrationSet, connection: Connection) -> Config:
    """An Alembic `Config` for `migrations` bound to an open `connection` (read by `run_online`)."""
    cfg = Config()
    cfg.set_main_option("script_location", str(migrations.script_location))
    cfg.attributes["connection"] = connection
    cfg.attributes["version_table"] = migrations.version_table
    return cfg


@cache
def _head_revision(script_location: Path) -> str | None:
    """The head revision of the migration scripts at `script_location` (read once per process)."""
    cfg = Config()
    cfg.set_main_option("script_location", str(script_location))
    return ScriptDirectory.from_config(cfg).get_current_head()


def upgrade_set(engine: Engine, migrations: MigrationSet) -> None:
    """Bring the database to the head revision of `migrations`; a no-op when already there.

    The already-there case is one query and skips Alembic's script loading, so opening a store that
    is up to date (every run and every campaign batch does) stays cheap.
    """
    if current_revision(engine, migrations) == _head_revision(migrations.script_location):
        return
    with engine.begin() as con:
        command.upgrade(_config(migrations, con), "head")


def upgrade(engine: Engine, schema_set: Literal["index", "sources"]) -> None:
    """Shorthand for `upgrade_set` on one of the two core sets."""
    upgrade_set(engine, _CORE_SETS[schema_set])


def current_revision(engine: Engine, migrations: MigrationSet) -> str | None:
    """The revision the database is at for `migrations`, or None before its first upgrade."""
    with engine.connect() as con:
        ctx = MigrationContext.configure(con, opts={"version_table": migrations.version_table})
        return ctx.get_current_revision()


def run_online() -> None:
    """The body every set's `env.py` runs: migrate on the connection `upgrade_set` supplied.

    Takes a transaction-scoped advisory lock keyed on the version table so two processes
    upgrading the same set at once serialise instead of racing on the DDL.
    """
    cfg = context.config
    connection = cfg.attributes["connection"]
    version_table = cfg.attributes["version_table"]
    connection.execute(text("SELECT pg_advisory_xact_lock(hashtext(:t))"), {"t": version_table})
    context.configure(connection=connection, target_metadata=None, version_table=version_table)
    with context.begin_transaction():
        context.run_migrations()
