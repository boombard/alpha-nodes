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
    ArmSpec,
    DifferenceRow,
    LabSpec,
    MarketSpec,
    MetricRow,
    PeriodSpec,
    ProfilePoint,
    ProfileRow,
    Ranking,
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
    rank_mean,
    top_share,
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


def _nets(s: "_Series", market: MarketSpec) -> tuple[float | None, float | None]:
    """The spread and top-excess nets of a windowed series set: gross mean less turnover times round trip."""
    cost = market.cost.round_trip()
    top_turn, bottom_turn = _mean_or_none(s["top_turnover"]), _mean_or_none(s["bottom_turnover"])
    return (
        _net(_mean_or_none(s["spread"]), [top_turn, bottom_turn], cost),
        _net(_mean_or_none(s["top_excess"]), [top_turn], cost),
    )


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
    name: str,
    ranking: Ranking,
    horizon: int,
    period: str,
) -> MetricRow:
    counts: pd.Series = s["names"]
    names: pd.Series = counts.loc[counts > 0]
    spread, excess = tstats(s["spread"], horizon), tstats(s["top_excess"], horizon)
    top_turn = _mean_or_none(s["top_turnover"])
    spread_net, top_excess_net = _nets(s, market)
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
        spread_net=spread_net,
        top_excess_net=top_excess_net,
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


SignalFrames = pd.DataFrame | Mapping[Ranking, pd.DataFrame]
"""A signal as one frame (the same under every ranking) or one frame per ranking (an arm's)."""


def _frame_for(signal: SignalFrames, ranking: Ranking, levels: pd.DataFrame) -> pd.DataFrame:
    """The frame to rank under `ranking`, checked against `levels`."""
    frame = signal[ranking] if isinstance(signal, Mapping) else signal
    _check_aligned(frame, levels)
    return frame


def arm_frames(
    arm: ArmSpec,
    value: pd.DataFrame,
    profitability: pd.DataFrame,
    sectors: Mapping[str, str | None],
    *,
    spec: LabSpec,
) -> dict[Ranking, pd.DataFrame]:
    """The frame of one arm under each of `spec.rankings`, built within that ranking's peers.

    The peer group is the sector under `sector` ranking (sectors under `spec.min_group` names are
    absent) and the whole market under `market` ranking. `restricted`: `value` where `profitability`
    is present; `conditional`: `value` where the profitability's peer percentile, among the names
    holding both, is at least 0.5; `rank_sum`: the mean of the two peer percentiles. The result
    is ranked afterwards like any signal. See design/finance/evaluation.md, Signal lab conventions, Arms.
    """
    _check_aligned(value, profitability)
    codes = sector_codes(value.columns, sectors)
    v, p = value.to_numpy(dtype=float), profitability.to_numpy(dtype=float)
    out: dict[Ranking, pd.DataFrame] = {}
    for ranking in spec.rankings:
        groups = codes if ranking == "sector" else None
        min_group = spec.min_group if groups is not None else 1
        match arm.kind:
            case "restricted":
                arr = np.where(np.isnan(p), np.nan, v)
            case "conditional":
                arr = top_share(v, p, groups, min_group)
            case "rank_sum":
                arr = rank_mean(v, p, groups, min_group)
        out[ranking] = pd.DataFrame(arr, index=value.index, columns=value.columns)
    return out


def evaluate_signal(
    signal: SignalFrames,
    levels: pd.DataFrame,
    sectors: Mapping[str, str | None],
    *,
    spec: LabSpec,
    market: MarketSpec,
    name: str,
) -> list[MetricRow]:
    """Evaluate one signal or arm of one market: a `MetricRow` per ranking, horizon and period.

    `signal` and `levels` (total-return index sampled on the formation dates) share index and
    columns; horizons count formation rows. `signal` is one frame, or a mapping with a frame per
    ranking (an arm, see `arm_frames`). The per-date series are computed once per
    (ranking, horizon) over all formation dates, then sliced to each period ("all" first,
    then `spec.periods`). Rows are ordered by ranking, horizon, period. See design/finance/evaluation.md,
    Evaluation, "Signal lab" (Net: turnover times the market's round-trip cost).
    """
    codes = sector_codes(levels.columns, sectors)
    windows = _windows(spec)
    rows: list[MetricRow] = []
    for ranking in spec.rankings:
        frame = _frame_for(signal, ranking, levels)
        groups = codes if ranking == "sector" else None
        for horizon in spec.horizons:
            series = _series(frame, levels, groups, horizon, spec)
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


