"""The lab's config file and its plain-text report.

`LabConfig` is the YAML a `alpha-nodes lab CONFIG` run reads (a `sources:` block and a `lab:`
block); `render_text` turns a `LabReport` into the report printed on stdout. See
documentation/design/finance/evaluation.md, Evaluation, "Signal lab", Running it.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Literal

import yaml
from lensgraph.sources import SourcesConfig
from pydantic import BaseModel, ConfigDict
from scipy.stats import norm

from alpha_nodes.evaluation.bounds import DELIST_GRID_NOTE
from alpha_nodes.evaluation.models import (
    DelistGrid,
    GridRowSet,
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
threshold for spotting IC/spread disagreement, not a significance rule (the multiple-testing bar is `tier`)."""

FWER = 0.05
"""Family-wise error rate the `strong` tier's Bonferroni bar targets."""

P_T3 = float(2 * norm.sf(3))
"""Two-sided p of |z| = 3, about 0.0027: the Harvey-Liu-Zhu (2016) bar for a new factor, as quoted by
Hou-Xue-Zhang (2017). See documentation/design/finance/evaluation.md, Signal lab, Multiple testing."""

Tier = Literal["strong", "t3", "exploratory"]
"""Multiple-testing verdict on one EWC p-value; printed as `**`, `*` and nothing."""

MARKERS: dict[Tier, str] = {"strong": "**", "t3": "*", "exploratory": ""}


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


def family_size(report: LabReport) -> int:
    """`N`, the multiple-testing family: the defined EWC p-values in `report`.

    Counts the IC, spread and top excess of every `MetricRow` (all rankings and periods) and the IC of
    every profile point. See documentation/design/finance/evaluation.md, Signal lab, Multiple testing.
    """
    stats = [s for r in report.rows for s in (r.ic, r.spread, r.top_excess)]
    stats += [pt.ic for row in report.profiles for pt in row.points]
    return sum(s.p_ewc is not None for s in stats)


PRINTED_PROFILE_RANKING = "market"
"""The only ranking whose horizon-profile tables the text report prints."""


def _profile_printed(row: ProfileRow, spec: LabSpec) -> bool:
    """Whether `render_text` prints a profile table for `row` (the rest is in the JSON only)."""
    return (
        row.ranking == PRINTED_PROFILE_RANKING
        and row.signal in spec.signals
        and any(m.name == row.market for m in spec.markets)
    )


def _unprinted_note(report: LabReport) -> str:
    """The header's reconciliation of N with the page: counted tests whose table is not printed.

    Empty when every counted test is printed; else e.g. ` (180 of them sector-ranking profile points,
    in the JSON only)`. Decided by `_profile_printed`, the same predicate that selects the tables.
    """
    by_ranking: dict[str, int] = {}
    for row in report.profiles:
        if not _profile_printed(row, report.spec):
            n = sum(pt.ic.p_ewc is not None for pt in row.points)
            if n:
                by_ranking[row.ranking] = by_ranking.get(row.ranking, 0) + n
    if not by_ranking:
        return ""
    parts = ", ".join(f"{n} of them {r}-ranking" for r, n in sorted(by_ranking.items()))
    return f" ({parts} profile points, in the JSON only)"


def tier(p: float | None, family: int) -> Tier:
    """Classify an EWC p-value against a family of `family` tests.

    `strong`: `p < min(0.05 / family, P_T3)` (Bonferroni at 5 % and t 3); `t3`: `p < P_T3`; else (also
    for an undefined p) `exploratory`.
    """
    if p is None:
        return "exploratory"
    if p < min(FWER / max(family, 1), P_T3):
        return "strong"
    return "t3" if p < P_T3 else "exploratory"


def _with_t(stats: TStats, decimals: int, family: int, scale: float = 1.0, *, marked: bool = True) -> str:
    """`mean (EWC t)` plus the tier marker, e.g. `0.031 (4.12)**`; `-` when the mean is undefined.

    `marked=False` omits the marker, for statistics outside the multiple-testing family (the banded excess).
    """
    if stats.mean is None:
        return NONE
    marker = MARKERS[tier(stats.p_ewc, family)] if marked else ""
    return f"{_num(stats.mean, decimals, scale)} ({_num(stats.t_ewc, 2)}){marker}"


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


