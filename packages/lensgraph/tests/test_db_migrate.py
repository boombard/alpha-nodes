"""The Alembic baselines (`lensgraph.db.migrate`) and the pg test fixtures that build on them."""

from collections.abc import Iterator

import pytest
from lensgraph.db.engine import make_engine
from lensgraph.db.migrate import (
    INDEX_MIGRATIONS,
    SOURCES_MIGRATIONS,
    current_revision,
    upgrade,
    upgrade_set,
)
from pg_fixtures import create_database, drop_database
from sqlalchemy import Engine, inspect, text

INDEX_TABLES = {
    "runs", "node_results", "llm_calls", "plan_nodes", "plan_edges", "memo",
    "campaigns", "campaign_runs", "campaign_draws", "campaign_decisions",
}  # fmt: skip
SOURCES_TABLES = {
    "raw_responses", "attempts", "coverage", "renormalisations", "expirations", "dataset_schemas",
}  # fmt: skip


@pytest.fixture
def blank_engine(pg_server: str) -> Iterator[Engine]:
    """An engine on an empty database (not cloned from the migrated template)."""
    name = create_database(pg_server, template="template0")
    engine = make_engine(f"{pg_server}/{name}")
    yield engine
    engine.dispose()
    drop_database(pg_server, name)


def _columns(engine: Engine, table: str) -> set[str]:
    return {c["name"] for c in inspect(engine).get_columns(table)}


def test_upgrade_index_creates_tables_with_seq(blank_engine: Engine):
    upgrade(blank_engine, "index")
    assert INDEX_TABLES <= set(inspect(blank_engine).get_table_names())
    for table in ("llm_calls", "plan_nodes", "plan_edges", "node_results", "campaign_runs"):
        assert "seq" in _columns(blank_engine, table)
    assert "score" in _columns(blank_engine, "campaign_draws")
    assert "rejections_json" in _columns(blank_engine, "llm_calls")


def test_index_baseline_column_types(blank_engine: Engine):
    upgrade(blank_engine, "index")
    types = {c["name"]: c["type"] for c in inspect(blank_engine).get_columns("runs")}
    assert getattr(types["started_at"], "timezone", None) is True
    assert str(types["config_json"]) == "JSONB"


def test_upgrade_sources_creates_dataset_schemas(blank_engine: Engine):
    upgrade(blank_engine, "sources")
    assert SOURCES_TABLES <= set(inspect(blank_engine).get_table_names())
    assert _columns(blank_engine, "dataset_schemas") == {
        "dataset", "schema_hash", "columns", "updated_at",
    }  # fmt: skip
    assert "rows_retracted" in _columns(blank_engine, "renormalisations")
    with blank_engine.begin() as con:
        assert con.execute(text("SELECT nextval('fact_version_seq')")).scalar_one() == 1
        assert con.execute(text("SELECT nextval('log_seq')")).scalar_one() == 1


def test_both_sets_share_one_database(blank_engine: Engine):
    upgrade(blank_engine, "index")
    upgrade(blank_engine, "sources")
    assert (INDEX_TABLES | SOURCES_TABLES) <= set(inspect(blank_engine).get_table_names())
    assert current_revision(blank_engine, INDEX_MIGRATIONS) == "0001"
    assert current_revision(blank_engine, SOURCES_MIGRATIONS) == "0001"
    assert {"alembic_version_index", "alembic_version_sources"} <= set(
        inspect(blank_engine).get_table_names()
    )


def test_upgrade_is_idempotent(blank_engine: Engine):
    assert current_revision(blank_engine, INDEX_MIGRATIONS) is None
    upgrade_set(blank_engine, INDEX_MIGRATIONS)
    upgrade_set(blank_engine, INDEX_MIGRATIONS)
    assert current_revision(blank_engine, INDEX_MIGRATIONS) == "0001"


def test_pg_server_major(pg_server: str):
    with make_engine(f"{pg_server}/postgres").connect() as con:
        assert con.execute(text("SHOW server_version_num")).scalar_one().startswith("17")


def test_pg_template_holds_every_set(pg_dsn: str):
    names = set(inspect(make_engine(pg_dsn)).get_table_names())
    assert (INDEX_TABLES | SOURCES_TABLES) <= names


def test_pg_dsn_is_fresh_per_test_first(pg_dsn: str):
    with make_engine(pg_dsn).begin() as con:
        con.execute(text("CREATE TABLE leftover (x int)"))


def test_pg_dsn_is_fresh_per_test(pg_dsn: str):
    """Runs after the test above: its table must not be visible in this fresh database."""
    assert "leftover" not in inspect(make_engine(pg_dsn)).get_table_names()


def test_pg_dsn_factory_gives_distinct_databases(pg_dsn_factory):
    first, second = pg_dsn_factory(), pg_dsn_factory()
    assert first != second
    with make_engine(first).begin() as con:
        con.execute(text("CREATE TABLE only_in_first (x int)"))
    assert "only_in_first" not in inspect(make_engine(second)).get_table_names()
