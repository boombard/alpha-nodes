"""Portfolio kernels: unit score, signal blend, return dispersion, Ledoit-Wolf, base-currency returns.

Atomic numpy kernels (no pandas, no pydantic) behind the MVP portfolio nodes; formulas and NaN
rules are in documentation/design/finance/portfolio.md, Kernels.
"""

import numpy as np

from alpha_nodes.kernels._validate import as_panel, check_window

_SQRT12 = float(np.sqrt(12.0))


def unit_score(pct: np.ndarray, sign: int = 1) -> np.ndarray:
    """Map percentiles in [0, 1] to unit-variance scores `z = (pct - 0.5) * sqrt(12)`.

    `sign=-1` scores `1 - pct` (lower is better). A NaN percentile gives `z = 0`: neutral,
    never filled by a model.
    """
    if sign not in (1, -1):
        raise ValueError(f"sign must be 1 or -1, got {sign}")
    p = np.asarray(pct, dtype=np.float64)
    if sign == -1:
        p = 1.0 - p
    return np.where(np.isnan(p), 0.0, (p - 0.5) * _SQRT12)


def blend_coefficients(
    ic: np.ndarray,
    admitted: np.ndarray,
    is_prior: np.ndarray,
    *,
    weighting: str,
    shrink_to_equal: float,
    max_prior_weight: float,
) -> np.ndarray:
    """Blend coefficients `b` for one market's signals; zero for every non-admitted signal.

    Only signals flagged `admitted` with `ic > 0` count (signs are fixed in advance, never flipped
    by an estimate). Base `b_k` is `ic_k` for `weighting="ic"` or 1 for `"equal"`; it is then
    shrunk `b = (1 - delta) b + delta mean(b)` over the admitted signals, and the `is_prior`
    coefficients are scaled down so their share of `sum(b)` is at most `max_prior_weight`.
    """
    if weighting not in ("ic", "equal"):
        raise ValueError(f"weighting must be 'ic' or 'equal', got {weighting!r}")
    if not 0.0 <= shrink_to_equal <= 1.0:
        raise ValueError(f"shrink_to_equal must be in [0, 1], got {shrink_to_equal}")
    if not 0.0 <= max_prior_weight <= 1.0:
        raise ValueError(f"max_prior_weight must be in [0, 1], got {max_prior_weight}")
    ic_arr = np.asarray(ic, dtype=np.float64)
    prior = np.asarray(is_prior, dtype=bool)
    with np.errstate(invalid="ignore"):
        keep = np.asarray(admitted, dtype=bool) & (ic_arr > 0)
    b = np.zeros(ic_arr.shape, dtype=np.float64)
    if not keep.any():
        return b
    base = ic_arr[keep] if weighting == "ic" else np.ones(int(keep.sum()))
    b[keep] = (1.0 - shrink_to_equal) * base + shrink_to_equal * base.mean()
    prior_sum = b[prior & keep].sum()
    other_sum = b[~prior & keep].sum()
    over_cap = prior_sum > max_prior_weight * (prior_sum + other_sum)
    # Solve s*P / (s*P + O) = cap for the prior scale s; with O = 0 the share is 1 whatever s is,
    # unless cap = 0, which drops the prior coefficients.
    if over_cap and (other_sum > 0 or max_prior_weight == 0.0):
        b[prior & keep] *= max_prior_weight * other_sum / ((1.0 - max_prior_weight) * prior_sum)
    return b


