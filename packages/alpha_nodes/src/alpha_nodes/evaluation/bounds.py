"""The delisting sensitivity grid: how large a missing-delisting effect would have to be to move a result.

The lab's universes drop names that delist inside a holding period (`forward_returns` is NaN when the
end level is absent). This module puts them back as an *assumption grid*: for each bucket `b` and horizon
`h` months, `delta_b = share_b(h) x (R_hp - m_b)` with `m_b` the survivors' mean forward return (the lab's
own number) and `R_hp = (1 + drift)(1 + terminal) - 1` the return of a name that delists within `h`
(zero return after delisting). It bounds only the dropped-delisting effect; it says nothing about
selection on later success, shows the bias required to move the result and not a measured bias, and
every value is an assumption. Pure Python: no pandas, no I/O.

The full specification, with the papers each value comes from, is section 7 item 4 of
documentation/research/signal-lab-survivorship.md; design/finance/evaluation.md, Signal lab conventions
(Delisting grid) holds the rules. `DelistGridSpec` (evaluation.models) carries the configurable values.
"""

from collections.abc import Sequence
from typing import Literal

from alpha_nodes.conventions import MONTHS_PER_YEAR
from alpha_nodes.evaluation.models import (
    BreakEven,
    DelistGrid,
    DelistGridSpec,
    GridCell,
    GridRowSet,
    MetricRow,
)

Bucket = Literal["bottom", "top", "universe"]

# Eisdorfer (2008) Table 2, p. 35: share of the bucket delisting within the holding period, all delisting
# types, no size filter, as (share at h = 6, share at h = 12). Extreme deciles applied to quartiles: an
# upper-side assumption (survivorship note, section 7 item 4).
SHARE_ANCHORS: dict[Bucket, tuple[float, float]] = {
    "bottom": (0.111, 0.200),
    "top": (0.084, 0.112),
    "universe": (0.033, 0.066),
}

# Eisdorfer Figure 1, p. 7: market-adjusted 24-month average returns of all bankrupt and all merged firms,
# used as upper bounds on the pre-delisting drift, scaled by min(h, 24) / 24 (an assumption).
CAP_FAIL = -0.63
CAP_MERGE = 0.47
CAP_MONTHS = 24

# Eisdorfer Table 2, general column: 55.9 % of delisted names merge, 44.1 % fail (universe mix); about 85 %
# of delisted top-decile names merge (86.4 % and 84.8 %), so 0.85 is used for both horizons.
UNIVERSE_MERGER_WEIGHT = 0.56
TOP_MERGER_WEIGHT = 0.85

DELIST_GRID_NOTE = (
    "Delisting sensitivity grid: bounds only the dropped-delisting effect (names that delist inside a holding "
    "period are missing from the survivor-only means). It says nothing about selection on later success, the "
    "other survivorship effect. It shows the bias required to move a result (the break-even share), not a "
    "measured bias (the break-even share is the smallest one at which the full change, the paired universe "
    "term included, reaches one standard error); every share, terminal return and drift in it is an "
    "assumption, with the extreme-decile "
    "shares of Eisdorfer (2008) applied to quartiles. Spread change = -delta_bottom (failures only); "
    "top-excess change = delta_top - delta_universe. See documentation/research/signal-lab-survivorship.md, "
    "section 7 item 4."
)
"""Scope statement of the grid, printed in the report section and carried in `LabReport.notes`."""

ANCHOR = "anchor"
"""Share kind of the Eisdorfer anchor; the low cases are named by their annual rate, e.g. `0.5%/yr`."""


def anchor_share(bucket: Bucket, horizon: int) -> float:
    """Eisdorfer share of `bucket`'s names delisting within `horizon` months (interpolated).

    Linear through (0, 0) and the 6-month anchor, linear between the 6- and 12-month anchors, and
    `anchor_12 x h / 12` beyond 12 (assumptions; section 7 item 4).
    """
    at6, at12 = SHARE_ANCHORS[bucket]
    if horizon <= 6:
        return at6 * horizon / 6
    if horizon <= 12:
        return at6 + (at12 - at6) * (horizon - 6) / 6
    return at12 * horizon / 12


def low_share(rate: float, horizon: int) -> float:
    """A low-case share given per year, scaled to `horizon` months by `h / 12`."""
    return rate * horizon / MONTHS_PER_YEAR


def drift_cap(kind: Literal["fail", "merge"], horizon: int) -> float:
    """The pre-delisting drift cap over `horizon` months: the 24-month figure times `min(h, 24) / 24`."""
    cap = CAP_FAIL if kind == "fail" else CAP_MERGE
    return cap * min(horizon, CAP_MONTHS) / CAP_MONTHS


