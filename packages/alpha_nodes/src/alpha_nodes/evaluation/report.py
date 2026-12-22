"""The lab's config file and its plain-text report.

`LabConfig` is the YAML a `alpha-nodes lab CONFIG` run reads (a `sources:` block and a `lab:`
block); `render_text` turns a `LabReport` into the report printed on stdout. See
documentation/design/finance/evaluation.md, Evaluation, "Signal lab", Running it.
"""

from bisect import bisect_right
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path
from typing import Literal

import yaml
from lensgraph.sources import SourcesConfig
from pydantic import BaseModel, ConfigDict
from scipy.stats import norm
from scipy.stats import t as student_t

from alpha_nodes.evaluation.bounds import DELIST_GRID_NOTE
from alpha_nodes.evaluation.models import (
    DelistGrid,
    DifferenceRow,
    GridRowSet,
    LabReport,
    LabSpec,
    MetricRow,
    PanelCoverage,
    PanelExclusion,
    ProfileRow,
    TStats,
)

NONE = "-"
"""How an undefined value prints."""

DISAGREE_P = 0.05
"""EWC p-value below which the summary's `flag` column treats an IC or spread as large. A display
threshold for spotting IC/spread disagreement, not a significance rule (the multiple-testing bar is `tier`)."""

FWER = 0.05
"""Family-wise error rate the `strong` tier's Holm step-down targets, and the FDR of the BHY view."""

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


def num(value: float | None, decimals: int, scale: float = 1.0) -> str:
    """`value * scale` to `decimals` places; `-` when undefined. Shared with the backtest report."""
    return NONE if value is None else f"{value * scale:.{decimals}f}"


def _defined_p(stats: Sequence[TStats]) -> list[float]:
    return [s.p_ewc for s in stats if s.p_ewc is not None]


def family_pvalues(report: LabReport) -> list[float]:
    """The defined EWC p-values of every test in `report`: the family Holm runs over.

    Counts the IC, spread and top excess of every `MetricRow` (all rankings and periods) and the IC of
    every profile point. See documentation/design/finance/evaluation.md, Signal lab, Multiple testing.
    """
    stats = [s for r in report.rows for s in (r.ic, r.spread, r.top_excess)]
    stats += [pt.ic for row in report.profiles for pt in row.points]
    return _defined_p(stats)


def distinct_pvalues(report: LabReport) -> list[float]:
    """The defined EWC p-values of the distinct hypotheses: each cell counted once.

    Only the `all` period counts (it contains `pre` and `post`). A profile point at k = 1 is dropped when
    the same market, signal and ranking has an `all` h = 1 row with a defined IC p, since it is that row's
    IC (design/finance/evaluation.md, Horizon profile). Rankings and horizons still count separately.
    """
    rows = [r for r in report.rows if r.period == "all"]
    stats = [s for r in rows for s in (r.ic, r.spread, r.top_excess)]
    h1 = {(r.market, r.signal, r.ranking) for r in rows if r.horizon == 1 and r.ic.p_ewc is not None}
    for row in report.profiles:
        if row.period != "all":
            continue
        duplicated = (row.market, row.signal, row.ranking) in h1
        stats += [pt.ic for pt in row.points if not (pt.k == 1 and duplicated)]
    return _defined_p(stats)


