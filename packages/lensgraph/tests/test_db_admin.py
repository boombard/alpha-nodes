"""Worktree database administration (`lensgraph.db.admin`): names, cloning, owners, orphan sweep.

The sweep tests use fake `registered_worktrees` and plain folders, so no real git worktrees are
needed. Cloning starts `pg_dump`/`pg_restore` subprocesses, so those tests are `e2e`.
"""

import subprocess
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from lensgraph.db import admin
from lensgraph.db.admin import (
    claim_index,
    clone_database,
    database_owner,
    database_state,
    drop_database,
    drop_own_database,
    find_pg_binary,
    orphaned_databases,
    prune_databases,
    worktree_db_name,
    write_env_local,
)
from lensgraph.db.engine import dsn_for, make_engine
from pg_fixtures import _admin_engine
from sqlalchemy import text


def _exists(pg_url: str, name: str) -> bool:
    with _admin_engine(pg_url).connect() as con:
        return con.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}).first() is not None


@pytest.fixture
def make_wt_db(pg_server: str) -> Iterator:
    """`make(owner)`: a new empty `wt_` database whose recorded owner is `owner` (None: no owner)."""
    created: list[str] = []

    def make(owner: Path | None) -> str:
        name = f"wt_t{uuid.uuid4().hex[:10]}"
        with _admin_engine(pg_server).connect() as con:
            con.execute(text(f'CREATE DATABASE "{name}"'))
            if owner is not None:
                con.execute(text(f"COMMENT ON DATABASE \"{name}\" IS '{owner.resolve()}'"))
        created.append(name)
        return name

    yield make
    with _admin_engine(pg_server).connect() as con:
        for name in created:
            con.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


def test_worktree_db_name_sanitises_and_truncates():
    assert worktree_db_name(Path("/x/task_244")) == "wt_task_244"
    lossy = worktree_db_name(Path("/x/Task-244.v2"))
    assert lossy.startswith("wt_task_244_v2_") and len(lossy) == len("wt_task_244_v2_") + 8
    long = worktree_db_name(Path("/x/" + "a" * 100))
    assert long.startswith("wt_aaa") and len(long.encode()) == 63


def test_worktree_db_names_that_would_collide_differ():
    names = {
        worktree_db_name(Path("/x/task-244")),
        worktree_db_name(Path("/x/task_244")),
        worktree_db_name(Path("/x/Task-244")),
        worktree_db_name(Path("/y/task-244")),
        worktree_db_name(Path("/x/" + "a" * 80 + "1")),
        worktree_db_name(Path("/x/" + "a" * 80 + "2")),
    }
    assert len(names) == 6
    assert all(len(n.encode()) <= 63 for n in names)


def test_write_env_local_preserves_other_lines(tmp_path: Path):
    (tmp_path / ".env.local").write_text("KEEP=1\nLENSGRAPH_INDEX_DB=old\n")
    path = write_env_local(tmp_path, "wt_x", tmp_path / "raw")
    lines = path.read_text().splitlines()
    assert path == tmp_path / ".env.local"
    assert "KEEP=1" in lines and "LENSGRAPH_INDEX_DB=wt_x" in lines
    assert "LENSGRAPH_INDEX_DB=old" not in lines
    assert f"LENSGRAPH_RAW_BLOBS={tmp_path / 'raw'}" in lines
    assert "LENSGRAPH_SOURCES_DIVERGENCE=local_copy" in lines


def test_drop_database_refuses_shared_names(pg_server: str):
    for name in ("lensgraph_sources", "lensgraph_index"):
        with pytest.raises(ValueError, match="shared"):
            drop_database(pg_server, name)


def test_drop_database_keeps_main_index_protected_inside_a_worktree(pg_server: str, monkeypatch):
    monkeypatch.setenv("LENSGRAPH_INDEX_DB", "wt_x")
    with pytest.raises(ValueError, match="shared"):
        drop_database(pg_server, "lensgraph_index")


@pytest.mark.parametrize("name", ["postgres", "template1", "template0", "lg_template"])
def test_drop_database_refuses_non_worktree_names(pg_server: str, name: str):
    with pytest.raises(ValueError, match="worktree database"):
        drop_database(pg_server, name)


def test_drop_database_terminates_connections(pg_server: str, make_wt_db):
    name = make_wt_db(None)
    engine = make_engine(dsn_for(pg_server, name))
    with engine.connect():
        assert drop_database(pg_server, name) is True
    engine.dispose()
    assert not _exists(pg_server, name)
    assert drop_database(pg_server, name) is False


def test_drop_own_database_drops_owned_wt_database(pg_server: str, make_wt_db, tmp_path: Path, monkeypatch):
    name = make_wt_db(tmp_path)
    monkeypatch.setenv("LENSGRAPH_INDEX_DB", name)  # as in a worktree's .env.local
    assert drop_own_database(pg_server, tmp_path, name) == name
    assert not _exists(pg_server, name)


