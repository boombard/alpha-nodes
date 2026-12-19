"""Tests for the backtest performance metrics and the Holm tiers across arm x benchmark rows."""

from datetime import date
from typing import get_args

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.backtest.metrics import coverage_summary, performance, performance_rows
from alpha_nodes.backtest.models import ArmSeries, BacktestSpec, BenchmarkSeries, Tier
from alpha_nodes.evaluation.metrics import tstats
from alpha_nodes.evaluation.models import PanelCoverage, PanelExclusion
from alpha_nodes.evaluation.report import P_T3, holm_adjusted
from alpha_nodes.evaluation.report import Tier as LabTier

from .conftest import month


def _dates(n: int, start: int = 0) -> list[date]:
    """`n` month-end-ish dates, one per month from 2010-01 plus `start` months."""
    return [d.date() for d in pd.date_range("2010-01-31", periods=start + n, freq="ME")[start:]]


def _arm(spec: BacktestSpec, name: str, returns: list[float], start: int = 0) -> ArmSeries:
    blend, candidates, portfolio = spec.resolved(spec.arms[0])
    return ArmSeries(
        arm=name, blend=blend, candidates=candidates, portfolio=portfolio,
        months=[month(d, r) for d, r in zip(_dates(len(returns), start), returns, strict=True)],
    )  # fmt: skip


def _bench(name: str, returns: list[float], start: int = 0) -> BenchmarkSeries:
    return BenchmarkSeries(name=name, dates=_dates(len(returns), start), returns=returns)


def test_annualised_return_geometric():
    row = performance("a", [0.10, -0.10, 0.05, 0.02])
    growth = 1.10 * 0.90 * 1.05 * 1.02
    assert row.months == 4
    assert row.ann_return == pytest.approx(growth ** (12 / 4) - 1)
    assert row.ann_vol == pytest.approx(np.std([0.10, -0.10, 0.05, 0.02], ddof=1) * np.sqrt(12))


def test_sharpe_over_cash_rate():
    r = [0.02, 0.01, 0.03, 0.00, 0.02]
    cash_monthly = 1.06 ** (1 / 12) - 1
    expected = (np.mean(r) - cash_monthly) * 12 / (np.std(r, ddof=1) * np.sqrt(12))
    assert performance("a", r, cash_rate_annual=0.06).sharpe == pytest.approx(expected)
    assert performance("a", r).sharpe > performance("a", r, cash_rate_annual=0.06).sharpe  # type: ignore[operator]


def test_max_drawdown_of_nav():
    # NAV 1 -> 1.2 -> 0.96 -> 1.056: peak 1.2, trough 0.96
    row = performance("a", [0.2, -0.2, 0.1])
    assert row.max_drawdown == pytest.approx(0.96 / 1.2 - 1)
    assert performance("a", [-0.1, 0.05]).max_drawdown == pytest.approx(-0.1)  # first month counts


def test_turnover_and_cost_are_annualised_means():
    row = performance("a", [0.01, 0.02], turnover=[0.1, 0.3], costs=[0.001, 0.003])
    assert row.ann_turnover == pytest.approx(0.2 * 12)
    assert row.ann_cost == pytest.approx(0.002 * 12)
    bare = performance("a", [0.01, 0.02])
    assert bare.ann_turnover is None and bare.ann_cost is None and bare.versus is None


def test_active_matches_tstats_of_the_difference():
    r = [0.03, -0.01, 0.02, 0.04, -0.02, 0.01, 0.00, 0.03]
    b = [0.01, 0.00, 0.01, 0.02, -0.01, 0.02, 0.01, 0.01]
    row = performance("a", r, versus=("b", b))
    expected = tstats(pd.Series(np.array(r) - np.array(b)), horizon=1)
    assert row.versus == "b"
    assert row.active_mean == pytest.approx(expected.mean)
    assert row.active_t == pytest.approx(expected.t_ewc)
    assert row.active_p == pytest.approx(expected.p_ewc)
    assert row.active_nu == expected.ewc_dof


def test_unequal_lengths_rejected():
    with pytest.raises(ValueError, match="same length"):
        performance("a", [0.01, 0.02], versus=("b", [0.01]))


def test_constant_series_has_undefined_t():
    row = performance("a", [0.01] * 12, versus=("b", [0.0] * 12))
    assert row.active_mean == pytest.approx(0.01)
    assert row.active_t is None and row.active_p is None
    assert row.sharpe is None  # zero volatility


def test_active_uses_common_dates(spec: BacktestSpec):
    arm_returns = [0.02, 0.01, -0.01, 0.03, 0.02, 0.00, 0.01, 0.02]
    bench_returns = [0.5, 0.5] + [0.01, 0.00, 0.01, 0.02, 0.01, 0.00]  # arm starts two months later
    rows = performance_rows(
        [_arm(spec, "a", arm_returns, start=2)], [_bench("b", bench_returns)], spec
    )
    versus = next(r for r in rows if r.series == "a" and r.versus == "b")
    arm_part, bench_part = arm_returns[:6], bench_returns[2:]
    expected = tstats(pd.Series(np.array(arm_part) - np.array(bench_part)), horizon=1)
    assert versus.months == 6
    assert versus.active_mean == pytest.approx(expected.mean)
    assert versus.active_t == pytest.approx(expected.t_ewc)


