"""Tests of the portfolio construction guide notebook (notebooks/portfolio_guide.py)."""

import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest

marimo = pytest.importorskip(
    "marimo", reason="marimo is in the `notebooks` group: uv sync --group notebooks"
)
pytest.importorskip(
    "altair", reason="altair is in the `notebooks` group: uv sync --group notebooks"
)

GUIDE = Path(__file__).resolve().parents[4] / "notebooks" / "portfolio_guide.py"


def _load_guide() -> ModuleType:
    """Import the notebook file by path (it is not part of an installed package)."""
    spec = importlib.util.spec_from_file_location("portfolio_guide", GUIDE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_guide_notebook_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every cell runs in fast mode without an error (marimo re-raises a failing cell)."""
    monkeypatch.setenv("PORTFOLIO_GUIDE_FAST", "1")
    outputs, _defs = _load_guide().app.run()
    assert outputs, "the notebook produced no output"


def test_every_section_is_shown(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each section's heading reaches a cell's displayed output (a cell shows only its last expression)."""
    monkeypatch.setenv("PORTFOLIO_GUIDE_FAST", "1")
    outputs, _defs = _load_guide().app.run()
    shown = " ".join(str(getattr(o, "text", "")) for o in outputs)
    headings = re.findall(r"^\s*## (\d+\. .+)$", GUIDE.read_text(), flags=re.MULTILINE)
    assert len(headings) == 12
    missing = [h for h in headings if h not in shown]
    assert not missing, missing


def test_guide_has_the_twelve_sections_in_order() -> None:
    """Section headings `## 1.` to `## 12.` appear once each, in order."""
    numbers = [
        int(m) for m in re.findall(r"^\s*## (\d+)\. ", GUIDE.read_text(), flags=re.MULTILINE)
    ]
    assert numbers == list(range(1, 13))


def test_guide_uses_repo_kernels_and_no_banned_constructs() -> None:
    """The guide imports the repo's kernels, adds no dataclass/TypedDict/NamedTuple, needs no network."""
    source = GUIDE.read_text()
    assert "from alpha_nodes.kernels.cross_section import" in source
    assert "from alpha_nodes.kernels.risk import" in source
    assert not re.search(r"@dataclass|TypedDict|NamedTuple", source)
    assert not re.search(
        r"^\s*def (peer_percentile|realised_volatility|max_drawdown)\(", source, re.MULTILINE
    )
    assert "requests" not in source and "urllib" not in source


def test_guide_does_not_call_volatility_a_non_return_signal() -> None:
    """The withdrawn 2026-12-08 rule ("volatility is a risk input, not a return signal") must not reappear."""
    text = " ".join(GUIDE.read_text().lower().split())
    assert "risk input, not a return signal" not in text
    assert "2026-12-08" not in text
