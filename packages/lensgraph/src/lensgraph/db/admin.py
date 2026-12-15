"""Administration of per-worktree run-index databases (milestone M14, TASK-244).

A worktree shares the source store and gets its own run index, `wt_<name>`, cloned from main's.
Each such database records its owning worktree folder (`COMMENT ON DATABASE`); a prune sweep drops
the ones whose worktree is gone, so cleanup does not depend on how the worktree was removed. See
documentation/design/core/artifact-store.md, Run index on Postgres, and documentation/workflow.md,
Worktree setup.
"""

import hashlib
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Final, Literal

import click
from sqlalchemy import Engine, make_url, text
from sqlalchemy.exc import SQLAlchemyError

from ..config import Settings
from .engine import check_server, dsn_for, make_engine

WORKTREE_PREFIX: Final = "wt_"
MAX_DB_NAME_BYTES: Final = 63
"""Postgres truncates identifiers longer than this."""
DEFAULT_SOURCES_DB: Final = "lensgraph_sources"
"""The shared source-store database name (`Settings.sources_db` default)."""
MAIN_INDEX_DB: Final = "lensgraph_index"
"""Main's run-index database (`Settings.index_db` default): what a worktree's index is cloned from."""
DEFAULT_PG_BIN: Final = Path("/opt/homebrew/opt/postgresql@17/bin")
"""Where Homebrew's keg-only `postgresql@17` puts `pg_dump` and `pg_restore`."""


def worktree_db_name(worktree: Path) -> str:
    """The run-index database name for `worktree`: `wt_` plus its folder name, lower-cased.

    Every character outside `[a-z0-9_]` becomes `_`, and the name is cut to Postgres' 63-byte
    limit. Where that mapping loses information (upper case, `-`, `.`, truncation) a short hash of
    the resolved path is appended, so `task-244` and `task_244` get different databases. Two
    folders with the same plain name elsewhere still collide; `claim_index` refuses that case.
    """
    base = worktree.name
    slug = WORKTREE_PREFIX + re.sub(r"[^a-z0-9_]", "_", base.lower())
    if re.fullmatch(r"[a-z0-9_]+", base) and len(slug) <= MAX_DB_NAME_BYTES:
        return slug
    digest = hashlib.sha1(str(worktree.resolve()).encode()).hexdigest()[:8]
    return f"{slug[: MAX_DB_NAME_BYTES - 9]}_{digest}"


def _shared_names() -> set[str]:
    """The databases every checkout shares (never dropped): the source store and main's index.

    Both the defaults and the current settings count: a worktree's `.env.local` points `index_db`
    at its own `wt_` database, which must not unprotect main's.
    """
    settings = Settings()
    return {DEFAULT_SOURCES_DB, MAIN_INDEX_DB, settings.sources_db, settings.index_db}


def _admin_engine(pg_url: str) -> Engine:
    """A short-lived autocommit engine on the `postgres` maintenance database (CREATE/DROP DATABASE)."""
    return make_engine(dsn_for(pg_url, "postgres")).execution_options(isolation_level="AUTOCOMMIT")


def _exists(engine: Engine, name: str) -> bool:
    with engine.connect() as con:
        return con.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}).first() is not None


def _quote(name: str) -> str:
    """`name` as a quoted SQL identifier."""
    return '"' + name.replace('"', '""') + '"'


def _ddl(engine: Engine, sql: str) -> None:
    """Run a DDL string verbatim (no `:name` bind parsing); `%` is escaped for the psycopg driver."""
    with engine.connect() as con:
        con.exec_driver_sql(sql.replace("%", "%%"))