def test_rows_cover_arms_alone_and_against_each_benchmark(spec: BacktestSpec):
    arms = [_arm(spec, "a", [0.01, 0.02, 0.0, 0.01]), _arm(spec, "c", [0.0, 0.01, 0.02, 0.01])]
    benches = [_bench("b1", [0.0, 0.01, 0.0, 0.0]), _bench("b2", [0.01, 0.0, 0.01, 0.0])]
    rows = performance_rows(arms, benches, spec)
    keys = [(r.series, r.versus) for r in rows]
    assert keys == [
        ("a", None), ("a", "b1"), ("a", "b2"), ("c", None), ("c", "b1"), ("c", "b2"), ("b1", None), ("b2", None),
    ]  # fmt: skip
    alone = rows[0]
    assert alone.ann_turnover == pytest.approx(0.1 * 12)  # fixture month: buy 0.1, sell 0.1
    assert alone.ann_cost == pytest.approx(0.001 * 12)
    assert alone.holm_p is None and alone.tier is None
    assert rows[-1].ann_turnover is None  # benchmarks carry no turnover


def test_holm_over_arm_benchmark_rows(spec: BacktestSpec):
    rng = np.random.default_rng(7)
    bench = rng.normal(0.005, 0.02, 60)
    arms = [
        _arm(spec, name, list(bench + rng.normal(edge, 0.01, 60)))
        for name, edge in (("strong", 0.02), ("mild", 0.004), ("none", 0.0))
    ]
    rows = performance_rows(arms, [_bench("b", list(bench))], spec)
    versus = [r for r in rows if r.versus is not None]
    ps = [r.active_p for r in versus]
    assert all(p is not None for p in ps)
    adjusted = holm_adjusted([p for p in ps if p is not None])
    assert sorted(r.holm_p for r in versus if r.holm_p is not None) == pytest.approx(adjusted)
    strong = next(r for r in versus if r.series == "strong")
    assert strong.active_p is not None and strong.active_p < P_T3
    assert strong.tier == "strong"
    assert next(r for r in versus if r.series == "none").tier == "exploratory"


def _arms_vs_base(spec: BacktestSpec) -> tuple[list[ArmSeries], np.ndarray]:
    rng = np.random.default_rng(11)
    base = rng.normal(0.005, 0.02, 48)
    arms = [_arm(spec, "base", list(base))] + [
        _arm(spec, name, list(base + rng.normal(edge, 0.01, 48)))
        for name, edge in (("strong", 0.02), ("mild", 0.004), ("none", 0.0))
    ]
    return arms, base


def test_arm_vs_base_rows_follow_each_arm(spec: BacktestSpec):
    arms, _ = _arms_vs_base(spec)
    rows = performance_rows(arms, [_bench("b", [0.0] * 48)], spec)
    keys = [(r.series, r.versus) for r in rows if r.series != "b"]
    assert keys == [
        ("base", None), ("base", "b"),
        ("strong", None), ("strong", "b"), ("strong", "base"),
        ("mild", None), ("mild", "b"), ("mild", "base"),
        ("none", None), ("none", "b"), ("none", "base"),
    ]  # fmt: skip
    assert {r.family for r in rows if r.versus == "base"} == {"arm"}
    assert {r.family for r in rows if r.versus == "b"} == {"benchmark"}


def test_arm_vs_base_matches_tstats_of_the_difference(spec: BacktestSpec):
    arms, base = _arms_vs_base(spec)
    rows = performance_rows(arms, [], spec)
    strong = next(a for a in arms if a.arm == "strong")
    diff = np.array([m.net_return for m in strong.months]) - base
    expected = tstats(pd.Series(diff), horizon=1)
    row = next(r for r in rows if (r.series, r.versus) == ("strong", "base"))
    assert row.active_mean == pytest.approx(expected.mean)
    assert row.active_t == pytest.approx(expected.t_ewc)
    assert row.active_p == pytest.approx(expected.p_ewc)


def test_arm_vs_base_holm_maps_back_to_the_arms_and_is_its_own_family(spec: BacktestSpec):
    arms, _ = _arms_vs_base(spec)
    rows = performance_rows(arms, [_bench("b", list(np.linspace(-0.01, 0.01, 48)))], spec)
    versus = [r for r in rows if r.versus == "base"]
    assert [r.series for r in versus] == ["strong", "mild", "none"]  # input order, not sorted-p order
    ps = [r.active_p for r in versus]
    assert all(p is not None for p in ps)
    defined = [p for p in ps if p is not None]
    adjusted = holm_adjusted(defined)
    order = sorted(range(len(defined)), key=lambda i: defined[i])
    for rank, i in enumerate(order):
        assert versus[i].holm_p == pytest.approx(adjusted[rank])  # each arm gets its own adjusted p
    assert versus[0].tier == "strong"
    bench_rows = [r for r in rows if r.family == "benchmark" and r.versus is not None]
    assert len(bench_rows) == 4  # benchmark family untouched by the arm comparisons


def test_no_base_arm_means_no_arm_rows(spec: BacktestSpec):
    rows = performance_rows([_arm(spec, "a", [0.01, 0.02, 0.0])], [], spec)
    assert [(r.series, r.versus) for r in rows] == [("a", None)]


def test_coverage_summary_counts_exclusions_by_reason():
    coverage = PanelCoverage(
        market="GB", members=10, with_prices=7,
        exclusions=[
            PanelExclusion(symbol="A", reason="no bars"),
            PanelExclusion(symbol="B", reason="no bars"),
            PanelExclusion(symbol="C", reason="not stored (offline)"),
        ],
        late_start=["D", "E"], suspect_bars=0,
    )  # fmt: skip
    summary = coverage_summary(coverage)
    assert summary.market == "GB" and summary.members == 10 and summary.late_starts == 2
    assert summary.excluded == {"no bars": 2, "not stored (offline)": 1}


def test_tier_matches_the_labs():
    assert get_args(Tier) == get_args(LabTier)