def r_hp(drift: float, cap: float, terminal: float) -> float:
    """`R_hp = (1 + drift x cap)(1 + terminal) - 1`: holding-period return of a name delisting within `h`.

    `drift` is the grid point (a fraction of `cap`, which is already scaled to the horizon).
    """
    return (1 + drift * cap) * (1 + terminal) - 1


def break_even_share(coef: float, se: float | None) -> float | None:
    """Smallest share at which a change `share x coef` rises by one standard error `se`.

    The change is linear in the share, so the answer is `se / coef`. None ("none") when the sign cannot
    get there (`coef <= 0`) or the standard error is undefined or zero.
    """
    if se is None or se <= 0 or coef <= 0:
        return None
    return se / coef


def _rate_label(rate: float) -> str:
    return f"{rate * 100:g}%/yr"


def _shares(bucket: Bucket, rates: Sequence[float], horizon: int) -> list[tuple[str, float]]:
    """The (kind, share) pairs of a bucket: the anchor then each low-case rate."""
    return [(ANCHOR, anchor_share(bucket, horizon)), *((_rate_label(r), low_share(r, horizon)) for r in rates)]


def _break_evens(
    values: Sequence[tuple[float, float, float]], mean: float, direction: Literal[-1, 1], se: float | None
) -> list[BreakEven]:
    """Break-even share per return value `(terminal, drift, R)`.

    For the bottom row set (the spread rises by `-delta`) and the universe row set (the top excess rises
    by `-delta_universe`) the statistic changes by `share x -(R - mean)`, so `direction` is -1. The top
    row sets use `_top_break_evens` (their change includes the paired universe term).
    """
    return [
        BreakEven(terminal=t, drift=k, ret=r, share=break_even_share(direction * (r - mean), se))
        for t, k, r in values
    ]


def _top_break_evens(
    values: Sequence[tuple[float, float, float]],
    pair_ts: Sequence[float],
    top_mean: float,
    universe_mean: float,
    universe_ret: dict[tuple[float, float], float],
    top_shares: Sequence[tuple[str, float]],
    universe_shares: dict[str, float],
    se: float | None,
) -> list[BreakEven]:
    """Break-even top share per return value and share kind, with the paired universe term included.

    `values` are `(terminal, drift, R)` of the top row set and `pair_ts` the failure terminal each pairs
    with in the universe. Along a kind's path the universe share is `ratio x` the top share, with
    `ratio = universe share / top share` of that kind, so the change is `share x ((R - m_top) -
    ratio x (R_u - m_u))`: linear, and the break-even is `se` over that coefficient.
    """
    out = []
    for kind, top_share in top_shares:
        ratio = universe_shares[kind] / top_share
        for (t, k, r), pair_t in zip(values, pair_ts, strict=True):
            coef = (r - top_mean) - ratio * (universe_ret[pair_t, k] - universe_mean)
            out.append(BreakEven(terminal=t, drift=k, ret=r, share_kind=kind, share=break_even_share(coef, se)))
    return out


def _cell(kind: str, share: float, t: float, k: float, r: float, mean: float, change: float | None) -> GridCell:
    delta = share * (r - mean)
    return GridCell(share_kind=kind, share=share, terminal=t, drift=k, ret=r, delta=delta,
                    restored_mean=mean + delta, change=change)  # fmt: skip


