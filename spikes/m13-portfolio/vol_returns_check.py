# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Realised-return checks for research/expected-returns.md (Correction 2026-12-12; throwaway research code).

Reads the GB panel prepared by `load_panel.py` (survivorship-biased, 243 formation dates 2006-08 to 2026-10).
Part 1 (IC pairing, Qian-Hua): the rank IC of 12-1 momentum against raw next-month returns and against returns
divided by each name's own trailing volatility (known at the formation date); plus the IC of low volatility itself
and the cross-sectional rank correlation of momentum with volatility.
Part 2 (R1 with returns): the spike's mean-variance book (cap 10 %, at most 25 names, Ledoit-Wolf) with
mu = IC * scale * z for scale = one dispersion D, or each stock's own total volatility (normalised to D's average
scale so lambda means the same). Same cost model as the spike.
Part 3 (low volatility as a candidate signal): equal-weight top 20 by momentum, by low volatility and by the
equal-weight average of the two percentile ranks, with their monthly-return correlation.

Run: uv run python spikes/m13-portfolio/vol_returns_check.py   (about 10 minutes; needs cvxpy and scikit-learn,
as vol_scale_check.py: `uv run --with skfolio==1.15.13 python ...` provides them)
"""

import math
import sys
from pathlib import Path

import cvxpy as cp
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.covariance import LedoitWolf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    MONTH,
    YEAR,
    SpikeConfig,
    cross_sectional_dispersion,
    gb_ic,
    momentum,
    prepare,
    run_backtest,
    score_percentile,
    summarise,
)

CAP = 0.10


def usable(prep, row: int) -> np.ndarray:
    """Eligible mask: full history and some trading in the covariance window (as vol_scale_check)."""
    ret = prep.ret.to_numpy()
    return prep.has_history.to_numpy()[row] & (np.abs(ret[row - YEAR + 1 : row + 1]).sum(0) > 0)


def own_vol(prep, row: int) -> np.ndarray:
    """Trailing 252-session daily return std, scaled to a month (ex ante at the formation row)."""
    ret = prep.ret.to_numpy()[row - YEAR + 1 : row + 1]
    return ret.std(0, ddof=1) * math.sqrt(MONTH)


def part1(prep, cfg) -> None:
    ret_all = prep.level.to_numpy()
    rows = [r for r in prep.formation_rows if r + MONTH < ret_all.shape[0]]
    ic_raw, ic_scaled, ic_lowvol, rho = [], [], [], []
    fit_z, fit_sz = [], []  # per-date Pearson fit of the (winsorised) next-month return to z and to vol * z
    for row in rows:
        elig = usable(prep, row)
        idx = np.flatnonzero(elig)
        mom = momentum(prep, row, cfg)[idx]
        vol = own_vol(prep, row)[idx]
        fwd = ret_all[row + MONTH, idx] / ret_all[row, idx] - 1.0
        ic_raw.append(spearmanr(mom, fwd)[0])
        ic_scaled.append(spearmanr(mom, fwd / vol)[0])
        ic_lowvol.append(spearmanr(-vol, fwd)[0])
        rho.append(spearmanr(mom, vol)[0])
        z = (score_percentile(momentum(prep, row, cfg), elig)[idx] - 0.5) * math.sqrt(12)
        lo, hi = np.percentile(fwd, [1, 99])
        y = np.clip(fwd, lo, hi)
        fit_z.append(np.corrcoef(z, y)[0, 1])
        fit_sz.append(np.corrcoef(vol * z, y)[0, 1])
    for name, s in (
        ("IC mom vs raw return", ic_raw),
        ("IC mom vs return / own vol", ic_scaled),
        ("IC low-vol (-vol) vs raw return", ic_lowvol),
        ("Spearman(mom, vol), per date", rho),
        ("Pearson(z, return clipped 1/99)", fit_z),
        ("Pearson(vol * z, return clipped 1/99)", fit_sz),
    ):
        a = np.asarray(s)
        print(f"{name}: mean {a.mean():+.4f}, sd {a.std(ddof=1):.3f}, naive t {a.mean() / (a.std(ddof=1) / math.sqrt(len(a))):+.2f}, n {len(a)}")


def solve(mu: np.ndarray, cov: np.ndarray, lam: float, cap: float) -> np.ndarray:
    """Long-only, budget 1, cap: maximise `mu'w - lam w'cov w`."""
    w = cp.Variable(len(mu))
    cp.Problem(cp.Maximize(mu @ w - lam * cp.quad_form(w, cp.psd_wrap(cov))), [w >= 0, cp.sum(w) == 1, w <= cap]).solve(solver="CLARABEL")
    return np.clip(w.value, 0, None)


def mv_fn(prep, cfg, kind: str, lam: float):
    """Two-pass (at most 25 names) mean-variance weight function with mu scaled by dispersion or own volatility."""
    ic = gb_ic()
    cache: dict[int, np.ndarray] = {}

    def fn(row: int, eligible: np.ndarray, drifted: np.ndarray) -> np.ndarray:
        if row in cache:
            return cache[row]
        elig = usable(prep, row) & eligible
        idx = np.flatnonzero(elig)
        pct = score_percentile(momentum(prep, row, cfg), elig)[idx]
        z = (pct - 0.5) * math.sqrt(12)
        disp = cross_sectional_dispersion(prep, row, elig, cfg)
        vol = own_vol(prep, row)[idx]
        scale = disp if kind == "disp" else disp * vol / vol.mean()
        mu = ic * scale * z
        x = prep.ret.to_numpy()[row - YEAR + 1 : row + 1][:, idx] * math.sqrt(MONTH)
        w1 = solve(mu, LedoitWolf().fit(x).covariance_, lam, CAP)
        keep = np.sort(np.argsort(-w1)[: cfg.max_names])
        cov2 = LedoitWolf().fit(x[:, keep]).covariance_
        w2 = solve(mu[keep], cov2, lam, CAP)
        out = np.zeros(len(eligible))
        out[idx[keep]] = w2
        out[out < cfg.min_trade_weight] = 0.0
        out = out / out.sum()
        cache[row] = out
        return out

    fn.cache = cache  # type: ignore[attr-defined]
    return fn


def held_vol(prep, fn) -> float:
    """Mean over formation dates of the weight-averaged monthly own volatility of the held names."""
    vals = [float(w @ own_vol(prep, r)) for r, w in fn.cache.items()]
    return float(np.mean(vals))


def topn_fn(prep, cfg, score_kind: str, n: int = 20):
    """Equal-weight top-n by momentum, by low volatility or by the average of the two percentile ranks."""
    def fn(row: int, eligible: np.ndarray, drifted: np.ndarray) -> np.ndarray:
        elig = usable(prep, row) & eligible
        pm = score_percentile(momentum(prep, row, cfg), elig)
        pv = score_percentile(-own_vol(prep, row), elig)
        s = {"mom": pm, "lowvol": pv, "blend": 0.5 * (pm + pv)}[score_kind]
        s = np.where(elig, s, -np.inf)
        w = np.zeros(len(eligible))
        w[np.argsort(-s)[:n]] = 1.0 / n
        return w

    return fn


def show(m) -> None:
    print(
        f"{m.name:22s} net {m.ann_return:6.2%}  vol {m.ann_vol:6.2%}  Sharpe {m.sharpe:4.2f}  maxDD {m.max_drawdown:7.1%}"
        f"  turnover {m.monthly_turnover:5.1%}  cost {m.ann_cost_drag:5.2%}  names {m.names_held:5.1f}"
    )


def main() -> None:
    cfg = SpikeConfig()
    prep = prepare(cfg)
    print(f"formation dates {len(prep.formation_rows)}")
    part1(prep, cfg)
    navs = {}
    for lam in (1.0, 4.0):
        for kind in ("disp", "own"):
            fn = mv_fn(prep, cfg, kind, lam)
            net = run_backtest(prep, cfg, fn, costs=True)
            gross = run_backtest(prep, cfg, fn, costs=False)
            m = summarise(f"MV {kind} lam {lam:g}", net, gross)
            show(m)
            print(f"{'':22s} mean weighted own monthly vol of held names {held_vol(prep, fn):.4f}")
    for kind in ("mom", "lowvol", "blend"):
        fn = topn_fn(prep, cfg, kind)
        net = run_backtest(prep, cfg, fn, costs=True)
        gross = run_backtest(prep, cfg, fn, costs=False)
        show(summarise(f"top20 {kind}", net, gross))
        navs[kind] = net.nav
    net_ew = run_backtest(prep, cfg, lambda r, e, d: e / e.sum(), costs=True, flat_fee=False)
    show(summarise("universe EW", net_ew, net_ew))
    monthly = pd.DataFrame({k: v.resample("ME").last().pct_change() for k, v in navs.items()}).dropna()
    print("monthly return correlation:\n", monthly.corr().round(2))


if __name__ == "__main__":
    main()
