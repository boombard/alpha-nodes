"""One-off operator script: copy the legacy DuckDB stores into Postgres.

Reads `<root>/index.duckdb` (run index) and `<root>/sources.duckdb` (source store) with the
`duckdb` package, writes every row into the Postgres databases named by a `StoreLocation`, and
hard-links the raw payload blobs from `<root>/blobs` into `location.raw_blobs`, so pilots, older
campaigns, memo hits and the signal-lab data open unchanged after the switch. Run-output blobs
stay where they are. The target must be empty unless `--force` (which truncates what it copies).

`duckdb` is a dev-group dependency of the workspace so this script keeps running after the
switch-over drops it from lensgraph. Reads use no ATTACH and no DuckDB postgres extension.
See documentation/operations.md, "Migrating the DuckDB store to Postgres", and
documentation/design/core/source-store.md, Storage (Postgres).

Usage: `uv run python scripts/migrate_duckdb_to_postgres.py --config <yaml with sources:> [--dry-run] [--force]`
"""

import json
import os
import shutil
from collections.abc import Iterator, Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final

import click
import duckdb
import pandas as pd
from lensgraph.db.engine import check_server, make_engine
from lensgraph.db.migrate import upgrade
from lensgraph.sources import Dataset
from lensgraph.sources.models import FACT_META_COLUMNS, ProviderCapabilities, RateLimitPolicy
from lensgraph.sources.pg_schema import facts_schema, quote_ident
from lensgraph.sources.pg_store import PostgresSourceStore
from lensgraph.sources.pg_upgrade import upgrade_sources
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from pydantic import BaseModel
from sqlalchemy import Connection, Engine, inspect, text
from sqlalchemy.exc import DataError

INDEX_TABLES: Final = (
    "runs", "node_results", "llm_calls", "plan_nodes", "plan_edges", "memo", "campaigns",
    "campaign_runs", "campaign_draws", "campaign_decisions",
)  # fmt: skip
"""Run-index tables, in copy order."""

SOURCE_TABLES: Final = (
    "raw_responses", "attempts", "coverage", "renormalisations", "expirations",
)  # fmt: skip
"""Fixed source-store tables (the `facts_<dataset>` tables follow them)."""

_LOG_TABLES: Final = ("raw_responses", "attempts", "renormalisations", "expirations")
_RUN_SEQ_TABLES: Final = ("llm_calls", "plan_nodes", "plan_edges")
_BATCH: Final = 5000
_BLOB_EXTENSIONS: Final = ("parquet", "json")
_RUN_SEQ_SQL: Final = "row_number() OVER (PARTITION BY run_id ORDER BY rowid) - 1"


class TargetNotEmpty(Exception):
    """The target database already holds migrated rows and `force` was not given."""


class CopyError(Exception):
    """Postgres rejected a value while copying a table (for example NaN or a NUL in JSON text)."""


class MigrationReport(BaseModel):
    """What a migration did (or, for a dry run, would do).

    Args:
        tables: per table, rows read from DuckDB and rows written to Postgres (0 for a dry run).
        raw_blobs_moved: raw payload blobs newly linked into `location.raw_blobs`.
        warnings: anything unexpected: missing tables or blobs, a failed post-copy check.
    """

    tables: dict[str, tuple[int, int]] = {}
    raw_blobs_moved: int = 0
    warnings: list[str] = []


def _utc(value: Any) -> Any:
    """`value` as an aware UTC datetime when it is a datetime (naive DuckDB timestamps are UTC)."""
    if isinstance(value, datetime):
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return value


def _open_duckdb(path: Path) -> duckdb.DuckDBPyConnection:
    """A read-only UTC connection to the DuckDB file `path`."""
    con = duckdb.connect(str(path), read_only=True)
    con.execute("SET TimeZone = 'UTC'")
    return con


def _duck_columns(con: duckdb.DuckDBPyConnection, table: str) -> set[str] | None:
    """The column names of DuckDB table `table`, or None when it does not exist."""
    rows = con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = ?", [table]
    ).fetchall()
    return {r[0] for r in rows} or None


def _pg_columns(con: Connection, table: str) -> list[tuple[str, str]]:
    """Postgres `table`'s (column, data type) pairs in declaration order."""
    rows = con.execute(
        text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = :t ORDER BY ordinal_position"
        ),
        {"t": table},
    )
    return [(r[0], r[1]) for r in rows]


