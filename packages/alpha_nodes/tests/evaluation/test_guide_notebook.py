"""Tests of the signal lab guide notebook (notebooks/signal_lab_guide.py, TASK-153)."""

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

GUIDE = Path(__file__).resolve().parents[4] / "notebooks" / "signal_lab_guide.py"

LAB_KERNEL_NAMES = {
    "rank_ic", "peer_percentile", "forward_returns", "bucket_of", "bucket_means", "present_mean",
    "naive_t", "newey_west_t", "ewc_t", "ewc_p", "ewc_dof", "llsw_nw_lag", "nw_fixed_b_null",
    "nw_fixed_b_p", "nw_fixed_b_crit", "tstats", "tier", "family_size", "evaluate_signal",
    "evaluate_profile", "render_text",
}  # fmt: skip
"""Names of lab functions: the guide must import them, never define its own."""


def _load_guide() -> ModuleType:
    """Import the notebook file by path (it is not part of an installed package)."""
    spec = importlib.util.spec_from_file_location("signal_lab_guide", GUIDE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_guide_notebook_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every cell runs in fast mode without an error (marimo re-raises a failing cell)."""
    monkeypatch.setenv("SIGNAL_LAB_GUIDE_FAST", "1")
    outputs, _defs = _load_guide().app.run()
    assert outputs, "the notebook produced no output"


def test_every_section_is_shown(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each section's heading reaches a cell's displayed output (a cell shows only its last expression)."""
    monkeypatch.setenv("SIGNAL_LAB_GUIDE_FAST", "1")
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


def test_guide_uses_lab_kernels() -> None:
    """The guide imports the lab's kernels and evaluation code and re-implements none of them."""
    source = GUIDE.read_text()
    assert "from alpha_nodes.kernels.inference import" in source
    assert "from alpha_nodes.kernels.cross_section import" in source
    assert "from alpha_nodes.evaluation" in source
    defined = set(re.findall(r"^\s*def (\w+)\(", source, flags=re.MULTILINE))
    assert not defined & LAB_KERNEL_NAMES, defined & LAB_KERNEL_NAMES
