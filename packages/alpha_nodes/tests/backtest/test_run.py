"""The backtest runner and its config file, on the synthetic panel (no store) and the shipped `runs/bt_mvp.yaml`."""

from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml
from alpha_nodes.backtest import run as run_module
from alpha_nodes.backtest.inputs import BacktestPanel
from alpha_nodes.backtest.models import ArmSpec, BacktestSpec
from alpha_nodes.backtest.run import BacktestConfig, load_backtest_config, run_backtest
from pydantic import ValidationError

from .test_loop import make_spec

RUNS = Path(__file__).parents[4] / "runs"


class _Clock:
    def now(self):
        from datetime import UTC, datetime

        return datetime(2026, 12, 15, 12, tzinfo=UTC)


class _Store:
    clock = _Clock()


async def test_run_backtest_one_row_per_arm_and_benchmark(
    synthetic_backtest_panel: BacktestPanel, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[bool] = []

    async def fake_load(spec: BacktestSpec, store: Any, *, offline: bool = False) -> BacktestPanel:
        seen.append(offline)
        return synthetic_backtest_panel

    monkeypatch.setattr(run_module, "load_backtest_panel", fake_load)
    spec = make_spec([ArmSpec(name="base"), ArmSpec(name="tight", portfolio_overrides={"max_weight": 0.2})])
    spec = spec.model_copy(update={"benchmarks": ["screen_equal", "candidates_equal"]})
    report = await run_backtest(spec, _Store(), offline=True)  # type: ignore[arg-type]
    assert seen == [True]  # the panel is loaded once
    assert [a.arm for a in report.arms] == ["base", "tight"]
    assert [b.name for b in report.benchmarks] == ["screen_equal", "candidates_equal"]
    assert {(r.series, r.versus) for r in report.rows} == {
        ("base", None), ("base", "screen_equal"), ("base", "candidates_equal"),
        ("tight", None), ("tight", "screen_equal"), ("tight", "candidates_equal"),
        ("screen_equal", None), ("candidates_equal", None),
    }  # fmt: skip
    assert report.created_at == _Clock().now()
    assert set(report.symbols) <= set(synthetic_backtest_panel.base_tr.columns)
    assert {c.market for c in report.coverage} == {"GB", "US"}


def test_config_rejects_unknown_keys(tmp_path: Path) -> None:
    doc = yaml.safe_load((RUNS / "bt_mvp.yaml").read_text())
    BacktestConfig.model_validate(doc)
    with pytest.raises(ValidationError, match="extra"):
        BacktestConfig.model_validate({**doc, "lab": {}})
    path = tmp_path / "bt.yaml"
    path.write_text(yaml.safe_dump({**doc, "backtest": {**doc["backtest"], "typo": 1}}))
    with pytest.raises(ValidationError, match="typo"):
        load_backtest_config(path)


def test_bt_mvp_matches_live_config() -> None:
    """`runs/bt_mvp.yaml` is the backtest of the live screen, signals, blend and portfolio of `runs/mvp_live.yaml`."""
    from alpha_nodes.portfolio.config import parse_block
    from alpha_nodes.portfolio.models import BlendSpec, CostModel

    config = load_backtest_config(RUNS / "bt_mvp.yaml")
    live = yaml.safe_load((RUNS / "mvp_live.yaml").read_text())
    spec = config.backtest
    screen = live["nodes"]["peer_distribution"]["screen"]
    assert sorted(m.name for m in spec.markets) == sorted(screen["countries"])
    for market in spec.markets:
        population = market.population
        assert population is not None and population.countries == [market.name]
        assert (population.broker, population.min_mcap_usd, population.min_adv_usd) == (
            screen["broker"], float(screen["min_mcap_usd"]), float(screen["min_adv_usd"]),
        )  # fmt: skip  (PyYAML reads `3.0e8` as a string)
        assert market.top_n_by_mcap == screen["top_n_by_mcap"].get(market.name)
    live_signals = {s["signal_id"]: s for s in live["nodes"]["signal_scores"]["signals"]}
    assert [s.signal_id for s in spec.signals] == ["mom_12_1", "season_1y"]
    for signal in spec.signals:
        assert signal.model_dump(exclude_defaults=True) == live_signals[signal.signal_id]
    assert spec.blend == BlendSpec.model_validate(live["nodes"]["signal_scores"]["blend"])
    block = parse_block(live)
    assert block is not None
    own = spec.portfolio.model_dump(exclude={"account_value", "base_currency", "min_trade_value", "cost"})
    assert own == block.model_dump(exclude={"account"})
    assert (spec.portfolio.base_currency, spec.portfolio.account_value) == ("GBP", 40000)
    cost = CostModel.model_validate(yaml.safe_load((RUNS / "accounts" / "ig-uk-cost.yaml").read_text()))
    assert spec.portfolio.cost == cost
    quota = live["campaign"]["quotas"]["levels"][0]["per_value"]
    assert spec.candidates.per_region == quota and spec.portfolio.region_level == "un_subregion"
    assert spec.arms[0].name == "base"  # then the M13.10 comparison arms, each differing from base
    assert len({a.name for a in spec.arms}) == len(spec.arms) == 15


async def test_run_backtest_without_months_raises(
    synthetic_backtest_panel: BacktestPanel, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_load(spec: BacktestSpec, store: Any, *, offline: bool = False) -> BacktestPanel:
        return synthetic_backtest_panel

    monkeypatch.setattr(run_module, "load_backtest_panel", fake_load)
    spec = make_spec().model_copy(update={"start": date(2090, 1, 1)})
    with pytest.raises(ValueError, match="no months"):
        await run_backtest(spec, _Store())  # type: ignore[arg-type]