def _select_sql(table: str, pg_cols: Sequence[tuple[str, str]], duck_cols: set[str]) -> str:
    """The DuckDB SELECT that yields `pg_cols` in order: stored columns, rowid-derived `seq`, else NULL."""
    parts = []
    for name, _ in pg_cols:
        q = quote_ident(name)
        if name == "seq" and table in _RUN_SEQ_TABLES:
            parts.append(_RUN_SEQ_SQL)  # the one place rowid is read
        elif name == "seq" and table == "node_results":
            parts.append(f"COALESCE(seq, {_RUN_SEQ_SQL})" if name in duck_cols else _RUN_SEQ_SQL)
        elif name in duck_cols:
            parts.append(q)
        else:
            parts.append("NULL")
    return f"SELECT {', '.join(parts)} FROM {quote_ident(table)}"


def _batches(
    con: duckdb.DuckDBPyConnection, sql: str, convert: Sequence[Any]
) -> Iterator[list[tuple[Any, ...]]]:
    """Rows of `sql` in batches, each value passed through its column's converter."""
    cursor = con.execute(sql)
    while rows := cursor.fetchmany(_BATCH):
        yield [tuple(c(v) for c, v in zip(convert, row, strict=True)) for row in rows]


def _count(con: duckdb.DuckDBPyConnection, table: str) -> int | None:
    """Rows in DuckDB `table`, or None when the table does not exist."""
    if _duck_columns(con, table) is None:
        return None
    row = con.execute(f"SELECT count(*) FROM {quote_ident(table)}").fetchone()
    return int(row[0]) if row else 0


def _column_warnings(table: str, pg_cols: Sequence[tuple[str, str]], duck_cols: set[str]) -> list[str]:
    """Warnings for DuckDB columns Postgres lacks and Postgres columns DuckDB lacks (read as NULL).

    `seq` is exempt where it is numbered from row order (`_select_sql`).
    """
    pg_names = {n for n, _ in pg_cols}
    numbered = {"seq"} if table in (*_RUN_SEQ_TABLES, "node_results") else set()
    extra = sorted(duck_cols - pg_names)
    missing = sorted(pg_names - duck_cols - numbered)
    out = []
    if extra:
        out.append(f"{table}: DuckDB columns not migrated: {', '.join(extra)}")
    if missing:
        out.append(f"{table}: columns missing from DuckDB, written as NULL: {', '.join(missing)}")
    return out


def _copy_table(
    duck: duckdb.DuckDBPyConnection, pg: Connection, table: str, report: MigrationReport
) -> int:
    """Copy DuckDB `table` into the same-named Postgres table; return the rows written.

    Column mismatches become `report` warnings. `CopyError` if Postgres rejects a value (the data
    is not rewritten).
    """
    duck_cols = _duck_columns(duck, table)
    pg_cols = _pg_columns(pg, table)
    if duck_cols is None or not pg_cols:
        return 0
    report.warnings += _column_warnings(table, pg_cols, duck_cols)
    marks = [
        f"CAST(:p{i} AS JSONB)" if kind == "jsonb" else f":p{i}" for i, (_, kind) in enumerate(pg_cols)
    ]
    insert = text(
        f"INSERT INTO {quote_ident(table)} ({', '.join(quote_ident(n) for n, _ in pg_cols)}) "
        f"VALUES ({', '.join(marks)})"
    )
    convert = [_utc if kind == "timestamp with time zone" else (lambda v: v) for _, kind in pg_cols]
    written = 0
    for batch in _batches(duck, _select_sql(table, pg_cols, duck_cols), convert):
        try:
            pg.execute(insert, [{f"p{i}": v for i, v in enumerate(row)} for row in batch])
        except DataError as exc:
            raise CopyError(f"{table}: Postgres rejected a value: {exc.orig}") from exc
        written += len(batch)
    return written


def _non_empty(engine: Engine, tables: Sequence[str]) -> list[str]:
    """The tables among `tables` that exist in the database and hold rows."""
    found = []
    with engine.connect() as con:
        existing = inspect(con)
        for table in tables:
            if existing.has_table(table) and con.execute(
                text(f"SELECT 1 FROM {quote_ident(table)} LIMIT 1")
            ).first():
                found.append(table)
    return found


def _set_sequence(pg: Connection, sequence: str, largest: int | None) -> None:
    """Make `nextval(sequence)` return more than `largest` (no change when there are no rows)."""
    if largest is not None:
        pg.execute(text("SELECT setval(:s, :v)"), {"s": sequence, "v": largest})


def _max(pg: Connection, tables: Sequence[str], column: str) -> int | None:
    """The greatest `column` across `tables`, or None when they are all empty."""
    values = [
        pg.execute(text(f"SELECT max({column}) FROM {quote_ident(t)}")).scalar() for t in tables
    ]
    present = [v for v in values if v is not None]
    return max(present) if present else None


