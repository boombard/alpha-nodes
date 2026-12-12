# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Construction check for research/expected-returns.md, section 3.2 (throwaway research code, no returns used).

Does scaling mu by each stock's own volatility (Grinold, residual or total) tilt a long-only mean-variance book to
high-volatility names, against the single cross-sectional dispersion used in the library spike? Every 6th formation
date of the GB panel; same Ledoit-Wolf covariance, cap 10 %, lambda 1 and 4.

Run: uv run --with skfolio==1.15.13 python spikes/m13-portfolio/vol_scale_check.py
"""

import math
import sys
from pathlib import Path

import cvxpy as cp
import numpy as np
from scipy.stats import spearmanr
from sklearn.covariance import LedoitWolf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    MONTH,
    SpikeConfig,
    cross_sectional_dispersion,
    gb_ic,
    momentum,
    prepare,
    score_percentile,
)

LAMBDAS = (1.0, 4.0)
CAP = 0.10
FIELDS = ("held", "wavg_vol", "wavg_pct", "mu_sd", "top5")


def solve(mu: np.ndarray, cov: np.ndarray, lam: float) -> np.ndarray:
    """Long-only, budget 1, cap `CAP`: maximise `mu'w - lam w'cov w`."""
    w = cp.Variable(len(mu))
    objective = cp.Maximize(mu @ w - lam * cp.quad_form(w, cp.psd_wrap(cov)))
    cp.Problem(objective, [w >= 0, cp.sum(w) == 1, w <= CAP]).solve(solver="CLARABEL")
    return np.clip(w.value, 0, None)


def one_date(prep, cfg, ic: float, row: int) -> dict:
    """Diagnostics of the books built from each mu variant at one formation row."""
    ret = prep.ret.to_numpy()
    eligible = prep.has_history.to_numpy()[row] & (np.abs(ret[row - 251 : row + 1]).sum(0) > 0)
    idx = np.flatnonzero(eligible)
    pct = score_percentile(momentum(prep, row, cfg), eligible)[idx]
    z = (pct - 0.5) * math.sqrt(12)
    x = ret[row - 251 : row + 1][:, idx] * math.sqrt(MONTH)
    cov = LedoitWolf().fit(x).covariance_
    vol = x.std(0, ddof=1)
    mkt = x.mean(1)
    beta = np.array([np.cov(x[:, j], mkt)[0, 1] for j in range(len(idx))]) / mkt.var(ddof=1)
    resid = np.sqrt(np.maximum(vol**2 - beta**2 * mkt.var(ddof=1), 1e-12))
    disp = cross_sectional_dispersion(prep, row, eligible, cfg)
    variants = {
        "disp": ic * disp * z,
        "own_total": ic * vol * z,
        "own_resid": ic * resid * z,
        "own_norm": ic
        * disp
        * (vol / vol.mean())
        * z,  # own-vol shape, same average scale as `disp`
    }
    out: dict = {
        "n": len(idx),
        "rho_vol": spearmanr(pct, vol)[0],
        "rho_resid": spearmanr(pct, resid)[0],
        "disp": disp,
        "vol": vol.mean(),
    }
    for lam in LAMBDAS:
        for name, mu in variants.items():
            w = solve(mu, cov, lam)
            out[f"{name}@{lam:g}"] = {
                "held": float((w > 1e-3).sum()),
                "wavg_vol": float(w @ vol),
                "wavg_pct": float(w @ pct),
                "mu_sd": float(mu.std()),
                "top5": float(np.sort(w)[-5:].sum()),
            }
    ew = np.zeros(len(idx))
    ew[np.argsort(-pct)[:25]] = 1 / 25
    out["ew25"] = {"wavg_vol": float(ew @ vol), "wavg_pct": float(ew @ pct)}
    return out


def main() -> None:
    cfg = SpikeConfig()
    prep = prepare(cfg)
    ic = gb_ic()
    rows = [one_date(prep, cfg, ic, r) for r in prep.formation_rows[::6]]
    mean = lambda f: float(np.mean([f(r) for r in rows]))
    print(f"dates {len(rows)}, median names {int(np.median([r['n'] for r in rows]))}, IC {ic:.4f}")
    print(
        f"mean Spearman(pct, own total vol) {mean(lambda r: r['rho_vol']):.3f}; (pct, residual vol) {mean(lambda r: r['rho_resid']):.3f}"
    )
    print(
        f"mean cross-sectional dispersion D {mean(lambda r: r['disp']):.4f}; mean own monthly vol {mean(lambda r: r['vol']):.4f}"
    )
    for lam in LAMBDAS:
        for name in ("disp", "own_total", "own_resid", "own_norm"):
            key = f"{name}@{lam:g}"
            print(key, {f: round(mean(lambda r, f=f, key=key: r[key][f]), 4) for f in FIELDS})
    ew = {f: round(mean(lambda r, f=f: r["ew25"][f]), 4) for f in ("wavg_vol", "wavg_pct")}
    print("equal-weight top 25", ew, "| universe mean vol", round(mean(lambda r: r["vol"]), 4))


if __name__ == "__main__":
    main()