def find_pg_binary(name: str) -> str:
    """Path of the `postgresql@17` client binary `name`: `POSTGRES_BIN`, then `PATH`, then Homebrew's keg.

    Raises `RuntimeError` naming where it looked when none has it.
    """
    candidates = [Path(os.environ["POSTGRES_BIN"]) / name] if os.environ.get("POSTGRES_BIN") else []
    on_path = shutil.which(name)
    if on_path:
        candidates.append(Path(on_path))
    candidates.append(DEFAULT_PG_BIN / name)
    for path in candidates:
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    raise RuntimeError(
        f"{name} not found (looked in POSTGRES_BIN, PATH and {DEFAULT_PG_BIN}); "
        "install it with `brew install postgresql@17` or set POSTGRES_BIN"
    )


def clone_database(pg_url: str, source: str, target: str, *, owner: Path | None = None) -> None:
    """Copy database `source` into a new database `target` (`pg_dump -Fc | pg_restore`).

    Online: works while `source` is in use, which a `CREATE DATABASE ... TEMPLATE` copy would not.
    `owner` (a worktree folder) is recorded on `target` with its resolved absolute path, for the
    prune sweep. Raises `ValueError` if `target` exists, `RuntimeError` if the copy fails (the
    half-made `target` is dropped).
    """
    engine = _admin_engine(pg_url)
    try:
        if _exists(engine, target):
            raise ValueError(f"database {target!r} exists already")
        _ddl(engine, f"CREATE DATABASE {_quote(target)}")
        try:
            _dump_restore(pg_url, source, target)
            if owner is not None:
                _set_owner(engine, target, owner)
        except BaseException:
            _ddl(engine, f"DROP DATABASE IF EXISTS {_quote(target)} WITH (FORCE)")
            raise
    finally:
        engine.dispose()


def _dump_restore(pg_url: str, source: str, target: str) -> None:
    """Pipe `pg_dump -Fc` of `source` into `pg_restore` of `target`; `RuntimeError` on either failure."""
    url = make_url(pg_url)
    conn = ["-h", str(url.host or "localhost"), "-p", str(url.port or 5432)]
    if url.username:
        conn += ["-U", url.username]
    env = {**os.environ, **({"PGPASSWORD": url.password} if url.password else {})}
    dump = subprocess.Popen(
        [find_pg_binary("pg_dump"), "-Fc", *conn, "-d", source], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env
    )
    restore = subprocess.run(
        [find_pg_binary("pg_restore"), "--no-owner", *conn, "-d", target],
        stdin=dump.stdout,
        check=False,
        capture_output=True,
        env=env,
    )
    assert dump.stdout is not None and dump.stderr is not None
    dump.stdout.close()
    dump_err = dump.stderr.read().decode().strip()
    dump.stderr.close()
    if dump.wait() != 0:
        raise RuntimeError(f"pg_dump of {source!r} failed: {dump_err}")
    if restore.returncode != 0:
        raise RuntimeError(f"pg_restore into {target!r} failed: {restore.stderr.decode().strip()}")


def _set_owner(engine: Engine, name: str, owner: Path) -> None:
    literal = str(owner.resolve()).replace("'", "''")
    _ddl(engine, f"COMMENT ON DATABASE {_quote(name)} IS '{literal}'")


def database_owner(pg_url: str, name: str) -> Path | None:
    """The worktree folder recorded on database `name`, or None (no such database, or no owner)."""
    engine = _admin_engine(pg_url)
    try:
        with engine.connect() as con:
            comment = con.execute(
                text("SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname = :n"),
                {"n": name},
            ).scalar()
    finally:
        engine.dispose()
    return Path(comment) if comment else None


def registered_worktrees(repo: Path) -> set[Path]:
    """Resolved paths of every worktree `git worktree list` knows for the repository at `repo` (main included)."""
    out = subprocess.run(
        ["git", "-C", str(repo), "worktree", "list", "--porcelain"], capture_output=True, text=True, check=True
    ).stdout
    return {Path(line.removeprefix("worktree ")).resolve() for line in out.splitlines() if line.startswith("worktree ")}


def worktree_databases(pg_url: str) -> list[str]:
    """Names of the `wt_` databases on the server, sorted, excluding the shared ones."""
    engine = _admin_engine(pg_url)
    try:
        with engine.connect() as con:
            names = con.execute(
                text("SELECT datname FROM pg_database WHERE datname LIKE 'wt\\_%' ORDER BY datname")
            ).scalars()
            return [n for n in names if n not in _shared_names()]
    finally:
        engine.dispose()


