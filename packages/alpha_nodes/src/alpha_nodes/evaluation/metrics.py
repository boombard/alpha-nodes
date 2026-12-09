"""Signal-lab metric assembly: one signal frame plus forward-return levels to `MetricRow`s.

Pandas glue over the cross-section and inference kernels, with no maths of its own
(documentation/design/finance/lenses.md, Calculation layers). Conventions (Rank IC, inference,
spread, top excess, turnover, net of costs): design/finance/evaluation.md, Evaluation, "Signal lab".
"""

import math
from collections.abc import Mapping

import numpy as np
import pandas as pd

from alpha_nodes.evaluation.models import (
    LabSpec,
    MarketSpec,
    MetricRow,
    PeriodSpec,
    ProfilePoint,
    ProfileRow,
    Ranking,
    SignalName,
    TStats,
)
from alpha_nodes.kernels.cross_section import (
    banded_members,
    bucket_means,
    bucket_turnover,
    forward_returns,
    member_mean,
    member_turnover,
    peer_percentile,
    present_mean,
    rank_ic,
)
from alpha_nodes.kernels.inference import (
    ewc_dof,
    ewc_p,
    ewc_t,
    llsw_nw_lag,
    naive_t,
    newey_west_t,
    nw_fixed_b_crit,
    nw_fixed_b_p,
)

ALL_PERIODS = "all"


def _finite_or_none(value: float) -> float | None:
    return None if math.isnan(value) else float(value)


def tstats(series: pd.Series, horizon: int) -> TStats:
    """Mean and t-statistics of a per-date series (design/finance/evaluation.md, Evaluation, Inference).

    Absent (NaN) dates are dropped and `n` counts what is left. Headline: the EWC t with
    `ewc_dof(n)` degrees of freedom and its Student p. Secondary: the Newey-West t with
    `llsw_nw_lag(n, horizon)` lags, no small-sample factor, with fixed-b p and 5 % critical
    value. The naive t is the foil. With fewer than two dates every statistic is None; an
    undefined t (zero variance) is None with a None p; with `ewc_dof(n) == 0` the EWC fields are None.
    """
    x = series.dropna().to_numpy(dtype=float)
    n = int(x.size)
    if n < 2:
        return TStats(
            mean=None, t_naive=None, t_ewc=None, p_ewc=None, ewc_dof=None,
            t_nw=None, p_nw=None, nw_crit=None, nw_lag=None, n=n,
        )  # fmt: skip
    nu = ewc_dof(n)
    t_ewc = ewc_t(x, nu)
    lag = llsw_nw_lag(n, horizon)
    t_nw = newey_west_t(x, lag, small_sample=False)
    mean = float(x.mean())
    t_clean = _finite_or_none(t_ewc)
    return TStats(
        mean=mean,
        t_naive=_finite_or_none(naive_t(x)),
        t_ewc=t_clean,
        se_ewc=None if not t_clean else abs(mean / t_clean),
        p_ewc=_finite_or_none(ewc_p(t_ewc, nu)),
        ewc_dof=nu if nu > 0 else None,
        t_nw=_finite_or_none(t_nw),
        p_nw=_finite_or_none(nw_fixed_b_p(t_nw, n, lag)),
        nw_crit=_finite_or_none(nw_fixed_b_crit(n, lag)),
        nw_lag=lag,
        n=n,
    )


def sector_codes(columns: pd.Index, sectors: Mapping[str, str | None]) -> np.ndarray:
    """One int sector code per column, for the grouped kernels; -1 for no (or unknown) sector."""
    labels = sorted({s for s in sectors.values() if s is not None})
    code = {label: i for i, label in enumerate(labels)}
    return np.array([code.get(sectors.get(c) or "", -1) for c in columns], dtype=np.intp)


def _mean_or_none(series: pd.Series) -> float | None:
    x = series.dropna()
    return float(x.mean()) if len(x) else None


def _net(gross: float | None, turnovers: list[float | None], round_trip: float) -> float | None:
    """`gross` less the given mean turnovers times the round-trip cost; None if any is None."""
    if gross is None or any(t is None for t in turnovers):
        return None
    return gross - sum(t for t in turnovers if t is not None) * round_trip


_Series = dict[str, pd.Series]
"""Per-date series of one (ranking, horizon): ic, spread, top_excess, turnovers, names, and with a band banded_*."""


