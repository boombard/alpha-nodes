"""`lensgraph sources upgrade`: prints one line per dataset; `--dry-run` changes nothing."""

from pathlib import Path

import pytest
from click.testing import CliRunner
from lensgraph.cli import main
from lensgraph.db.engine import make_engine
from sqlalchemy import inspect


@pytest.fixture
def config(tmp_path: Path, pg_dsn: str, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A `sources:` YAML for the toy catalog, with the settings pointing at the test database."""
    server, database = pg_dsn.rsplit("/", 1)
    monkeypatch.setenv("LENSGRAPH_PG_URL", server)
    monkeypatch.setenv("LENSGRAPH_SOURCES_DB", database)
    monkeypatch.chdir(tmp_path)  # no stray ./.env
    path = tmp_path / "sources.yaml"
    path.write_text(
        "sources:\n  catalog: toy.sources_nodes:CATALOG\n  providers:\n"
        "    assays: [fake]\n    strain_info: [fake]\n"
    )
    return path


def tables(pg_dsn: str) -> set[str]:
    engine = make_engine(pg_dsn)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_sources_upgrade_cli_prints_actions(config: Path, pg_dsn: str):
    result = CliRunner().invoke(main, ["sources", "upgrade", "--config", str(config)])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines() == ["assays: created", "strain_info: created"]
    assert {"facts_assays", "facts_strain_info"} <= tables(pg_dsn)
    again = CliRunner().invoke(main, ["sources", "upgrade", "--config", str(config)])
    assert again.output.splitlines() == ["assays: unchanged", "strain_info: unchanged"]


def test_sources_upgrade_cli_dry_run_changes_nothing(config: Path, pg_dsn: str):
    result = CliRunner().invoke(main, ["sources", "upgrade", "--dry-run", "--config", str(config)])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines() == ["assays: would create", "strain_info: would create"]
    assert "facts_assays" not in tables(pg_dsn)


def test_sources_upgrade_cli_needs_config():
    result = CliRunner().invoke(main, ["sources", "upgrade"])
    assert result.exit_code == 2
