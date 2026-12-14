"""Tests for run configuration: RunConfig YAML loading, load_object and Settings."""

import os
from pathlib import Path

import pytest
from lensgraph.cli import load_env
from lensgraph.config import RunConfig, Settings, load_object, load_sources_config
from pydantic import ValidationError

TOY_YAML = Path(__file__).parent / "toy" / "toy_run.yaml"


def test_run_config_from_yaml_roundtrip():
    cfg = RunConfig.from_yaml(TOY_YAML)
    assert cfg.targets == []
    assert cfg.panel is not None and cfg.panel.lenses == ["growth_lens", "safety_lens"]
    assert [c.id for c in cfg.candidates] == ["S1", "S2", "S3"]
    assert cfg.nodes["safety_lens"]["profile"] == "test"
    assert cfg.brief is not None
    assert RunConfig.model_validate(cfg.model_dump(mode="json")) == cfg


def test_toy_registry_and_services_resolve_from_config():
    cfg = RunConfig.from_yaml(TOY_YAML)
    registry = load_object(cfg.registry)
    assert "growth_lens" in registry.names() and "safety_lens" in registry.names()
    assert cfg.services is not None and {"assays", "profiles"} <= set(load_object(cfg.services))


@pytest.mark.parametrize(
    ("extra", "key"),
    [("bogus_key: 1\n", "bogus_key"), ("report_typo: 1\n", "report_typo")],
)
def test_unknown_key_rejected_top_level(tmp_path, extra, key):
    path = tmp_path / "run.yaml"
    path.write_text(TOY_YAML.read_text() + extra)
    with pytest.raises(ValidationError, match=key):
        RunConfig.from_yaml(path)


def test_report_key_rejected(tmp_path):
    path = tmp_path / "run.yaml"
    path.write_text(TOY_YAML.read_text() + "report:\n  max_rows: 3\n")
    with pytest.raises(ValidationError, match="report"):
        RunConfig.from_yaml(path)


def test_load_object_factory_and_attr():
    assert load_object("toy.registry:build_services")["assays"] is not None
    assert load_object("pathlib:Path") is Path  # classes are returned, not instantiated
    assert load_object("os.path:sep") == "/"
    with pytest.raises(ImportError, match="no_such_mod:x"):
        load_object("no_such_mod:x")
    with pytest.raises(AttributeError, match="os.path:nope"):
        load_object("os.path:nope")


def test_settings_env_prefix(monkeypatch, tmp_path):
    monkeypatch.setenv("LENSGRAPH_STORE_ROOT", str(tmp_path))
    monkeypatch.setenv("LENSGRAPH_LOCAL_MODEL", "ollama:x")
    settings = Settings()
    assert settings.store_root == tmp_path and settings.local_model == "ollama:x"


def test_load_sources_config_ignores_other_blocks(tmp_path):
    path = tmp_path / "lab.yaml"
    path.write_text("sources:\n  catalog: toy.sources_nodes:CATALOG\n  providers:\n    assays: [fake]\nextra_block:\n  anything: [1, 2]\n")
    cfg = load_sources_config(path)
    assert cfg.catalog == "toy.sources_nodes:CATALOG" and cfg.providers == {"assays": ["fake"]}


def test_load_sources_config_still_strict_inside_sources(tmp_path):
    path = tmp_path / "lab.yaml"
    path.write_text("sources:\n  catalog: toy.sources_nodes:CATALOG\n  providrs:\n    assays: [fake]\nextra_block: 1\n")
    with pytest.raises(ValidationError, match="providrs"):
        load_sources_config(path)


def test_load_sources_config_without_section_names_the_file(tmp_path):
    path = tmp_path / "nosources.yaml"
    path.write_text("registry: x:y\n")
    with pytest.raises(ValueError, match="nosources.yaml.*sources"):
        load_sources_config(path)


def test_settings_pg_defaults(monkeypatch):
    for var in ("PG_URL", "SOURCES_DB", "INDEX_DB", "RAW_BLOBS", "SOURCES_DIVERGENCE"):
        monkeypatch.delenv(f"LENSGRAPH_{var}", raising=False)
    settings = Settings()
    assert settings.pg_url == "postgresql+psycopg://lensgraph:lensgraph@localhost:5432"
    assert (settings.sources_db, settings.index_db) == ("lensgraph_sources", "lensgraph_index")
    assert settings.raw_blobs is None and settings.sources_divergence == "fail"


def test_settings_pg_env(monkeypatch, tmp_path):
    monkeypatch.setenv("LENSGRAPH_INDEX_DB", "wt_x")
    monkeypatch.setenv("LENSGRAPH_RAW_BLOBS", str(tmp_path))
    monkeypatch.setenv("LENSGRAPH_SOURCES_DIVERGENCE", "local_copy")
    settings = Settings()
    assert settings.index_db == "wt_x" and settings.raw_blobs == tmp_path
    assert settings.sources_divergence == "local_copy"


def test_load_env_reads_env_local_after_env(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("LG_A=from_env\nLG_B=from_env\nLG_PRESET=from_env\n")
    (tmp_path / ".env.local").write_text("LG_B=from_local\nLG_C=from_local\nLG_PRESET=from_local\n")
    monkeypatch.chdir(tmp_path)
    for var in ("LG_A", "LG_B", "LG_C"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("LG_PRESET", "shell")
    load_env()
    # `.env` wins over `.env.local` (loaded first, never overriding); a set variable wins over both.
    assert os.environ["LG_A"] == "from_env"
    assert os.environ["LG_B"] == "from_env"
    assert os.environ["LG_C"] == "from_local"
    assert os.environ["LG_PRESET"] == "shell"
