"""Tests of the lab config loader and the text report."""

import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from alpha_nodes.evaluation.models import (
    LabReport,
    LabSpec,
    MetricRow,
    PanelCoverage,
    PanelExclusion,
    StageTiming,
    TStats,
)
from alpha_nodes.evaluation.report import LabConfig, load_lab_config, render_text
from pydantic import ValidationError

from .conftest import NOW

REPO = Path(__file__).resolve().parents[4]
SOURCES = {"catalog": "alpha_nodes.catalog:CATALOG", "providers": {"prices": ["yfinance"]}}


def _write(tmp_path: Path, doc: dict) -> Path:
    path = tmp_path / "lab.yaml"
    path.write_text(yaml.safe_dump(doc, default_flow_style=False))
    return path


def test_load_lab_config_rejects_unknown_key(tmp_path: Path, lab_spec: LabSpec) -> None:
    doc = {"sources": SOURCES, "lab": lab_spec.model_dump(mode="json")}
    assert isinstance(load_lab_config(_write(tmp_path, doc)), LabConfig)
    with pytest.raises(ValidationError):
        load_lab_config(_write(tmp_path, {**doc, "extra": 1}))


LAB_CONFIGS = sorted((REPO / "runs").glob("*lab*.yaml"))


def test_there_are_lab_configs() -> None:
    assert LAB_CONFIGS, "no runs/*lab*.yaml found: the parametrized load test would be empty"


@pytest.mark.parametrize("path", LAB_CONFIGS, ids=lambda p: p.name)
def test_lab_configs_load(path: Path) -> None:
    """Every lab config under runs/ loads, so a new one is covered without editing this test."""
    assert isinstance(load_lab_config(path), LabConfig)


def test_m9_lab_yaml_screens_gb_de_and_us() -> None:
    """The M9 demo config holds GB, DE (one venue each) and the 99 pinned US large caps."""
    config = load_lab_config(REPO / "runs" / "m9_lab.yaml")
    markets = {m.name: m for m in config.lab.markets}
    assert list(markets) == ["GB", "US", "DE"]
    assert markets["US"].symbols is not None and len(markets["US"].symbols) == 99
    assert markets["GB"].cost.buy_bps == 60
    assert len(config.lab.signals) == 7
    venues = {}
    for name in ("GB", "DE"):
        population = markets[name].population
        assert population is not None
        venues[name] = [e for c in population.selected_countries() for e in population.listing_entities(c)]
    assert venues == {"GB": ["GB:XLON"], "DE": ["DE:XETR"]}


def _stats(mean: float | None, t: float | None = None) -> TStats:
    return TStats(mean=mean, t_naive=t, t_nw=t, nw_lag=3 if mean is not None else None, n=100)


def _row(signal: str, **extra: object) -> MetricRow:
    base = {
        "market": "TOY", "signal": signal, "ranking": "market", "horizon": 3, "period": "all",
        "names_median": 30.0, "ic": _stats(0.0309, 1.95), "spread": _stats(0.00842, 1.85),
        "top_excess": _stats(0.004, 1.0), "top_turnover": 0.4, "spread_net": 0.002,
        "top_excess_net": 0.0021,
    }  # fmt: skip
    return MetricRow.model_validate({**base, **extra})


@pytest.fixture
def report(lab_spec: LabSpec) -> LabReport:
    coverage = PanelCoverage(
        market="TOY", members=6, with_prices=5, exclusions=[PanelExclusion(symbol="X", reason="no bars")],
        late_start=["E"], suspect_bars=2,
        suspect_reasons={"non_session_bar": 2, "missing_sessions:1": 1}, notes=["a population note"],
    )  # fmt: skip
    undefined = _stats(None)
    rows = [
        _row("mom_12_1"),
        _row("rev_1m", ic=undefined, spread=undefined, top_excess=undefined, top_turnover=None,
             top_excess_net=None, names_median=None),
    ]
    return LabReport(
        spec=lab_spec, created_at=NOW, coverage=[coverage], rows=rows,
        timings=[StageTiming(stage="panel:TOY", seconds=1.5)],
        notes=["Survivorship bias: universes are current listings only."],
    )  # fmt: skip


def test_render_text_sections(report: LabReport) -> None:
    text = render_text(report)
    assert "2026-11-30" in text and "TOY" in text
    assert "coverage: 6 members, 5 with prices" in text
    assert "no bars x1" in text and "late starts: 1" in text and "suspect bars: 2" in text
    assert "a population note" in text
    assert "-- TOY / mom_12_1 --" in text and "-- TOY / rev_1m --" in text
    assert "panel:TOY: 1.5 s" in text
    assert "Survivorship bias" in text
    undefined_row = next(ln for ln in text.splitlines() if ln.startswith("market ") and ln.split()[3] == "-")
    assert undefined_row.split()[3:] == ["-"] * 8


def test_render_text_prints_suspect_reasons(report: LabReport) -> None:
    text = render_text(report)
    assert "suspect reasons: missing_sessions:1 x1; non_session_bar x2" in text
    empty = report.model_copy(update={"coverage": [report.coverage[0].model_copy(update={"suspect_reasons": {}})]})
    assert "suspect reasons" not in render_text(empty)


def test_render_text_numbers(report: LabReport) -> None:
    text = render_text(report)
    assert "0.031 (1.95)" in text
    assert "0.84 (1.85)" in text
    assert "0.40" in text and "0.21" in text  # top excess gross and net, in percent


def test_cli_import_does_not_load_evaluation() -> None:
    code = "import sys, alpha_nodes.cli; sys.exit('alpha_nodes.evaluation' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
