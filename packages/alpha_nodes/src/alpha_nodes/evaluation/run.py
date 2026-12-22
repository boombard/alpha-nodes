"""Signal-lab runner: load each market's panel, compute every signal, assemble metrics.

`run_lab` is async because the panel loader is; `evaluate_panel` is sync with no I/O, so the
speed benchmark (scripts/lab_bench.py) and tests can run it on a synthetic `PricePanel`.
Stages are timed separately (`panel:<market>`, `signals:<market>`, `metrics:<market>`, and
`overlap:<market>` when the spec asks for signal overlaps) so a regression is attributable. See documentation/design/finance/evaluation.md, Evaluation, "Signal lab".
"""

import time
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager

import numpy as np
import pandas as pd
from lensgraph.sources import SourceStore

from alpha_nodes.evaluation.bounds import DELIST_GRID_NOTE, delist_grids
from alpha_nodes.evaluation.metrics import (
    arm_frames,
    evaluate_difference,
    evaluate_profile,
    evaluate_signal,
)
from alpha_nodes.evaluation.models import (
    DifferenceRow,
    LabReport,
    LabSpec,
    MarketSpec,
    MetricRow,
    OverlapRow,
    PanelCoverage,
    PricePanel,
    ProfileRow,
    SignalName,
    StageTiming,
)
from alpha_nodes.evaluation.panel import load_panel
from alpha_nodes.evaluation.signals import compute_signal, sample_levels
from alpha_nodes.kernels import rank_ic

SURVIVORSHIP_NOTE = (
    "Survivorship bias: universes are today's listings, or names that are in the universe because they "
    "did well afterwards, such as today's largest companies. In US evidence, dropping delisted losers "
    "understates a momentum spread, while including names because they did well afterwards overstates "
    "it; the evidence does not say which wins here, so the sign of the spread is unknown. The long-only "
    "top bucket is likely overstated by the second effect; the size is not measured. See "
    "documentation/research/signal-lab-survivorship.md."
)
BAND_NOTE = (
    "Banded excess: its t is outside the multiple-testing family (the family counts IC, spread, top excess "
    "and profile points), so banded t cells carry no tier marker."
)
DIFFERENCE_NOTE = (
    "Paired differences (a minus b): the t is of the per-date difference over the dates where both are defined. "
    "Their p-values are outside the multiple-testing family (the family counts the IC, spread and top excess "
    "of every signal and arm), so difference cells carry no tier marker."
)
INFERENCE_NOTE = (
    "Inference: headline is the EWC t (nu = floor(0.4 n^(2/3)), Student t_nu p-value); secondary is the "
    "Newey-West t (LLSW bandwidth, lags = max(ceil(1.3 sqrt(n)), horizon) - 1, fixed-b p-value); "
    "the naive t is a foil. n counts dates with a value; nu and lags are reported per row."
)


class StageTimer:
    """Collects wall time per named stage; a stage entered again adds to its total."""

    def __init__(self) -> None:
        self._seconds: dict[str, float] = {}

    @contextmanager
    def _stage(self, name: str) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            self._seconds[name] = self._seconds.get(name, 0.0) + time.perf_counter() - start

    def stage(self, name: str) -> AbstractContextManager[None]:
        """Time the `with` block under `name`, e.g. `with timer.stage("signals:GB"): ...`."""
        return self._stage(name)

    @property
    def timings(self) -> list[StageTiming]:
        """One `StageTiming` per stage, in first-entered order."""
        return [StageTiming(stage=s, seconds=sec) for s, sec in self._seconds.items()]


def evaluate_panel(
    spec: LabSpec, market: MarketSpec, panel: PricePanel, timer: StageTimer
) -> tuple[list[MetricRow], list[ProfileRow]]:
    """Every signal, then every arm, of the spec on one panel: the metric rows and horizon profiles, no I/O.

    Signals are computed and evaluated one at a time (so only one signal frame is alive, plus the
    frames that arms are built from), timed as `signals:<market>` (signal kernels and forward-return
    levels) and `metrics:<market>` (which includes the profiles and the arm frames). Arm rows follow
    the signal rows, in `spec.arms` order.
    """
    signals_stage, metrics_stage = f"signals:{market.name}", f"metrics:{market.name}"
    tolerance = spec.bar_tolerance_days
    with timer.stage(signals_stage):
        levels = sample_levels(panel, tolerance)
    components = {c for arm in spec.arms for c in (arm.value, arm.profitability)}
    kept: dict[str, pd.DataFrame] = {}
    rows: list[MetricRow] = []
    profiles: list[ProfileRow] = []
    for name in spec.signals:
        with timer.stage(signals_stage):
            signal = compute_signal(name, panel, tolerance)
        if name in components:
            kept[name] = signal
        with timer.stage(metrics_stage):
            rows += evaluate_signal(
                signal, levels, panel.sectors, spec=spec, market=market, name=name
            )
            profiles += evaluate_profile(
                signal, levels, panel.sectors, spec=spec, market=market, name=name
            )
    for arm in spec.arms:
        with timer.stage(metrics_stage):
            frames = arm_frames(arm, kept[arm.value], kept[arm.profitability], panel.sectors, spec=spec)
            rows += evaluate_signal(frames, levels, panel.sectors, spec=spec, market=market, name=arm.name)
            profiles += evaluate_profile(frames, levels, panel.sectors, spec=spec, market=market, name=arm.name)
    return rows, profiles