DatabaseState = Literal["live", "orphan", "foreign", "ownerless"]


def _common_dir(folder: Path) -> Path | None:
    """The shared git directory of the checkout at `folder` (the same for all its worktrees), or None."""
    out = subprocess.run(
        ["git", "-C", str(folder), "rev-parse", "--git-common-dir"], check=False, capture_output=True, text=True
    )
    if out.returncode != 0:
        return None
    path = Path(out.stdout.strip())
    return (path if path.is_absolute() else folder / path).resolve()


def database_state(pg_url: str, name: str, repo: Path) -> DatabaseState:
    """How worktree database `name` relates to the repository at `repo`.

    - `ownerless`: no recorded owner (never pruned);
    - `live`: the owner folder exists and is a registered worktree of `repo`;
    - `foreign`: the owner folder exists and belongs to a different repository (never pruned: this
      checkout cannot tell whether it is live);
    - `orphan`: the owner folder is gone, is no longer a git checkout, or `repo` no longer lists it.
    """
    owner = database_owner(pg_url, name)
    if owner is None:
        return "ownerless"
    if not owner.is_dir():
        return "orphan"
    if owner.resolve() in registered_worktrees(repo):
        return "live"
    theirs = _common_dir(owner)
    if theirs is not None and theirs != _common_dir(repo):
        return "foreign"
    return "orphan"


def orphaned_databases(pg_url: str, repo: Path) -> list[str]:
    """`wt_` databases whose worktree is gone (see `database_state`); never shared, ownerless or foreign ones."""
    return [n for n in worktree_databases(pg_url) if database_state(pg_url, n, repo) == "orphan"]


def prune_databases(pg_url: str, repo: Path, *, dry_run: bool = False) -> list[str]:
    """Drop every orphaned database (see `orphaned_databases`) and return their names; `dry_run` drops none."""
    orphans = orphaned_databases(pg_url, repo)
    if not dry_run:
        for name in orphans:
            drop_database(pg_url, name)
    return orphans


def drop_database(pg_url: str, name: str) -> bool:
    """Drop worktree database `name` after ending its connections; True if it existed.

    Refuses the shared source-store and main-index databases and any name without the `wt_`
    prefix (`postgres`, `template1`, ...) with `ValueError`.
    """
    if name in _shared_names():
        raise ValueError(f"refusing to drop shared database {name!r}")
    return _drop_wt_database(pg_url, name)


def _drop_wt_database(pg_url: str, name: str) -> bool:
    """Drop `name` (must have the `wt_` prefix) with its connections; True if it existed.

    No shared-name check: `drop_database` and `drop_own_database` each do their own.
    """
    if not name.startswith(WORKTREE_PREFIX):
        raise ValueError(f"refusing to drop {name!r}: not a worktree database (no {WORKTREE_PREFIX!r} prefix)")
    engine = _admin_engine(pg_url)
    try:
        existed = _exists(engine, name)
        _ddl(engine, f"DROP DATABASE IF EXISTS {_quote(name)} WITH (FORCE)")
        return existed
    finally:
        engine.dispose()


def drop_own_database(pg_url: str, worktree: Path, index_db: str) -> str | None:
    """Drop `worktree`'s own run-index database `index_db`; the dropped name, or None if nothing to drop.

    Used by Orca's archive hook (`scripts/orca-archive.sh`, see documentation/workflow.md, Cleanup),
    which runs before the worktree is deregistered, so the prune sweep cannot see it as an orphan yet.
    Nothing to drop: no such database, or `index_db` is not a `wt_` database (the shared index).
    Raises `ValueError` when the recorded owner is another folder: it never drops another
    worktree's database. A database with no recorded owner is also refused.
    """
    if not index_db.startswith(WORKTREE_PREFIX):
        return None
    owner = database_owner(pg_url, index_db)
    if owner is None:
        if not _database_exists(pg_url, index_db):
            return None
        raise ValueError(f"refusing to drop {index_db!r}: no recorded owner")
    if owner.resolve() != worktree.resolve():
        raise ValueError(f"refusing to drop {index_db!r}: owned by {owner}, not {worktree.resolve()}")
    return index_db if _drop_wt_database(pg_url, index_db) else None