def _series(
    signal: pd.DataFrame,
    levels: pd.DataFrame,
    groups: np.ndarray | None,
    horizon: int,
    spec: LabSpec,
) -> _Series:
    """The per-date series of one ranking and horizon over every formation date."""
    sig = signal.to_numpy(dtype=float)
    fwd = forward_returns(levels.to_numpy(dtype=float), horizon)
    min_group = spec.min_group if groups is not None else 1
    ic = rank_ic(sig, fwd, groups, min_group, spec.min_names)
    both = ~np.isnan(fwd) & ~np.isnan(sig)
    pct = peer_percentile(np.where(both, sig, np.nan), groups, min_group)
    top = spec.quantiles - 1
    means = bucket_means(pct, fwd, spec.quantiles, spec.min_names)
    universe = present_mean(pct, fwd, spec.min_names)
    excess = means[:, top] - universe
    out = {
        "ic": ic,
        "spread": means[:, top] - means[:, 0],
        "top_excess": excess,
        "bottom_mean": means[:, 0],
        "top_mean": means[:, top],
        "universe_mean": universe,
        "top_turnover": bucket_turnover(pct, spec.quantiles, top, horizon),
        "bottom_turnover": bucket_turnover(pct, spec.quantiles, 0, horizon),
        "names": both.sum(axis=1).astype(float),
    }
    if spec.band is not None:
        members = banded_members(pct, spec.quantiles, spec.band.exit_pct, horizon)
        excess = member_mean(members, fwd, spec.min_names) - universe
        buys, sells = member_turnover(members, horizon)
        # Turnover counts only on dates with a banded excess and both legs defined, so the mean
        # buys and mean sells cover the same dates (design/finance/evaluation.md, Signal lab conventions, Band).
        traded = ~np.isnan(excess) & ~np.isnan(buys) & ~np.isnan(sells)
        out["banded_excess"] = excess
        out["banded_buys"] = np.where(traded, buys, np.nan)
        out["banded_sells"] = np.where(traded, sells, np.nan)
    result: _Series = {k: pd.Series(v, index=signal.index) for k, v in out.items()}
    return result


def _window(series: _Series, period: PeriodSpec | None) -> _Series:
    """Restrict every series to formation dates in the period; None keeps all of them."""
    if period is None:
        return series
    start, end = pd.Timestamp(period.start), pd.Timestamp(period.end)
    window: _Series = {k: s.loc[(s.index >= start) & (s.index <= end)] for k, s in series.items()}
    return window


def _row(
    s: _Series,
    *,
    market: MarketSpec,
    name: SignalName,
    ranking: Ranking,
    horizon: int,
    period: str,
) -> MetricRow:
    counts: pd.Series = s["names"]
    names: pd.Series = counts.loc[counts > 0]
    spread, excess = tstats(s["spread"], horizon), tstats(s["top_excess"], horizon)
    top_turn, bottom_turn = _mean_or_none(s["top_turnover"]), _mean_or_none(s["bottom_turnover"])
    cost = market.cost.round_trip()
    banded_excess: TStats | None = None
    banded_buys: float | None = None
    banded_net: float | None = None
    if "banded_excess" in s:
        banded_excess = tstats(s["banded_excess"], horizon)
        banded_buys, banded_sells = _mean_or_none(s["banded_buys"]), _mean_or_none(s["banded_sells"])
        if banded_excess.mean is not None and banded_buys is not None and banded_sells is not None:
            costs = banded_buys * market.cost.buy_bps + banded_sells * market.cost.sell_bps
            banded_net = banded_excess.mean - costs / 1e4  # stamp duty is on buys only
    return MetricRow(
        market=market.name,
        signal=name,
        ranking=ranking,
        horizon=horizon,
        period=period,
        names_median=float(names.median()) if len(names) else None,
        ic=tstats(s["ic"], horizon),
        spread=spread,
        top_excess=excess,
        bottom_mean=_mean_or_none(s["bottom_mean"]),
        top_mean=_mean_or_none(s["top_mean"]),
        universe_mean=_mean_or_none(s["universe_mean"]),
        top_turnover=top_turn,
        spread_net=_net(spread.mean, [top_turn, bottom_turn], cost),
        top_excess_net=_net(excess.mean, [top_turn], cost),
        banded_excess=banded_excess,
        banded_buy_turnover=banded_buys,
        banded_excess_net=banded_net,
    )


