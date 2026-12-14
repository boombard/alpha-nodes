"""Engine helpers (`lensgraph.db.engine`) and the Postgres version pin shared with compose.yaml."""

import re
from pathlib import Path

import pytest
import yaml
from lensgraph.db import engine as engine_mod
from lensgraph.db.engine import (
    POSTGRES_MAJOR,
    ServerVersionMismatch,
    check_server,
    dsn_for,
    make_engine,
    server_major,
)
from sqlalchemy import text

REPO_ROOT = Path(__file__).parents[3]


def test_make_engine_rewrites_driver():
    engine = make_engine("postgresql://u:p@localhost:5432/db")
    assert engine.url.drivername == "postgresql+psycopg"
    assert engine.pool._pre_ping is True  # pyright: ignore[reportAttributeAccessIssue]


def test_make_engine_keeps_explicit_driver():
    engine = make_engine("postgresql+psycopg://u:p@localhost/db")
    assert engine.url.drivername == "postgresql+psycopg"


def test_dsn_for_swaps_the_database():
    dsn = dsn_for("postgresql+psycopg://lensgraph:lensgraph@localhost:5432", "lensgraph_index")
    assert dsn == "postgresql+psycopg://lensgraph:lensgraph@localhost:5432/lensgraph_index"
    assert dsn_for(dsn, "other").endswith("/other")


def test_check_server_accepts_major_17(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(engine_mod, "server_major", lambda engine: 17)
    check_server(make_engine("postgresql://localhost/x"))


def test_check_server_rejects_other_major(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(engine_mod, "server_major", lambda engine: 16)
    with pytest.raises(ServerVersionMismatch, match=r"16.*17|17.*16"):
        check_server(make_engine("postgresql://localhost/x"))


def test_server_major_reads_the_running_server(pg_dsn: str):
    assert server_major(make_engine(pg_dsn)) == POSTGRES_MAJOR


def test_select_one_through_engine(pg_dsn: str):
    with make_engine(pg_dsn).connect() as con:
        assert con.execute(text("SELECT 1")).scalar_one() == 1


def test_compose_image_major_matches_constant():
    compose = yaml.safe_load((REPO_ROOT / "compose.yaml").read_text())
    image = compose["services"]["postgres"]["image"]
    match = re.fullmatch(r"postgres:(\d+)\.(\d+)", image)
    assert match, f"image {image!r} must be pinned to a patch tag like postgres:17.5"
    assert int(match.group(1)) == POSTGRES_MAJOR


def test_compose_init_script_creates_both_databases():
    sql = (REPO_ROOT / "docker/postgres/init/01-databases.sql").read_text()
    assert "lensgraph_sources" in sql and "lensgraph_index" in sql
