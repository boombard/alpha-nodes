"""Checks for research/factor-regression.md, sections 2 and 3: Fama-MacBeth slopes against the IC blend.

Throwaway research code, seeded synthetic data (assumed parameters, not measurements). No store, no network.

Part A (identity). On each date the OLS slope of next returns on cross-sectionally standardised scores `Z` is
`gamma = R^-1 c`, with `R = Z'Z/N` the score correlation matrix and `c = Z'r/N` the covariances of the scores with the
returns, so `c_k = (Pearson IC_k) x sd(r)`. The script checks that to machine precision, then measures how far four
practical departures move the implied mu: rank (Spearman) IC instead of Pearson, a per-date against a time-averaged
`R`, heavy-tailed returns without and with winsorising, and a dispersion `D` averaged over dates.

Part B (ridge). With `rho_hat = rho + eps`, `eps ~ N(0, s^2/T R)` (the estimation error of per-signal ICs from T
months, `s` = 0.17 the sd of the monthly GB IC), the Gaussian posterior mean under the prior `b ~ N(0, tau^2 I)` is
`(R + lambda I)^-1 rho_hat` with `lambda = s^2 / (T tau^2)`. The script compares the mean true IC of the resulting blend
against equal weight, IC-proportional and `R^-1 rho_hat` weights, as in `blend_sim.py` (signs forced non-negative).

Run: uv run python spikes/m13-portfolio/fm_vs_ic_blend.py
"""

import numpy as np
from scipy import stats

SD_IC = 0.17
RNG = np.random.default_rng(11)


def uniform_scores(x: np.ndarray) -> np.ndarray:
    """Peer percentile mapped to a unit-variance uniform score, per column, as in expected-returns.md 2.1."""
    pct = (stats.rankdata(x, axis=0) - 0.5) / x.shape[0]
    return (pct - 0.5) * np.sqrt(12)


def one_date(
    n: int, corr: np.ndarray, beta: np.ndarray, df: float
) -> tuple[np.ndarray, np.ndarray]:
    """Scores (N x K, rank-uniform) and next returns, linear in the scores with Student-t noise (df)."""
    k = len(beta)
    raw = RNG.normal(size=(n, k)) @ np.linalg.cholesky(corr).T
    z = uniform_scores(raw)
    noise = RNG.standard_t(df, size=n) * 0.08 / np.sqrt(df / (df - 2))
    return z, z @ beta + noise


def part_a() -> None:
    k, n, t = 3, 270, 240
    corr = np.array([[1, -0.3, 0.1], [-0.3, 1, 0.0], [0.1, 0.0, 1]])
    beta = np.array([0.003, 0.002, 0.001])  # monthly return per unit score (assumed)
    rows = {"fm_uni": [], "ic_d": [], "fm_multi": [], "blend": []}
    gam_t, rho_t, d_t, r_t, rho_sp_t, gam_w_t, rho_w_t, d_w_t = ([] for _ in range(8))
    z_last = np.zeros((n, k))
    for _ in range(t):
        z, r = one_date(n, corr, beta, df=3.5)
        z = (z - z.mean(0)) / z.std(0)  # exact standardisation, so Z'1 = 0 and diag(Z'Z/N) = 1
        rc = r - r.mean()
        gam = np.linalg.lstsq(z, rc, rcond=None)[
            0
        ]  # per-date multivariate OLS (no intercept: Z and r demeaned)
        rr = z.T @ z / n
        rho = np.array([np.corrcoef(z[:, j], r)[0, 1] for j in range(k)])
        d = r.std()
        uni = np.array([(z[:, j] @ rc) / (z[:, j] @ z[:, j]) for j in range(k)])
        rows["fm_uni"].append(np.abs(uni - rho * d).max())
        rows["fm_multi"].append(np.abs(gam - d * np.linalg.solve(rr, rho)).max())
        gam_t.append(gam)
        rho_t.append(rho)
        d_t.append(d)
        r_t.append(rr)
        rho_sp_t.append(np.array([stats.spearmanr(z[:, j], r)[0] for j in range(k)]))
        lo, hi = np.percentile(r, [1, 99])
        rw = np.clip(r, lo, hi)
        gam_w_t.append(np.linalg.lstsq(z, rw - rw.mean(), rcond=None)[0])
        rho_w_t.append(np.array([np.corrcoef(z[:, j], rw)[0, 1] for j in range(k)]))
        d_w_t.append(rw.std())
        z_last = z
    print(
        "Part A: identity and departures (synthetic, N=270, K=3, 240 dates, Student-t(3.5) noise)"
    )
    print(f"  max |univariate FM slope - IC x D| over dates and signals: {max(rows['fm_uni']):.2e}")
    print(
        f"  max |multivariate FM slope - D R^-1 IC| over dates and signals: {max(rows['fm_multi']):.2e}"
    )
    fm = np.mean(gam_t, axis=0)
    r_bar, rho_bar, d_bar = np.mean(r_t, axis=0), np.mean(rho_t, axis=0), np.mean(d_t)
    blend = d_bar * np.linalg.solve(r_bar, rho_bar)
    rho_sp = np.mean(rho_sp_t, axis=0)
    blend_sp = d_bar * np.linalg.solve(r_bar, rho_sp)
    fm_w = np.mean(gam_w_t, axis=0)
    blend_w = np.mean(d_w_t) * np.linalg.solve(r_bar, np.mean(rho_w_t, axis=0))
    print(f"  true betas                                  {beta}")
    print(f"  time-mean FM slopes (per-date R, IC, D)     {np.round(fm, 5)}")
    print(f"  D_bar R_bar^-1 IC_bar (Pearson, averaged)   {np.round(blend, 5)}")
    print(f"  same with Spearman rank IC                  {np.round(blend_sp, 5)}")
    print(f"  FM on returns winsorised at 1/99 pct        {np.round(fm_w, 5)}")
    print(f"  winsorised blend (Pearson IC, D)            {np.round(blend_w, 5)}")
    mu_fm, mu_bl, mu_sp = (z_last @ x for x in (fm, blend, blend_sp))
    print(
        "  cross-sectional corr of mu on the last date: FM vs blend "
        f"{np.corrcoef(mu_fm, mu_bl)[0, 1]:.5f}; FM vs rank-IC blend {np.corrcoef(mu_fm, mu_sp)[0, 1]:.5f}"
    )
    print(
        f"  mean |FM slope - averaged blend| as a share of mean |FM slope|: {np.abs(fm - blend).mean() / np.abs(fm).mean():.3%}"
    )
    # per-date slopes are D_t-weighted: a date with high dispersion counts more in the FM mean
    w = np.array(d_t)
    print(
        f"  sd of D_t across dates / mean D_t: {w.std() / w.mean():.3f}  (equal-weight FM mean against D_bar x IC_bar differ by cov(D, IC))"
    )