def claim_index(
    pg_url: str, source: str, target: str, owner: Path, repo: Path
) -> Literal["cloned", "kept", "replaced"]:
    """Make `target` the run-index database of worktree `owner`: the idempotent step of worktree setup.

    - absent: clone `source` into it (`cloned`);
    - already owned by `owner` (a re-run): keep it (`kept`);
    - left by a gone worktree, or with no owner: drop it and clone afresh (`replaced`);
    - owned by another live worktree (two folders mapping to one name): `ValueError`, nothing dropped.
    """
    if not _database_exists(pg_url, target):
        clone_database(pg_url, source, target, owner=owner)
        return "cloned"
    current = database_owner(pg_url, target)
    if current is not None and current.resolve() == owner.resolve():
        return "kept"
    state = database_state(pg_url, target, repo)
    if state in ("live", "foreign"):
        raise ValueError(
            f"database {target!r} belongs to the worktree {current}, which still exists: "
            f"two worktrees map to one name. Rename one folder; nothing was dropped."
        )
    drop_database(pg_url, target)
    clone_database(pg_url, source, target, owner=owner)
    return "replaced"


def _database_exists(pg_url: str, name: str) -> bool:
    engine = _admin_engine(pg_url)
    try:
        return _exists(engine, name)
    finally:
        engine.dispose()


_ENV_KEYS: Final = ("LENSGRAPH_INDEX_DB", "LENSGRAPH_RAW_BLOBS", "LENSGRAPH_SOURCES_DIVERGENCE")


def write_env_local(worktree: Path, index_db: str, raw_blobs: Path) -> Path:
    """Point `worktree`'s `.env.local` at its own index database and raw blobs; return the file.

    Sets `LENSGRAPH_INDEX_DB`, `LENSGRAPH_RAW_BLOBS` and `LENSGRAPH_SOURCES_DIVERGENCE=local_copy`
    (a worktree with a changed schema serves that dataset from its own database). Other lines of an
    existing file are kept.
    """
    path = worktree / ".env.local"
    kept = [
        line
        for line in (path.read_text().splitlines() if path.exists() else [])
        if line.split("=", 1)[0].strip() not in _ENV_KEYS
    ]
    values = [f"LENSGRAPH_INDEX_DB={index_db}", f"LENSGRAPH_RAW_BLOBS={raw_blobs}", "LENSGRAPH_SOURCES_DIVERGENCE=local_copy"]
    path.write_text("\n".join([*kept, *values]) + "\n")
    return path


# -- command line --------------------------------------------------------------------------------------


def _repo_root() -> Path:
    """The git checkout the command runs in (any worktree: `git worktree list` is the same everywhere)."""
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], check=False, capture_output=True, text=True)
    if out.returncode != 0:
        raise click.ClickException("not inside a git checkout")
    return Path(out.stdout.strip())


def _guard[T](action: Callable[[], T]) -> T:
    """Run `action()`, turning the errors an admin command can raise into one-line CLI failures (exit 2)."""
    try:
        return action()
    except (ValueError, RuntimeError, OSError, SQLAlchemyError, subprocess.CalledProcessError) as exc:
        raise click.UsageError(" ".join(str(getattr(exc, "orig", None) or exc).split())) from exc


@click.group("db")
def db_group() -> None:
    """Manage the per-worktree run-index databases on the Postgres server (LENSGRAPH_PG_URL)."""


