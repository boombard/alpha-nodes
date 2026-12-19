"""Contracts of the walk-forward backtest (design/finance/evaluation.md, Portfolio backtest)."""

import importlib
import sys
from datetime import date

import pytest
from alpha_nodes.backtest.models import (
    ArmSpec,
    BacktestMarket,
    BacktestReport,
    BacktestSpec,
    CandidateSpec,
    EvidenceSpec,
    MonthRecord,
    _spec_json,
    report_id,
)
from alpha_nodes.portfolio.models import SignalSpec, TurnoverControl
from pydantic import ValidationError

from .conftest import month


def test_market_needs_exactly_one_universe() -> None:
    with pytest.raises(ValidationError):
        BacktestMarket(name="GB", calendar_mic="XLON")
    with pytest.raises(ValidationError):
        BacktestMarket(name="GB", calendar_mic="XLON", symbols=["A"], top_n_by_mcap=3)
    with pytest.raises(ValidationError):
        BacktestMarket(name="GB", calendar_mic="NOPE", symbols=["A"])
    assert BacktestMarket(name="GB", calendar_mic="XLON", symbols=["A"]).symbols == ["A"]


def test_rolling_window_needs_window_months() -> None:
    with pytest.raises(ValidationError):
        EvidenceSpec(window="rolling")
    with pytest.raises(ValidationError):
        EvidenceSpec(window="rolling", window_months=12, min_months=36)
    assert EvidenceSpec(window="rolling", window_months=60).window_months == 60


@pytest.mark.parametrize("per_region", [None, {"Europe": 0}, {}])
def test_quota_mode_needs_positive_per_region(per_region) -> None:
    with pytest.raises(ValidationError):
        CandidateSpec(mode="quota", per_region=per_region)
    assert CandidateSpec(mode="screen").per_region is None


def test_arm_names_unique(spec: BacktestSpec) -> None:
    with pytest.raises(ValidationError):
        BacktestSpec(**{**spec.model_dump(), "arms": [ArmSpec(name="a"), ArmSpec(name="a")]})
    with pytest.raises(ValidationError):
        BacktestSpec(**{**spec.model_dump(), "arms": []})


def test_market_names_unique(spec: BacktestSpec) -> None:
    market = spec.markets[0]
    with pytest.raises(ValidationError):
        BacktestSpec(**{**spec.model_dump(), "markets": [market, market]})


def test_arm_overrides_must_give_valid_portfolio_spec(spec: BacktestSpec) -> None:
    bad = ArmSpec(name="bad", portfolio_overrides={"max_weight": 2})
    with pytest.raises(ValidationError):
        BacktestSpec(**{**spec.model_dump(), "arms": [bad]})


def test_resolved_applies_overrides(spec: BacktestSpec) -> None:
    blend, candidates, portfolio = spec.resolved(spec.arms[1])
    assert portfolio.max_weight == 0.07
    assert portfolio.model_copy(update={"max_weight": spec.portfolio.max_weight}) == spec.portfolio
    assert (blend, candidates) == (spec.blend, spec.candidates)
    assert spec.resolved(spec.arms[0])[2] == spec.portfolio


def test_start_after_history_start(spec: BacktestSpec) -> None:
    with pytest.raises(ValidationError):
        BacktestSpec(**{**spec.model_dump(), "start": spec.history_start})


def test_signal_field_must_be_lab_signal(spec: BacktestSpec) -> None:
    bad = SignalSpec(signal_id="x", source="peer_distribution", field="mom_12_1")
    bad = bad.model_copy(update={"field": "not_a_signal"})
    with pytest.raises(ValidationError):
        BacktestSpec(**{**spec.model_dump(), "signals": [bad]})


def test_month_record_round_trips_json() -> None:
    record = month(date(2010, 1, 29), 0.1)
    assert MonthRecord.model_validate_json(record.model_dump_json()) == record


def test_report_round_trips_json(report: BacktestReport) -> None:
    assert BacktestReport.model_validate_json(report.model_dump_json()) == report


