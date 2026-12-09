"""The lab's config file and its plain-text report.

`LabConfig` is the YAML a `alpha-nodes lab CONFIG` run reads (a `sources:` block and a `lab:`
block); `render_text` turns a `LabReport` into the report printed on stdout. See
documentation/design/finance.md, Evaluation, "Signal lab", Running it.
"""

from collections.abc import Sequence
from pathlib import Path

import yaml
from lensgraph.sources import SourcesConfig
from pydantic import BaseModel, ConfigDict

from alpha_nodes.evaluation.models import (
    LabReport,
    LabSpec,
    MetricRow,
    PanelCoverage,
    ProfileRow,
    TStats,
)

NONE = "-"
"""How an undefined value prints."""

DISAGREE_P = 0.05
"""EWC p-value below which the summary's `flag` column treats an IC or spread as large. A display
threshold for spotting IC/spread disagreement, not a significance rule (the multiple-testing bar is TASK-150)."""


class LabConfig(BaseModel):
    """The lab YAML file: where the data comes from and what to evaluate; nothing else is allowed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sources: SourcesConfig
    lab: LabSpec


def load_lab_config(path: Path) -> LabConfig:
    """Parse and validate the lab YAML at `path` (`OSError`, `yaml.YAMLError`, `ValidationError` propagate)."""
    return LabConfig.model_validate(yaml.safe_load(path.read_text()))


def _num(value: float | None, decimals: int, scale: float = 1.0) -> str:
    return NONE if value is None else f"{value * scale:.{decimals}f}"


def _with_t(stats: TStats, decimals: int, scale: float = 1.0) -> str:
    """`mean (EWC t)`, e.g. `0.031 (2.41)`; `-` when the mean is undefined."""
    if stats.mean is None:
        return NONE
    return f"{_num(stats.mean, decimals, scale)} ({_num(stats.t_ewc, 2)})"


def _p(value: float | None) -> str:
    """A p-value with 3 significant digits; `-` when undefined."""
    return NONE if value is None else f"{value:.3g}"


def _table(header: Sequence[str], body: Sequence[Sequence[str]]) -> list[str]:
    """Left-aligned first three columns, right-aligned rest, two spaces apart."""
    widths = [max(len(r[i]) for r in [header, *body]) for i in range(len(header))]

    def line(row: Sequence[str]) -> str:
        cells = [c.ljust(w) if i < 3 else c.rjust(w) for i, (c, w) in enumerate(zip(row, widths, strict=True))]
        return "  ".join(cells).rstrip()

    return [line(header), *(line(r) for r in body)]


def _coverage_lines(cov: PanelCoverage) -> list[str]:
    lines = [f"coverage: {cov.members} members, {cov.with_prices} with prices"]
    reasons: dict[str, int] = {}
    for ex in cov.exclusions:
        reasons[ex.reason] = reasons.get(ex.reason, 0) + 1
    if reasons:
        lines.append("  exclusions: " + "; ".join(f"{r} x{n}" for r, n in sorted(reasons.items())))
    else:
        lines.append("  exclusions: none")
    lines.append(f"  late starts: {len(cov.late_start)}")
    lines.append(f"  suspect bars: {cov.suspect_bars}")
    if cov.suspect_reasons:
        lines.append("  suspect reasons: " + "; ".join(f"{r} x{n}" for r, n in sorted(cov.suspect_reasons.items())))
    lines += [f"  note: {n}" for n in cov.notes]
    return lines


def _signal_table(rows: list[MetricRow], spec: LabSpec) -> list[str]:
    periods = ["all", *(p.name for p in spec.periods)]
    order = sorted(
        rows,
        key=lambda r: (spec.rankings.index(r.ranking), spec.horizons.index(r.horizon), periods.index(r.period)),
    )
    header = ["ranking", "horizon", "period", "names", "IC (EWC t)", "IC p", "nu", "IC NW t", "IC NW p",
              "lag", "t naive", "spread % (EWC t)", "top excess % (EWC t)", "net %", "turnover"]  # fmt: skip
    if spec.band is not None:
        header += ["banded % (EWC t)", "banded net %", "banded buys"]
    body = [
        [
            r.ranking, f"{r.horizon}m", r.period, _num(r.names_median, 0), _with_t(r.ic, 3),
            _p(r.ic.p_ewc), NONE if r.ic.ewc_dof is None else str(r.ic.ewc_dof),
            _num(r.ic.t_nw, 2), _p(r.ic.p_nw), NONE if r.ic.nw_lag is None else str(r.ic.nw_lag),
            _num(r.ic.t_naive, 2), _with_t(r.spread, 2, 100), _with_t(r.top_excess, 2, 100),
            _num(r.top_excess_net, 2, 100), _num(r.top_turnover, 2),
        ]
        for r in order
    ]  # fmt: skip
    if spec.band is not None:
        for line, r in zip(body, order, strict=True):
            banded = NONE if r.banded_excess is None else _with_t(r.banded_excess, 2, 100)
            line += [banded, _num(r.banded_excess_net, 2, 100), _num(r.banded_buy_turnover, 2)]
    return _table(header, body)


def _disagree(row: MetricRow) -> bool:
    """True when the IC and the spread of `row` split: exactly one has `p_ewc < DISAGREE_P`, or both do with opposite signs."""
    ic_t, spread_t = row.ic.t_ewc, row.spread.t_ewc
    ic_p, spread_p = row.ic.p_ewc, row.spread.p_ewc
    if ic_t is None or spread_t is None or ic_p is None or spread_p is None:
        return False
    ic_big, spread_big = ic_p < DISAGREE_P, spread_p < DISAGREE_P
    if ic_big != spread_big:
        return True
    return ic_big and (ic_t > 0) != (spread_t > 0)


def _summary_table(rows: list[MetricRow], spec: LabSpec, market: str) -> list[str]:
    """Per signal and horizon, IC and spread EWC t side by side for every period, market ranking only.

    The `flag` column says `disagree` if `_disagree` holds in any period. See
    documentation/design/finance.md, Evaluation, "Signal lab", Running it.
    """
    periods = ["all", *(p.name for p in spec.periods)]
    cells = {(r.signal, r.horizon, r.period): r for r in rows if r.market == market and r.ranking == "market"}
    header = ["signal", "horizon"]
    for p in periods:
        header += [f"{p} IC (EWC t)", f"{p} spread % (EWC t)"]
    header.append("flag")
    body = []
    for signal in spec.signals:
        for horizon in spec.horizons:
            by_period = [cells.get((signal, horizon, p)) for p in periods]
            if not any(by_period):
                continue
            line = [signal, f"{horizon}m"]
            for r in by_period:
                line += [NONE, NONE] if r is None else [_with_t(r.ic, 3), _with_t(r.spread, 2, 100)]
            line.append("disagree" if any(r is not None and _disagree(r) for r in by_period) else "")
            body.append(line)
    return [f"-- {market} summary (market ranking) --", *_table(header, body)]


def _profile_table(profiles: list[ProfileRow], spec: LabSpec) -> list[str]:
    """One line per k: per period the mean IC with its EWC t, and the running `cum IC`.

    `profiles` are one signal's market-ranking rows; see finance.md, Signal lab conventions, Horizon profile.
    """
    by_period = {p.period: p for p in profiles}
    periods = [p for p in ["all", *(p.name for p in spec.periods)] if p in by_period]
    header = ["k"]
    for p in periods:
        header += [f"{p} IC (EWC t)", f"{p} cum IC"]
    ks = sorted({pt.k for row in profiles for pt in row.points})
    body = []
    for k in ks:
        line = [str(k)]
        for p in periods:
            point = next((pt for pt in by_period[p].points if pt.k == k), None)
            line += [NONE, NONE] if point is None else [_with_t(point.ic, 3), _num(point.cum_ic, 3)]
        body.append(line)
    return _table(header, body)


def render_text(report: LabReport) -> str:
    """The report as text: header, per market coverage and a table per signal, timings, notes.

    Table cells: `mean (EWC t)`; spread and top excess are percentages per
    horizon (two decimals), the latter gross and net of costs; undefined values print as `-`. With `spec.band` the signal tables add
    `banded % (EWC t)`, `banded net %` and `banded buys` (holding-band excess, its net and mean buy share). Before a
    market's signal tables comes its summary (`_summary_table`). After a signal's table, when the report
    has profiles, comes its one-month profile for the market ranking (`_profile_table`).
    """
    spec = report.spec
    out = [
        f"Signal lab report, {report.created_at:%Y-%m-%d}",
        f"markets: {', '.join(m.name for m in spec.markets)}",
        f"formation: {spec.formation_start} to {spec.formation_end or 'last month-end with data'}",
    ]
    coverage = {c.market: c for c in report.coverage}
    for market in spec.markets:
        out += ["", f"== {market.name} =="]
        if market.name in coverage:
            out += _coverage_lines(coverage[market.name])
        if any(r.market == market.name and r.ranking == "market" for r in report.rows):
            out += ["", *_summary_table(report.rows, spec, market.name)]
        for signal in spec.signals:
            rows = [r for r in report.rows if r.market == market.name and r.signal == signal]
            if rows:
                out += ["", f"-- {market.name} / {signal} --", *_signal_table(rows, spec)]
            profiles = [
                p for p in report.profiles
                if p.market == market.name and p.signal == signal and p.ranking == "market"
            ]  # fmt: skip
            if profiles:
                out += ["", f"-- {market.name} / {signal} one-month profile (market ranking) --"]
                out += _profile_table(profiles, spec)
    out += ["", "== timings =="]
    out += [f"{t.stage}: {t.seconds:.1f} s" for t in report.timings]
    out += ["", "== notes =="]
    out += [f"- {n}" for n in report.notes]
    return "\n".join(out)
