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

from alpha_nodes.evaluation.models import LabReport, LabSpec, MetricRow, PanelCoverage, TStats

NONE = "-"
"""How an undefined value prints."""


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
    """`mean (NW t)`, e.g. `0.031 (1.95)`; `-` when the mean is undefined."""
    if stats.mean is None:
        return NONE
    return f"{_num(stats.mean, decimals, scale)} ({_num(stats.t_nw, 2)})"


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
    header = ["ranking", "horizon", "period", "names", "IC (NW t)", "t naive", "lag",
              "spread % (NW t)", "top excess %", "net %", "turnover"]  # fmt: skip
    body = [
        [
            r.ranking, f"{r.horizon}m", r.period, _num(r.names_median, 0), _with_t(r.ic, 3),
            _num(r.ic.t_naive, 2), NONE if r.ic.nw_lag is None else str(r.ic.nw_lag),
            _with_t(r.spread, 2, 100), _num(r.top_excess.mean, 2, 100), _num(r.top_excess_net, 2, 100),
            _num(r.top_turnover, 2),
        ]
        for r in order
    ]  # fmt: skip
    return _table(header, body)


def render_text(report: LabReport) -> str:
    """The report as text: header, per market coverage and a table per signal, timings, notes.

    Table cells: IC and spread as `mean (Newey-West t)`; spread and top excess are percentages per
    horizon (two decimals), the latter gross and net of costs; undefined values print as `-`.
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
        for signal in spec.signals:
            rows = [r for r in report.rows if r.market == market.name and r.signal == signal]
            if rows:
                out += ["", f"-- {market.name} / {signal} --", *_signal_table(rows, spec)]
    out += ["", "== timings =="]
    out += [f"{t.stage}: {t.seconds:.1f} s" for t in report.timings]
    out += ["", "== notes =="]
    out += [f"- {n}" for n in report.notes]
    return "\n".join(out)