def ridge_coefficients(ic: np.ndarray, corr: np.ndarray, lam: float, admitted: np.ndarray) -> np.ndarray:
    """Ridge Fama-MacBeth blend coefficients `(R + lam I)^-1 IC` over the admitted signals; zero elsewhere.

    With unit-variance scores the cross-sectional regression slope is `R^-1 IC` (`R` the score
    correlation); `lam > 0` shrinks it towards the IC-proportional blend (large `lam`: `b ~ IC / lam`),
    `lam = 0` is the plain regression blend. Signs are fixed in advance: a coefficient whose sign
    differs from its IC's (or is zero) is set to 0, as the IC blend never flips a sign; the solve is
    not repeated without the zeroed signals. `ic` and `admitted` are `(K,)`, `corr` is `(K, K)`; a NaN
    IC is not admitted. `lam < 0` raises `ValueError`. See design/finance/portfolio.md, Signal scores
    (ridge blend, backtest only).
    """
    if lam < 0:
        raise ValueError(f"lam must be >= 0, got {lam}")
    ic_arr = np.asarray(ic, dtype=np.float64)
    r = np.asarray(corr, dtype=np.float64)
    keep = np.asarray(admitted, dtype=bool) & np.isfinite(ic_arr)
    b = np.zeros(ic_arr.shape, dtype=np.float64)
    if not keep.any():
        return b
    sub = r[np.ix_(keep, keep)] + lam * np.eye(int(keep.sum()))
    solved = np.linalg.lstsq(sub, ic_arr[keep], rcond=None)[0]
    b[keep] = np.where(solved * ic_arr[keep] > 0, solved, 0.0)
    return b


