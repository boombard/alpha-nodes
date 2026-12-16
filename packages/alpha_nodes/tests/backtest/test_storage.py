"""Stored backtest reports: save, list and load by id (design/finance/evaluation.md, Portfolio backtest, Storage and exploration)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alpha_nodes.backtest.models import BacktestReport
from alpha_nodes.backtest.storage import list_backtests, load_backtest, save_backtest


def _later(report: BacktestReport, **kw) -> BacktestReport:
    """The same report created at another time (so another id)."""
    return BacktestReport.model_validate(
        {**report.model_dump(mode="json", exclude={"id"}), **kw}
    )


def test_save_then_load_round_trips(report: BacktestReport, tmp_path: Path) -> None:
    path = save_backtest(report, tmp_path)
    assert path.parent == tmp_path / "backtest"
    assert path.name == "demo-20261215T120000Z.json"
    assert load_backtest(tmp_path, report.id) == report


def test_list_newest_first(report: BacktestReport, tmp_path: Path) -> None:
    newer = _later(report, created_at=datetime(2026, 12, 16, 9, tzinfo=UTC).isoformat())
    save_backtest(report, tmp_path)
    save_backtest(newer, tmp_path)
    listing = list_backtests(tmp_path)
    assert [item.id for item in listing] == [newer.id, report.id]
    first = listing[1]
    assert (first.config_name, first.arms) == ("demo", ["base"])
    assert (first.start, first.end) == (report.arms[0].months[0].formation_date, report.arms[0].months[-1].formation_date)
    assert first.path.is_file()


def test_list_skips_unreadable_file(report: BacktestReport, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    save_backtest(report, tmp_path)
    (tmp_path / "backtest" / "broken.json").write_text("{not json")
    (tmp_path / "backtest" / "empty.json").write_text(json.dumps({"id": "bt-x"}))
    with caplog.at_level("WARNING"):
        listing = list_backtests(tmp_path)
    assert [item.id for item in listing] == [report.id]
    assert "broken.json" in caplog.text and "empty.json" in caplog.text


def test_list_without_directory_is_empty(tmp_path: Path) -> None:
    assert list_backtests(tmp_path) == []


def test_load_unknown_id_raises(report: BacktestReport, tmp_path: Path) -> None:
    save_backtest(report, tmp_path)
    with pytest.raises(KeyError, match="bt-nope"):
        load_backtest(tmp_path, "bt-nope")


def test_save_never_overwrites(report: BacktestReport, tmp_path: Path) -> None:
    first = save_backtest(report, tmp_path)
    second = save_backtest(report, tmp_path)
    assert first != second and first.is_file() and second.is_file()
    assert first.read_text() == second.read_text()


def test_storage_imports_no_evaluation_or_cvxpy() -> None:
    """The web app uses `backtest.storage`: a fresh import loads no `alpha_nodes.evaluation`, loop or cvxpy."""
    import importlib
    import sys

    saved = dict(sys.modules)
    try:
        for name in [m for m in sys.modules if m.split(".")[0] == "cvxpy" or m.startswith(("alpha_nodes.backtest", "alpha_nodes.evaluation"))]:
            del sys.modules[name]
        importlib.import_module("alpha_nodes.backtest.storage")
        loaded = [m for m in sys.modules if m.startswith(("alpha_nodes.evaluation", "alpha_nodes.backtest.loop")) or m.split(".")[0] == "cvxpy"]
        assert not loaded, loaded
    finally:
        sys.modules.clear()
        sys.modules.update(saved)
