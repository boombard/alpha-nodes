"""`StoreLocation`: the resolved storage addresses of one store."""

from pathlib import Path

import pytest
from lensgraph import Settings, StoreLocation
from pydantic import ValidationError


def test_store_location_from_settings_defaults(tmp_path: Path):
    settings = Settings(store_root=tmp_path)
    loc = StoreLocation.from_settings(settings)
    assert loc.root == tmp_path
    assert loc.index_dsn == "postgresql+psycopg://lensgraph:lensgraph@localhost:5432/lensgraph_index"
    assert loc.sources_dsn == "postgresql+psycopg://lensgraph:lensgraph@localhost:5432/lensgraph_sources"
    assert loc.raw_blobs == tmp_path / "raw"
    assert loc.blobs_dir == tmp_path / "blobs"
    assert loc.sources_divergence == "fail"


def test_store_location_root_argument_wins(tmp_path: Path):
    loc = StoreLocation.from_settings(Settings(store_root=tmp_path / "a"), root=tmp_path / "b")
    assert loc.root == tmp_path / "b"
    assert loc.raw_blobs == tmp_path / "b" / "raw"


def test_store_location_raw_blobs_override(tmp_path: Path):
    shared = tmp_path / "shared-raw"
    loc = StoreLocation.from_settings(Settings(store_root=tmp_path, raw_blobs=shared))
    assert loc.raw_blobs == shared


def test_store_location_uses_pg_settings(tmp_path: Path):
    settings = Settings(
        store_root=tmp_path,
        pg_url="postgresql+psycopg://u:p@db:6543",
        index_db="idx",
        sources_db="src",
        sources_divergence="local_copy",
    )
    loc = StoreLocation.from_settings(settings)
    assert loc.index_dsn == "postgresql+psycopg://u:p@db:6543/idx"
    assert loc.sources_dsn == "postgresql+psycopg://u:p@db:6543/src"
    assert loc.sources_divergence == "local_copy"


def test_store_location_is_frozen_and_strict(tmp_path: Path):
    loc = StoreLocation.from_settings(Settings(store_root=tmp_path))
    with pytest.raises(ValidationError):
        loc.root = tmp_path / "x"
    with pytest.raises(ValidationError):
        StoreLocation(**loc.model_dump(), extra_field=1)  # pyright: ignore[reportCallIssue]


def test_store_location_fixture_points_both_dsns_at_the_test_database(
    store_location: StoreLocation, pg_dsn: str, tmp_path: Path
):
    assert store_location.index_dsn == store_location.sources_dsn == pg_dsn
    assert store_location.raw_blobs == tmp_path / "raw"
