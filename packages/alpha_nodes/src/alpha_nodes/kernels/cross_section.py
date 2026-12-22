"""Cross-section kernels for the signal lab: peer ranks, forward returns, IC and buckets.

All take 2-D float64 `(dates, assets)` arrays with NaN = absent (inf raises) and are
vectorised across dates: ranking runs along the asset axis, and only the ~11 groups are
looped. M9's lab and M10's lens path (`peer_percentile`) share them; see
documentation/design/finance/evaluation.md, Evaluation, "Signal lab: library decision and design"
(Conventions) and Calculation layers (the 2-D exception).
"""

import numpy as np
from scipy import stats

from alpha_nodes.kernels._validate import as_panel, check_window


def _percentile(values: np.ndarray, min_group: int) -> np.ndarray:
    """Percentile of each present value within its row; rows with < min_group present are NaN."""
    ranks = stats.rankdata(values, axis=1, method="average", nan_policy="omit")
    n = (~np.isnan(values)).sum(axis=1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        pct = np.where(n == 1, 0.5, (ranks - 1) / (n - 1))
    pct = np.where(np.isnan(values), np.nan, pct)
    return np.where(n < min_group, np.nan, pct)


def _check_groups(groups: np.ndarray, n_assets: int) -> np.ndarray:
    arr = np.asarray(groups)
    if arr.shape != (n_assets,) or not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(f"groups must be a 1-D int array of length {n_assets}")
    return arr


def peer_percentile(
    values: np.ndarray, groups: np.ndarray | None = None, min_group: int = 1
) -> np.ndarray:
    """Percentile rank of each asset among its peers on each date, in `[0, 1]`.

    Per row (and per group when `groups` is given): `pct = (r - 1) / (n - 1)` with `r` the
    average rank of ties among the `n` present values; a lone member gets 0.5. `groups` holds
    one int code per asset column, -1 meaning no group (absent). Groups with fewer than
    `min_group` present members are NaN. Returns `(T, N)`.
    """
    x = as_panel(values, "values")
    min_group = check_window(min_group, "min_group")
    if groups is None:
        return _percentile(x, min_group)
    g = _check_groups(groups, x.shape[1])
    out = np.full_like(x, np.nan)
    for code in np.unique(g[g >= 0]):
        cols = g == code
        out[:, cols] = _percentile(x[:, cols], min_group)
    return out


def top_share(
    values: np.ndarray,
    filter: np.ndarray,
    groups: np.ndarray | None,
    min_group: int,
    min_pct: float = 0.5,
) -> np.ndarray:
    """`values` kept where the `filter`'s peer percentile is `>= min_pct`, NaN elsewhere; `(T, N)`.

    The filter is ranked over the names holding both `values` and `filter`, within `groups` (the
    whole row when None), with `peer_percentile`'s rules (ties averaged, groups under `min_group`
    absent). The default `min_pct=0.5` keeps the upper half. Used by the signal lab's conditional
    arm: value among the more profitable half of the peers (design/finance/evaluation.md, Signal lab
    conventions, Arms). The kept values are not re-ranked here.
    """
    v, f, both = _paired(values, filter, ("values", "filter"))
    pct = peer_percentile(np.where(both, f, np.nan), groups, min_group)
    with np.errstate(invalid="ignore"):  # NaN compares False: absent is never kept
        keep = pct >= min_pct
    return np.where(keep, v, np.nan)


def rank_mean(a: np.ndarray, b: np.ndarray, groups: np.ndarray | None, min_group: int) -> np.ndarray:
    """Mean of the two peer percentiles over the names holding both `a` and `b`, `(T, N)`.

    Each is ranked among the names holding both, within `groups` (`peer_percentile`'s rules), so
    the result lies in `[0, 1]` and is NaN where either is absent. Used by the signal lab's
    rank-sum arm (design/finance/evaluation.md, Signal lab conventions, Arms).
    """
    x, y, both = _paired(a, b, ("a", "b"))
    pa = peer_percentile(np.where(both, x, np.nan), groups, min_group)
    pb = peer_percentile(np.where(both, y, np.nan), groups, min_group)
    return (pa + pb) / 2


def forward_returns(levels: np.ndarray, horizon: int, skip: int = 0) -> np.ndarray:
    """Simple return over `horizon` rows starting `skip` rows ahead: `levels[t+skip+h] / levels[t+skip] - 1`.

    `levels` are positive where present (e.g. a total-return index). NaN if either end is
    absent; the last `skip + horizon` rows are NaN. `skip=0` is the plain forward return; the
    signal lab's horizon profile uses `horizon=1, skip=k-1` for the single month `k` ahead
    (documentation/design/finance/evaluation.md, Signal lab conventions, Horizon profile). Returns `(T, N)`.
    """
    x = as_panel(levels, "levels")
    horizon = check_window(horizon, "horizon")
    if skip < 0:
        raise ValueError(f"skip must be >= 0, got {skip}")
    if (x[~np.isnan(x)] <= 0).any():
        raise ValueError("levels must be positive where present")
    out = np.full_like(x, np.nan)
    ahead = skip + horizon
    if ahead < x.shape[0]:
        out[:-ahead] = x[ahead:] / x[skip : x.shape[0] - horizon] - 1
    return out


def _row_pearson(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Pearson correlation per row over positions finite in both; NaN if degenerate."""
    ok = ~np.isnan(a) & ~np.isnan(b)
    n = ok.sum(axis=1)
    a0, b0 = np.where(ok, a, 0.0), np.where(ok, b, 0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        da = np.where(ok, a0 - a0.sum(axis=1, keepdims=True) / n[:, None], 0.0)
        db = np.where(ok, b0 - b0.sum(axis=1, keepdims=True) / n[:, None], 0.0)
        va, vb = (da * da).sum(axis=1), (db * db).sum(axis=1)
        corr = (da * db).sum(axis=1) / np.sqrt(va * vb)
    # Constant rows have exactly-zero deviations only up to rounding, so test relatively.
    degenerate = (va <= 1e-24 * np.maximum(n, 1)) | (vb <= 1e-24 * np.maximum(n, 1))
    return np.where(degenerate, np.nan, corr)


def _paired(
    a: np.ndarray, b: np.ndarray, names: tuple[str, str]
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Validate two same-shape panels; return both plus the mask of positions present in both."""
    pa, pb = as_panel(a, names[0]), as_panel(b, names[1])
    if pa.shape != pb.shape:
        raise ValueError(f"{names[0]} and {names[1]} must have the same shape")
    return pa, pb, ~np.isnan(pa) & ~np.isnan(pb)


def rank_ic(
    signal: np.ndarray,
    fwd: np.ndarray,
    groups: np.ndarray | None = None,
    min_group: int = 1,
    min_n: int = 20,
) -> np.ndarray:
    """Rank information coefficient per date, shape `(T,)`.

    On the names present in both `signal` and `fwd`, the Pearson correlation of
    `peer_percentile(signal)` and `peer_percentile(fwd)` (same `groups`, so a pooled
    within-group Spearman when grouped; plain Spearman otherwise). NaN when fewer than
    `min_n` such names remain or either side has zero variance.
    """
    s, f, both = _paired(signal, fwd, ("signal", "fwd"))
    ps = peer_percentile(np.where(both, s, np.nan), groups, min_group)
    pf = peer_percentile(np.where(both, f, np.nan), groups, min_group)
    ic = _row_pearson(ps, pf)
    enough = (~np.isnan(ps) & ~np.isnan(pf)).sum(axis=1) >= min_n
    return np.where(enough, ic, np.nan)


def bucket_of(pct: np.ndarray, quantiles: int) -> np.ndarray:
    """Bucket index `min(floor(pct * q), q - 1)` as floats; 0 is bottom, `q - 1` top; NaN stays NaN."""
    p = as_panel(pct, "pct")
    q = check_window(quantiles, "quantiles", minimum=2)
    with np.errstate(invalid="ignore"):
        return np.minimum(np.floor(p * q), q - 1)


def bucket_means(pct: np.ndarray, fwd: np.ndarray, quantiles: int, min_n: int = 20) -> np.ndarray:
    """Equal-weight mean forward return per bucket per date, shape `(T, q)`.

    Over names with both a percentile and a forward return; a row with fewer than `min_n`
    such names, or an empty bucket, is NaN.
    """
    p, f, both = _paired(pct, fwd, ("pct", "fwd"))
    b = bucket_of(np.where(both, p, np.nan), quantiles)
    f0 = np.where(both, f, 0.0)
    out = np.full((p.shape[0], quantiles), np.nan)
    for k in range(quantiles):
        member = b == k
        count = member.sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            out[:, k] = np.where(count > 0, (f0 * member).sum(axis=1) / count, np.nan)
    return np.where(both.sum(axis=1, keepdims=True) >= min_n, out, np.nan)


def present_mean(pct: np.ndarray, fwd: np.ndarray, min_n: int = 20) -> np.ndarray:
    """Cross-section mean forward return per date over names with both, shape `(T,)`.

    NaN under `min_n` names; the baseline for top-bucket excess.
    """
    _, f, both = _paired(pct, fwd, ("pct", "fwd"))
    n = both.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(both, f, 0.0).sum(axis=1) / n
    return np.where(n >= min_n, mean, np.nan)


def bucket_turnover(pct: np.ndarray, quantiles: int, bucket: int, lag: int) -> np.ndarray:
    """Share of names in `bucket` at `t` that were not in it at `t - lag`, shape `(T,)`.

    A name absent at `t - lag` counts as not in the bucket. NaN for `t < lag` or when the
    bucket is empty at `t`.
    """
    lag = check_window(lag, "lag")
    bucket = check_window(bucket, "bucket", minimum=0)
    if bucket >= quantiles:
        raise ValueError(f"bucket must be < quantiles ({quantiles}), got {bucket}")
    inside = bucket_of(pct, quantiles) == bucket
    out = np.full(inside.shape[0], np.nan)
    if lag < inside.shape[0]:
        now, before = inside[lag:], inside[:-lag]
        count = now.sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            out[lag:] = np.where(count > 0, (now & ~before).sum(axis=1) / count, np.nan)
    return out


def banded_members(pct: np.ndarray, quantiles: int, exit_pct: float, step: int) -> np.ndarray:
    """Membership of a long-only portfolio with a holding band, bool `(T, N)`.

    A name enters when `pct >= (q - 1) / q` (the top bucket, as `bucket_of`) and, once in, stays
    while it is present with `pct >= exit_pct`. The portfolio is rebalanced every `step` rows, so
    row `t` looks back at row `t - step` only: the `step` interleaved chains of rows never see each
    other, and rows `t < step` use the entry rule alone. A name absent (NaN) at `t` is not a member,
    so the gap also breaks its hold chain. `exit_pct` must lie in `(0, (q - 1) / q)`. See
    documentation/design/finance/evaluation.md, Signal lab conventions (Band).
    """
    p = as_panel(pct, "pct")
    q = check_window(quantiles, "quantiles", minimum=2)
    step = check_window(step, "step")
    entry = (q - 1) / q
    if not 0 < exit_pct < entry:
        raise ValueError(f"exit_pct must be in (0, {entry}), got {exit_pct}")
    with np.errstate(invalid="ignore"):  # NaN compares False: absent is never a member
        enters, stays = p >= entry, p >= exit_pct
    members = np.zeros(p.shape, dtype=bool)
    for t in range(p.shape[0]):
        members[t] = enters[t] | (members[t - step] & stays[t] if t >= step else False)
    return members


def member_mean(members: np.ndarray, fwd: np.ndarray, min_n: int = 20) -> np.ndarray:
    """Equal-weight mean forward return of the members per date, shape `(T,)`.

    Members without a forward return are ignored. NaN when fewer than `min_n` names have a forward
    return on the date (a count looser than `present_mean`'s, which also needs a signal), or none of
    the members does. Subtract `present_mean` for banded excess: the difference is NaN if either side
    is, so the stricter count decides.
    """
    m = np.asarray(members, dtype=bool)
    f = as_panel(fwd, "fwd")
    if m.shape != f.shape:
        raise ValueError("members and fwd must have the same shape")
    present = ~np.isnan(f)
    held = m & present
    count = held.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(held, f, 0.0).sum(axis=1) / count
    return np.where((count > 0) & (present.sum(axis=1) >= min_n), mean, np.nan)


def member_turnover(members: np.ndarray, lag: int) -> tuple[np.ndarray, np.ndarray]:
    """Buys and sells of a banded portfolio against `t - lag`, each shape `(T,)`.

    Buys: the share of members at `t` that were not members at `t - lag`. Sells: the share of
    members at `t - lag` that are not members at `t` (a name that vanished counts as sold).
    Buys are NaN when no names are held at `t`, sells when none were held at `t - lag`, and both
    for `t < lag`. Costed separately because stamp duty is charged on buys only.
    """
    lag = check_window(lag, "lag")
    m = np.asarray(members, dtype=bool)
    buys = np.full(m.shape[0], np.nan)
    sells = np.full(m.shape[0], np.nan)
    if lag < m.shape[0]:
        now, before = m[lag:], m[:-lag]
        n_now, n_before = now.sum(axis=1), before.sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            buys[lag:] = np.where(n_now > 0, (now & ~before).sum(axis=1) / n_now, np.nan)
            sells[lag:] = np.where(n_before > 0, (before & ~now).sum(axis=1) / n_before, np.nan)
    return buys, sells


def percentile_among(value: float, peers: np.ndarray) -> float:
    """Percentile of one `value` among `peers`, in `[0, 1]`: the single-candidate `peer_percentile`.

    `(r - 1) / (n - 1)` with `r` the average rank (ties averaged) of `value` among `peers` plus
    itself and `n = len(peers) + 1`; 0.5 when `peers` is empty. Unlike the 2-D kernels, NaN is not
    "absent" here: a non-finite `value` or peer raises `ValueError`, so callers drop absent peers
    first. See documentation/design/finance/lenses.md, Peer ranking.
    """
    p = np.asarray(peers, dtype=np.float64)
    if p.ndim != 1:
        raise ValueError(f"peers must be 1-D, got {p.ndim}-D")
    if not np.isfinite(value) or not np.isfinite(p).all():
        raise ValueError("value and peers must be finite")
    if p.size == 0:
        return 0.5
    below, equal = float((p < value).sum()), float((p == value).sum())
    rank = below + (equal + 2) / 2  # `value` ties with `equal` peers, so its average rank is below + (equal + 2) / 2
    return (rank - 1) / p.size


def quartile_of(pct: float) -> int:
    """Quartile 1 (bottom) to 4 (top) of a percentile in `[0, 1]`: `bucket_of(pct, 4) + 1`."""
    return int(bucket_of(np.array([[pct]]), 4)[0, 0]) + 1