def evaluate_difference(
    a: SignalFrames,
    b: SignalFrames,
    levels: pd.DataFrame,
    sectors: Mapping[str, str | None],
    *,
    spec: LabSpec,
    market: MarketSpec,
    a_name: str,
    b_name: str,
) -> list[DifferenceRow]:
    """The paired difference `a - b` of two signals or arms: a `DifferenceRow` per ranking, horizon and period.

    The per-date series of each operand (IC, spread, top excess) are computed as for `evaluate_signal`;
    each row is the `tstats` of their difference over the dates where both are defined, so the
    t reflects the pairing, not two separate ts. The nets are a's net less b's. Rows are in
    `evaluate_signal`'s order. See design/finance/evaluation.md, Signal lab conventions, Paired differences.
    """
    codes = sector_codes(levels.columns, sectors)
    windows = _windows(spec)
    rows: list[DifferenceRow] = []
    for ranking in spec.rankings:
        groups = codes if ranking == "sector" else None
        frame_a, frame_b = _frame_for(a, ranking, levels), _frame_for(b, ranking, levels)
        for horizon in spec.horizons:
            series_a = _series(frame_a, levels, groups, horizon, spec)
            series_b = _series(frame_b, levels, groups, horizon, spec)
            for period_name, period in windows:
                sa, sb = _window(series_a, period), _window(series_b, period)
                (spread_a, top_a), (spread_b, top_b) = _nets(sa, market), _nets(sb, market)
                rows.append(
                    DifferenceRow(
                        market=market.name, a=a_name, b=b_name, ranking=ranking, horizon=horizon,
                        period=period_name,
                        ic=tstats(sa["ic"] - sb["ic"], horizon),
                        spread=tstats(sa["spread"] - sb["spread"], horizon),
                        top_excess=tstats(sa["top_excess"] - sb["top_excess"], horizon),
                        spread_net=None if spread_a is None or spread_b is None else spread_a - spread_b,
                        top_excess_net=None if top_a is None or top_b is None else top_a - top_b,
                    )
                )  # fmt: skip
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
    signal: SignalFrames,
    levels: pd.DataFrame,
    sectors: Mapping[str, str | None],
    *,
    spec: LabSpec,
    market: MarketSpec,
    name: str,
) -> list[ProfileRow]:
    """The one-month-return horizon profile of one signal: a `ProfileRow` per ranking and period.

    Takes the arguments of `evaluate_signal` (a mapping gives a frame per ranking). For k = 1..`spec.profile_months`, the rank IC (same
    ranking, `min_names` and `min_group` as the IC rows) of the signal at formation date t against
    the single-month return of month t + k, `forward_returns(levels, 1, skip=k-1)`. The IC series
    are computed once over all formation dates, then sliced per period. Rows are ordered by
    ranking, then period ("all" first); `[]` when `profile_months` is 0. At k = 1 the series is
    that of the h = 1 IC row. See design/finance/evaluation.md, Signal lab conventions, Horizon profile.
    """
    if spec.profile_months == 0:
        return []
    codes = sector_codes(levels.columns, sectors)
    lev = levels.to_numpy(dtype=float)
    rows: list[ProfileRow] = []
    for ranking in spec.rankings:
        frame = _frame_for(signal, ranking, levels)
        sig = frame.to_numpy(dtype=float)
        groups = codes if ranking == "sector" else None
        min_group = spec.min_group if groups is not None else 1
        per_k = [
            pd.Series(
                rank_ic(sig, forward_returns(lev, 1, skip=k - 1), groups, min_group, spec.min_names),
                index=frame.index,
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
