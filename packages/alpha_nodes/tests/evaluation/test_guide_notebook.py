"""Tests of the signal lab guide notebook (notebooks/signal_lab_guide.py, TASK-153)."""

import importlib.util
import re
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

marimo = pytest.importorskip(
    "marimo", reason="marimo is in the `notebooks` group: uv sync --group notebooks"
)
pytest.importorskip(
    "altair", reason="altair is in the `notebooks` group: uv sync --group notebooks"
)

pytestmark = pytest.mark.e2e  # runs the notebook

GUIDE = Path(__file__).resolve().parents[4] / "notebooks" / "signal_lab_guide.py"


def _load_guide() -> ModuleType:
    """Import the notebook file by path (it is not part of an installed package)."""
    spec = importlib.util.spec_from_file_location("signal_lab_guide", GUIDE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def outputs() -> list[Any]:
    """The notebook run once in fast mode: the outputs of its cells."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("SIGNAL_LAB_GUIDE_FAST", "1")
        out, _defs = _load_guide().app.run()
    return out


def test_guide_notebook_runs(outputs: list[Any]) -> None:
    """Every cell runs in fast mode without an error (marimo re-raises a failing cell)."""
    assert outputs, "the notebook produced no output"


def test_every_section_is_shown(outputs: list[Any]) -> None:
    """Each section's heading reaches a cell's displayed output (a cell shows only its last expression)."""
    shown = " ".join(str(getattr(o, "text", "")) for o in outputs)
    headings = re.findall(r"^\s*## (\d+\. .+)$", GUIDE.read_text(), flags=re.MULTILINE)
    assert len(headings) == 12
    missing = [h for h in headings if h not in shown]
    assert not missing, missing
