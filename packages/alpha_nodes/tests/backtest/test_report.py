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