def test_drop_own_database_refuses_other_owner(pg_server: str, make_wt_db, tmp_path: Path):
    name = make_wt_db(tmp_path / "other")
    with pytest.raises(ValueError, match="owned by"):
        drop_own_database(pg_server, tmp_path, name)
    assert _exists(pg_server, name)


def test_drop_own_database_skips_shared_index(pg_server: str, tmp_path: Path):
    assert drop_own_database(pg_server, tmp_path, "lensgraph_index") is None


def test_drop_own_database_missing_is_noop(pg_server: str, tmp_path: Path):
    assert drop_own_database(pg_server, tmp_path, "wt_does_not_exist") is None


def test_orphaned_when_owner_folder_deleted(pg_server: str, make_wt_db, tmp_path: Path, monkeypatch):
    gone = tmp_path / "gone"
    gone.mkdir()
    name = make_wt_db(gone)
    gone.rmdir()
    monkeypatch.setattr(admin, "registered_worktrees", lambda repo: {gone.resolve()})
    assert name in orphaned_databases(pg_server, tmp_path)


def test_orphaned_when_owner_not_registered(pg_server: str, make_wt_db, tmp_path: Path, monkeypatch):
    folder = tmp_path / "plain-folder"
    folder.mkdir()
    name = make_wt_db(folder)
    monkeypatch.setattr(admin, "registered_worktrees", lambda repo: set())
    assert name in orphaned_databases(pg_server, tmp_path)


def test_live_worktree_database_not_orphaned(pg_server: str, make_wt_db, tmp_path: Path, monkeypatch):
    folder = tmp_path / "live"
    folder.mkdir()
    name = make_wt_db(folder)
    monkeypatch.setattr(admin, "registered_worktrees", lambda repo: {folder.resolve()})
    assert name not in orphaned_databases(pg_server, tmp_path)
    assert database_owner(pg_server, name) == folder.resolve()


def test_ownerless_and_shared_databases_never_pruned(pg_server: str, make_wt_db, tmp_path: Path, monkeypatch):
    ownerless = make_wt_db(None)
    shared = make_wt_db(tmp_path / "never-existed")  # would be an orphan, but names the main index
    monkeypatch.setenv("LENSGRAPH_INDEX_DB", shared)
    monkeypatch.setattr(admin, "registered_worktrees", lambda repo: set())
    assert shared not in prune_databases(pg_server, tmp_path)
    assert _exists(pg_server, ownerless)
    assert _exists(pg_server, shared)


def test_prune_dry_run_drops_nothing(pg_server: str, make_wt_db, tmp_path: Path, monkeypatch):
    orphan = make_wt_db(tmp_path / "never-existed")
    monkeypatch.setattr(admin, "registered_worktrees", lambda repo: set())
    assert orphan in prune_databases(pg_server, tmp_path, dry_run=True)
    assert _exists(pg_server, orphan)
    assert orphan in prune_databases(pg_server, tmp_path)
    assert not _exists(pg_server, orphan)


def _git_init(folder: Path) -> Path:
    folder.mkdir()
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    return folder


def test_foreign_repo_owner_is_not_orphaned_or_pruned(pg_server: str, make_wt_db, tmp_path: Path, monkeypatch):
    mine, theirs = _git_init(tmp_path / "mine"), _git_init(tmp_path / "theirs")
    name = make_wt_db(theirs)
    monkeypatch.setattr(admin, "registered_worktrees", lambda repo: {mine.resolve()})
    assert database_state(pg_server, name, mine) == "foreign"
    assert name not in prune_databases(pg_server, mine)
    assert _exists(pg_server, name)


def test_same_repo_owner_no_longer_listed_is_orphaned(pg_server: str, make_wt_db, tmp_path: Path, monkeypatch):
    mine = _git_init(tmp_path / "mine")
    name = make_wt_db(mine)
    monkeypatch.setattr(admin, "registered_worktrees", lambda repo: set())
    assert database_state(pg_server, name, mine) == "orphan"


def test_claim_index_replaces_leftover_keeps_own_and_refuses_live_other(
    pg_server: str, pg_dsn: str, make_wt_db, tmp_path: Path, monkeypatch
):
    source = pg_dsn.rsplit("/", 1)[1]
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    monkeypatch.setattr(admin, "registered_worktrees", lambda repo: {a.resolve(), b.resolve()})
    name = make_wt_db(None)  # a leftover with no owner
    try:
        assert claim_index(pg_server, source, name, a, tmp_path) == "replaced"
        assert database_owner(pg_server, name) == a.resolve()
        assert claim_index(pg_server, source, name, a, tmp_path) == "kept"
        with pytest.raises(ValueError, match="still exists"):
            claim_index(pg_server, source, name, b, tmp_path)  # a collides with b: nothing dropped
        assert database_owner(pg_server, name) == a.resolve()
        monkeypatch.setattr(admin, "registered_worktrees", lambda repo: {b.resolve()})
        a.rmdir()
        assert claim_index(pg_server, source, name, b, tmp_path) == "replaced"  # a's worktree is gone
    finally:
        drop_database(pg_server, name)