def _windows(spec: LabSpec) -> list[tuple[str, PeriodSpec | None]]:
    """Period "all" (no restriction) first, then each of `spec.periods`."""
    return [(ALL_PERIODS, None), *((p.name, p) for p in spec.periods)]


def _check_aligned(signal: pd.DataFrame, levels: pd.DataFrame) -> None:
    if not signal.index.equals(levels.index) or not signal.columns.equals(levels.columns):
        raise ValueError("signal and levels must share index and columns")


def evaluate_signal(
    signal: pd.DataFrame,
    levels: pd.DataFrame,
    sectors: Mapping[str, str | None],
    *,
    spec: LabSpec,
    market: MarketSpec,
    name: SignalName,
) -> list[MetricRow]:
    """Evaluate one signal of one market: a `MetricRow` per ranking, horizon and period.

    `signal` and `levels` (total-return index sampled on the formation dates) share index and
    columns; horizons count formation rows. The per-date series are computed once per
    (ranking, horizon) over all formation dates, then sliced to each period ("all" first,
    then `spec.periods`). Rows are ordered by ranking, horizon, period. See design/finance/evaluation.md,
    Evaluation, "Signal lab" (Net: turnover times the market's round-trip cost).
    """
    _check_aligned(signal, levels)
    codes = sector_codes(signal.columns, sectors)
    windows = _windows(spec)
    rows: list[MetricRow] = []
    for ranking in spec.rankings:
        groups = codes if ranking == "sector" else None
        for horizon in spec.horizons:
            series = _series(signal, levels, groups, horizon, spec)
            for period_name, period in windows:
                rows.append(
                    _row(
                        _window(series, period),
                        market=market,
                        name=name,
                        ranking=ranking,
                        horizon=horizon,
                        period=period_name,
                    )
                )
    return rows


def _profile_points(ics: list[pd.Series]) -> list[ProfilePoint]:
    """Profile points from the per-k IC series (k = 1..K, already windowed), with the running `cum_ic`."""
    points: list[ProfilePoint] = []
    cum: float | None = 0.0
    for k, ic in enumerate(ics, start=1):
        stats = tstats(ic, 1)  # one-month returns do not overlap; persistence is left to the EWC t
        cum = None if cum is None or stats.mean is None else cum + stats.mean
        points.append(ProfilePoint(k=k, ic=stats, cum_ic=cum))
    return points


def evaluate_profile(
    signal: pd.DataFrame,
    levels: pd.DataFrame,
    sectors: Mapping[str, str | None],
    *,
    spec: LabSpec,
    market: MarketSpec,
    name: SignalName,
) -> list[ProfileRow]:
    """The one-month-return horizon profile of one signal: a `ProfileRow` per ranking and period.

    Takes the arguments of `evaluate_signal`. For k = 1..`spec.profile_months`, the rank IC (same
    ranking, `min_names` and `min_group` as the IC rows) of the signal at formation date t against
    the single-month return of month t + k, `forward_returns(levels, 1, skip=k-1)`. The IC series
    are computed once over all formation dates, then sliced per period. Rows are ordered by
    ranking, then period ("all" first); `[]` when `profile_months` is 0. At k = 1 the series is
    that of the h = 1 IC row. See design/finance/evaluation.md, Signal lab conventions, Horizon profile.
    """
    _check_aligned(signal, levels)
    if spec.profile_months == 0:
        return []
    codes = sector_codes(signal.columns, sectors)
    sig, lev = signal.to_numpy(dtype=float), levels.to_numpy(dtype=float)
    rows: list[ProfileRow] = []
    for ranking in spec.rankings:
        groups = codes if ranking == "sector" else None
        min_group = spec.min_group if groups is not None else 1
        per_k = [
            pd.Series(
                rank_ic(sig, forward_returns(lev, 1, skip=k - 1), groups, min_group, spec.min_names),
                index=signal.index,
            )
            for k in range(1, spec.profile_months + 1)
        ]
        for period_name, period in _windows(spec):
            windowed = [_window({"ic": ic}, period)["ic"] for ic in per_k]
            rows.append(
                ProfileRow(
                    market=market.name, signal=name, ranking=ranking, period=period_name,
                    points=_profile_points(windowed),
                )
            )  # fmt: skip
    return rows
