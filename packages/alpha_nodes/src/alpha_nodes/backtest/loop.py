"""The walk-forward rebalance loop and the benchmark series (design/finance/evaluation.md, Portfolio backtest).

`run_arm` builds one arm's portfolio at every formation date from the in-memory `BacktestPanel`, with the live
pipeline: lab signals -> `score_cross_section` (evidence from `walk_forward_evidence`) -> candidates ->
`expected_returns` -> Ledoit-Wolf covariance -> the arm's policy -> trades and costs -> the one-month return, after
which the weights drift. Nothing dated after a formation date reaches that date's weights. The loop is pure: the
caller loads the panel once and no step does I/O. `benchmark_series` gives the gross-of-cost comparison series.

Each step is a small private function so it is tested alone; `_Prepared` holds what is computed once per run
(signals, IC series, level lookups).
"""

import math
from collections.abc import Mapping, Sequence
from datetime import date
from typing import cast

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict

from alpha_nodes.backtest.evidence import ic_series, walk_forward_corr, walk_forward_evidence
from alpha_nodes.backtest.inputs import BacktestPanel
from alpha_nodes.backtest.models import (
    ArmSeries,
    ArmSpec,
    BacktestSpec,
    BenchmarkSeries,
    CandidateSpec,
    MonthRecord,
)
from alpha_nodes.conventions import MONTHS_PER_YEAR
from alpha_nodes.evaluation.signals import compute_signal, sample_levels
from alpha_nodes.kernels import peer_percentile
from alpha_nodes.kernels.portfolio import return_dispersion, unit_score
from alpha_nodes.peers import POOL_KEY
from alpha_nodes.portfolio.build import (
    MIN_OBS_FRACTION,
    expected_returns,
    guard_evidence,
    monthly_covariance,
)
from alpha_nodes.portfolio.models import (
    DROPPED_NOTE,
    NO_RETURNS_GAPS_WHY,
    BlendSpec,
    InfeasibleConstraints,
    OptimiserFailed,
    PolicyInputs,
    PortfolioSpec,
    SignalEvidence,
    SignalScores,
    TurnoverControl,
)
from alpha_nodes.portfolio.policies import Listing, policy_for
from alpha_nodes.portfolio.returns import lookback_days, returns_matrix
from alpha_nodes.portfolio.scoring import score_cross_section
from alpha_nodes.portfolio.trades import cost_rates

NO_TURNOVER_CONTROL = TurnoverControl()
"""Turnover control off: trade all the way to the target (the live behaviour)."""

EPS = 1e-12
"""Weight changes and weights below this are treated as zero."""


