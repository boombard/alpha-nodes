"""`scripts/migrate_duckdb_to_postgres.py`: legacy DuckDB stores copied into Postgres.

The legacy files come from `legacy_duckdb` (frozen DDL); the script is loaded by path since it
lives outside every package.
"""

import importlib.util
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType

import duckdb
import pytest
from legacy_duckdb import build_legacy_index, build_legacy_sources
from lensgraph.sources import DateInterval
from lensgraph.sources.pg_store import PostgresSourceStore
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex
from pg_fixtures import execute_sql, fetch_rows, open_source_store
from toy.sources_catalog import ASSAYS, STRAIN_INFO, FakeAssayProvider

_SCRIPT = Path(__file__).parents[3] / "scripts" / "migrate_duckdb_to_postgres.py"
DATASETS = {ASSAYS.name: ASSAYS, STRAIN_INFO.name: STRAIN_INFO}


@pytest.fixture(scope="module")
def script() -> ModuleType:
    """The migration script as a module."""
    spec = importlib.util.spec_from_file_location("migrate_duckdb_to_postgres", _SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def legacy(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    """A legacy store root (index, sources, blobs) and its blob hashes."""
    root = tmp_path / "legacy"
    root.mkdir()
    build_legacy_index(root / "index.duckdb")
    return root, build_legacy_sources(root)


@pytest.fixture
def migrated(script: ModuleType, legacy: tuple[Path, dict[str, str]], store_location: StoreLocation):
    """The report of migrating `legacy` into `store_location`."""
    return script.migrate(legacy[0], store_location, DATASETS)


def _source_store(location: StoreLocation) -> PostgresSourceStore:
    """An offline source store over the migrated database (a stand-in provider only names the chain)."""
    fake = FakeAssayProvider()
    return open_source_store(
        location.sources_dsn,
        FileBlobStore(location.raw_blobs),
        DATASETS,
        {name: [fake] for name in DATASETS},
        offline=True,
    )


def test_migrate_copies_index_rows_and_seq_order(migrated, store_location: StoreLocation) -> None:
    assert migrated.tables["runs"] == (2, 2)
    assert migrated.tables["llm_calls"] == (3, 3)
    assert all(read == written for read, written in migrated.tables.values())
    assert migrated.warnings == []
    index = PostgresRunIndex.open(store_location.index_dsn)
    try:
        assert [c.model for c in index.llm_calls("r1")] == ["model-a", "model-c"]
        assert index.llm_calls("r1")[1].rejections == ["bad cite"]
        assert [n.key.name for n in index.plan_graph("r1").nodes] == ["growth", "safety"]
        assert [e.target.name for e in index.plan_graph("r1").edges] == ["safety", "verdict"]
        assert [r.key.name for r in index.node_results("r1")] == ["growth", "safety"]
        assert index.run_info("r1").started_at == datetime(2026, 3, 1, 9, tzinfo=UTC)
        assert index.campaign_result_hash("c1") == "rh"
        assert [d.candidate for d in index.campaign_draws("c1")] == ["S1", "S2"]
    finally:
        index.close()
    assert fetch_rows(store_location.index_dsn, "SELECT seq FROM llm_calls ORDER BY run_id, seq") == [
        (0,), (1,), (0,)
    ]  # fmt: skip


def test_migrate_preserves_memo_rows(migrated, store_location: StoreLocation) -> None:
    index = PostgresRunIndex.open(store_location.index_dsn)
    try:
        assert index.lookup_memo("mk1") == "oh1"
        assert index.lookup_memo("mk3") == "oh2"
        assert index.lookup_memo("missing") is None
    finally:
        index.close()


def test_migrate_preserves_fact_versions_and_as_of(migrated, store_location: StoreLocation) -> None:
    assert migrated.tables["facts_assays"] == (3, 3)
    store = _source_store(store_location)
    try:
        interval = DateInterval(start=date(2026, 3, 2), end=date(2026, 3, 2))
        latest = store.query("assays", "S1", interval).frame
        earlier = store.query("assays", "S1", interval, as_of=date(2026, 3, 5)).frame
        assert latest["od600"].tolist() == [1.2]
        assert latest["repairs"].tolist() == [["fix"]]
        assert earlier["od600"].tolist() == [1.0]
        assert store.revision(["assays"]) == '{"assays": [7, 11]}'
        assert [r.raw_id for r in store.raw_responses("assays", "fake")] == ["raw-1"]
        assert len(store.attempts()) == 1
    finally:
        store.close()


def test_migrate_moves_raw_blobs_only(
    migrated, legacy: tuple[Path, dict[str, str]], store_location: StoreLocation
) -> None:
    hashes = legacy[1]
    assert migrated.raw_blobs_moved == 1
    assert FileBlobStore(store_location.raw_blobs).has(hashes["raw"])
    assert not FileBlobStore(store_location.raw_blobs).has(hashes["output"])
    assert FileBlobStore(legacy[0] / "blobs").has(hashes["output"])


def test_migrate_sets_sequences_past_max(migrated, store_location: StoreLocation) -> None:
    [(fact_next,)] = fetch_rows(store_location.sources_dsn, "SELECT nextval('fact_version_seq')")
    [(log_next,)] = fetch_rows(store_location.sources_dsn, "SELECT nextval('log_seq')")
    assert fact_next > 9
    assert log_next > 11


def test_migrate_refuses_non_empty_target(
    script: ModuleType, legacy: tuple[Path, dict[str, str]], store_location: StoreLocation
) -> None:
    execute_sql(store_location.index_dsn, "INSERT INTO memo (memo_key, output_hash) VALUES ('x', 'y')")
    with pytest.raises(script.TargetNotEmpty):
        script.migrate(legacy[0], store_location, DATASETS)
    assert fetch_rows(store_location.index_dsn, "SELECT count(*) FROM runs") == [(0,)]


def test_force_replaces_a_non_empty_target(
    script: ModuleType, legacy: tuple[Path, dict[str, str]], store_location: StoreLocation
) -> None:
    execute_sql(store_location.index_dsn, "INSERT INTO memo (memo_key, output_hash) VALUES ('x', 'y')")
    report = script.migrate(legacy[0], store_location, DATASETS, force=True)
    assert report.warnings == []
    assert fetch_rows(store_location.index_dsn, "SELECT memo_key FROM memo ORDER BY 1") == [
        ("mk1",), ("mk3",)
    ]  # fmt: skip


def test_migrating_twice_is_refused(
    script: ModuleType, migrated, legacy: tuple[Path, dict[str, str]], store_location: StoreLocation
) -> None:
    with pytest.raises(script.TargetNotEmpty):
        script.migrate(legacy[0], store_location, DATASETS)


def test_dry_run_writes_nothing(
    script: ModuleType, legacy: tuple[Path, dict[str, str]], store_location: StoreLocation
) -> None:
    report = script.migrate(legacy[0], store_location, DATASETS, dry_run=True)
    assert report.tables["runs"] == (2, 0)
    assert report.tables["facts_assays"] == (3, 0)
    assert report.raw_blobs_moved == 0
    assert fetch_rows(store_location.index_dsn, "SELECT count(*) FROM runs") == [(0,)]
    assert fetch_rows(store_location.sources_dsn, "SELECT count(*) FROM raw_responses") == [(0,)]
    assert fetch_rows(
        store_location.sources_dsn,
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'facts_assays'",
    ) == [(0,)]
    assert not store_location.raw_blobs.exists()


def test_extra_duckdb_column_is_warned_about(
    script: ModuleType, legacy: tuple[Path, dict[str, str]], store_location: StoreLocation
) -> None:
    con = duckdb.connect(str(legacy[0] / "sources.duckdb"))
    con.execute("ALTER TABLE facts_assays ADD COLUMN extra_col VARCHAR")
    con.close()
    report = script.migrate(legacy[0], store_location, DATASETS)
    assert "facts_assays: DuckDB columns not migrated: extra_col" in report.warnings


def test_old_schema_numbers_node_results_and_nulls_missing_columns(
    script: ModuleType, tmp_path: Path, store_location: StoreLocation
) -> None:
    root = tmp_path / "old"
    root.mkdir()
    build_legacy_index(root / "index.duckdb", "old")
    build_legacy_sources(root, "old")
    report = script.migrate(root, store_location, DATASETS)
    assert sorted(report.warnings) == [
        "campaign_draws: columns missing from DuckDB, written as NULL: score",
        "llm_calls: columns missing from DuckDB, written as NULL: rejections_json",
        "renormalisations: columns missing from DuckDB, written as NULL: rows_retracted",
    ]  # fmt: skip
    dsn = store_location.index_dsn
    assert fetch_rows(dsn, "SELECT run_id, node, seq FROM node_results ORDER BY run_id, seq") == [
        ("r1", "growth", 0), ("r1", "safety", 1), ("r2", "growth", 0)
    ]  # fmt: skip
    assert fetch_rows(dsn, "SELECT count(*) FROM llm_calls WHERE rejections_json IS NOT NULL") == [(0,)]
    assert fetch_rows(dsn, "SELECT count(*) FROM campaign_draws WHERE score IS NOT NULL") == [(0,)]
    assert fetch_rows(store_location.sources_dsn, "SELECT rows_retracted FROM renormalisations") == [(None,)]


def test_blob_copy_fallback_is_atomic_and_replaces_a_stale_tmp(
    script: ModuleType,
    legacy: tuple[Path, dict[str, str]],
    store_location: StoreLocation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = legacy[1]["raw"]
    stale = store_location.raw_blobs / raw[:2] / f"{raw}.parquet.tmp"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"truncated")

    def no_link(*args: object, **kwargs: object) -> None:
        raise OSError("cross-device")

    monkeypatch.setattr(os, "link", no_link)
    report = script.migrate(legacy[0], store_location, DATASETS)
    assert report.raw_blobs_moved == 1
    assert not stale.exists()
    assert FileBlobStore(store_location.raw_blobs).has(raw)
    assert FileBlobStore(store_location.raw_blobs).get(raw).equals(
        FileBlobStore(legacy[0] / "blobs").get(raw)
    )


def test_nan_in_json_names_the_table(
    script: ModuleType, legacy: tuple[Path, dict[str, str]], store_location: StoreLocation
) -> None:
    con = duckdb.connect(str(legacy[0] / "index.duckdb"))
    con.execute("UPDATE node_results SET meta_json = '{\"x\": NaN}' WHERE node = 'growth' AND run_id = 'r1'")
    con.close()
    with pytest.raises(script.CopyError, match="node_results"):
        script.migrate(legacy[0], store_location, DATASETS)
    assert fetch_rows(store_location.index_dsn, "SELECT count(*) FROM runs") == [(0,)]
