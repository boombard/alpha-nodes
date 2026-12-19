"""Tests for the backtest text report."""

import pytest
from alpha_nodes.backtest.models import BacktestReport
from alpha_nodes.backtest.report import render_text

BIAS_LINES = {
    "survivorship": "Survivorship: universes are current listings",
    "market cap": "look-ahead in selection",
    "price only": "fundamental signals are not backtested",
    "no AI gate": "no AI gate: candidates are the top names by composite",
    "whole shares": "Whole shares are ignored",
    "cost source": "prior:toy",
    "benchmarks": "Benchmarks are gross of costs",
}


@pytest.fixture
def text(report: BacktestReport) -> str:
    return render_text(report)


def test_header_states_period_markets_arms_and_tests(text: str):
    head = text.split("Biases and assumptions")[0]
    assert "2010-01-29" in head and "2010-02-26" in head
    assert "2 months" in head
    assert "GB" in head
    assert "base" in head and "screen_equal" in head
    assert "tests" in head


def test_performance_table_has_one_line_per_row(text: str):
    assert "series" in text and "ann ret" in text and "sharpe" in text
    assert "base" in text and "vs screen_equal" in text


def test_notes_count_per_arm(report: BacktestReport):
    assert "notes: base 0" in render_text(report)


@pytest.mark.parametrize("line", BIAS_LINES.values(), ids=BIAS_LINES.keys())
def test_report_states_biases(text: str, line: str):
    assert "Biases and assumptions" in text
    assert line in text


def test_biases_block_is_present_for_any_report(report: BacktestReport):
    bare = report.model_copy(update={"rows": [], "coverage": [], "notes": []})
    assert "Biases and assumptions" in render_text(bare)


def test_arm_vs_base_rows_in_text_and_frame(report: BacktestReport):
    arm_row = report.rows[0].model_copy(
        update={
            "series": "tight", "versus": "base", "family": "arm", "active_mean": 0.004,
            "active_t": 2.5, "active_p": 0.01, "active_nu": 5, "holm_p": 0.02, "tier": "exploratory",
        }
    )  # fmt: skip
    with_arm = report.model_copy(update={"rows": [*report.rows, arm_row]})
    text = render_text(with_arm)
    assert "tight vs base" in text
    assert "arm-vs-base" in text.split("Biases and assumptions")[0]
    frame = with_arm.performance_frame()
    assert list(frame["family"]) == ["benchmark", "arm"]
    assert frame.loc[1, "holm_p"] == pytest.approx(0.02)