def _signal_table(rows: list[MetricRow], spec: LabSpec, family: int) -> list[str]:
    periods = ["all", *(p.name for p in spec.periods)]
    order = sorted(
        rows,
        key=lambda r: (
            spec.rankings.index(r.ranking),
            spec.horizons.index(r.horizon),
            periods.index(r.period),
        ),
    )
    header = ["ranking", "horizon", "period", "names", "IC (EWC t)", "IC p", "nu", "IC NW t", "IC NW p",
              "lag", "t naive", "spread % (EWC t)", "top excess % (EWC t)", "net %", "turnover"]  # fmt: skip
    if spec.band is not None:
        header += ["banded % (EWC t)", "banded net %", "banded buys"]
    body = [
        [
            r.ranking, f"{r.horizon}m", r.period, _num(r.names_median, 0), _with_t(r.ic, 3, family),
            _p(r.ic.p_ewc), NONE if r.ic.ewc_dof is None else str(r.ic.ewc_dof),
            _num(r.ic.t_nw, 2), _p(r.ic.p_nw), NONE if r.ic.nw_lag is None else str(r.ic.nw_lag),
            _num(r.ic.t_naive, 2), _with_t(r.spread, 2, family, 100), _with_t(r.top_excess, 2, family, 100),
            _num(r.top_excess_net, 2, 100), _num(r.top_turnover, 2),
        ]
        for r in order
    ]  # fmt: skip
    if spec.band is not None:
        for line, r in zip(body, order, strict=True):
            banded = NONE if r.banded_excess is None else _with_t(r.banded_excess, 2, family, 100, marked=False)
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


def _summary_table(rows: list[MetricRow], spec: LabSpec, market: str, family: int) -> list[str]:
    """Per signal and horizon, IC, spread and top excess EWC t side by side for every period, market ranking only.

    The `flag` column says `disagree` if `_disagree` holds in any period (IC against spread; top excess
    does not enter it). See
    documentation/design/finance/evaluation.md, Evaluation, "Signal lab", Running it.
    """
    periods = ["all", *(p.name for p in spec.periods)]
    cells = {(r.signal, r.horizon, r.period): r for r in rows if r.market == market and r.ranking == "market"}
    header = ["signal", "horizon"]
    for p in periods:
        header += [f"{p} IC (EWC t)", f"{p} spread % (EWC t)", f"{p} top excess % (EWC t)"]
    header.append("flag")
    body = []
    for signal in spec.signals:
        for horizon in spec.horizons:
            by_period = [cells.get((signal, horizon, p)) for p in periods]
            if not any(by_period):
                continue
            line = [signal, f"{horizon}m"]
            for r in by_period:
                line += (
                    [NONE] * 3
                    if r is None
                    else [
                        _with_t(r.ic, 3, family),
                        _with_t(r.spread, 2, family, 100),
                        _with_t(r.top_excess, 2, family, 100),
                    ]
                )
            line.append("disagree" if any(r is not None and _disagree(r) for r in by_period) else "")
            body.append(line)
    return [f"-- {market} summary (market ranking) --", *_table(header, body)]


def _profile_table(profiles: list[ProfileRow], spec: LabSpec, family: int) -> list[str]:
    """One line per k: per period the mean IC with its EWC t, and the running `cum IC`.

    `profiles` are one signal's market-ranking rows; see design/finance/evaluation.md, Signal lab conventions, Horizon profile.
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
            line += [NONE, NONE] if point is None else [_with_t(point.ic, 3, family), _num(point.cum_ic, 3)]
        body.append(line)
    return _table(header, body)


ROW_SET_LABELS = {
    "bottom": "bottom, failures",
    "top_merger": "top, merger-only",
    "top_mixed": "top, mixed",
    "universe": "universe",
}
"""Printed names of the grid's row sets."""


def _range(values: list[float], decimals: int, scale: float = 100.0) -> str:
    """`min to max` of `values` (scaled; `-` when empty); one number when they are equal."""
    if not values:
        return NONE
    lo, hi = _num(min(values), decimals, scale), _num(max(values), decimals, scale)
    return lo if lo == hi else f"{lo} to {hi}"


def _grid_line(grid: DelistGrid, rs: GridRowSet) -> list[str]:
    """One summary line of a row set: the range of its changes and of its break-even shares.

    The change is the spread change (bottom), the top-excess change (top rows) or `-delta` (universe, its
    contribution to the top excess). Break-even shares are shares of the bucket's names, in percent, over
    the row set's return values; `none` counts the values that cannot reach one se.
    """
    changes = [c.change if c.change is not None else -c.delta for c in rs.cells]
    shares = [b.share for b in rs.break_evens if b.share is not None]
    none = len(rs.break_evens) - len(shares)
    return [
        grid.signal, f"{grid.horizon}m", ROW_SET_LABELS[rs.name], rs.statistic.replace("_", " "),
        _num(rs.se, 2, 100), _range(changes, 2), _range(shares, 1), f"{none}/{len(rs.break_evens)}",
    ]  # fmt: skip


