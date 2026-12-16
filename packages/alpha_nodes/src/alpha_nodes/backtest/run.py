"""Backtest runner and its config file (design/finance/evaluation.md, Portfolio backtest, Runner and CLI).

`run_backtest` loads the panel once, runs every arm and benchmark on it and assembles the `BacktestReport`;
the `alpha-nodes backtest` command (`cli.py`) wraps it. `BacktestConfig` is the YAML file (`runs/bt_mvp.yaml`):
the `sources:` wiring plus the `backtest:` spec.
"""

from collections import Counter
from pathlib import Path

import yaml
from lensgraph.sources import SourcesConfig, SourceStore
from pydantic import BaseModel, ConfigDict

from alpha_nodes.backtest.inputs import BacktestPanel
from alpha_nodes.backtest.loop import benchmark_series, run_arm
from alpha_nodes.backtest.metrics import performance_rows
from alpha_nodes.backtest.models import (
    BacktestReport,
    BacktestSpec,
    CoverageSummary,
    SymbolInfo,
)
from alpha_nodes.backtest.panel import load_backtest_panel


class BacktestConfig(BaseModel):
    """The backtest YAML file: where the data comes from and what to backtest; nothing else is allowed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sources: SourcesConfig
    backtest: BacktestSpec


def load_backtest_config(path: Path) -> BacktestConfig:
    """Parse and validate the backtest YAML at `path` (`OSError`, `yaml.YAMLError`, `ValidationError` propagate)."""
    return BacktestConfig.model_validate(yaml.safe_load(path.read_text()))


def _symbols(panel: BacktestPanel) -> dict[str, SymbolInfo]:
    """Static facts of every symbol in the panel, for the report's frames."""
    market_of = {s: name for name, p in panel.panels.items() for s in p.tr.columns}
    return {
        s: SymbolInfo(
            listing_country=panel.listing_country[s],
            region=panel.region[s],
            sector=panel.sector[s],
            currency=panel.currency[s],
            market=market_of[s],
        )
        for s in panel.base_tr.columns
    }


def _coverage(panel: BacktestPanel) -> tuple[list[CoverageSummary], list[str]]:
    """Per-market coverage summaries and the population notes of the panels (prefixed by market)."""
    summaries = [
        CoverageSummary(
            market=name,
            members=c.members,
            excluded=dict(Counter(e.reason for e in c.exclusions)),
            late_starts=len(c.late_start),
        )
        for name, c in panel.coverage.items()
    ]
    notes = [f"{name}: {n}" for name, c in panel.coverage.items() for n in c.notes]
    return summaries, notes


async def run_backtest(
    spec: BacktestSpec, store: SourceStore, *, offline: bool = False
) -> BacktestReport:
    """Run the whole backtest: load the panel once, then every arm in order, every benchmark and the statistics.

    `config_name` is left empty for the caller to fill in (`report.model_copy`), since the spec does not know its
    file; `created_at` is the store clock's now. `offline=True` serves only what the store holds.

    Raises:
        ValueError: an arm has no months (no formation date has a following month in the data, e.g. every symbol
            excluded or `start` beyond the data), because the statistics of an empty series are undefined and the
            report could not be stored and loaded back.
    """
    panel = await load_backtest_panel(spec, store, offline=offline)
    arms = [run_arm(panel, spec, arm) for arm in spec.arms]
    empty = [a.arm for a in arms if not a.months]
    if empty:
        excluded = sum(len(c.exclusions) for c in panel.coverage.values())
        raise ValueError(
            f"no months to backtest for arm(s) {', '.join(empty)}: {len(panel.base_tr.columns)} symbols with prices, "
            f"{excluded} excluded (see the coverage), formation from {spec.start}"
        )
    benchmarks = [benchmark_series(panel, spec, name) for name in spec.benchmarks]
    coverage, notes = _coverage(panel)
    return BacktestReport(
        config_name="",
        spec=spec,
        created_at=store.clock.now(),
        arms=arms,
        benchmarks=benchmarks,
        rows=performance_rows(arms, benchmarks, spec),
        symbols=_symbols(panel),
        coverage=coverage,
        notes=notes,
    )
