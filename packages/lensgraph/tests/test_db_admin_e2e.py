"""`clone_database` against a real server: `pg_dump | pg_restore` subprocesses (e2e)."""

from pathlib import Path

import pytest
from lensgraph.db.admin import clone_database, database_owner, drop_database, find_pg_binary
from lensgraph.db.engine import dsn_for
from pg_fixtures import execute_sql, fetch_rows
from sqlalchemy import make_url


def _has_pg_tools() -> bool:
    try:
        find_pg_binary("pg_dump")
        find_pg_binary("pg_restore")
    except RuntimeError:
        return False
    return True


pytestmark = [pytest.mark.e2e, pytest.mark.skipif(not _has_pg_tools(), reason="pg_dump/pg_restore (postgresql@17) not found")]


def _name(dsn: str) -> str:
    return str(make_url(dsn).database)


def test_clone_database_copies_index_rows_and_records_owner(pg_server: str, pg_dsn: str, tmp_path: Path):
    execute_sql(pg_dsn, "INSERT INTO memo (memo_key, output_hash) VALUES ('k', 'h')")
    target = "wt_clone_e2e"
    try:
        clone_database(pg_server, _name(pg_dsn), target, owner=tmp_path)
        rows = fetch_rows(dsn_for(pg_server, target), "SELECT memo_key, output_hash FROM memo")
        assert rows == [("k", "h")]
        assert database_owner(pg_server, target) == tmp_path.resolve()
    finally:
        drop_database(pg_server, target)