class _Prepared(BaseModel):
    """What one run computes once: signal values and IC series on the backtest's formation dates, and daily level lookups.

    `values[signal_id]` and the IC arrays are on `panel.formation`; `last_pos[p, j]` is the row of the last bar of
    symbol `j` at or before daily row `p` (-1 before its first), which gives the tolerance-aware level at any date.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True, extra="forbid")

    panel: BacktestPanel
    spec: BacktestSpec
    symbols: list[str]
    markets: list[str]  # market name of each symbol
    values: dict[str, np.ndarray]  # signal_id -> (formation x symbols)
    ic: dict[str, dict[str, np.ndarray]]  # market -> signal_id -> IC per formation row
    unit: dict[str, dict[str, np.ndarray]]  # market -> signal_id -> unit scores (formation x market symbols), NaN unranked
    levels: np.ndarray  # daily base-currency levels, (days x symbols)
    days: np.ndarray  # datetime64[D] of each daily row
    last_pos: np.ndarray


def _day(formation: pd.DatetimeIndex, t: int) -> date:
    """The calendar date of formation index `t`."""
    return cast(pd.Timestamp, formation[t]).date()


def _on_formation(frame: pd.DataFrame, formation: pd.DatetimeIndex) -> pd.DataFrame:
    """`frame` (indexed by one market's month-end sessions) re-indexed to the backtest's formation dates by calendar month."""
    by_month = frame.copy()
    by_month.index = pd.DatetimeIndex(frame.index).to_period("M")
    out = by_month.reindex(formation.to_period("M"))
    out.index = formation
    return out


def _prepare(panel: BacktestPanel, spec: BacktestSpec) -> _Prepared:
    """Compute the per-run state: lab signals per market, then each signal's IC series per market (once, up front)."""
    symbols = list(panel.base_tr.columns)
    n = len(symbols)
    col = {s: j for j, s in enumerate(symbols)}
    markets = [""] * n
    for name, market_panel in panel.panels.items():
        for s in market_panel.tr.columns:
            if s in col:
                markets[col[s]] = name
    formation = panel.formation
    values = {s.signal_id: np.full((len(formation), n), np.nan) for s in spec.signals}
    ic: dict[str, dict[str, np.ndarray]] = {}
    unit: dict[str, dict[str, np.ndarray]] = {}
    for name, market_panel in panel.panels.items():
        cols = [col[s] for s in market_panel.tr.columns if s in col]
        names = [symbols[j] for j in cols]
        levels = _on_formation(sample_levels(market_panel, spec.bar_tolerance_days), formation)[
            names
        ]
        ic[name], unit[name] = {}, {}
        raw: dict[str, np.ndarray] = {}
        for signal in spec.signals:
            if signal.field not in raw:
                frame = compute_signal(signal.field, market_panel, spec.bar_tolerance_days)  # type: ignore[arg-type]  # validated lab names
                raw[signal.field] = _on_formation(frame, formation)[names].to_numpy(dtype=float)
            sig = raw[signal.field]
            values[signal.signal_id][:, cols] = sig
            ic[name][signal.signal_id] = ic_series(
                peer_percentile(signal.sign * sig), levels.to_numpy(dtype=float)
            )
            pct = peer_percentile(sig)  # market-wide ranking, as for the IC
            unit[name][signal.signal_id] = np.where(np.isnan(pct), np.nan, unit_score(pct, signal.sign))
    level_values = panel.base_tr.to_numpy(dtype=float)
    rows = np.arange(len(level_values))[:, None]
    last_pos = np.maximum.accumulate(np.where(np.isfinite(level_values), rows, -1), axis=0)
    return _Prepared(
        panel=panel, spec=spec, symbols=symbols, markets=markets, values=values, ic=ic, unit=unit,
        levels=level_values, days=panel.base_tr.index.to_numpy().astype("datetime64[D]"),
        last_pos=last_pos,
    )  # fmt: skip


def _row_of(prep: _Prepared, t: int) -> int:
    """The daily row of formation date `t` (the last row on or before it)."""
    return int(prep.panel.base_tr.index.searchsorted(prep.panel.formation[t], side="right")) - 1


def _formation_rows(prep: _Prepared) -> list[int]:
    """Formation indices a run steps through: from `spec.start`, each with a following formation date."""
    formation = prep.panel.formation
    # Starts at 1, not 0: the evidence at `t` needs the IC rows of earlier months (`walk_forward_evidence` needs t >= 1).
    return [t for t in range(1, len(formation) - 1) if _day(formation, t) >= prep.spec.start]


def _level_row(prep: _Prepared, row: int) -> tuple[np.ndarray, np.ndarray]:
    """Each symbol's last level at or before daily `row` and whether that bar is within `bar_tolerance_days` of it."""
    pos = prep.last_pos[row]
    cols = np.arange(len(prep.symbols))
    level = np.where(pos >= 0, prep.levels[np.maximum(pos, 0), cols], np.nan)
    age = (prep.days[row] - prep.days[np.maximum(pos, 0)]).astype(int)
    fresh = (pos >= 0) & (age <= prep.spec.bar_tolerance_days)
    return level, fresh


def _scores_at(prep: _Prepared, t: int, blend: BlendSpec) -> SignalScores:
    """Step 1: the live scores at formation `t`: signal values, peer chains `[country, pool]`, walk-forward evidence.

    Raises `EvidenceAfterFormation` (live guard) if any evidence reaches the formation date.
    """
    panel, spec = prep.panel, prep.spec
    formation = panel.formation
    evidence: list[SignalEvidence] = []
    for name, series in prep.ic.items():
        evidence += walk_forward_evidence(series, formation, t, name, spec.evidence)
    corr = (
        {name: walk_forward_corr(z, t, spec.evidence) for name, z in prep.unit.items()}
        if blend.weighting == "ridge"
        else None
    )
    values = {
        sid: [None if np.isnan(v) else float(v) for v in arr[t]] for sid, arr in prep.values.items()
    }
    chains = {sid: [[panel.listing_country[s], POOL_KEY] for s in prep.symbols] for sid in prep.values}
    result = score_cross_section(
        effective_date=_day(formation, t), signals=spec.signals, symbols=prep.symbols,
        markets=prep.markets, sectors=[panel.sector.get(s) for s in prep.symbols], values=values,
        chains=chains, min_peers=spec.min_peers, evidence=evidence, blend=blend, corr=corr,
    )  # fmt: skip
    guard_evidence(result)
    return result


def _candidates(
    composite: Mapping[str, float], region: Mapping[str, str | None], spec: CandidateSpec
) -> dict[str, float]:
    """Step 2: symbol -> composite of the month's candidates.

    Quota mode keeps the top `per_region[label]` names of each region by composite (ties by symbol; a region with
    fewer takes all; a name with no listed region is never a candidate). Screen mode keeps every scored name.
    """
    if spec.mode == "screen":
        return dict(composite)
    chosen: dict[str, float] = {}
    for label, quota in (spec.per_region or {}).items():
        members = sorted(
            (s for s in composite if region.get(s) == label), key=lambda s: (-composite[s], s)
        )
        chosen.update({s: composite[s] for s in members[:quota]})
    return dict(sorted(chosen.items(), key=lambda kv: (-kv[1], kv[0])))


def _composites(scores: SignalScores) -> dict[str, float]:
    """The scored names' composites (those without one are not scored)."""
    return {s: c for s, c in zip(scores.symbols, scores.composite, strict=True) if c is not None}


def _dispersion_at(prep: _Prepared, t: int, portfolio: PortfolioSpec) -> float:
    """`D_t`: `return_dispersion` over the whole screen's base-currency levels on or before formation `t`."""
    sessions = portfolio.dispersion_window_sessions
    n_rows = portfolio.dispersion_windows * sessions + 1
    end = _row_of(prep, t) + 1
    return return_dispersion(
        prep.levels[max(0, end - n_rows) : end], sessions, portfolio.dispersion_windows
    )


def _covariance_at(
    prep: _Prepared, t: int, symbols: Sequence[str], portfolio: PortfolioSpec
) -> tuple[list[str], np.ndarray, np.ndarray, list[str]]:
    """Step 3b: kept symbols, their monthly covariance (`cov_estimator`), their monthly volatilities and a note per dropped symbol.

    The live rule on levels up to `t` only: each symbol's own bars are turned into weekly (W-FRI, the current week
    cut at `t`) or daily returns by `returns_matrix`, the last `cov_window` of them; `ReturnsMatrix.complete()`
    zero-fills a closed-market week and drops a symbol with other gaps or fewer than `MIN_OBS_FRACTION` of the window.
    """
    row = _row_of(prep, t)
    base = prep.panel.base_tr
    day = cast(pd.Timestamp, base.index[row])
    back = pd.Timedelta(days=lookback_days(portfolio.cov_window, portfolio.cov_frequency))
    lo = int(base.index.searchsorted(cast(pd.Timestamp, day - back)))  # pyright: ignore[reportCallIssue, reportArgumentType]
    window = base.iloc[lo : row + 1][list(symbols)]
    bars: dict[str, pd.DataFrame] = {}
    excluded: dict[str, str] = {}
    for s in symbols:
        levels = window[s].dropna()
        if levels.empty:
            excluded[s] = "no bars"
        else:
            bars[s] = pd.DataFrame({"tr": levels, "fxv": 1.0, "suspect": False})
    matrix = returns_matrix(
        bars, symbols, excluded, end=day.date(), periods=portfolio.cov_window,
        frequency=portfolio.cov_frequency, base_currency=portfolio.base_currency,
        min_obs=math.ceil(MIN_OBS_FRACTION * portfolio.cov_window),
    )  # fmt: skip
    complete = matrix.complete()
    kept = [s for s in symbols if s in complete.columns]
    notes = [
        DROPPED_NOTE.format(symbol=s, why=matrix.excluded.get(s, NO_RETURNS_GAPS_WHY))
        for s in symbols
        if s not in kept
    ]
    if not kept:
        return [], np.zeros((0, 0)), np.zeros(0), notes
    cov, vol = monthly_covariance(complete[kept].to_numpy(dtype=float), portfolio)
    return kept, cov, vol, notes


class _Trading(BaseModel):
    """The outcome of one month's trades: weights after trading, cost (fraction of NAV), turnovers and notes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    weights: dict[str, float]
    cost: float
    buy_turnover: float
    sell_turnover: float
    notes: list[str]


def _controlled(before: float, after: float, turnover: TurnoverControl) -> float:
    """The weight a name is traded towards once turnover control is applied (design/finance/portfolio.md, Turnover control).

    A name leaving the target (target 0, held) is always sold in full, so no residual tail of ever-smaller
    positions builds up; otherwise a gap under `band` (judged on the full gap to the target) means no
    trade, and any other name moves `fraction` of the way. Defaults return `after` unchanged.
    """
    if turnover.is_off:
        return after
    if after <= EPS and before > EPS:
        return after
    gap = after - before
    if abs(gap) < turnover.band:
        return before
    return before + turnover.fraction * gap


def _apply_trades(
    drifted: Mapping[str, float],
    target: Mapping[str, float],
    *,
    nav: float,
    portfolio: PortfolioSpec,
    listings: Mapping[str, Listing],
    turnover: TurnoverControl = NO_TURNOVER_CONTROL,
) -> _Trading:
    """Step 5: trade from the drifted weights towards `target` with the cost formula and the minimum trade.

    Turnover control (`_controlled`: rebalance band, partial rebalance; `turnover`) first replaces each name's target by the
    weight it is traded towards; the minimum trade then applies to that move.
    A trade below `min_trade_value / nav` is not made (the drifted weight stays and the policy weight is noted)
    unless it is a full exit. Each trade made costs `|delta| * rate + flat_fee / nav`, with the live rule's `rate` and
    `flat_fee` from `trades.cost_rates` (`MissingCostEntry` if the country has no entry); this function only scales to NAV. Skipped sells
    could leave more than 100 % invested, so the buys are scaled back to keep cash non-negative.
    """
    threshold = portfolio.min_trade_value / nav
    final: dict[str, float] = {}
    made: dict[str, float] = {}
    notes: list[str] = []
    for s in sorted(set(drifted) | set(target)):
        before, after = drifted.get(s, 0.0), _controlled(drifted.get(s, 0.0), target.get(s, 0.0), turnover)
        delta = after - before
        if abs(delta) < EPS:
            final[s] = before
            continue
        if abs(delta) < threshold and not (after <= EPS and before > EPS):
            final[s] = before
            notes.append(
                f"{s}: trade {delta:+.4f} below the minimum, kept {before:.4f} (policy weight {after:.4f})"
            )
            continue
        final[s], made[s] = after, delta
    excess = sum(final.values()) - 1.0
    buys = sum(d for d in made.values() if d > 0)
    if excess > EPS and buys > 0:
        scale = max(0.0, (buys - excess) / buys)
        for s, d in list(made.items()):
            if d > 0:
                made[s] = d * scale
                final[s] = drifted.get(s, 0.0) + made[s]
        notes.append(f"buys scaled by {scale:.3f}: skipped sells left the account over-invested")
    cost, bought, sold = 0.0, 0.0, 0.0
    for s, d in made.items():
        if abs(d) < EPS:
            continue
        listing = listings[s]
        flat, rate = cost_rates(listing.country, listing.currency, "buy" if d > 0 else "sell", portfolio, s)
        cost += abs(d) * rate + flat / nav  # the fee is in base currency; weights are fractions of NAV
        bought, sold = (bought + d, sold) if d > 0 else (bought, sold - d)
    return _Trading(
        weights={s: w for s, w in final.items() if w > EPS}, cost=cost, buy_turnover=bought,
        sell_turnover=sold, notes=notes,
    )  # fmt: skip


def _month_returns(prep: _Prepared, t: int) -> tuple[np.ndarray, np.ndarray]:
    """Each symbol's base-currency total return from formation `t` to `t + 1`, and whether it has a bar at `t + 1`.

    The return is to the symbol's last bar up to the next date, so a name with no bar there (delisted, halted) exits
    at its last bar (a zero return when it has none after `t`). NaN where the symbol had no level at `t`.
    """
    row0, row1 = _row_of(prep, t), _row_of(prep, t + 1)
    start, fresh0 = _level_row(prep, row0)
    end_pos = prep.last_pos[row1]
    end = np.where(
        end_pos >= 0, prep.levels[np.maximum(end_pos, 0), np.arange(len(prep.symbols))], np.nan
    )
    _, fresh1 = _level_row(prep, row1)
    with np.errstate(invalid="ignore", divide="ignore"):
        ret = np.where(fresh0, end / start - 1.0, np.nan)
    return ret, fresh1


def _equal_return(ret: np.ndarray, members: np.ndarray, cash_monthly: float) -> float:
    """Mean return of `members` (a boolean mask); the cash return when there are none."""
    picked = ret[members & np.isfinite(ret)]
    return float(picked.mean()) if picked.size else cash_monthly


def run_arm(panel: BacktestPanel, spec: BacktestSpec, arm: ArmSpec) -> ArmSeries:
    """One arm's walk-forward run: monthly portfolios from `spec.start` to the last formation date with a following month.

    The arm's blend, candidates and portfolio settings are `spec.resolved(arm)` and its turnover control `spec.turnover_for(arm)`; its `evidence`, if set, replaces the spec's. At each date the loop scores, picks
    candidates, builds mu and the covariance, asks the policy for target weights, trades from the drifted weights
    (`_apply_trades`), and earns the next month's return: `sum w_i r_i + cash * cash_rate_annual / 12` gross, less the
    cost. Weights drift as `w (1 + r) / (1 + gross)` while NAV compounds by `1 + gross - cost`, so the cost
    shortfall sits in cash. A held name with no bar at the next date, or no fresh level at `t`, exits (its proceeds
    become cash; with no fresh level its return is booked at zero). A month where the policy cannot run (no candidates, no dispersion or covariance, an infeasible or failed
    solve) keeps the drifted weights and records why. Whole shares are ignored.
    """
    blend, candidate_spec, portfolio = spec.resolved(arm)
    turnover = spec.turnover_for(arm)
    if arm.evidence is not None:  # the arm's own evidence window (only the scoring step reads it)
        spec = spec.model_copy(update={"evidence": arm.evidence})
    prep = _prepare(panel, spec)
    col = {s: j for j, s in enumerate(prep.symbols)}
    listings = {
        s: Listing(country=panel.listing_country[s], currency=panel.currency[s])
        for s in prep.symbols
    }
    cash_monthly = spec.cash_rate_annual / MONTHS_PER_YEAR
    drifted: dict[str, float] = {}
    nav = portfolio.account_value
    months: list[MonthRecord] = []
    for t in _formation_rows(prep):
        notes: list[str] = []
        scores = _scores_at(prep, t, blend)
        candidates = _candidates(_composites(scores), panel.region, candidate_spec)
        solver_status: str | None = None
        binding: list[str] = []
        target: dict[str, float] | None = None
        needs_dispersion = portfolio.mu_scale == "dispersion"
        dispersion = _dispersion_at(prep, t, portfolio) if candidates and needs_dispersion else float("nan")
        if not candidates:
            notes.append("no candidates: weights kept")
        elif needs_dispersion and not np.isfinite(dispersion):
            notes.append("return dispersion undefined: weights kept")
        else:
            kept, cov, vol, cov_notes = _covariance_at(prep, t, list(candidates), portfolio)
            notes += cov_notes
            if not kept:
                notes.append("no candidate has a full covariance window: weights kept")
            else:
                inputs = PolicyInputs(
                    formation_date=scores.effective_date,
                    expected=expected_returns(
                        scores, kept, vol.tolist() if portfolio.mu_scale == "own_vol" else dispersion
                    ),
                    cov_monthly=cov,
                    sectors=[panel.sector.get(s) for s in kept],
                    regions=[panel.region.get(s) for s in kept],
                    current=dict(drifted),
                    spec=portfolio,
                )
                try:
                    result = policy_for(portfolio, listings).target_weights(inputs)
                except (InfeasibleConstraints, OptimiserFailed) as exc:
                    solver_status = (
                        "infeasible" if isinstance(exc, InfeasibleConstraints) else "failed"
                    )
                    notes.append(f"{solver_status} solve ({exc}): drifted weights kept")
                else:
                    target, solver_status, binding = (
                        result.weights,
                        result.solver_status,
                        list(result.binding),
                    )
        if target is None:
            trading = _Trading(
                weights=dict(drifted), cost=0.0, buy_turnover=0.0, sell_turnover=0.0, notes=[]
            )
        else:
            trading = _apply_trades(
                drifted, target, nav=nav, portfolio=portfolio, listings=listings, turnover=turnover
            )
        notes += trading.notes
        weights = trading.weights
        ret, has_next = _month_returns(prep, t)
        cash = 1.0 - sum(weights.values())
        gross = cash * cash_monthly
        stays: dict[str, bool] = {}  # held name -> still held (fresh level now and a bar at the next date)
        for s, w in weights.items():
            r = ret[col[s]]
            stays[s] = bool(has_next[col[s]]) and bool(np.isfinite(r))
            if not np.isfinite(r):
                notes.append(f"{s}: no fresh level at the formation date, exited at once at a zero return")
                r = 0.0
            elif not has_next[col[s]]:
                notes.append(f"{s}: no bar at the next formation date, exited at its last bar")
            gross += w * r
        months.append(
            MonthRecord(
                formation_date=scores.effective_date, weights=weights, previous_weights=dict(drifted),
                candidates=candidates, cash=cash, n_candidates=len(candidates),
                buy_turnover=trading.buy_turnover, sell_turnover=trading.sell_turnover, cost=trading.cost,
                gross_return=gross, net_return=gross - trading.cost, binding=binding,
                solver_status=solver_status, notes=notes,
            )
        )  # fmt: skip
        nav *= 1.0 + gross - trading.cost
        # Drift divides by 1 + gross while NAV compounds by 1 + gross - cost: the cost shortfall sits in cash.
        drifted = {
            s: w * (1.0 + max(ret[col[s]], -1.0)) / (1.0 + gross) for s, w in weights.items() if stays[s]
        }
    return ArmSeries(
        arm=arm.name, blend=blend, candidates=candidate_spec, portfolio=portfolio, turnover=turnover,
        months=months,
    )


def benchmark_series(panel: BacktestPanel, spec: BacktestSpec, name: str) -> BenchmarkSeries:
    """A benchmark's monthly returns on the same formation dates as the arms, gross of costs and rebalanced monthly.

    `screen_equal`: equal weight over every screen member with a bar at the formation date. `candidates_equal`:
    equal weight over the candidates of the base settings (`spec.blend`, `spec.candidates`). A month with no members
    earns the cash rate.

    Raises:
        ValueError: `name` is not one of the two benchmarks.
    """
    if name not in ("screen_equal", "candidates_equal"):
        raise ValueError(f"unknown benchmark {name!r}")
    prep = _prepare(panel, spec)
    col = {s: j for j, s in enumerate(prep.symbols)}
    cash_monthly = spec.cash_rate_annual / MONTHS_PER_YEAR
    dates: list[date] = []
    returns: list[float] = []
    for t in _formation_rows(prep):
        ret, _ = _month_returns(prep, t)
        if name == "screen_equal":
            members = np.isfinite(ret)
        else:
            chosen = _candidates(
                _composites(_scores_at(prep, t, spec.blend)), panel.region, spec.candidates
            )
            members = np.zeros(len(prep.symbols), dtype=bool)
            members[[col[s] for s in chosen]] = True
        dates.append(_day(panel.formation, t))
        returns.append(_equal_return(ret, members, cash_monthly))
    return BenchmarkSeries(name=name, dates=dates, returns=returns)
