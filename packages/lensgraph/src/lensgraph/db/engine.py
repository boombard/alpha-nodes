"""SQLAlchemy engines for the Postgres-backed stores, and the server-version pin.

The supported server major is `POSTGRES_MAJOR`; compose.yaml pins the same major and a test keeps
the two in step. See documentation/design/core/source-store.md, Storage.
"""

from typing import Final

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

POSTGRES_MAJOR: Final[int] = 17
"""The one Postgres major version the stores are built and tested against."""

_DRIVER = "postgresql+psycopg"


class ServerVersionMismatch(Exception):
    """The connected server's major version is not `POSTGRES_MAJOR`."""


def make_engine(dsn: str) -> Engine:
    """An engine for `dsn`, using the psycopg 3 driver (a plain `postgresql://` DSN is rewritten).

    Connections are pinged before use, so a server restart does not surface as a stale-pool error.
    """
    url = make_url(dsn)
    if url.drivername == "postgresql":
        url = url.set(drivername=_DRIVER)
    return create_engine(url, pool_pre_ping=True)


def server_major(engine: Engine) -> int:
    """The major version of the server `engine` is connected to (for example 17)."""
    with engine.connect() as con:
        return int(con.execute(text("SHOW server_version_num")).scalar_one()) // 10000


def check_server(engine: Engine) -> None:
    """Raise `ServerVersionMismatch` unless the server is major `POSTGRES_MAJOR`."""
    found = server_major(engine)
    if found != POSTGRES_MAJOR:
        raise ServerVersionMismatch(
            f"Postgres server is major {found}, but lensgraph needs major {POSTGRES_MAJOR}"
        )


def dsn_for(pg_url: str, database: str) -> str:
    """`pg_url` (a server address, optionally with a database) pointed at `database`.

    The password is kept: the result is a connection string, not for logging.
    """
    return make_url(pg_url).set(database=database).render_as_string(hide_password=False)