def _grid_section(report: LabReport) -> list[str]:
    """The delisting-grid section: scope statement, the share anchors, then a table per market.

    Only the market-ranking, whole-window grids are printed; the cells and the other grids are in the JSON.
    """
    spec = report.spec
    printed = [g for g in report.delist_grids if g.ranking == "market" and g.period == "all"]
    out = ["", "== delisting sensitivity grid ==", DELIST_GRID_NOTE]
    seen: dict[int, dict[str, float]] = {}
    for g in printed:
        seen.setdefault(g.horizon, g.anchors)
    for h in sorted(seen):
        a = seen[h]
        out.append(
            f"share anchors at {h}m (names delisting within the horizon): bottom {a['bottom'] * 100:.1f} %, "
            f"top {a['top'] * 100:.1f} %, universe {a['universe'] * 100:.1f} %"
        )
    header = ["signal", "horizon", "row set", "statistic", "se %", "change % (min to max)",
              "break-even share % (min to max)", "none"]  # fmt: skip
    for market in spec.markets:
        grids = {(g.signal, g.horizon): g for g in printed if g.market == market.name}
        body = [
            _grid_line(g, rs)
            for signal in spec.signals
            for h in spec.horizons
            if (g := grids.get((signal, h))) is not None
            for rs in g.row_sets
        ]
        if body:
            out += ["", f"-- {market.name} delisting grid (market ranking, all periods; one se = EWC) --", *_table(header, body)]
    return out


def render_text(report: LabReport) -> str:
    """The report as text: header, per market coverage and a table per signal, timings, notes.

    The header's `multiple testing` line gives the family size and the two bars; each `(EWC t)` cell
    carries `**`/`*` by `tier`. Table cells: `mean (EWC t)`; spread and top excess are percentages per
    horizon (two decimals), the latter gross and net of costs; undefined values print as `-`. With `spec.band` the signal tables add
    `banded % (EWC t)`, `banded net %` and `banded buys` (holding-band excess, its net and mean buy share). Before a
    market's signal tables comes its summary (`_summary_table`). After a signal's table, when the report
    has profiles, comes its one-month profile for the market ranking (`_profile_table`). With `spec.delist_grid`,
    a section after the markets prints the grid's scope statement, the share anchors and, per market, one line per
    signal, horizon and row set (`_grid_section`); the full cells are in the JSON.
    """
    spec = report.spec
    family = family_size(report)
    bonferroni = FWER / max(family, 1)
    out = [
        f"Signal lab report, {report.created_at:%Y-%m-%d}",
        f"markets: {', '.join(m.name for m in spec.markets)}",
        f"formation: {spec.formation_start} to {spec.formation_end or 'last month-end with data'}",
        (
            f"multiple testing: {family} tests{_unprinted_note(report)}; ** = Bonferroni 5 % (p < {_p(bonferroni)}, about |z| "
            f"{norm.isf(bonferroni / 2):.3g}; an upper bound, the tests are correlated) and t 3; "
            f"* = t 3 (p < {_p(P_T3)}); unmarked = exploratory"
            + ("; banded t is outside the family and never marked" if spec.band is not None else "")
        ),
    ]
    coverage = {c.market: c for c in report.coverage}
    for market in spec.markets:
        out += ["", f"== {market.name} =="]
        if market.name in coverage:
            out += _coverage_lines(coverage[market.name])
        if any(r.market == market.name and r.ranking == "market" for r in report.rows):
            out += ["", *_summary_table(report.rows, spec, market.name, family)]
        for signal in spec.signals:
            rows = [r for r in report.rows if r.market == market.name and r.signal == signal]
            if rows:
                out += ["", f"-- {market.name} / {signal} --", *_signal_table(rows, spec, family)]
            profiles = [
                p for p in report.profiles
                if p.market == market.name and p.signal == signal and _profile_printed(p, spec)
            ]  # fmt: skip
            if profiles:
                out += ["", f"-- {market.name} / {signal} one-month profile (market ranking) --"]
                out += _profile_table(profiles, spec, family)
    if report.delist_grids:
        out += _grid_section(report)
    out += ["", "== timings =="]
    out += [f"{t.stage}: {t.seconds:.1f} s" for t in report.timings]
    out += ["", "== notes =="]
    out += [f"- {n}" for n in report.notes]
    return "\n".join(out)
