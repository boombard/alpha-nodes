"""Price section facts for the peer-rank nodes (TASK-171); see design/frontend.md, Views (price)."""

from datetime import date

import pandas as pd
import pytest
from alpha_nodes.metrics import DrawdownResult, MomentumResult, TrendResult, VolatilityResult
from alpha_nodes.peers import PeerRankResult, RiskProfileResult
from alpha_nodes.web.finance.models import SectionStatus
from alpha_nodes.web.finance.price import price_section
from lensgraph.charts import LineChart

OK = SectionStatus(state="ok")
WINDOW = {"bars": 10, "start": date(2026, 1, 1), "end": date(2026, 1, 12), "suspect_bars": 0, "currency": "GBP"}


@pytest.fixture
def base_outputs() -> dict[str, object]:
    """The outputs of the six price nodes, as an old run (before the peer nodes) stored them."""
    days = pd.to_datetime(["2026-01-01", "2026-01-02"])
    return {
        "price_chart": LineChart(title="Price", x=[d.date() for d in days], series={"close": [1.0, 2.0]}, y_label="p"),
        "total_return": pd.DataFrame({"date": days, "tr_index": [1.0, 1.1]}),
        "momentum": MomentumResult(**WINDOW, total_return=0.1),
        "trend": TrendResult(**WINDOW, tr_index=1.1, ma=1.0, pct_above_ma=0.1, ma_slope=0.0),
        "volatility": VolatilityResult(**WINDOW, annualised=0.2),
        "drawdown": DrawdownResult(**WINDOW, max_drawdown=0.1, peak_date=None, trough_date=None),
    }


@pytest.fixture
def peer_outputs() -> dict[str, object]:
    return {
        "momentum_rank": PeerRankResult(
            field="mom_12_1", percentile=0.8, quartile=4, peer_count=40, peer_set="GB", fallback=False
        ),
        "risk_profile": RiskProfileResult(
            volatility_pct=0.9, drawdown_pct=0.4, level="high", peer_count=40, peer_set="GB", fallback=False
        ),
    }


def facts_of(outputs: dict[str, object], prefix: str) -> dict[str, object]:
    section = price_section(outputs, OK, SectionStatus(state="not_fetched"), {}, {})
    return {f.key: f.raw for f in section.facts if f.key.startswith(prefix)}


def test_price_facts_include_momentum_rank(base_outputs: dict[str, object], peer_outputs: dict[str, object]) -> None:
    facts = facts_of(base_outputs | peer_outputs, "momentum_rank.")
    assert facts == {
        "momentum_rank.percentile": 0.8,
        "momentum_rank.quartile": 4,
        "momentum_rank.peer_count": 40,
        "momentum_rank.peer_set": "GB",
        "momentum_rank.fallback": False,
    }


def test_price_facts_include_risk_profile(base_outputs: dict[str, object], peer_outputs: dict[str, object]) -> None:
    facts = facts_of(base_outputs | peer_outputs, "risk_profile.")
    assert facts == {
        "risk_profile.volatility_pct": 0.9,
        "risk_profile.drawdown_pct": 0.4,
        "risk_profile.level": "high",
        "risk_profile.peer_count": 40,
        "risk_profile.peer_set": "GB",
        "risk_profile.fallback": False,
    }


def test_price_section_without_peer_nodes(base_outputs: dict[str, object]) -> None:
    section = price_section(base_outputs, OK, SectionStatus(state="not_fetched"), {}, {})
    assert section.status.state == "ok"
    assert {f.key.split(".")[0] for f in section.facts} == {"momentum", "trend", "volatility", "drawdown"}
