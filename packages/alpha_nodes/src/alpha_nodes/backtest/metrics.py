"""Performance metrics of the backtest and Holm inference across arms.

Per series: annualised geometric return, volatility, Sharpe over the cash rate, max drawdown of the NAV, annual
turnover and cost. Against a benchmark the monthly active return is tested by the lab's EWC t, and the p-values of
all arm x benchmark rows form one Holm family (design/finance/evaluation.md, Portfolio backtest, Metrics and
inference). Reuses `kernels.risk.max_drawdown`, `evaluation.metrics.tstats` and the lab's tier rule, so the
backtest has no statistics of its own. Research tooling: the lens path never imports it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import date
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from alpha_nodes.backtest.models import (
    ArmSeries,
    BacktestSpec,
    BenchmarkSeries,
    CoverageSummary,
    PerformanceRow,
)
from alpha_nodes.conventions import MONTHS_PER_YEAR
from alpha_nodes.evaluation.metrics import tstats
from alpha_nodes.evaluation.report import Family, tier
from alpha_nodes.kernels import (
    cagr,
    compound_nav,
    per_period_rate,
    realised_volatility,
    sharpe_ratio,
)
from alpha_nodes.kernels.risk import max_drawdown

if TYPE_CHECKING:
    from alpha_nodes.evaluation.models import PanelCoverage

BASE_ARM = "base"
"""Name of the arm the other arms are tested against (design/finance/evaluation.md, Portfolio backtest)."""


def coverage_summary(coverage: PanelCoverage) -> CoverageSummary:
    """The lab's `PanelCoverage` of one market as the plain `CoverageSummary` a `BacktestReport` stores.

    Exclusions are counted by their reason text; `late_starts` is the number of late-start names.
    """
    return CoverageSummary(
        market=coverage.market,
        members=coverage.members,
        excluded=dict(Counter(e.reason for e in coverage.exclusions)),
        late_starts=len(coverage.late_start),
    )


def performance(
    name: str,
    returns: Sequence[float],
    *,
    versus: tuple[str, Sequence[float]] | None = None,
    turnover: Sequence[float] | None = None,
    costs: Sequence[float] | None = None,
    cash_rate_annual: float = 0.0,
) -> PerformanceRow:
    """Summary statistics of one series of monthly returns, optionally tested against another.

    `returns` are net simple monthly returns. Return is the geometric annualisation, volatility the monthly sample
    standard deviation x sqrt(12), Sharpe the mean monthly return over the monthly equivalent of `cash_rate_annual`,
    annualised, over that volatility (None at zero volatility or under two months). Each is one kernel call
    (`compound_nav`, `cagr`, `realised_volatility`, `sharpe_ratio`, `per_period_rate`), so the kernels are the swap point. Max drawdown is of the NAV
    starting at 1. `turnover` (one-way, share of NAV per month) and `costs` (share of NAV per month) are annualised
    by x12. With `versus = (name, returns)` of the same length (callers align the dates), `active_*` are the mean
    of the monthly difference and its EWC t, p and degrees of freedom (`tstats(horizon=1)`); None when undefined,
    e.g. a constant difference. `holm_p` and `tier` stay None here; `performance_rows` sets them across arms.
    """
    r = np.asarray(returns, dtype=float)
    n = int(r.size)
    nav = compound_nav(r)
    cash_monthly = per_period_rate(cash_rate_annual, MONTHS_PER_YEAR)
    sharpe = sharpe_ratio(r, MONTHS_PER_YEAR, cash_monthly)
    active = None
    versus_name = None
    if versus is not None:
        versus_name, other = versus
        if len(other) != n:
            raise ValueError("a series and its versus must have the same length")
        active = tstats(pd.Series(r - np.asarray(other, dtype=float)), horizon=1)
    return PerformanceRow(
        series=name,
        versus=versus_name,
        months=n,
        ann_return=cagr(float(nav[0]), float(nav[-1]), n / MONTHS_PER_YEAR),
        ann_vol=realised_volatility(r, MONTHS_PER_YEAR),
        sharpe=None if np.isnan(sharpe) else sharpe,
        max_drawdown=float(max_drawdown(nav)),
        ann_turnover=None if turnover is None else float(np.mean(turnover)) * MONTHS_PER_YEAR,
        ann_cost=None if costs is None else float(np.mean(costs)) * MONTHS_PER_YEAR,
        active_mean=None if active is None else active.mean,
        active_t=None if active is None else active.t_ewc,
        active_p=None if active is None else active.p_ewc,
        active_nu=None if active is None else active.ewc_dof,
        holm_p=None,
        tier=None,
    )


def _aligned(dates: Sequence[date], other: BenchmarkSeries) -> tuple[list[int], list[float]]:
    """Positions in `dates` that `other` also has, and `other`'s returns on those dates (in `dates` order)."""
    theirs = dict(zip(other.dates, other.returns, strict=True))
    keep = [i for i, d in enumerate(dates) if d in theirs]
    return keep, [theirs[dates[i]] for i in keep]


