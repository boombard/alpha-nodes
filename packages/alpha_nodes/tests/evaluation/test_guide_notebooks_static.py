"""Static checks of the guide notebooks (`notebooks/*.py`): section order and kernel reuse, read from the source.

The notebooks are executed in the `e2e` modules `test_*guide_notebook.py`; nothing runs here.
"""

import re
from pathlib import Path

NOTEBOOKS = Path(__file__).resolve().parents[4] / "notebooks"
SIGNAL_LAB_GUIDE = NOTEBOOKS / "signal_lab_guide.py"
PORTFOLIO_GUIDE = NOTEBOOKS / "portfolio_guide.py"
QUALITY_VALUE_GUIDE = NOTEBOOKS / "quality_value_guide.py"

LAB_KERNEL_NAMES = {
    "rank_ic", "peer_percentile", "forward_returns", "bucket_of", "bucket_means", "present_mean",
    "naive_t", "newey_west_t", "ewc_t", "ewc_p", "ewc_dof", "llsw_nw_lag", "nw_fixed_b_null",
    "nw_fixed_b_p", "nw_fixed_b_crit", "tstats", "tier", "evaluate_signal",
    "evaluate_profile", "render_text",
}  # fmt: skip
"""Names of lab functions: the signal lab guide must import them, never define its own."""

KERNEL_NAMES = {
    "safe_ratio", "guarded_ratio", "guarded_sum_ratio", "owner_earnings", "median_tail", "cagr",
    "capitalised_value", "invested_capital", "incremental_return", "mean_std",
    "coefficient_of_variation", "percentile_among", "quartile_of",
}  # fmt: skip
"""Names of the quality_value lens's kernels: its guide must import them, never define its own."""


def test_signal_lab_guide_has_the_twelve_sections_in_order() -> None:
    """Section headings `## 1.` to `## 12.` appear once each, in order."""
    numbers = [
        int(m) for m in re.findall(r"^\s*## (\d+)\. ", SIGNAL_LAB_GUIDE.read_text(), flags=re.MULTILINE)
    ]
    assert numbers == list(range(1, 13))


def test_signal_lab_guide_uses_lab_kernels() -> None:
    """The guide imports the lab's kernels and evaluation code and re-implements none of them."""
    source = SIGNAL_LAB_GUIDE.read_text()
    assert "from alpha_nodes.kernels.inference import" in source
    assert "from alpha_nodes.kernels.cross_section import" in source
    assert "from alpha_nodes.evaluation" in source
    defined = set(re.findall(r"^\s*def (\w+)\(", source, flags=re.MULTILINE))
    assert not defined & LAB_KERNEL_NAMES, defined & LAB_KERNEL_NAMES


def test_portfolio_guide_has_the_twelve_sections_in_order() -> None:
    """Section headings `## 1.` to `## 12.` appear once each, in order."""
    numbers = [
        int(m) for m in re.findall(r"^\s*## (\d+)\. ", PORTFOLIO_GUIDE.read_text(), flags=re.MULTILINE)
    ]
    assert numbers == list(range(1, 13))


def test_portfolio_guide_uses_repo_kernels_and_no_banned_constructs() -> None:
    """The guide imports the repo's kernels, adds no dataclass/TypedDict/NamedTuple, needs no network."""
    source = PORTFOLIO_GUIDE.read_text()
    assert "from alpha_nodes.kernels.cross_section import" in source
    assert "from alpha_nodes.kernels.risk import" in source
    assert not re.search(r"@dataclass|TypedDict|NamedTuple", source)
    assert not re.search(
        r"^\s*def (peer_percentile|realised_volatility|max_drawdown)\(", source, re.MULTILINE
    )
    assert "requests" not in source and "urllib" not in source


def test_portfolio_guide_does_not_call_volatility_a_non_return_signal() -> None:
    """The withdrawn 2026-12-08 rule ("volatility is a risk input, not a return signal") must not reappear."""
    text = " ".join(PORTFOLIO_GUIDE.read_text().lower().split())
    assert "risk input, not a return signal" not in text
    assert "2026-12-08" not in text


def test_quality_value_guide_uses_lens_kernels() -> None:
    """The guide imports the lens's kernels and re-implements none of them."""
    source = QUALITY_VALUE_GUIDE.read_text()
    assert "from alpha_nodes.kernels.fundamentals import" in source
    assert "from alpha_nodes.kernels.cross_section import" in source
    defined = set(re.findall(r"^\s*def (\w+)\(", source, flags=re.MULTILINE))
    assert not defined & KERNEL_NAMES, defined & KERNEL_NAMES
