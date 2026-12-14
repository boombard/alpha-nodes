"""Pytest plugin: a throwaway Postgres server and a fresh, migrated database per test.

Registered from the root `conftest.py`. One server per xdist worker (pytest-postgresql, random
port, durability off for speed) holds a migrated template database; every `pg_dsn` is a cheap
`CREATE DATABASE ... TEMPLATE` copy of it, dropped at teardown. Missing Postgres is a failure
with an install hint, never a skip. See documentation/design/core/artifact-store.md, Tests.
"""

import shutil
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from lensgraph.db.engine import POSTGRES_MAJOR, check_server, dsn_for, make_engine
from lensgraph.db.migrate import INDEX_MIGRATIONS, SOURCES_MIGRATIONS, MigrationSet, upgrade_set
from lensgraph.sources import Dataset, Provider
from lensgraph.sources.pg_store import PostgresSourceStore
from lensgraph.store.base import BlobStore
from lensgraph.store.location import StoreLocation
from pytest_postgresql import factories
from sqlalchemy import Engine, make_url, text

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


def _server_url(dsn: str) -> str:
    """`dsn` without its database: the server address `dsn_for` and `_admin_engine` take."""
    return make_url(dsn).set(database=None).render_as_string(hide_password=False)


def clone_database(dsn: str) -> str:
    """A new database that is a copy of the one `dsn` names (same server); return its DSN.

    Used to copy a finished store (`CREATE DATABASE ... TEMPLATE`). The source's other connections
    are terminated first, since a template must have none; its pooled engines reconnect on next
    use. The copy is not dropped: the throwaway server and its data directory go at session end.
    """
    pg_url, source = _server_url(dsn), str(make_url(dsn).database)
    _terminate_backends(pg_url, source)
    return dsn_for(pg_url, create_database(pg_url, source))


def _terminate_backends(pg_url: str, database: str) -> None:
    """Disconnect every session of `database` (a template or a database being replaced must have none)."""
    with _admin_engine(pg_url).connect() as con:
        con.execute(
            text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :name"),
            {"name": database},
        )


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
    return location_for(tmp_path, pg_dsn)


def location_for(root: Path, dsn: str) -> StoreLocation:
    """A `StoreLocation` at `root` whose index and source databases are both `dsn`."""
    return StoreLocation(root=root, index_dsn=dsn, sources_dsn=dsn, raw_blobs=root / "raw")


def copy_store(location: StoreLocation, root: Path) -> StoreLocation:
    """A copy of a finished store: its directory copied to `root` and its index database cloned.

    Tests that change a store (restart a campaign, drop its logs) work on a copy, so the shared
    session store stays as built. The source databases are not disconnected beyond `clone_database`.
    """
    shutil.copytree(location.root, root, dirs_exist_ok=True)
    return location_for(root, clone_database(location.index_dsn))


def restore_store(source: StoreLocation, target: StoreLocation) -> None:
    """Make `target` a copy of the finished store `source`: its files copied over and its index database replaced.

    For tests that re-run over a shared store: the test's own `store_location` becomes the copy, so
    the run that follows needs no other wiring. Both locations' databases must be on one server and
    `target`'s database must not be in use yet.
    """
    shutil.copytree(source.root, target.root, dirs_exist_ok=True)
    pg_url, name = _server_url(target.index_dsn), str(make_url(target.index_dsn).database)
    _terminate_backends(pg_url, name)
    _terminate_backends(pg_url, str(make_url(source.index_dsn).database))
    with _admin_engine(pg_url).connect() as con:
        con.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        con.execute(
            text(
                f'CREATE DATABASE "{name}" TEMPLATE "{make_url(source.index_dsn).database}" STRATEGY file_copy'
            )
        )


def set_store_env(monkeypatch: pytest.MonkeyPatch, location: StoreLocation) -> None:
    """Point the `LENSGRAPH_*` settings at `location`, so a CLI run with no `--store` resolves to it.

    Needs both databases on one server, as `location_for` builds them.
    """
    index, sources = make_url(location.index_dsn), make_url(location.sources_dsn)
    monkeypatch.setenv("LENSGRAPH_PG_URL", index.set(database=None).render_as_string(hide_password=False))
    monkeypatch.setenv("LENSGRAPH_INDEX_DB", str(index.database))
    monkeypatch.setenv("LENSGRAPH_SOURCES_DB", str(sources.database))
    monkeypatch.setenv("LENSGRAPH_STORE_ROOT", str(location.root))
    monkeypatch.setenv("LENSGRAPH_RAW_BLOBS", str(location.raw_blobs))


@pytest.fixture
def store_env(store_location: StoreLocation, monkeypatch: pytest.MonkeyPatch) -> StoreLocation:
    """`store_location` with the `LENSGRAPH_*` environment pointing at it (for CLI tests)."""
    set_store_env(monkeypatch, store_location)
    return store_location


@pytest.fixture
def store_factory(tmp_path: Path, pg_dsn_factory: Callable[[], str]) -> Callable[[str], StoreLocation]:
    """`store_factory("a")`: a second store, rooted at `tmp_path / "a"`, in its own fresh database."""
    return lambda name: location_for(tmp_path / name, pg_dsn_factory())


def open_source_store(
    dsn: str, blobs: BlobStore, datasets: Mapping[str, Dataset], providers: Mapping[str, Sequence[Provider]], **kwargs: Any
) -> PostgresSourceStore:
    """A `PostgresSourceStore` on the database `dsn` (its own engine; `close()` disposes it).

    The test stand-in for the old `DuckDBSourceStore(path, blobs, datasets, providers, ...)`:
    extra keyword arguments (`clock`, `offline`, `policy_overrides`, ...) pass through.
    """
    return PostgresSourceStore(make_engine(dsn), blobs, datasets, providers, **kwargs)


def fetch_rows(dsn: str, sql: str, **params: Any) -> list[tuple[Any, ...]]:
    """Run `sql` (named `:params`; a list binds as an array) on the database `dsn` and return its rows.

    For the few tests that check the stored tables directly rather than through an index method.
    """
    engine = make_engine(dsn)
    try:
        with engine.connect() as con:
            return [tuple(r) for r in con.execute(text(sql), params)]
    finally:
        engine.dispose()


def execute_sql(dsn: str, sql: str, **params: Any) -> None:
    """Run the statement `sql` (named `:params`) in a transaction on the database `dsn`; for test set-up edits."""
    engine = make_engine(dsn)
    try:
        with engine.begin() as con:
            con.execute(text(sql), params)
    finally:
        engine.dispose()