def pool_ic(ic: np.ndarray, admitted: np.ndarray, pool: float) -> np.ndarray:
    """Partially pool one signal's ICs across markets: `ic' = (1 - pool) ic + pool mean(ic)`.

    `ic` is `(M,)`, the signal's IC in each market, `admitted` flags the markets whose evidence
    counts (the mean is over the admitted markets with `ic > 0`, equal weight; only those are
    changed). Pooling never admits a market and never flips a sign: other entries are returned
    unchanged, and no admitted market returns `ic` unchanged. `pool` outside [0, 1] raises
    `ValueError`. See design/finance/portfolio.md, Signal scores.
    """
    if not 0.0 <= pool <= 1.0:
        raise ValueError(f"pool must be in [0, 1], got {pool}")
    ic_arr = np.asarray(ic, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        keep = np.asarray(admitted, dtype=bool) & (ic_arr > 0)
    out = ic_arr.copy()
    if keep.any():
        out[keep] = (1.0 - pool) * ic_arr[keep] + pool * ic_arr[keep].mean()
    return out


def composite(z: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Composite score `z @ b` for an `(N, K)` score matrix and `(K,)` coefficients.

    NaN scores count as 0, but a row whose every score is NaN gives NaN so the caller can tell
    "no signal" from "neutral".
    """
    zz = np.asarray(z, dtype=np.float64)
    bb = np.asarray(b, dtype=np.float64)
    if zz.ndim != 2 or bb.ndim != 1 or zz.shape[1] != bb.shape[0]:
        raise ValueError(f"z (N, K) and b (K,) must align, got {zz.shape} and {bb.shape}")
    out = np.nan_to_num(zz, nan=0.0) @ bb
    out[np.isnan(zz).all(axis=1)] = np.nan
    return out


def return_dispersion(levels: np.ndarray, window: int, n_windows: int) -> float:
    """Mean cross-sectional standard deviation of window simple returns (the scale `D`).

    `levels` is a `(T, N)` total-return index, NaN = no bar. Takes `n_windows` non-overlapping
    windows of `window` bars ending at the last row; for each, the sample (ddof=1) standard
    deviation across the names with a bar at both window ends. Windows with fewer than two such
    names (including windows beyond the history) are skipped; no usable window gives NaN.
    """
    lv = as_panel(levels, "levels")
    w = check_window(window)
    n = check_window(n_windows, "n_windows")
    t = lv.shape[0]
    stds: list[float] = []
    for j in range(n):
        end = t - 1 - j * w
        start = end - w
        if start < 0:
            break
        with np.errstate(invalid="ignore", divide="ignore"):
            r = lv[end] / lv[start] - 1.0
        r = r[np.isfinite(r)]
        if r.size >= 2:
            stds.append(float(np.std(r, ddof=1)))
    return float(np.mean(stds)) if stds else float("nan")


def ledoit_wolf(returns: np.ndarray) -> tuple[np.ndarray, float]:
    """Ledoit-Wolf shrunk covariance towards a constant-variance target, and the shrinkage.

    `returns` is `(T, N)` without NaN. Mean-centred; target `mu I` with `mu = trace(S) / N`;
    identical to scikit-learn's `LedoitWolf` (the test oracle). Raises `ValueError` on NaN/inf
    or `T < 2`.
    """
    x = np.asarray(returns, dtype=np.float64)
    if x.ndim != 2:
        raise ValueError(f"returns must be 2-D (T, N), got {x.ndim}-D")
    if not np.isfinite(x).all():
        raise ValueError("returns must not contain NaN or inf")
    t, p = x.shape
    if t < 2:
        raise ValueError(f"ledoit_wolf needs T >= 2 observations, got T={t}")
    xc = x - x.mean(axis=0)
    emp = xc.T @ xc / t
    mu = np.trace(emp) / p
    x2 = xc**2
    beta_ = float(np.sum(x2.T @ x2))
    delta_ = float(np.sum((xc.T @ xc) ** 2)) / t**2
    beta = (beta_ / t - delta_) / (p * t)
    delta = (delta_ - 2.0 * mu * np.trace(emp) + p * mu**2) / p
    beta = min(beta, delta)
    # A single asset has nothing to shrink towards; scikit-learn reports 0 there, so do we.
    shrinkage = 0.0 if p == 1 or beta == 0 else float(beta / delta)
    return (1.0 - shrinkage) * emp + shrinkage * mu * np.eye(p), shrinkage


def _checked_returns(returns: np.ndarray, name: str) -> np.ndarray:
    """`returns` as a finite `(T, N)` float array with `T >= 2`, else `ValueError` (shared by the covariance kernels)."""
    x = np.asarray(returns, dtype=np.float64)
    if x.ndim != 2:
        raise ValueError(f"returns must be 2-D (T, N), got {x.ndim}-D")
    if not np.isfinite(x).all():
        raise ValueError("returns must not contain NaN or inf")
    if x.shape[0] < 2:
        raise ValueError(f"{name} needs T >= 2 observations, got T={x.shape[0]}")
    return x


def ledoit_wolf_single_index(returns: np.ndarray, market: np.ndarray) -> tuple[np.ndarray, float]:
    """Ledoit-Wolf (2003) covariance shrunk towards the single-index (market-model) target, and the shrinkage.

    `returns` is `(T, N)` without NaN; `market` is the `(T,)` market return series (the design uses the equal-weighted
    mean of the names in the window). Both are mean-centred. The target has the sample variances on the diagonal and
    `cov(i, m) cov(j, m) / var(m)` off it; the intensity is the paper's `kappa / T` clipped to [0, 1].
    A constant market series (zero variance) has no index to shrink towards: the sample covariance, shrinkage 0.
    Raises `ValueError` on a bad shape, NaN/inf or `T < 2`. Estimator choice: design/finance/portfolio.md, Covariance.
    """
    x = _checked_returns(returns, "ledoit_wolf_single_index")
    m = np.asarray(market, dtype=np.float64)
    t = x.shape[0]
    if m.shape != (t,) or not np.isfinite(m).all():
        raise ValueError(f"market must be a finite ({t},) series aligned with returns, got shape {m.shape}")
    x = x - x.mean(axis=0)
    m = m - m.mean()
    sample = x.T @ x / t
    cov_m = x.T @ m / t
    var_m = float(m @ m) / t
    if var_m <= 0.0:
        return sample, 0.0
    prior = np.outer(cov_m, cov_m) / var_m
    np.fill_diagonal(prior, np.diag(sample))
    y = x**2
    phi_mat = y.T @ y / t - 2.0 * (x.T @ x) * sample / t + sample**2
    phi = float(phi_mat.sum())
    temp = x * m[:, None]
    v1 = y.T @ temp / t - cov_m[:, None] * sample
    roff1 = float((v1 * cov_m[None, :]).sum() - (np.diag(v1) * cov_m).sum()) / var_m
    v3 = temp.T @ temp / t - var_m * sample
    cc = np.outer(cov_m, cov_m)
    roff3 = float((v3 * cc).sum() - (np.diag(v3) * cov_m**2).sum()) / var_m**2
    rho = float(np.trace(phi_mat)) + 2.0 * roff1 - roff3
    gamma = float(np.linalg.norm(sample - prior, "fro") ** 2)
    if gamma <= 0.0:
        return sample, 0.0
    shrinkage = float(max(0.0, min(1.0, (phi - rho) / gamma / t)))
    return shrinkage * prior + (1.0 - shrinkage) * sample, shrinkage


def pca_covariance(returns: np.ndarray, k: int) -> np.ndarray:
    """Statistical-factor covariance: the top `k` principal components of the sample plus a diagonal specific variance.

    `returns` is `(T, N)` without NaN, mean-centred (ddof 0, like `ledoit_wolf`). The factor part is
    `sum_{j<=k} lambda_j v_j v_j'`; each name's specific variance is its sample variance minus the factor part's
    diagonal, floored at 1e-8 of the sample variance so the result is positive definite even when `N > T`.
    With `k == N` the factor part is the whole sample, so the result is the sample covariance (up to that floor,
    which only binds on an exact-zero residual). `1 <= k <= N` else `ValueError`.
    Estimator choice: design/finance/portfolio.md, Covariance.
    """
    x = _checked_returns(returns, "pca_covariance")
    t, n = x.shape
    if not 1 <= k <= n:
        raise ValueError(f"k must be in [1, {n}], got {k}")
    x = x - x.mean(axis=0)
    sample = x.T @ x / t
    values, vectors = np.linalg.eigh(sample)
    top = np.argsort(values)[::-1][:k]
    lam = np.clip(values[top], 0.0, None)
    loadings = vectors[:, top] * np.sqrt(lam)
    factor = loadings @ loadings.T
    var = np.diag(sample)
    specific = np.maximum(var - np.diag(factor), 1e-8 * var)
    return factor + np.diag(specific)


def to_base_returns(local: np.ndarray, fx: np.ndarray) -> np.ndarray:
    """Base-currency return `(1 + r_local)(1 + r_fx) - 1`.

    `fx` is the return of the base-currency value of one unit of the listing currency.
    """
    a = np.asarray(local, dtype=np.float64)
    f = np.asarray(fx, dtype=np.float64)
    if a.shape != f.shape:
        raise ValueError(f"local and fx must have the same shape, got {a.shape} and {f.shape}")
    return (1.0 + a) * (1.0 + f) - 1.0


def trailing_mean(
    x: np.ndarray, end: int, window: int | None, min_n: int
) -> tuple[float, float, int]:
    """Mean, standard error and count of the finite values of `x[:end]` (the last `window` of them if given).

    Nothing at or after index `end` is read, which is what keeps a walk-forward estimate free of
    look-ahead (design/finance/evaluation.md, Portfolio backtest). The standard error is
    `std(ddof=1) / sqrt(n)`. With `n < min_n` (or `n < 2`) the mean and error are NaN; the count is
    still returned.
    """
    if end < 0:
        raise ValueError(f"end must be >= 0, got {end}")
    if window is not None and window <= 0:
        raise ValueError(f"window must be positive, got {window}")
    v = np.asarray(x, dtype=np.float64)[:end]
    v = v[np.isfinite(v)]
    if window is not None:
        v = v[-window:]
    n = int(v.size)
    if n < max(min_n, 2):
        return float("nan"), float("nan"), n
    return float(v.mean()), float(v.std(ddof=1) / np.sqrt(n)), n