def grid_row_sets(
    spec: DelistGridSpec,
    horizon: int,
    bottom_mean: float,
    top_mean: float,
    universe_mean: float,
    spread_se: float | None,
    top_excess_se: float | None,
) -> list[GridRowSet]:
    """The four row sets of the grid at one horizon: bottom, top merger-only, top mixed, universe.

    The means are the survivors' mean forward returns over `horizon`; the standard errors are the EWC
    ones of the spread (bottom row set) and of the top excess (the other three), used by the
    break-even shares. Cells: bottom is failure returns only; top merger-only uses each merger terminal;
    top mixed is `0.85 R_merger(k) + 0.15 R_fail(t, 0)`; universe is `0.56 R_merger(k) + 0.44 R_fail(t, k)`
    (same `k` on both sides). The mixes use the first merger terminal. The spread change of a bottom
    cell is `-delta`; a top cell's change is `delta_top - delta_universe`, paired with the universe cell of
    the same drift, share kind and failure terminal (the middle one for merger-only rows). The
    break-evens solve the full change: the smallest share lifting the statistic by one se. For a top row
    the change includes the paired universe delta; along a share kind's path the universe share is
    tied to the top share by the ratio of the two cells' shares, so the change stays linear in the top
    share and the solution is closed form.
    """
    cap_f, cap_m = drift_cap("fail", horizon), drift_cap("merge", horizon)
    mix_merger = spec.merger_terminals[0]
    pair_t = sorted(spec.fail_terminals)[len(spec.fail_terminals) // 2]
    drifts = spec.drift_points
    r_merger = {k: r_hp(k, cap_m, mix_merger) for k in drifts}
    r_fail = {(t, k): r_hp(k, cap_f, t) for t in spec.fail_terminals for k in drifts}
    r_fail0 = {t: r_hp(0.0, cap_f, t) for t in spec.fail_terminals}  # top non-mergers: no drift

    universe_ret = {
        (t, k): UNIVERSE_MERGER_WEIGHT * r_merger[k] + (1 - UNIVERSE_MERGER_WEIGHT) * r
        for (t, k), r in r_fail.items()
    }
    universe_shares = _shares("universe", spec.low_shares, horizon)
    universe_share_of = dict(universe_shares)
    universe_delta = {
        (kind, t, k): share * (r - universe_mean)
        for kind, share in universe_shares
        for (t, k), r in universe_ret.items()
    }
    top_shares = _shares("top", spec.top_low_shares, horizon)
    merger_only = [(mt, k, r_hp(k, cap_m, mt)) for mt in spec.merger_terminals for k in drifts]
    mixed = [
        (t, k, TOP_MERGER_WEIGHT * r_merger[k] + (1 - TOP_MERGER_WEIGHT) * r_fail0[t])
        for t in spec.fail_terminals
        for k in drifts
    ]
    fail_values = [(t, k, r) for (t, k), r in r_fail.items()]
    universe_values = [(t, k, r) for (t, k), r in universe_ret.items()]

    bottom = [
        _cell(kind, share, t, k, r, bottom_mean, -share * (r - bottom_mean))
        for kind, share in _shares("bottom", spec.low_shares, horizon)
        for t, k, r in fail_values
    ]
    top_merger = [
        _cell(kind, share, mt, k, r, top_mean, share * (r - top_mean) - universe_delta[kind, pair_t, k])
        for kind, share in top_shares
        for mt, k, r in merger_only
    ]
    top_mixed = [
        _cell(kind, share, t, k, r, top_mean, share * (r - top_mean) - universe_delta[kind, t, k])
        for kind, share in top_shares
        for t, k, r in mixed
    ]
    universe = [
        _cell(kind, share, t, k, r, universe_mean, None)
        for kind, share in universe_shares
        for t, k, r in universe_values
    ]
    return [
        GridRowSet(name="bottom", statistic="spread", survivor_mean=bottom_mean, se=spread_se, cells=bottom,
                   break_evens=_break_evens(fail_values, bottom_mean, -1, spread_se)),
        GridRowSet(name="top_merger", statistic="top_excess", survivor_mean=top_mean, se=top_excess_se,
                   cells=top_merger,
                   break_evens=_top_break_evens(merger_only, [pair_t] * len(merger_only), top_mean, universe_mean,
                                                universe_ret, top_shares, universe_share_of, top_excess_se)),
        GridRowSet(name="top_mixed", statistic="top_excess", survivor_mean=top_mean, se=top_excess_se,
                   cells=top_mixed,
                   break_evens=_top_break_evens(mixed, [t for t, _, _ in mixed], top_mean, universe_mean,
                                                universe_ret, top_shares, universe_share_of, top_excess_se)),
        GridRowSet(name="universe", statistic="top_excess", survivor_mean=universe_mean, se=top_excess_se,
                   cells=universe, break_evens=_break_evens(universe_values, universe_mean, -1, top_excess_se)),
    ]  # fmt: skip


def delist_grids(spec: DelistGridSpec, rows: Sequence[MetricRow]) -> list[DelistGrid]:
    """One `DelistGrid` per metric row that has all three survivor means, in row order.

    The standard errors are the row's EWC ones (`spread.se_ewc`, `top_excess.se_ewc`); an undefined one
    makes that row set's break-evens "none".
    """
    grids = []
    for r in rows:
        if r.bottom_mean is None or r.top_mean is None or r.universe_mean is None:
            continue
        grids.append(
            DelistGrid(
                market=r.market, signal=r.signal, ranking=r.ranking, horizon=r.horizon, period=r.period,
                anchors={b: anchor_share(b, r.horizon) for b in SHARE_ANCHORS},
                row_sets=grid_row_sets(
                    spec, r.horizon, r.bottom_mean, r.top_mean, r.universe_mean,
                    r.spread.se_ewc, r.top_excess.se_ewc,
                ),
            )
        )  # fmt: skip
    return grids