def blend_ic(w: np.ndarray, ic: np.ndarray, corr: np.ndarray) -> float:
    """True IC of the blend `w'z` given true per-signal ICs and score correlation."""
    return float(w @ ic / np.sqrt(w @ corr @ w))


def part_b(
    true_ic: list[float], rho: float | np.ndarray, label: str, tau: float = 0.03, trials: int = 4000
) -> None:
    ic = np.array(true_ic)
    k = len(ic)
    corr = rho if isinstance(rho, np.ndarray) else np.full((k, k), rho)
    np.fill_diagonal(corr, 1.0)
    chol = np.linalg.cholesky(corr)
    oracle = blend_ic(np.linalg.solve(corr, ic), ic, corr)
    equal = blend_ic(np.ones(k), ic, corr)
    print(
        f"\n{label}: true ICs {true_ic}, score corr {rho if not isinstance(rho, np.ndarray) else 'block matrix'}; oracle {oracle:.4f}, equal {equal:.4f}, tau {tau}"
    )
    print(
        "  T  | lam=s2/(T tau2) | IC-prop | R^-1 IC | ridge (prior) | ridge lam=0.5 | ridge lam=2 | 50/50 IC-prop+equal | (mean true IC of blend)"
    )
    for t in (24, 60, 120, 240, 380):
        se = SD_IC / np.sqrt(t)
        lam = SD_IC**2 / (t * tau**2)
        acc = {key: [] for key in ("icp", "opt", "rp", "r05", "r2", "shr")}
        for _ in range(trials):
            est = ic + se * (chol @ RNG.normal(size=k))
            icp = np.clip(est, 0, None)
            shr = 0.5 * icp / icp.sum() + 0.5 / k if icp.sum() > 0 else np.ones(k)
            for key, w in (
                ("shr", shr),
                ("icp", est),
                ("opt", np.linalg.solve(corr, est)),
                ("rp", np.linalg.solve(corr + lam * np.eye(k), est)),
                ("r05", np.linalg.solve(corr + 0.5 * np.eye(k), est)),
                ("r2", np.linalg.solve(corr + 2.0 * np.eye(k), est)),
            ):
                w = np.clip(w, 0, None)
                acc[key].append(blend_ic(w if w.sum() > 0 else np.ones(k), ic, corr))
        m = {key: np.mean(v) for key, v in acc.items()}
        print(
            f"  {t:>3} | {lam:>7.3f}         | {m['icp']:.4f}  | {m['opt']:.4f}  | {m['rp']:.4f}        | {m['r05']:.4f}        | {m['r2']:.4f}        | {m['shr']:.4f}"
        )


if __name__ == "__main__":
    part_a()
    part_b([0.03, 0.02], -0.3, "A: momentum + value, both real")
    part_b([0.03, 0.02, 0.0], -0.1, "B: add a third signal with no real IC")
    part_b([0.03, 0.01], 0.6, "C: two correlated signals, one weak")
    part_b([0.03, 0.025, 0.02, 0.0, 0.0], 0.5, "D: five signals, three real, equal correlation 0.5")
    # E: ten fundamentals-like signals in two blocks of five (within-block corr 0.7, between 0.2): block 1 real, block 2 not
    blocks = np.full((10, 10), 0.2)
    blocks[:5, :5] = 0.7
    blocks[5:, 5:] = 0.7
    part_b(
        [0.012] * 5 + [0.0] * 5,
        blocks,
        "E: ten collinear signals, five with IC 0.012, five with none",
        tau=0.02,
    )
