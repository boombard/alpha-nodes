"""Trend, volatility and drawdown the price section computes itself (TASK-177); see design/frontend.md, Views (price)."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.metrics import TrendResult
from alpha_nodes.nodes.price_calcs import Drawdown, Trend, Volatility
from alpha_nodes.web.finance.models import SectionStatus
from alpha_nodes.web.finance.price import derived_results, price_section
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