def _link_raw_blobs(duck: duckdb.DuckDBPyConnection, root: Path, target: Path, report: MigrationReport) -> None:
    """Hard-link (or copy across devices) every referenced raw payload blob into `target`."""
    source = root / "blobs"
    if source.resolve() == target.resolve():
        return
    hashes = [
        r[0]
        for r in duck.execute(
            "SELECT DISTINCT payload_hash FROM raw_responses WHERE payload_hash IS NOT NULL"
        ).fetchall()
    ]
    for h in sorted(hashes):
        found = next(
            (p for ext in _BLOB_EXTENSIONS if (p := source / h[:2] / f"{h}.{ext}").exists()), None
        )
        if found is None:
            report.warnings.append(f"raw blob {h} not found under {source}")
            continue
        dest = target / h[:2] / found.name
        if dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".tmp")  # replaced into place, so dest is never partial
        tmp.unlink(missing_ok=True)
        try:
            os.link(found, tmp)
        except OSError:  # across devices
            shutil.copy2(found, tmp)
        os.replace(tmp, dest)
        report.raw_blobs_moved += 1


class _ChainProvider:
    """A stand-in provider that only names a fallback chain for the read-only check store."""

    library_version = "migration"

    def __init__(self, name: str, datasets: frozenset[str]) -> None:
        self.name = name
        self.capabilities = ProviderCapabilities(datasets=datasets, rate_limit=RateLimitPolicy())

    def normaliser_version(self, dataset: str) -> str:
        """Unused: the check store is offline and never normalises."""
        return "migration"

    def fetch(self, dataset: Any, items: Any) -> Any:
        """Never called: the check store is offline."""
        raise RuntimeError("migration check store does not fetch")

    def normalise(self, dataset: Any, raw: Any, payload: Any) -> Any:
        """Never called: the check store never renormalises."""
        raise RuntimeError("migration check store does not normalise")


def _norm(value: Any) -> Any:
    """A comparable form of one cell: NULL/NaN as None, date-likes as Timestamps, labels as lists."""
    if isinstance(value, list | tuple):
        return list(value)
    if isinstance(value, datetime | date):
        return pd.Timestamp(value)
    return None if pd.isna(value) else value


def _duck_latest(duck: duckdb.DuckDBPyConnection, ds: Dataset, entity: str, provider: str) -> list[list[Any]]:
    """The latest non-rejected version per key of `entity`'s facts from `provider`, canonical columns."""
    columns = list(facts_schema(ds).columns)
    select = ", ".join(quote_ident(c) for c in columns)
    keys = ", ".join(quote_ident(k) for k in ds.key_columns)
    table = quote_ident(f"facts_{ds.name}")
    rows = duck.execute(
        f"SELECT {select} FROM (SELECT *, row_number() OVER (PARTITION BY {keys or '1'} "
        f"ORDER BY version_seq DESC) AS _rn FROM {table} "
        "WHERE entity = ? AND provider = ? AND params = '{}') "
        f"WHERE _rn = 1 AND quality <> 'rejected' ORDER BY {keys or 'entity'}",
        [entity, provider],
    ).fetchall()
    return [[_norm(v) for v in row] for row in rows]


def _check_sources(
    duck: duckdb.DuckDBPyConnection,
    location: StoreLocation,
    datasets: Mapping[str, Dataset],
    present: Sequence[str],
    report: MigrationReport,
) -> None:
    """Warn unless the Postgres store's `revision` and one `query` per dataset match DuckDB's."""
    names = {n: frozenset({n}) for n in present}
    chains: dict[str, list[_ChainProvider]] = {}
    pool: dict[str, _ChainProvider] = {}
    for name in present:
        rows = duck.execute(
            f"SELECT DISTINCT provider FROM {quote_ident('facts_' + name)} ORDER BY provider"
        ).fetchall()
        chains[name] = [
            pool.setdefault(p, _ChainProvider(p, names[name])) for p, in rows
        ] or [_ChainProvider("migration", names[name])]
    engine = make_engine(location.sources_dsn)
    store = PostgresSourceStore(
        engine,
        FileBlobStore(location.raw_blobs),
        {n: datasets[n] for n in present},
        chains,  # type: ignore[arg-type]  # stand-ins satisfy Provider structurally
        offline=True,
    )
    try:
        state = {}
        for name in sorted(present):
            state[name] = [
                duck.execute(f"SELECT max(seq) FROM {t} WHERE dataset = ?", [name]).fetchone()[0]  # type: ignore[index]
                for t in ("renormalisations", "expirations")
            ]
        if store.revision(present) != json.dumps(state, sort_keys=True):
            report.warnings.append("revision differs between DuckDB and Postgres")
        for name in present:
            _check_query(duck, store, datasets[name], report)
    finally:
        store.close()