def evaluate_differences(
    spec: LabSpec, market: MarketSpec, panel: PricePanel, timer: StageTimer
) -> list[DifferenceRow]:
    """The `spec.differences` of one panel, with no I/O; `[]` without any.

    Recomputes only the operands (and the components of the arm operands), so a spec without
    differences pays nothing; timed as `differences:<market>`. Rows follow the spec's order of
    differences, then `evaluate_difference`'s. See design/finance/evaluation.md, Signal lab
    conventions, Paired differences.
    """
    if not spec.differences:
        return []
    arms = {a.name: a for a in spec.arms}
    operands = list(dict.fromkeys(o for d in spec.differences for o in (d.a, d.b)))
    with timer.stage(f"differences:{market.name}"):
        tolerance = spec.bar_tolerance_days
        levels = sample_levels(panel, tolerance)
        needed = {c for o in operands for c in ((arms[o].value, arms[o].profitability) if o in arms else (o,))}
        plain = {n: compute_signal(n, panel, tolerance) for n in sorted(needed)}  # type: ignore[arg-type]
        frames = {
            o: arm_frames(arms[o], plain[arms[o].value], plain[arms[o].profitability], panel.sectors, spec=spec)
            if o in arms
            else plain[o]
            for o in operands
        }
        return [
            row
            for d in spec.differences
            for row in evaluate_difference(
                frames[d.a], frames[d.b], levels, panel.sectors,
                spec=spec, market=market, a_name=d.a, b_name=d.b,
            )
        ]  # fmt: skip


def evaluate_overlaps(spec: LabSpec, market: MarketSpec, panel: PricePanel) -> list[OverlapRow]:
    """The rank correlation of each `spec.overlaps` pair on one panel, with no I/O and no forward return.

    At each formation date from `spec.overlap_start` (else `formation_start`) the Spearman correlation
    across the names holding both signals (`rank_ic` applied to two signals), kept when at least
    `spec.overlap_min_names` names do; the row is the median and quartiles over those dates. A pair's
    signals need not be in `spec.signals`. Used to read how distinct a new signal is from the old ones
    (documentation/research/signal-lab-lowrisk.md, section 3).
    """
    start = np.datetime64(spec.overlap_start or spec.formation_start)
    keep = panel.formation.to_numpy() >= start
    names: list[SignalName] = list(dict.fromkeys(n for pair in spec.overlaps for n in (pair.a, pair.b)))
    frames = {n: compute_signal(n, panel, spec.bar_tolerance_days).to_numpy()[keep] for n in names}
    rows: list[OverlapRow] = []
    for pair in spec.overlaps:
        corr = rank_ic(frames[pair.a], frames[pair.b], min_n=spec.overlap_min_names)
        corr = corr[~np.isnan(corr)]
        q25, median, q75 = (float(q) for q in np.percentile(corr, [25, 50, 75])) if corr.size else (None,) * 3
        rows.append(
            OverlapRow(market=market.name, a=pair.a, b=pair.b, n_dates=int(corr.size), median=median, q25=q25, q75=q75)
        )
    return rows


def _notes(spec: LabSpec, coverage: list[PanelCoverage]) -> list[str]:
    """Report notes that every run carries: survivorship, late starts, costs, the NW lag rule."""
    notes = [SURVIVORSHIP_NOTE]
    for market, cov in zip(spec.markets, coverage, strict=True):
        notes.append(
            f"{market.name}: {len(cov.late_start)} late start(s) (first bar after the formation "
            f"start; their early history is missing)."
        )
        cost = market.cost
        notes.append(
            f"{market.name}: assumed costs {cost.buy_bps:g} bps buy + {cost.sell_bps:g} bps sell per trade."
        )
    notes.append(INFERENCE_NOTE)
    if spec.band is not None:
        notes.append(BAND_NOTE)
    if spec.differences:
        notes.append(DIFFERENCE_NOTE)
    if spec.delist_grid is not None:
        notes.append(DELIST_GRID_NOTE)
    return notes


async def run_lab(spec: LabSpec, store: SourceStore, *, offline: bool = False) -> LabReport:
    """Run the whole lab: per market, load the panel then evaluate every signal, arm and difference.

    With `spec.delist_grid`, the delisting grid of every metric row is added (stage `delist_grid`).

    `created_at` is the store clock's now. `offline=True` serves only what the store holds.
    """
    timer = StageTimer()
    rows: list[MetricRow] = []
    profiles: list[ProfileRow] = []
    coverage: list[PanelCoverage] = []
    overlaps: list[OverlapRow] = []
    differences: list[DifferenceRow] = []
    for market in spec.markets:
        with timer.stage(f"panel:{market.name}"):
            panel = await load_panel(spec, market, store, offline=offline)
        coverage.append(panel.coverage)
        market_rows, market_profiles = evaluate_panel(spec, market, panel, timer)
        rows += market_rows
        profiles += market_profiles
        differences += evaluate_differences(spec, market, panel, timer)
        if spec.overlaps:
            with timer.stage(f"overlap:{market.name}"):
                overlaps += evaluate_overlaps(spec, market, panel)
    grids = []
    if spec.delist_grid is not None:
        with timer.stage("delist_grid"):
            grids = delist_grids(spec.delist_grid, rows)
    return LabReport(
        spec=spec,
        created_at=store.clock.now(),
        coverage=coverage,
        rows=rows,
        profiles=profiles,
        delist_grids=grids,
        overlaps=overlaps,
        differences=differences,
        timings=timer.timings,
        notes=_notes(spec, coverage),
    )
