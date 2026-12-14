"""Pytest plugin: a throwaway Postgres server and a fresh, migrated database per test.

Registered from the root `conftest.py`. One server per xdist worker (pytest-postgresql, random
port, durability off for speed) holds a migrated template database; every `pg_dsn` is a cheap
`CREATE DATABASE ... TEMPLATE` copy of it, dropped at teardown. Missing Postgres is a failure
with an install hint, never a skip. See documentation/design/core/artifact-store.md, Tests.
"""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from lensgraph.db.engine import POSTGRES_MAJOR, check_server, dsn_for, make_engine
from lensgraph.db.migrate import INDEX_MIGRATIONS, SOURCES_MIGRATIONS, MigrationSet, upgrade_set
from lensgraph.store.location import StoreLocation
from pytest_postgresql import factories
from sqlalchemy import Engine, text

TEMPLATE_DB = "lg_template"
_PG_OPTIONS = "-c fsync=off -c synchronous_commit=off -c full_page_writes=off"
_pg_proc = factories.postgresql_proc(port=None, postgres_options=_PG_OPTIONS)


_ADMIN_ENGINES: dict[str, Engine] = {}


def _admin_engine(pg_url: str) -> Engine:
    """A cached autocommit engine on the `postgres` maintenance database (CREATE/DROP DATABASE).

    Kept for the life of the process: reconnecting for every test database would dominate its cost.
    """
    if pg_url not in _ADMIN_ENGINES:
        engine = make_engine(dsn_for(pg_url, "postgres"))
        _ADMIN_ENGINES[pg_url] = engine.execution_options(isolation_level="AUTOCOMMIT")
    return _ADMIN_ENGINES[pg_url]


def create_database(pg_url: str, template: str = TEMPLATE_DB) -> str:
    """Create a uniquely named database on the server at `pg_url` copied from `template`; return its name."""
    name = f"lg_{uuid.uuid4().hex[:12]}"
    with _admin_engine(pg_url).connect() as con:
        con.execute(text(f'CREATE DATABASE "{name}" TEMPLATE "{template}" STRATEGY file_copy'))
    return name


_PENDING_DROPS: dict[str, list[str]] = {}


def drop_database(pg_url: str, name: str) -> None:
    """Retire database `name`: disconnect it now, and drop it with the next call.

    `DROP DATABASE ... WITH (FORCE)` on a database a test left connected costs about 0.12 s, because
    it polls for the backends to exit. Terminating the backends first and dropping on the *next*
    call finds them gone, and the drop then takes about 0.01 s. The database retired last is never
    dropped: the throwaway server and its data directory go at the end of the session.
    """
    queue = _PENDING_DROPS.setdefault(pg_url, [])
    with _admin_engine(pg_url).connect() as con:
        con.execute(
            text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :name"),
            {"name": name},
        )
        for old in queue:
            con.execute(text(f'DROP DATABASE IF EXISTS "{old}" WITH (FORCE)'))
    queue[:] = [name]


@pytest.fixture(scope="session")
def pg_server(request: pytest.FixtureRequest) -> str:
    """The server address (no database) of this worker's Postgres, checked to be major 17."""
    exe = Path(request.config.getini("postgresql_exec"))
    if not exe.exists():
        pytest.fail(
            f"Postgres {POSTGRES_MAJOR} not found at {exe}. Install it with "
            f"`brew install postgresql@{POSTGRES_MAJOR}` (keg-only; no service needed).",
            pytrace=False,
        )
    proc = request.getfixturevalue("_pg_proc")
    url = f"postgresql+psycopg://{proc.user}@{proc.host}:{proc.port}"
    engine = make_engine(dsn_for(url, "postgres"))
    try:
        check_server(engine)
    finally:
        engine.dispose()
    return url


@pytest.fixture(scope="session")
def pg_migration_sets() -> list[MigrationSet]:
    """The migration sets the template database is upgraded with, in order.

    Override in a conftest to add a domain's sets (the root conftest does for finance).
    """
    return [INDEX_MIGRATIONS, SOURCES_MIGRATIONS]


@pytest.fixture(scope="session")
def pg_template(pg_server: str, pg_migration_sets: list[MigrationSet]) -> str:
    """Name of the template database, migrated once per worker with every set in `pg_migration_sets`."""
    with _admin_engine(pg_server).connect() as con:
        con.execute(text(f'CREATE DATABASE "{TEMPLATE_DB}"'))
    engine = make_engine(dsn_for(pg_server, TEMPLATE_DB))
    try:
        for migrations in pg_migration_sets:
            upgrade_set(engine, migrations)
    finally:
        engine.dispose()  # CREATE DATABASE ... TEMPLATE needs no open connection to the template
    return TEMPLATE_DB


def _factory(pg_server: str, pg_template: str) -> Iterator[Callable[[], str]]:
    """Yield a callable making fresh databases from the template; drop them all afterwards."""
    created: list[str] = []

    def make() -> str:
        name = create_database(pg_server, pg_template)
        created.append(name)
        return dsn_for(pg_server, name)

    try:
        yield make
    finally:
        for name in created:
            drop_database(pg_server, name)


@pytest.fixture
def pg_dsn_factory(pg_server: str, pg_template: str) -> Iterator[Callable[[], str]]:
    """Each call returns the DSN of a new database; all are dropped at the end of the test."""
    yield from _factory(pg_server, pg_template)


@pytest.fixture(scope="session")
def pg_session_dsn_factory(pg_server: str, pg_template: str) -> Iterator[Callable[[], str]]:
    """`pg_dsn_factory` for session-scoped store fixtures; databases are dropped at session end."""
    yield from _factory(pg_server, pg_template)


@pytest.fixture
def pg_dsn(pg_dsn_factory: Callable[[], str]) -> str:
    """DSN of a fresh migrated database, private to the test."""
    return pg_dsn_factory()


@pytest.fixture
def store_location(tmp_path: Path, pg_dsn: str) -> StoreLocation:
    """A `StoreLocation` whose index and source DSNs both point at the test's one database."""
    return StoreLocation(
        root=tmp_path, index_dsn=pg_dsn, sources_dsn=pg_dsn, raw_blobs=tmp_path / "raw"
    )