def test_claim_index_clones_when_absent(pg_server: str, pg_dsn: str, tmp_path: Path):
    name = f"wt_claim_{uuid.uuid4().hex[:8]}"
    try:
        assert claim_index(pg_server, pg_dsn.rsplit("/", 1)[1], name, tmp_path, tmp_path) == "cloned"
    finally:
        drop_database(pg_server, name)


def test_owner_path_with_colon_and_percent_is_recorded(pg_server: str, make_wt_db, tmp_path: Path):
    owner = tmp_path / "we:ird %s 'q'"
    owner.mkdir()
    name = make_wt_db(None)
    engine = admin._admin_engine(pg_server)
    admin._set_owner(engine, name, owner)
    engine.dispose()
    assert database_owner(pg_server, name) == owner.resolve()


def test_find_pg_binary_order_and_error(tmp_path: Path, monkeypatch):
    fake = tmp_path / "pg_dump"
    fake.write_text("#!/bin/sh\n")
    fake.chmod(0o755)
    monkeypatch.setenv("POSTGRES_BIN", str(tmp_path))
    assert find_pg_binary("pg_dump") == str(fake)
    monkeypatch.delenv("POSTGRES_BIN")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert find_pg_binary("pg_dump") == str(fake)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(admin, "DEFAULT_PG_BIN", tmp_path / "nowhere")
    with pytest.raises(RuntimeError, match="not found"):
        find_pg_binary("pg_dump")


def test_clone_database_refuses_existing_target(pg_server: str, pg_dsn: str, make_wt_db):
    existing = make_wt_db(None)
    source = pg_dsn.rsplit("/", 1)[1]
    with pytest.raises(ValueError, match="exists"):
        clone_database(pg_server, source, existing)


# -- CLI ---------------------------------------------------------------------------------------------


@pytest.fixture
def pg_env(pg_server: str, monkeypatch):
    """Point `LENSGRAPH_PG_URL` at the test server and keep `registered_worktrees` empty."""
    monkeypatch.setenv("LENSGRAPH_PG_URL", pg_server)
    monkeypatch.setattr(admin, "registered_worktrees", lambda repo: set())
    return pg_server


def _invoke(*args: str):
    from click.testing import CliRunner
    from lensgraph.cli import main

    return CliRunner().invoke(main, ["db", *args])


def test_cli_prune_prints_dropped_and_dry_run_keeps(pg_env: str, make_wt_db, tmp_path: Path):
    orphan = make_wt_db(tmp_path / "never-existed")
    dry = _invoke("prune", "--dry-run")
    assert dry.exit_code == 0 and orphan in dry.output and _exists(pg_env, orphan)
    real = _invoke("prune")
    assert real.exit_code == 0 and orphan in real.output and not _exists(pg_env, orphan)


def test_cli_drop_refuses_shared_database(pg_env: str):
    result = _invoke("drop", "lensgraph_index")
    assert result.exit_code == 2 and "shared" in result.output


def test_cli_drop_removes_database(pg_env: str, make_wt_db):
    name = make_wt_db(None)
    assert _invoke("drop", name).exit_code == 0
    assert not _exists(pg_env, name)


def test_cli_drop_current_drops_own_database(pg_env: str, make_wt_db, tmp_path: Path, monkeypatch):
    root = _git_init(tmp_path / "wt")
    name = make_wt_db(root)
    monkeypatch.setenv("LENSGRAPH_INDEX_DB", name)
    monkeypatch.chdir(root)
    result = _invoke("drop", "--current")
    assert result.exit_code == 0 and name in result.output and not _exists(pg_env, name)
    assert "nothing to drop" in _invoke("drop", "--current").output


def test_db_drop_current_and_target_are_exclusive(pg_env: str):
    both = _invoke("drop", "wt_x", "--current")
    neither = _invoke("drop")
    assert both.exit_code == 2 and neither.exit_code == 2


def test_cli_status_marks_orphans_ownerless_and_foreign(pg_env: str, make_wt_db, tmp_path: Path):
    orphan, ownerless = make_wt_db(tmp_path / "never-existed"), make_wt_db(None)
    foreign = make_wt_db(_git_init(tmp_path / "other-repo"))
    result = _invoke("status")
    assert result.exit_code == 0
    lines = {line.split()[0]: line for line in result.output.splitlines() if line.startswith("wt_")}
    assert "orphan" in lines[orphan] and "no owner" in lines[ownerless] and "foreign" in lines[foreign]
    assert "server" in result.output and "sources" in result.output
