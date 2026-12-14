"""Tests of the execution guide notebook (notebooks/execution_guide.py)."""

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

pytestmark = pytest.mark.e2e  # runs the notebook

GUIDE = Path(__file__).resolve().parents[3] / "notebooks" / "execution_guide.py"


def _load_guide() -> ModuleType:
    """Import the notebook file by path (it is not part of an installed package)."""
    spec = importlib.util.spec_from_file_location("execution_guide", GUIDE)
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
    """Sections `## 1.` to `## 4.` appear once each, in order, and reach a cell's output."""
    headings = re.findall(r"^\s*## (\d+\. .+)$", GUIDE.read_text(), flags=re.MULTILINE)
    assert [int(h.split(".")[0]) for h in headings] == [1, 2, 3, 4]
    shown = " ".join(str(getattr(o, "text", "")) for o in run[0])
    assert [h for h in headings if h not in shown] == []


def test_ticket_matches_the_rules(run: tuple[Any, dict[str, Any]]) -> None:
    """The demo ticket lists sells first, shows GB in pence, and worst-case cash is below cash left."""
    ticket = run[1]["TICKET"]
    assert [o.side for o in ticket.orders] == sorted(
        (o.side for o in ticket.orders), key=lambda s: s != "sell"
    )
    assert {o.display_unit for o in ticket.orders if o.symbol.endswith(".L")} == {"GBp"}
    assert ticket.worst_case_cash_base < ticket.cash_left_base
