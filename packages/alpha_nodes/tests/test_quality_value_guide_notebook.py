"""Tests of the quality_value guide notebook (notebooks/quality_value_guide.py)."""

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

from alpha_nodes.lenses.quality_value import DILUTION_THRESHOLD
from alpha_nodes.metrics import (
    BalanceSheetResult,
    CapitalReturnsResult,
    CashGenerationResult,
    FundamentalTrendResult,
    ProfitabilityResult,
    ValuationResult,
)
from alpha_nodes.peers import FUNDAMENTAL_PEER_FIELDS

REPO = Path(__file__).resolve().parents[3]
GUIDE = REPO / "notebooks" / "quality_value_guide.py"
PROMPT = (
    Path(__file__).resolve().parents[1] / "src" / "alpha_nodes" / "prompts" / "quality_value.md.j2"
)
RESULT_MODELS = {
    "profitability": ProfitabilityResult,
    "capital_returns": CapitalReturnsResult,
    "balance_sheet": BalanceSheetResult,
    "cash_generation": CashGenerationResult,
    "fundamental_trend": FundamentalTrendResult,
    "valuation": ValuationResult,
}
KERNEL_NAMES = {
    "safe_ratio", "guarded_ratio", "guarded_sum_ratio", "owner_earnings", "median_tail", "cagr",
    "capitalised_value", "invested_capital", "incremental_return", "mean_std",
    "coefficient_of_variation", "percentile_among", "quartile_of",
}  # fmt: skip
"""Names of the lens's kernels: the guide must import them, never define its own."""


def _load_guide() -> ModuleType:
    """Import the notebook file by path (it is not part of an installed package)."""
    spec = importlib.util.spec_from_file_location("quality_value_guide", GUIDE)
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


def test_every_section_is_shown_in_order(run: tuple[Any, dict[str, Any]]) -> None:
    """Sections `## 1.` to `## 13.` appear once each, in order, and each heading reaches a cell's output."""
    headings = re.findall(r"^\s*## (\d+\. .+)$", GUIDE.read_text(), flags=re.MULTILINE)
    assert [int(h.split(".")[0]) for h in headings] == list(range(1, 14))
    shown = " ".join(str(getattr(o, "text", "")) for o in run[0])
    assert [h for h in headings if h not in shown] == []


def test_guide_uses_lens_kernels() -> None:
    """The guide imports the lens's kernels and re-implements none of them."""
    source = GUIDE.read_text()
    assert "from alpha_nodes.kernels.fundamentals import" in source
    assert "from alpha_nodes.kernels.cross_section import" in source
    defined = set(re.findall(r"^\s*def (\w+)\(", source, flags=re.MULTILINE))
    assert not defined & KERNEL_NAMES, defined & KERNEL_NAMES


def test_computed_fields_are_result_model_fields(run: tuple[Any, dict[str, Any]]) -> None:
    """Every field the guide computes is a field of a calc node's result model (it teaches no invented name)."""
    model_fields = {f for m in RESULT_MODELS.values() for f in m.model_fields}
    computed = set(next(iter(run[1]["FIELDS"].values())))
    assert computed <= model_fields, computed - model_fields


def test_glossary_ids_exist(run: tuple[Any, dict[str, Any]]) -> None:
    """Each glossary id names a real result-model field or a `<field>_rank` input, and every ranked field is listed."""
    ids = [f for term in run[1]["GLOSSARY"] for f in term.fields]
    for fid in ids:
        if fid.endswith("_rank"):
            assert fid.removesuffix("_rank") in FUNDAMENTAL_PEER_FIELDS, fid
        else:
            node, field = fid.split(".")
            assert field in RESULT_MODELS[node].model_fields, fid
    assert {f"{f}_rank" for f in FUNDAMENTAL_PEER_FIELDS} <= set(ids)


def _prompt_number(prompt: str, pattern: str) -> float:
    """The number captured by `pattern` in the lens prompt (fails if the prompt no longer says it)."""
    match = re.search(pattern, prompt)
    assert match, pattern
    return float(match[1])


def test_flag_thresholds_match_the_prompt(run: tuple[Any, dict[str, Any]]) -> None:
    """The guide's flag triggers are the ones the lens prompt states (the lens code, for computed `dilution`)."""
    prompt, defs = PROMPT.read_text(), run[1]
    assert _prompt_number(prompt, r"`interest_cover` below (\d+)") == defs["HIGH_LEVERAGE_COVER"]
    assert defs["DILUTION_CAGR"] == DILUTION_THRESHOLD
    assert _prompt_number(prompt, r"`loss_years` of (\d+)") == defs["LOSS_YEARS_MIN"]
    assert _prompt_number(prompt, r"`fcf_conversion` below ([\d.]+)") == defs["LOW_CONVERSION"]


def test_steady_and_cyclical_companies_differ_as_taught(run: tuple[Any, dict[str, Any]]) -> None:
    """The two example companies show what the prose says: one raises no flag, the other raises four."""
    defs = run[1]
    steady, cyclical = (defs["FIELDS"][n] for n in ("Steady Co", "Cyclical Co"))
    args = ("interest_cover", "share_count_cagr", "loss_years", "fcf_conversion")
    assert defs["raised_flags"](*(steady[a] for a in args)) == []
    assert defs["raised_flags"](*(cyclical[a] for a in args)) == [
        "high_leverage", "dilution", "inconsistent_earnings", "low_cash_conversion",
    ]  # fmt: skip
