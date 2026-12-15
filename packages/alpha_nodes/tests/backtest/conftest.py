"""Shared builders for the backtest model tests."""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from alpha_nodes.backtest.models import (
    ArmSeries,
    ArmSpec,
    BacktestMarket,
    BacktestReport,
    BacktestSpec,
    BenchmarkSeries,
    CandidateSpec,
    CoverageSummary,
    EvidenceSpec,
    MonthRecord,
    PerformanceRow,
    SymbolInfo,
)
from alpha_nodes.portfolio.models import BlendSpec, CostModel, PortfolioSpec, SignalSpec


@pytest.fixture
def portfolio_spec() -> PortfolioSpec:
    cost = CostModel(
        buy_bps={"GB": 50.0}, sell_bps={"GB": 10.0}, flat_fee={"GB": 5.0}, source="prior:toy"
    )
    return PortfolioSpec(cost=cost)


@pytest.fixture
def spec(portfolio_spec: PortfolioSpec) -> BacktestSpec:
    return BacktestSpec(
        markets=[BacktestMarket(name="GB", calendar_mic="XLON", symbols=["AAA.L", "BBB.L"])],
        history_start=date(2005, 1, 1),
        start=date(2010, 1, 1),
        signals=[SignalSpec(signal_id="mom", source="peer_distribution", field="mom_12_1")],
        min_peers=5,
        evidence=EvidenceSpec(),
        blend=BlendSpec(),
        candidates=CandidateSpec(mode="quota", per_region={"Europe": 24}),
        portfolio=portfolio_spec,
        arms=[
            ArmSpec(name="base"),
            ArmSpec(name="tight", portfolio_overrides={"max_weight": 0.07}),
        ],
    )


def month(formation: date, net: float, **kw) -> MonthRecord:
    base: dict[str, Any] = {
        "formation_date": formation, "weights": {"AAA.L": 0.6}, "previous_weights": {"AAA.L": 0.5, "BBB.L": 0.1},
        "candidates": {"AAA.L": 0.9, "BBB.L": 0.2}, "cash": 0.4, "n_candidates": 2, "buy_turnover": 0.1,
        "sell_turnover": 0.1, "cost": 0.001, "gross_return": net + 0.001, "net_return": net, "binding": ["max_weight"],
        "solver_status": "optimal",
    }  # fmt: skip
    return MonthRecord(**{**base, **kw})


@pytest.fixture
def report(spec: BacktestSpec) -> BacktestReport:
    arm = spec.resolved(spec.arms[0])
    series = ArmSeries(
        arm="base", blend=arm[0], candidates=arm[1], portfolio=arm[2],
        months=[month(date(2010, 1, 29), 0.10), month(date(2010, 2, 26), -0.05)],
    )  # fmt: skip
    return BacktestReport(
        config_name="demo", spec=spec, created_at=datetime(2026, 12, 15, 12, tzinfo=UTC), arms=[series],
        benchmarks=[BenchmarkSeries(name="screen_equal", dates=[date(2010, 1, 29), date(2010, 2, 26)], returns=[0.02, 0.01])],
        rows=[PerformanceRow(
            series="base", versus="screen_equal", months=2, ann_return=0.1, ann_vol=0.2, sharpe=None,
            max_drawdown=-0.05, ann_turnover=1.0, ann_cost=0.01, active_mean=None, active_t=None,
            active_p=None, active_nu=None, holm_p=None, tier=None,
        )],
        symbols={
            "AAA.L": SymbolInfo(listing_country="GB", region="Europe", sector="Energy", currency="GBP", market="GB"),
            "BBB.L": SymbolInfo(listing_country="GB", region="Europe", sector=None, currency="GBP", market="GB"),
        },
        coverage=[CoverageSummary(market="GB", members=2, excluded={"no_prices": 0}, late_starts=0)],
        notes=["survivorship"],
    )  # fmt: skip