def test_report_id_is_content_hash(report: BacktestReport) -> None:
    def rebuilt(**update) -> BacktestReport:
        data = {**report.model_dump(mode="json"), **update}
        if "id" not in update:
            del data["id"]
        return BacktestReport.model_validate(data)

    assert report.id.startswith("bt-") and len(report.id) == 15
    assert rebuilt().id == report.id
    assert rebuilt(notes=["different"]).id == report.id
    assert rebuilt(created_at="2026-12-15T13:00:00Z").id != report.id
    with pytest.raises(ValidationError):
        rebuilt(id="bt-000000000000")


def test_returns_frame_nav_compounds_net(report: BacktestReport) -> None:
    frame = report.returns_frame()
    arm = frame[frame["series"] == "base"]
    assert set(arm["kind"]) == {"arm"}
    assert arm["nav"].tolist() == pytest.approx([1.10, 1.10 * 0.95])
    bench = frame[frame["kind"] == "benchmark"]
    assert bench["net"].tolist() == [0.02, 0.01]
    assert list(frame.columns) == [
        "date", "series", "kind", "gross", "net", "cost", "buy_turnover", "sell_turnover", "nav",
    ]  # fmt: skip


def test_weights_frame_trade_is_weight_minus_previous(report: BacktestReport) -> None:
    frame = report.weights_frame()
    first = frame[frame["date"] == frame["date"].min()].set_index("symbol")
    assert first.loc["AAA.L", "trade"] == pytest.approx(0.1)
    assert first.loc["BBB.L", "trade"] == pytest.approx(-0.1)
    assert first.loc["AAA.L", "region"] == "Europe"
    assert first.loc["BBB.L", "composite"] == 0.2


def test_performance_frame_one_row_per_row(report: BacktestReport) -> None:
    assert len(report.performance_frame()) == len(report.rows)


def test_models_import_no_evaluation_or_cvxpy() -> None:
    """A fresh import of `backtest.models` loads no `alpha_nodes.evaluation` and no cvxpy (checked in-process by
    hiding those modules, re-importing, then restoring `sys.modules`)."""
    saved = dict(sys.modules)
    hidden = ("alpha_nodes.backtest", "alpha_nodes.evaluation", "cvxpy")
    try:
        for name in [
            m for m in sys.modules if m.split(".")[0] == "cvxpy" or m.startswith(hidden[:2])
        ]:
            del sys.modules[name]
        importlib.import_module("alpha_nodes.backtest.models")
        loaded = [
            m
            for m in sys.modules
            if m.startswith("alpha_nodes.evaluation") or m.split(".")[0] == "cvxpy"
        ]
        assert not loaded, loaded
    finally:
        sys.modules.clear()
        sys.modules.update(saved)


@pytest.mark.parametrize("fields", [{"band": -0.01}, {"fraction": 0.0}, {"fraction": 1.5}])
def test_turnover_control_is_validated(fields: dict) -> None:
    with pytest.raises(ValidationError):
        TurnoverControl(**fields)


def test_turnover_control_defaults_are_off(spec: BacktestSpec) -> None:
    assert spec.turnover.is_off and spec.turnover_for(spec.arms[0]).is_off
    assert not TurnoverControl(band=0.01).is_off and not TurnoverControl(fraction=0.5).is_off


def test_arm_turnover_overrides_the_spec(spec: BacktestSpec) -> None:
    arm = ArmSpec(name="partial", turnover=TurnoverControl(fraction=0.5))
    assert spec.turnover_for(arm) == TurnoverControl(fraction=0.5)


def test_report_id_ignores_unused_turnover_control(spec: BacktestSpec, report: BacktestReport) -> None:
    """A spec that does not use turnover control hashes as before M13.13, so stored reports still load."""
    assert "turnover" not in _spec_json(spec)
    used = spec.model_copy(update={"arms": [*spec.arms, ArmSpec(name="b", turnover=TurnoverControl(band=0.01))]})
    assert '"turnover"' in _spec_json(used)
    assert report_id(used, report.created_at) != report_id(spec, report.created_at)
