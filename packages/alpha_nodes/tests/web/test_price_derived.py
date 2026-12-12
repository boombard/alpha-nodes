"""Trend, volatility and drawdown the price section computes itself (TASK-177); see design/frontend.md, Views (price)."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.metrics import TrendResult
from alpha_nodes.nodes.price_calcs import (
    Drawdown,
    Momentum,
    PriceChart,
    TotalReturn,
    Trend,
    Volatility,
)
from alpha_nodes.web.finance.models import SectionStatus
from alpha_nodes.web.finance.price import (
    derived_names,
    derived_results,
    price_section,
    total_return_frame,
)
from lensgraph.charts import LineChart
from lensgraph.node import NodeContext
from lensgraph.types import CandidateRef

OK = SectionStatus(state="ok")
CTX = NodeContext(run_id="view", candidate=CandidateRef(id="X"))


@pytest.fixture
def tr() -> pd.DataFrame:
    """Four years of business-day total-return index with a deterministic wobble."""
    days = pd.bdate_range("2022-01-03", periods=1000)
    level = 1.0 + np.arange(1000) * 0.001 + 0.05 * np.sin(np.arange(1000) / 7.0)
    return pd.DataFrame(
        {"date": days, "close": level, "dividends": 0.0, "tr_index": level, "suspect": False, "currency": "GBP"}
    )


def test_derived_results_compute_from_total_return(tr: pd.DataFrame) -> None:
    got = derived_results(tr, {}, {}, "X")
    assert got["trend"] == Trend().run(CTX, tr)
    assert got["volatility"] == Volatility().run(CTX, tr)
    assert got["drawdown"] == Drawdown().run(CTX, tr)
    assert got["trend"].ma is not None  # type: ignore[attr-defined]


def test_derived_results_include_momentum_and_chart(tr: pd.DataFrame) -> None:
    got = derived_results(tr, {}, {}, "X")
    assert got["momentum"] == Momentum().run(CTX, tr)
    assert got["price_chart"] == PriceChart().run(CTX, tr)


def test_total_return_frame_derives_from_prices_unless_stored(tr: pd.DataFrame) -> None:
    prices = pd.DataFrame(tr[["date", "close", "dividends", "currency"]])
    derived = total_return_frame({"prices": prices}, {}, "X")
    pd.testing.assert_frame_equal(derived, TotalReturn().run(CTX, prices))
    assert total_return_frame({"prices": prices, "total_return": tr}, {}, "X") is tr


def test_derived_names_lists_what_is_not_stored() -> None:
    assert derived_names({"total_return", "trend"}) == ["momentum", "price_chart", "volatility", "drawdown"]
    assert derived_names(set()) == ["total_return", "momentum", "price_chart", "trend", "volatility", "drawdown"]


def test_derived_results_use_run_config_params(tr: pd.DataFrame) -> None:
    default = derived_results(tr, {}, {}, "X")["trend"]
    custom = derived_results(tr, {}, {"trend": {"ma_window": 50}}, "X")["trend"]
    assert custom == Trend(ma_window=50).run(CTX, tr)
    assert custom.ma != default.ma  # type: ignore[attr-defined]


def test_stored_derived_output_wins(tr: pd.DataFrame) -> None:
    stored = Trend().run(CTX, tr).model_copy(update={"ma": 123.0})
    assert isinstance(stored, TrendResult)
    got = derived_results(tr, {"trend": stored}, {}, "X")
    assert got["trend"] is stored
    assert got["volatility"] == Volatility().run(CTX, tr)


def test_price_section_ok_without_trend_nodes(tr: pd.DataFrame) -> None:
    from alpha_nodes.metrics import MomentumResult

    window = {"bars": 10, "start": date(2026, 1, 1), "end": date(2026, 1, 12), "suspect_bars": 0, "currency": "GBP"}
    outputs = {
        "price_chart": LineChart(title="P", x=[date(2026, 1, 1)], series={"close": [1.0]}, y_label="p"),
        "total_return": tr,
        "momentum": MomentumResult(**window, total_return=0.1),
    }
    section = price_section(outputs, OK, SectionStatus(state="not_fetched"), {}, {}, node_params={}, candidate="X")
    prefixes = {f.key.split(".")[0] for f in section.facts}
    assert {"momentum", "trend", "volatility", "drawdown"} <= prefixes
    assert "trend.pct_above_ma" in {f.key for f in section.facts}


def test_price_section_marks_derived_facts_and_leaves_stored_ones_plain(tr: pd.DataFrame) -> None:
    status = SectionStatus(state="ok", derived=["momentum", "price_chart"])
    section = price_section({"total_return": tr}, status, SectionStatus(state="not_fetched"), {}, {}, candidate="X")
    by_key = {f.key: f for f in section.facts}
    assert by_key["momentum.total_return"].status.derived == ["momentum"]
    assert by_key["trend.pct_above_ma"].status.derived == []
    assert section.status.derived == ["momentum", "price_chart"]
    assert len(section.charts) == 2


def test_price_section_builds_from_prices_alone(tr: pd.DataFrame) -> None:
    prices = pd.DataFrame(tr[["date", "close", "dividends", "currency"]])
    status = SectionStatus(state="ok", derived=derived_names(set()))
    section = price_section({"prices": prices}, status, SectionStatus(state="not_fetched"), {}, {}, candidate="X")
    assert section.status.state == "ok" and len(section.charts) == 2 and section.facts


def test_price_section_fails_when_a_node_cannot_be_computed(tr: pd.DataFrame) -> None:
    broken = tr.drop(columns="tr_index")  # a stored frame the nodes cannot read
    status = SectionStatus(state="ok", derived=derived_names({"total_return"}))
    section = price_section({"total_return": broken}, status, SectionStatus(state="not_fetched"), {}, {}, candidate="X")
    assert section.status.state == "failed" and section.status.error
    assert section.charts == [] and section.facts == []
