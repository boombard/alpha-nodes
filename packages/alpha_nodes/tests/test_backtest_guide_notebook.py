"""Tests of the backtest guide notebook (notebooks/backtest_guide.py)."""

import importlib.util
import re
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

pytest.importorskip(
    "marimo", reason="marimo is in the `notebooks` group: uv sync --group notebooks"
)
pytest.importorskip(
    "altair", reason="altair is in the `notebooks` group: uv sync --group notebooks"
)

pytestmark = pytest.mark.e2e  # runs the notebook: a whole backtest on synthetic data

GUIDE = Path(__file__).resolve().parents[3] / "notebooks" / "backtest_guide.py"


def _load_guide() -> ModuleType:
    """Import the notebook file by path (it is not part of an installed package)."""
    spec = importlib.util.spec_from_file_location("backtest_guide", GUIDE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def run() -> tuple[Any, dict[str, Any]]:
    """The notebook run once: its cell outputs and the names its cells define."""
    return _load_guide().app.run()


def test_guide_notebook_runs(run: tuple[Any, dict[str, Any]]) -> None:
    """Every cell runs without an error (marimo re-raises a failing cell)."""
    assert run[0], "the notebook produced no output"


def test_sections_are_shown_in_order(run: tuple[Any, dict[str, Any]]) -> None:
    """Sections `## 1.` to `## 9.` appear once each, in order, and reach a cell's output."""
    headings = re.findall(r"^\s*## (\d+\. .+)$", GUIDE.read_text(), flags=re.MULTILINE)
    assert [int(h.split(".")[0]) for h in headings] == list(range(1, 10))
    shown = " ".join(str(getattr(o, "text", "")) for o in run[0])
    assert [h for h in headings if h not in shown] == []


def test_every_figure_comes_from_the_real_backtest(run: tuple[Any, dict[str, Any]]) -> None:
    """The report is the loop's own: every arm and benchmark of the spec ran, and the rows are `performance_rows`'."""
    report = run[1]["REPORT"]
    assert [a.arm for a in report.arms] == [a.name for a in report.spec.arms]
    assert [b.name for b in report.benchmarks] == report.spec.benchmarks
    assert all(a.months for a in report.arms)
    assert report.rows == run[1]["performance_rows"](report.arms, report.benchmarks, report.spec)


def test_arms_cover_the_comparison_set(run: tuple[Any, dict[str, Any]]) -> None:
    """The guide runs an arm for each lever: policy, caps, pooling, blends, three covariance estimators, mu scale and the rolling evidence window."""
    report = run[1]["REPORT"]
    spec = report.spec
    portfolio = {a.name: a.portfolio_overrides for a in spec.arms}
    assert {o.get("cov_estimator") for o in portfolio.values()} >= {None, "single_index", "pca"}
    assert {o.get("mu_scale") for o in portfolio.values()} >= {None, "own_vol"}
    assert {a.blend.weighting for a in spec.arms if a.blend} == {"equal", "ridge", "ic"}
    assert any(o.get("policy") == "top_n_equal" for o in portfolio.values())
    assert any("region_caps" in o for o in portfolio.values())
    assert any(a.candidates and a.candidates.mode == "screen" for a in spec.arms)
    rolling = next(a for a in spec.arms if a.evidence and a.evidence.window == "rolling")
    assert rolling.name in {a.arm for a in report.arms}
    assert rolling.name in {r.series for r in report.rows if r.versus}  # in the Holm family


def test_risk_model_uses_the_real_kernels(run: tuple[Any, dict[str, Any]]) -> None:
    """The three estimators are the kernels' own: shrinkage in [0, 1] and a PCA covariance that is positive definite."""
    names = run[1]
    for shrink in (names["LW_SHRINK"], names["SI_SHRINK"]):
        assert 0.0 <= shrink <= 1.0
    assert min(names["COVS"]["pca"].diagonal()) > 0


def test_report_round_trips_through_storage(run: tuple[Any, dict[str, Any]]) -> None:
    """The report the guide saves and loads back with `backtest.storage` is the same report."""
    assert run[1]["LOADED"] == run[1]["REPORT"]
