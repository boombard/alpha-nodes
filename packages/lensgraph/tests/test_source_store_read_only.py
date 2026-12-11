"""Read-only source store: queries work, writes are refused, a held or missing file raises."""

import asyncio
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from lensgraph.sources import DateInterval, DuckDBSourceStore, FakeClock
from lensgraph.store.base import StoreLocked
from lensgraph.store.memory import InMemoryBlobStore
from toy.sources_catalog import ASSAYS, STRAIN_INFO, FakeAssayProvider


def _open(path: Path, *, read_only: bool) -> DuckDBSourceStore:
    fake = FakeAssayProvider()
    return DuckDBSourceStore(
        path,
        InMemoryBlobStore(),
        {ASSAYS.name: ASSAYS, STRAIN_INFO.name: STRAIN_INFO},
        {ASSAYS.name: [fake], STRAIN_INFO.name: [fake]},
        clock=FakeClock(datetime(2026, 3, 10, 12, tzinfo=UTC)),
        read_only=read_only,
    )


def _interval() -> DateInterval:
    return DateInterval(start=date(2026, 3, 1), end=date(2026, 3, 3))


def test_read_only_store_queries_and_refuses_writes(tmp_path: Path) -> None:
    path = tmp_path / "sources.duckdb"
    writer = _open(path, read_only=False)
    asyncio.run(writer.ensure("assays", ["S1"], _interval()))
    expected = writer.query("assays", "S1", _interval()).frame
    writer.close()

    reader = _open(path, read_only=True)
    try:
        got = reader.query("assays", "S1", _interval())
        assert not got.empty
        assert got.frame.equals(expected)
        with pytest.raises(RuntimeError, match="read-only source store"):
            asyncio.run(reader.ensure("assays", ["S2"], _interval()))
        with pytest.raises(RuntimeError, match="read-only source store"):
            asyncio.run(reader.get("assays", "S2", _interval()))
        with pytest.raises(RuntimeError, match="read-only source store"):
            reader.expire("strain_info", "fake", ["S1"])
        with pytest.raises(RuntimeError, match="read-only source store"):
            reader.renormalise("assays", "fake")
        with pytest.raises(RuntimeError, match="read-only source store"):
            reader.renormalise("assays", "fake", retract=True)
    finally:
        reader.close()


def test_read_only_store_locked_raises_store_locked(tmp_path: Path) -> None:
    path = tmp_path / "sources.duckdb"
    _open(path, read_only=False).close()
    holder = subprocess.Popen(
        [sys.executable, "-c",
         "import duckdb, sys, time; c = duckdb.connect(sys.argv[1]); print('ready', flush=True); time.sleep(60)",
         str(path)],
        stdout=subprocess.PIPE, text=True,
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "ready"
        with pytest.raises(StoreLocked):
            _open(path, read_only=True)
    finally:
        holder.kill()
        holder.wait()


def test_read_only_store_missing_file(tmp_path: Path) -> None:
    path = tmp_path / "nope.duckdb"
    with pytest.raises(FileNotFoundError):
        _open(path, read_only=True)
    assert not path.exists()


def test_read_only_store_revision_follows_the_writer_log(tmp_path: Path) -> None:
    path = tmp_path / "sources.duckdb"
    writer = _open(path, read_only=False)
    asyncio.run(writer.ensure("assays", ["S1"], _interval()))
    writer.renormalise("assays", "fake")
    expected = writer.revision(["assays", "strain_info"])
    writer.close()

    reader = _open(path, read_only=True)
    try:
        assert reader.revision(["strain_info", "assays"]) == expected
    finally:
        reader.close()