def holm_adjusted(pvalues: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values, in ascending order of `pvalues` (sorted copy), capped at 1.

    `adj(b) = max_{j <= b} (M + 1 - j) p(j)`; rejecting `adj < alpha` is Holm's procedure, which controls
    the family-wise error under any dependence and dominates Bonferroni (Harvey-Liu-Zhu 2016, Table 3).
    Tied p-values get the same adjusted value.
    """
    ordered = sorted(pvalues)
    m = len(ordered)
    out: list[float] = []
    running = 0.0
    for j, p in enumerate(ordered):
        running = max(running, (m - j) * p)
        out.append(min(1.0, running))
    return out


def bhy_discoveries(pvalues: Sequence[float], fdr: float = FWER) -> int:
    """Number of discoveries of the Benjamini-Hochberg-Yekutieli step-up at FDR `fdr`.

    Rejects the `b` smallest p-values for the largest `b` with `p(b) <= b * fdr / (M c(M))` and
    `c(M) = sum_{j <= M} 1/j`, valid under arbitrary dependence (HLZ 2016, pp. 20-22).
    """
    ordered = sorted(pvalues)
    m = len(ordered)
    c = sum(1 / j for j in range(1, m + 1))
    return max((b for b, p in enumerate(ordered, start=1) if p <= b * fdr / (m * c)), default=0)


class Family(BaseModel):
    """The multiple-testing family of one report; see design/finance/evaluation.md, Multiple testing.

    `pvalues` is every defined EWC p in the run (N of them; Holm tiers run over these); `distinct` is the
    p-values of the distinct hypotheses (each cell once), the base of the BHY view.
    """

    model_config = ConfigDict(frozen=True)

    pvalues: tuple[float, ...]
    distinct: tuple[float, ...] = ()

    @cached_property
    def _sorted(self) -> list[float]:
        return sorted(self.pvalues)

    @cached_property
    def _adjusted(self) -> list[float]:
        return holm_adjusted(self.pvalues)

    @property
    def n(self) -> int:
        """`N`: the number of tests."""
        return len(self.pvalues)

    def holm_p(self, p: float) -> float:
        """Holm-adjusted p of the family member `p`; `ValueError` when `p` is not in the family.

        A non-member has no rank, so no adjusted value is defined (borrowing a neighbour's would be too small).
        """
        rank = bisect_right(self._sorted, p)
        if not rank or self._sorted[rank - 1] != p:
            raise ValueError(f"{p} is not a p-value of the family")
        return self._adjusted[rank - 1]

    @property
    def holm_discoveries(self) -> int:
        """Tests with Holm-adjusted p below `FWER` over all N."""
        return sum(a < FWER for a in self._adjusted)

    @property
    def bhy_discoveries(self) -> int:
        """BHY discoveries at FDR `FWER` over the distinct hypotheses."""
        return bhy_discoveries(self.distinct)


def build_family(report: LabReport) -> Family:
    """The `Family` of `report`: all defined EWC p-values plus the distinct-hypothesis p-values."""
    return Family(pvalues=tuple(family_pvalues(report)), distinct=tuple(distinct_pvalues(report)))


_NO_FAMILY = Family(pvalues=())
"""Placeholder family for cells printed without a marker (`_with_t(marked=False)` never consults it)."""

PRINTED_PROFILE_RANKING = "market"
"""The only ranking whose horizon-profile tables the text report prints."""


def _profile_printed(row: ProfileRow, spec: LabSpec) -> bool:
    """Whether `render_text` prints a profile table for `row` (the rest is in the JSON only)."""
    return (
        row.ranking == PRINTED_PROFILE_RANKING
        and row.signal in spec.evaluated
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


def tier(p: float | None, family: Family) -> Tier:
    """Classify an EWC p-value against `family`.

    `strong`: Holm-adjusted `p < 0.05` over the family and `p < P_T3`; `t3`: `p < P_T3`; else (also
    for an undefined p) `exploratory`. `p` must be a family member (`ValueError` otherwise).
    """
    if p is None:
        return "exploratory"
    if p < P_T3 and family.holm_p(p) < FWER:
        return "strong"
    return "t3" if p < P_T3 else "exploratory"


def t3_equivalents(report: LabReport) -> tuple[float, float] | None:
    """Min and max EWC t that `P_T3` is equivalent to, over the distinct `nu` of the report's rows.

    The `*` bar is a p-value; at the row's `nu` it is `t_nu.isf(P_T3 / 2)`, above 3 for finite `nu`.
    None when no row has a defined `nu`.
    """
    stats = [s for r in report.rows for s in (r.ic, r.spread, r.top_excess)]
    stats += [pt.ic for row in report.profiles for pt in row.points]
    nus = {s.ewc_dof for s in stats if s.ewc_dof}
    if not nus:
        return None
    ts = [float(student_t.isf(P_T3 / 2, nu)) for nu in nus]
    return min(ts), max(ts)


def _with_t(stats: TStats, decimals: int, family: Family, scale: float = 1.0, *, marked: bool = True) -> str:
    """`mean (EWC t)` plus the tier marker, e.g. `0.031 (4.12)**`; `-` when the mean is undefined.

    `marked=False` omits the marker, for statistics outside the multiple-testing family (the banded excess).
    """
    if stats.mean is None:
        return NONE
    marker = MARKERS[tier(stats.p_ewc, family)] if marked else ""
    return f"{num(stats.mean, decimals, scale)} ({num(stats.t_ewc, 2)}){marker}"


def p_value(value: float | None) -> str:
    """A p-value with 3 significant digits; `-` when undefined."""
    return NONE if value is None else f"{value:.3g}"


def _table(header: Sequence[str], body: Sequence[Sequence[str]]) -> list[str]:
    """Left-aligned first three columns, right-aligned rest, two spaces apart."""
    widths = [max(len(r[i]) for r in [header, *body]) for i in range(len(header))]

    def line(row: Sequence[str]) -> str:
        cells = [c.ljust(w) if i < 3 else c.rjust(w) for i, (c, w) in enumerate(zip(row, widths, strict=True))]
        return "  ".join(cells).rstrip()

    return [line(header), *(line(r) for r in body)]


def _reason_counts(items: list[PanelExclusion]) -> str:
    """`reason xN` per distinct reason, sorted and joined by `; `."""
    counts: dict[str, int] = {}
    for item in items:
        counts[item.reason] = counts.get(item.reason, 0) + 1
    return "; ".join(f"{r} x{n}" for r, n in sorted(counts.items()))


def _coverage_lines(cov: PanelCoverage) -> list[str]:
    lines = [f"coverage: {cov.members} members, {cov.with_prices} with prices"]
    lines.append("  exclusions: " + (_reason_counts(cov.exclusions) if cov.exclusions else "none"))
    if cov.no_fundamentals:
        lines.append(f"  no fundamentals: {len(cov.no_fundamentals)} ({_reason_counts(cov.no_fundamentals)})")
    lines.append(f"  late starts: {len(cov.late_start)}")
    lines.append(f"  suspect bars: {cov.suspect_bars}")
    if cov.suspect_reasons:
        lines.append("  suspect reasons: " + "; ".join(f"{r} x{n}" for r, n in sorted(cov.suspect_reasons.items())))
    lines += [f"  note: {n}" for n in cov.notes]
    return lines


def _signal_table(rows: list[MetricRow], spec: LabSpec, family: Family) -> list[str]:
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
            r.ranking, f"{r.horizon}m", r.period, num(r.names_median, 0), _with_t(r.ic, 3, family),
            p_value(r.ic.p_ewc), NONE if r.ic.ewc_dof is None else str(r.ic.ewc_dof),
            num(r.ic.t_nw, 2), p_value(r.ic.p_nw), NONE if r.ic.nw_lag is None else str(r.ic.nw_lag),
            num(r.ic.t_naive, 2), _with_t(r.spread, 2, family, 100), _with_t(r.top_excess, 2, family, 100),
            num(r.top_excess_net, 2, 100), num(r.top_turnover, 2),
        ]
        for r in order
    ]  # fmt: skip
    if spec.band is not None:
        for line, r in zip(body, order, strict=True):
            banded = NONE if r.banded_excess is None else _with_t(r.banded_excess, 2, family, 100, marked=False)
            line += [banded, num(r.banded_excess_net, 2, 100), num(r.banded_buy_turnover, 2)]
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


def _summary_table(rows: list[MetricRow], spec: LabSpec, market: str, family: Family) -> list[str]:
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
    for signal in spec.evaluated:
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


def _profile_table(profiles: list[ProfileRow], spec: LabSpec, family: Family) -> list[str]:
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
            line += [NONE, NONE] if point is None else [_with_t(point.ic, 3, family), num(point.cum_ic, 3)]
        body.append(line)
    return _table(header, body)


def _difference_table(rows: list[DifferenceRow], spec: LabSpec) -> list[str]:
    """The paired differences of one market: per pair, ranking, horizon and period, the mean, EWC t and p.

    Cells are `mean (EWC t)` with no tier marker (the differences are outside the multiple-testing
    family), spread and top excess in percent, plus the net differences (a's net minus b's).
    """
    periods = ["all", *(p.name for p in spec.periods)]
    pairs = [(d.a, d.b) for d in spec.differences]
    order = sorted(
        rows,
        key=lambda r: (
            pairs.index((r.a, r.b)),
            spec.rankings.index(r.ranking),
            spec.horizons.index(r.horizon),
            periods.index(r.period),
        ),
    )
    header = ["a - b", "ranking", "horizon", "period", "IC diff (EWC t)", "IC p", "spread % (EWC t)", "spread p",
              "top excess % (EWC t)", "top excess p", "spread net %", "top excess net %"]  # fmt: skip
    body = [
        [
            f"{r.a} - {r.b}", r.ranking, f"{r.horizon}m", r.period,
            _with_t(r.ic, 3, _NO_FAMILY, marked=False), p_value(r.ic.p_ewc),
            _with_t(r.spread, 2, _NO_FAMILY, 100, marked=False), p_value(r.spread.p_ewc),
            _with_t(r.top_excess, 2, _NO_FAMILY, 100, marked=False), p_value(r.top_excess.p_ewc),
            num(r.spread_net, 2, 100), num(r.top_excess_net, 2, 100),
        ]
        for r in order
    ]  # fmt: skip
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
    lo, hi = num(min(values), decimals, scale), num(max(values), decimals, scale)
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
        num(rs.se, 2, 100), _range(changes, 2), _range(shares, 1), f"{none}/{len(rs.break_evens)}",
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
            for signal in spec.evaluated
            for h in spec.horizons
            if (g := grids.get((signal, h))) is not None
            for rs in g.row_sets
        ]
        if body:
            out += ["", f"-- {market.name} delisting grid (market ranking, all periods; one se = EWC) --", *_table(header, body)]
    return out


def _multiple_testing_line(report: LabReport, family: Family) -> str:
    """The header's multiple-testing line: counts, the tier legend and the `*` bar's t-equivalent."""
    t3 = t3_equivalents(report)
    equivalent = (
        "" if t3 is None
        else f", an EWC t of about {t3[0]:.3g}" + (f" to {t3[1]:.3g}" if round(t3[1], 3) != round(t3[0], 3) else "")
        + " at the reported nu, not t 3"
    )  # fmt: skip
    return (
        f"multiple testing: {family.n} tests{_unprinted_note(report)}, {len(family.distinct)} distinct "
        f"hypotheses (all period; k = 1 profile points not repeated); Holm 5 % discoveries "
        f"{family.holm_discoveries} of {family.n}, BHY (FDR 5 %) discoveries {family.bhy_discoveries} "
        f"of {len(family.distinct)}; ** = Holm-adjusted p < 0.05 and p < {p_value(P_T3)} (an upper bound, the tests are "
        f"correlated); * = p < {p_value(P_T3)}{equivalent}; unmarked = exploratory"
        + ("; banded t is outside the family and never marked" if report.spec.band is not None else "")
    )


def render_text(report: LabReport) -> str:
    """The report as text: header, per market coverage and a table per signal, timings, notes.

    The header's `multiple testing` line gives the family size and the two bars; each `(EWC t)` cell
    carries `**`/`*` by `tier`. Table cells: `mean (EWC t)`; spread and top excess are percentages per
    horizon (two decimals), the latter gross and net of costs; undefined values print as `-`. With `spec.band` the signal tables add
    `banded % (EWC t)`, `banded net %` and `banded buys` (holding-band excess, its net and mean buy share). Before a
    market's signal tables comes its summary (`_summary_table`). After a signal's table, when the report
    has profiles, comes its one-month profile for the market ranking (`_profile_table`). With `spec.delist_grid`,
    a section after the markets prints the grid's scope statement, the share anchors and, per market, one line per
    signal, horizon and row set (`_grid_section`). Arms print as signals do. With differences, a section per
    market after the markets lists the paired differences without tier markers (`_difference_table`); the full cells are in the JSON. With `spec.overlaps`, a
    `signal overlap` section lists each pair's median rank correlation per market.
    """
    spec = report.spec
    family = build_family(report)
    out = [
        f"Signal lab report, {report.created_at:%Y-%m-%d}",
        f"markets: {', '.join(m.name for m in spec.markets)}",
        f"formation: {spec.formation_start} to {spec.formation_end or 'last month-end with data'}",
        _multiple_testing_line(report, family),
    ]
    coverage = {c.market: c for c in report.coverage}
    for market in spec.markets:
        out += ["", f"== {market.name} =="]
        if market.name in coverage:
            out += _coverage_lines(coverage[market.name])
        if any(r.market == market.name and r.ranking == "market" for r in report.rows):
            out += ["", *_summary_table(report.rows, spec, market.name, family)]
        for signal in spec.evaluated:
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
    for market in spec.markets:
        differences = [d for d in report.differences if d.market == market.name]
        if differences:
            out += ["", f"== {market.name} differences (a minus b; no tier markers) =="]
            out += _difference_table(differences, spec)
    if report.delist_grids:
        out += _grid_section(report)
    if report.overlaps:
        out += ["", "== signal overlap (median per-date rank correlation; quartiles; dates) =="]
        out += [
            f"{o.market}: {o.a} vs {o.b}: {num(o.median, 3)} ({num(o.q25, 3)} to {num(o.q75, 3)}; {o.n_dates})"
            for o in report.overlaps
        ]
    out += ["", "== timings =="]
    out += [f"{t.stage}: {t.seconds:.1f} s" for t in report.timings]
    out += ["", "== notes =="]
    out += [f"- {n}" for n in report.notes]
    return "\n".join(out)
