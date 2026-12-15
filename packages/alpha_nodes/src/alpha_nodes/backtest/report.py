"""Plain-text report of a `BacktestReport` (design/finance/evaluation.md, Portfolio backtest, Biases every report states).

`render_text` prints the header, the performance table with the lab's tier markers, per-arm notes and the
Biases and assumptions block, which is always present. Charts and the web view are elsewhere.
"""

from __future__ import annotations

from collections.abc import Sequence

from alpha_nodes.backtest.models import BacktestReport, PerformanceRow
from alpha_nodes.evaluation.report import FWER, MARKERS, NONE, P_T3, num, p_value
from alpha_nodes.portfolio.models import CostModel

BIASES_TITLE = "Biases and assumptions"


def _table(header: Sequence[str], body: Sequence[Sequence[str]]) -> list[str]:
    """Left-aligned first column, right-aligned rest, two spaces apart."""
    widths = [max(len(r[i]) for r in [header, *body]) for i in range(len(header))]
    return [
        "  ".join(
            c.ljust(w) if i == 0 else c.rjust(w)
            for i, (c, w) in enumerate(zip(row, widths, strict=True))
        ).rstrip()
        for row in [header, *body]
    ]


def _active_cell(row: PerformanceRow) -> str:
    """`mean % (EWC t)` plus the tier marker, e.g. `0.45 (3.10)*`; `-` when undefined."""
    if row.active_mean is None:
        return NONE
    marker = MARKERS[row.tier] if row.tier else ""
    return f"{num(row.active_mean, 2, 100)} ({num(row.active_t, 2)}){marker}"


def _performance_table(rows: Sequence[PerformanceRow]) -> list[str]:
    header = ["series", "months", "ann ret %", "ann vol %", "sharpe", "max dd %", "turnover %", "cost %",
              "active %/mo (EWC t)", "p", "nu", "holm p"]  # fmt: skip
    body = [
        [
            r.series if r.versus is None else f"{r.series} vs {r.versus}",
            str(r.months),
            num(r.ann_return, 2, 100),
            num(r.ann_vol, 2, 100),
            num(r.sharpe, 2),
            num(r.max_drawdown, 2, 100),
            num(r.ann_turnover, 0, 100),
            num(r.ann_cost, 2, 100),
            _active_cell(r) if r.versus else NONE,
            p_value(r.active_p),
            NONE if r.active_nu is None else str(r.active_nu),
            p_value(r.holm_p),
        ]
        for r in rows
    ]
    return _table(header, body)


def _cost_line(cost: CostModel) -> str:
    """One cost model in a line: bps ranges, fees, FX and source."""

    def span(d: dict[str, float]) -> str:
        return f"{min(d.values()):g}-{max(d.values()):g}" if d else NONE

    return (
        f"buy {span(cost.buy_bps)} bps, sell {span(cost.sell_bps)} bps by listing country, flat fee "
        f"{span(cost.flat_fee)} per trade, FX {cost.fx_bps:g} bps (source: {cost.source})"
    )


def _biases(report: BacktestReport) -> list[str]:
    """The block every report prints, whatever the run: the known biases and the cost assumptions."""
    lines = [
        BIASES_TITLE,
        (
            "- Survivorship: universes are current listings, so names that were delisted are missing "
            "(research/signal-lab-survivorship.md); the sign of the net bias is unknown."
        ),
        "- The screen uses today's market cap (`top_n_by_mcap`): look-ahead in selection.",
        "- Price-only signals: fundamental signals are not backtested (no point-in-time history in free data).",
        "- There is no AI gate: candidates are the top names by composite.",
        "- Whole shares are ignored: weights are continuous.",
    ]
    costs: dict[str, list[str]] = {}
    for arm in report.arms:
        costs.setdefault(_cost_line(arm.portfolio.cost), []).append(arm.arm)
    for line, names in costs.items():
        lines.append(f"- Costs ({', '.join(names)}): {line}.")
    lines.append("- Benchmarks are gross of costs and rebalance monthly at no cost.")
    return lines


def render_text(report: BacktestReport) -> str:
    """The report as text: header, performance table, notes per arm, then the Biases and assumptions block.

    The header gives the period, months, markets, arms, benchmarks and the number of tests (the active-return
    p-values of the Holm family). Table cells are percentages; an arm against a benchmark shows the mean monthly
    active return with its EWC t, marked `**` (Holm-adjusted p < 0.05 and p < 0.0027), `*` (p < 0.0027) or nothing
    (exploratory; marker rules as the lab's). Undefined values print as `-`.
    """
    dates = sorted({m.formation_date for a in report.arms for m in a.months})
    tests = sum(r.active_p is not None for r in report.rows)
    lines = [
        f"Backtest {report.id} ({report.config_name}), created {report.created_at:%Y-%m-%d %H:%M} UTC",
        f"period: {dates[0] if dates else NONE} to {dates[-1] if dates else NONE}, {len(dates)} months",
        f"markets: {', '.join(m.name for m in report.spec.markets)}",
        f"arms: {', '.join(a.arm for a in report.arms)}",
        f"benchmarks: {', '.join(b.name for b in report.benchmarks) or NONE}",
        (
            f"{tests} tests (active-return EWC p, Holm over arm x benchmark rows; ** = Holm-adjusted p < {FWER} and "
            f"p < {P_T3:.3g}, * = p < {P_T3:.3g}, unmarked = exploratory)"
        ),
        "",
        *_performance_table(report.rows),
        "",
        "notes: "
        + ", ".join(f"{a.arm} {sum(len(m.notes) for m in a.months)}" for a in report.arms),
    ]
    for c in report.coverage:
        excluded = sum(c.excluded.values())
        lines.append(
            f"coverage {c.market}: {c.members} members, {excluded} excluded, {c.late_starts} late starts"
        )
    lines += [f"note: {n}" for n in report.notes]
    return "\n".join([*lines, "", *_biases(report), ""])