@db_group.command("clone-index")
@click.argument("target")
@click.option("--from", "source", help="Database to copy (default: main's index, lensgraph_index).")
@click.option("--owner", type=click.Path(path_type=Path), help="Worktree folder that owns TARGET (dropped with it).")
@click.option(
    "--claim",
    is_flag=True,
    help="Setup mode (needs --owner): keep TARGET if --owner already owns it, replace one left by a gone "
    "worktree or with no owner, refuse one owned by a live worktree.",
)
def clone_index_command(target: str, source: str | None, owner: Path | None, claim: bool) -> None:
    """Copy a run-index database into a new database TARGET (online; main may be running)."""
    source = source or MAIN_INDEX_DB
    pg_url = Settings().pg_url
    if claim:
        if owner is None:
            raise click.UsageError("--claim needs --owner")
        action = _guard(lambda: claim_index(pg_url, source, target, owner, _repo_root()))
        click.echo(f"{target}: {action}" + ("" if action == "kept" else f" from {source}"))
        return
    _guard(lambda: clone_database(pg_url, source, target, owner=owner))
    click.echo(f"cloned {source} -> {target}")


@db_group.command("drop")
@click.argument("target", required=False)
@click.option("--current", is_flag=True, help="Drop this worktree's own run-index database (the archive hook).")
def drop_command(target: str | None, current: bool) -> None:
    """Drop database TARGET, ending its connections. Never the shared databases.

    With --current instead of TARGET: drop the current worktree's own `wt_` database, only if
    it records this folder as its owner; prints `nothing to drop` when there is none.
    """
    if current == (target is not None):
        raise click.UsageError("give exactly one of TARGET or --current")
    settings = Settings()
    if current:
        dropped = _guard(lambda: drop_own_database(settings.pg_url, _repo_root(), settings.index_db))
        click.echo(f"dropped {dropped}" if dropped else "nothing to drop")
        return
    assert target is not None
    existed = _guard(lambda: drop_database(settings.pg_url, target))
    click.echo(f"dropped {target}" if existed else f"{target} does not exist")


@db_group.command("prune")
@click.option("--dry-run", is_flag=True, help="List the orphans without dropping them.")
def prune_command(dry_run: bool) -> None:
    """Drop every `wt_` database whose worktree is gone, printing each one."""
    names = _guard(lambda: prune_databases(Settings().pg_url, _repo_root(), dry_run=dry_run))
    for name in names:
        click.echo(f"{'would drop' if dry_run else 'dropped'} {name}")


@db_group.command("status")
@click.option("--config", type=click.Path(path_type=Path), help="A YAML with a `sources:` section: also show each dataset's routing.")
def status_command(config: Path | None) -> None:
    """Server version, the databases in use, the `wt_` databases with their owners, and (with --config) routing."""
    settings = Settings()
    _guard(lambda: _print_status(settings, config))


def _print_status(settings: Settings, config: Path | None) -> None:
    """The body of `db status` (see `status_command`)."""
    engine = make_engine(dsn_for(settings.pg_url, "postgres"))
    try:
        check_server(engine)
        with engine.connect() as con:
            click.echo(f"server: {con.execute(text('SHOW server_version')).scalar_one()}")
    finally:
        engine.dispose()
    click.echo(f"sources: {settings.sources_db}")
    click.echo(f"index: {settings.index_db}")
    repo = _repo_root()
    marks = {"ownerless": "no owner", "orphan": "orphan", "foreign": "foreign", "live": ""}
    for name in worktree_databases(settings.pg_url):
        owner = database_owner(settings.pg_url, name)
        mark = marks[database_state(settings.pg_url, name, repo)]
        click.echo(f"{name}  {owner or '-'}  {mark}".rstrip())
    if config is not None:
        from ..cli import (  # circular at import time
            _open_source_store,
            _read_yaml_config,
            store_location,
        )
        from ..config import load_sources_config

        sources = _read_yaml_config(load_sources_config, config)
        store = _open_source_store(store_location(None), sources)
        try:
            for dataset, route in sorted(store.routing().items()):
                click.echo(f"dataset {dataset}: {route}")
        finally:
            store.close()