def performance_rows(
    arms: Sequence[ArmSeries], benchmarks: Sequence[BenchmarkSeries], spec: BacktestSpec
) -> list[PerformanceRow]:
    """Every arm alone, against each benchmark and against the `base` arm, then every benchmark alone.

    Against rows are computed on the dates the two series share. The active-return EWC p-values of all
    arm x benchmark rows form one Holm family, those of the arm-vs-`base` rows (`family="arm"`, one per non-base
    arm; none when no arm is named `base`) a second: `holm_p` is the adjusted p within the family and `tier` the lab's verdict
    (`strong`, `t3` or `exploratory`; an undefined p is exploratory). Rows alone have neither. Arms report one-way
    turnover, the mean of the buy and sell shares. `spec.cash_rate_annual` is the Sharpe's cash rate.
    """
    rows: list[PerformanceRow] = []
    cash = spec.cash_rate_annual
    base_arm = next((a for a in arms if a.arm == BASE_ARM), None)
    base = (
        None
        if base_arm is None
        else BenchmarkSeries(
            name=BASE_ARM,
            dates=[m.formation_date for m in base_arm.months],
            returns=[m.net_return for m in base_arm.months],
        )
    )
    for arm in arms:
        dates = [m.formation_date for m in arm.months]
        net = [m.net_return for m in arm.months]
        turnover = [(m.buy_turnover + m.sell_turnover) / 2 for m in arm.months]
        costs = [m.cost for m in arm.months]
        rows.append(
            performance(arm.arm, net, turnover=turnover, costs=costs, cash_rate_annual=cash)
        )
        for other_series, family in [(b, "benchmark") for b in benchmarks] + (
            [(base, "arm")] if base is not None and arm.arm != BASE_ARM else []
        ):
            keep, other = _aligned(dates, other_series)
            row = performance(
                arm.arm,
                [net[i] for i in keep],
                versus=(other_series.name, other),
                turnover=[turnover[i] for i in keep],
                costs=[costs[i] for i in keep],
                cash_rate_annual=cash,
            )
            rows.append(row.model_copy(update={"family": family}))
    rows.extend(performance(b.name, b.returns, cash_rate_annual=cash) for b in benchmarks)
    return _with_holm(rows)


def _with_holm(rows: list[PerformanceRow]) -> list[PerformanceRow]:
    """`rows` with `holm_p` and `tier` set on the against rows, each `family` being its own Holm family of defined p-values."""
    families = {
        kind: Family(
            pvalues=tuple(r.active_p for r in rows if r.family == kind and r.active_p is not None)
        )
        for kind in ("benchmark", "arm")
    }
    out: list[PerformanceRow] = []
    for row in rows:
        if row.versus is None:
            out.append(row)
        else:
            p, family = row.active_p, families[row.family]
            out.append(
                row.model_copy(
                    update={
                        "holm_p": None if p is None else family.holm_p(p),
                        "tier": tier(p, family),
                    }
                )
            )
    return out