def _check_query(
    duck: duckdb.DuckDBPyConnection, store: PostgresSourceStore, ds: Dataset, report: MigrationReport
) -> None:
    """Warn when `store.query` for one sampled entity differs from the same read on DuckDB."""
    sample = duck.execute(
        f"SELECT entity FROM {quote_ident('facts_' + ds.name)} WHERE params = '{{}}' "
        "ORDER BY entity LIMIT 1"
    ).fetchone()
    if sample is None:
        return
    entity = sample[0]
    sliced = store.query(ds.name, entity, None)
    if sliced.provider is None:
        report.warnings.append(f"query({ds.name!r}, {entity!r}) is empty in Postgres")
        return
    columns = [c for c in sliced.frame.columns if c not in FACT_META_COLUMNS]
    got = [[_norm(v) for v in row] for row in sliced.frame[columns].itertuples(index=False)]
    if got != _duck_latest(duck, ds, entity, sliced.provider):
        report.warnings.append(f"query({ds.name!r}, {entity!r}) differs between DuckDB and Postgres")


def migrate(
    duckdb_root: Path,
    location: StoreLocation,
    datasets: Mapping[str, Dataset],
    *,
    dry_run: bool = False,
    force: bool = False,
) -> MigrationReport:
    """Copy `duckdb_root`'s DuckDB stores into the Postgres databases of `location`.

    Index tables keep every row (with `seq` filled for `llm_calls`, `plan_nodes` and `plan_edges`
    from DuckDB `rowid` order, and naive timestamps read as UTC); the source store keeps raw
    responses, attempts, coverage, logs and each dataset's facts with `version_seq` preserved, and
    `fact_version_seq` and `log_seq` are set past the maxima. Raw payload blobs are hard-linked into
    `location.raw_blobs`. Afterwards row counts, `revision` and one `query` per dataset are compared
    with DuckDB; differences are warnings.

    Args:
        duckdb_root: directory holding `index.duckdb`, `sources.duckdb` and `blobs/`.
        location: the target; its databases are migrated and its `raw_blobs` receives the blobs.
        datasets: every dataset to migrate (facts tables are created through `upgrade_sources`).
        dry_run: only count the rows to copy; nothing is written and Postgres is not contacted.
        force: truncate the copied tables first instead of refusing a non-empty target.

    Raises:
        TargetNotEmpty: the target holds rows and `force` is not set.
        FileNotFoundError: neither DuckDB file exists.
    """
    report = MigrationReport()
    index_path, sources_path = duckdb_root / "index.duckdb", duckdb_root / "sources.duckdb"
    if not index_path.exists() and not sources_path.exists():
        raise FileNotFoundError(f"no index.duckdb or sources.duckdb under {duckdb_root}")
    index_duck = _open_duckdb(index_path) if index_path.exists() else None
    sources_duck = _open_duckdb(sources_path) if sources_path.exists() else None
    for path, con in ((index_path, index_duck), (sources_path, sources_duck)):
        if con is None:
            report.warnings.append(f"{path.name} not found; skipped")
    facts = [f"facts_{n}" for n in datasets]
    plan = [(con, t) for con, tables in ((index_duck, INDEX_TABLES), (sources_duck, (*SOURCE_TABLES, *facts))) for t in tables if con]  # fmt: skip
    try:
        counts = {}
        for con, table in plan:
            n = _count(con, table)
            if n is None:
                report.warnings.append(f"table {table} not in DuckDB; skipped")
            counts[table] = n or 0
        if sources_duck:
            stray = {t for t in _duck_tables(sources_duck) if t.startswith("facts_")} - set(facts)
            report.warnings += [f"DuckDB table {t} has no dataset; not migrated" for t in sorted(stray)]
        if dry_run:
            report.tables = {t: (n, 0) for t, n in counts.items()}
            return report
        written = _write(index_duck, sources_duck, location, datasets, force, report)
        report.tables = {t: (n, written.get(t, 0)) for t, n in counts.items()}
        for table, (read, wrote) in report.tables.items():
            if read != wrote:
                report.warnings.append(f"{table}: read {read} rows, wrote {wrote}")
        if sources_duck:
            present = [n for n in datasets if _count(sources_duck, f"facts_{n}") is not None]
            if present:
                _check_sources(sources_duck, location, datasets, present, report)
            _link_raw_blobs(sources_duck, duckdb_root, location.raw_blobs, report)
        return report
    finally:
        for con in (index_duck, sources_duck):
            if con:
                con.close()


