"""The signal lab: offline evaluation of candidate signals on historical price panels.

The lab measures whether a signal (momentum, volatility, ...) ranks later returns, net of
costs, over wide price panels. It is research tooling beside the lens path, never part of it:
registry, campaigns, lenses, nodes and web must not import this package (a subprocess test
enforces it; documentation/design/overview.md D20, design/finance/evaluation.md Evaluation, "Signal lab").

This module exports the contracts; see `models` for each.
"""

from alpha_nodes.evaluation.models import (
    PANEL_SCHEMA,
    ArmKind,
    ArmSpec,
    BandSpec,
    CostSpec,
    DelistGridSpec,
    DifferenceRow,
    DifferenceSpec,
    LabReport,
    LabSpec,
    MarketSpec,
    MetricRow,
    PanelCoverage,
    PanelExclusion,
    PeriodSpec,
    PricePanel,
    ProfilePoint,
    ProfileRow,
    Ranking,
    SignalName,
    StageTiming,
    TStats,
)

__all__ = [
    "PANEL_SCHEMA",
    "ArmKind",
    "ArmSpec",
    "BandSpec",
    "CostSpec",
    "DelistGridSpec",
    "DifferenceRow",
    "DifferenceSpec",
    "LabReport",
    "LabSpec",
    "MarketSpec",
    "MetricRow",
    "PanelCoverage",
    "PanelExclusion",
    "PeriodSpec",
    "PricePanel",
    "ProfilePoint",
    "ProfileRow",
    "Ranking",
    "SignalName",
    "StageTiming",
    "TStats",
]