def _duck_tables(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Names of the tables in the DuckDB file."""
    return [r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()]


def _write(
    index_duck: duckdb.DuckDBPyConnection | None,
    sources_duck: duckdb.DuckDBPyConnection | None,
    location: StoreLocation,
    datasets: Mapping[str, Dataset],
    force: bool,
    report: MigrationReport,
) -> dict[str, int]:
    """Check the target is empty (or `force`), upgrade both schemas, copy every table; return rows written per table."""
    facts = [f"facts_{n}" for n in datasets]
    index_engine, sources_engine = make_engine(location.index_dsn), make_engine(location.sources_dsn)
    written: dict[str, int] = {}
    try:
        for engine in {location.index_dsn: index_engine, location.sources_dsn: sources_engine}.values():
            check_server(engine)
        occupied = _non_empty(index_engine, INDEX_TABLES) + _non_empty(
            sources_engine, [*SOURCE_TABLES, *facts]
        )
        if occupied and not force:
            raise TargetNotEmpty(
                f"target database already holds rows in {', '.join(occupied)}; use --force to replace them"
            )
        upgrade(index_engine, "index")
        upgrade_sources(sources_engine, datasets)
        if index_duck:
            with index_engine.begin() as pg:
                _truncate(pg, INDEX_TABLES)
                for table in INDEX_TABLES:
                    written[table] = _copy_table(index_duck, pg, table, report)
        if sources_duck:
            with sources_engine.begin() as pg:
                _truncate(pg, [*SOURCE_TABLES, *facts])
                for table in [*SOURCE_TABLES, *facts]:
                    written[table] = _copy_table(sources_duck, pg, table, report)
                _set_sequence(pg, "fact_version_seq", _max(pg, facts, "version_seq"))
                _set_sequence(pg, "log_seq", _max(pg, _LOG_TABLES, "seq"))
    finally:
        index_engine.dispose()
        sources_engine.dispose()
    return written


def _truncate(pg: Connection, tables: Sequence[str]) -> None:
    """Empty `tables` (a `--force` re-run replaces what an earlier run copied).

    CASCADE also empties finance tables that reference `campaigns` (e.g. `portfolios`).
    """
    pg.execute(text(f"TRUNCATE {', '.join(quote_ident(t) for t in tables)} CASCADE"))


@click.command()
@click.option(
    "--config", required=True, type=click.Path(path_type=Path, exists=True),
    help="Any YAML with a `sources:` section; it names the datasets to migrate.",
)
@click.option(
    "--duckdb-root", type=click.Path(path_type=Path, exists=True), default=None,
    help="Directory holding index.duckdb, sources.duckdb and blobs/ (default: the store root).",
)
@click.option("--dry-run", is_flag=True, help="Only count the rows that would be copied.")
@click.option("--force", is_flag=True, help="Truncate the migrated tables when the target is not empty.")
def main(config: Path, duckdb_root: Path | None, dry_run: bool, force: bool) -> None:
    """Copy the DuckDB index and source store into Postgres and link the raw blobs.

    The target databases and raw blob directory come from the lensgraph settings
    (LENSGRAPH_PG_URL, LENSGRAPH_STORE_ROOT, ...). Stop campaigns and back up the store first.
    """
    from lensgraph.cli import load_env, store_location
    from lensgraph.config import load_sources_config
    from lensgraph.graph import ParamsError
    from lensgraph.sources.pg_upgrade import catalog_datasets

    load_env()
    try:
        datasets = catalog_datasets(load_sources_config(config))
    except (OSError, ValueError, ParamsError) as exc:  # unreadable, invalid or sourceless config
        raise click.ClickException(f"{config}: {exc}") from exc
    location = store_location(None)
    try:
        report = migrate(duckdb_root or location.root, location, datasets, dry_run=dry_run, force=force)
    except (TargetNotEmpty, CopyError, FileNotFoundError) as exc:
        raise click.ClickException(str(exc)) from exc
    for table, (read, wrote) in report.tables.items():
        click.echo(f"{table}: read {read}, wrote {wrote}")
    click.echo(f"raw blobs linked: {report.raw_blobs_moved}")
    for warning in report.warnings:
        click.echo(f"WARNING: {warning}", err=True)
    if report.warnings:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
