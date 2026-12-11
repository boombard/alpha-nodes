# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Cross-checks of the spike (TASK-199): covariance, optimiser weights, the benchmark, the momentum kernel.

`uv run --with skfolio==1.15.13 python spikes/m13-portfolio/crosscheck.py`
(a) skfolio LedoitWolf vs scikit-learn's and vs a plain numpy Ledoit-Wolf, on three formation windows;
(b) skfolio mean-variance weights vs a direct cvxpy solve and vs scipy SLSQP, same problem, three dates, c and d;
(c) the equal-weight benchmark's monthly returns recomputed in plain pandas;
(d) vectorised 12-1 momentum vs `alpha_nodes.kernels.returns.skip_return`.
"""

import sys

import numpy as np
import pandas as pd
from common import SpikeConfig, momentum_kernel_check, prepare, run_backtest
from cvxpy import Maximize, Problem, Variable, norm1, psd_wrap, quad_form
from portfolios import (
    make_weight_fn,
    mean_variance,
    patch_scipy_cholesky,
    solve_two_pass,
    window_returns,
)
from scipy.optimize import minimize
from skfolio.moments import LedoitWolf as SkfolioLedoitWolf
from sklearn.covariance import LedoitWolf as SkLedoitWolf


def numpy_ledoit_wolf(X: np.ndarray) -> tuple[np.ndarray, float]:
    """Ledoit and Wolf (2004) shrinkage towards `mu * I`, `mu = trace(S)/p`, written from the paper."""
    n, p = X.shape
    Xc = X - X.mean(axis=0)
    S = Xc.T @ Xc / n
    m = np.trace(S) / p
    d2 = np.sum((S - m * np.eye(p)) ** 2) / p
    b2 = min(sum(np.sum((np.outer(x, x) - S) ** 2) for x in Xc) / (n * n * p), d2)
    delta = b2 / d2
    return delta * m * np.eye(p) + (1 - delta) * S, delta


def direct_cvxpy(X: pd.DataFrame, mu: np.ndarray, cfg: SpikeConfig, prev: np.ndarray | None, penalty: float, cap: float) -> np.ndarray:
    """The same problem posed directly in cvxpy with scikit-learn's covariance (the cross-check twin)."""
    sigma = SkLedoitWolf().fit(X.to_numpy()).covariance_
    w = Variable(len(mu))
    obj = mu @ w - cfg.risk_aversion * quad_form(w, psd_wrap(sigma))
    if penalty > 0:
        obj = obj - penalty * norm1(w - prev)
    Problem(Maximize(obj), [w >= 0, w <= cap, w.sum() == 1]).solve(solver="CLARABEL", tol_gap_abs=1e-12, tol_gap_rel=1e-12, tol_feas=1e-12)
    return np.asarray(w.value, dtype=float)


def objective(w: np.ndarray, X: pd.DataFrame, mu: np.ndarray, cfg: SpikeConfig, prev: np.ndarray | None, penalty: float) -> float:
    """The utility `mu'w - lambda w'Sigma w - penalty |w - prev|_1`, Sigma from scikit-learn's Ledoit-Wolf."""
    sigma = SkLedoitWolf().fit(X.to_numpy()).covariance_
    val = float(mu @ w - cfg.risk_aversion * w @ sigma @ w)
    return val - (penalty * float(np.abs(w - prev).sum()) if penalty > 0 else 0.0)


def main() -> None:
    """Run the four cross-checks and print one line per result."""
    patched = "--no-patch" not in sys.argv  # scipy #26388 workaround, see portfolios.patch_scipy_cholesky
    if patched:
        patch_scipy_cholesky()
    print(f"scipy cholesky workaround: {patched}")
    cfg = SpikeConfig()
    prep = prepare(cfg)
    rows = prep.formation_rows
    picks = [rows[10], rows[120], rows[230]]

    print("== (a) covariance")
    for row in picks:
        el = prep.has_history.iloc[row].to_numpy()
        X = window_returns(prep, row, el, cfg)
        a = SkfolioLedoitWolf().fit(X.to_numpy())
        b = SkLedoitWolf().fit(X.to_numpy())
        c, delta = numpy_ledoit_wolf(X.to_numpy())
        raw = X.to_numpy() / np.sqrt(21)
        scaled = 21 * SkLedoitWolf().fit(raw).covariance_
        print(
            f"{prep.ret.index[row].date()} n={X.shape[1]} obs={X.shape[0]} "
            f"skfolio-sklearn max|d|={np.abs(a.covariance_ - b.covariance_).max():.2e} "
            f"skfolio-numpy={np.abs(a.covariance_ - c).max():.2e} sklearn-numpy={np.abs(b.covariance_ - c).max():.2e} "
            f"scale-equivariance={np.abs(b.covariance_ - scaled).max():.2e} "
            f"shrinkage skfolio={a.shrinkage_:.6f} numpy={delta:.6f} max|cov|={np.abs(b.covariance_).max():.3e}"
        )

    print("== (b) optimiser weights vs direct cvxpy and scipy (pass-1 problem, then the full two-pass)")
    fn_c = make_weight_fn("c", prep, cfg)
    for row in picks:
        el = prep.has_history.iloc[row].to_numpy()
        prev_row = rows[rows.index(row) - 1]
        prev_all = fn_c(prev_row, prep.has_history.iloc[prev_row].to_numpy(), np.zeros(len(el)))
        for label, penalty in (("c", 0.0), ("d", cfg.turnover_penalty)):
            idx = np.flatnonzero(el)
            X = window_returns(prep, row, el, cfg)
            from common import (
                cross_sectional_dispersion,
                expected_returns,
                gb_ic,
                momentum,
                score_percentile,
            )

            pct = score_percentile(momentum(prep, row, cfg), el)
            mu = expected_returns(np.nan_to_num(pct, nan=0.5), gb_ic(), cross_sectional_dispersion(prep, row, el, cfg))[idx]
            prev = prev_all[idx]
            ws = mean_variance(X, mu, cfg, prev, penalty, cfg.cap)
            wd = direct_cvxpy(X, mu, cfg, prev, penalty, cfg.cap)
            two_s = solve_two_pass(prep, row, el, prev_all, cfg, penalty)
            two_d = solve_two_pass(prep, row, el, prev_all, cfg, penalty, optimiser=direct_cvxpy)
            print(
                f"{prep.ret.index[row].date()} {label} pass1 max|w_skfolio-w_cvxpy|={np.abs(ws - wd).max():.2e} "
                f"obj skfolio={objective(ws, X, mu, cfg, prev, penalty):.10f} cvxpy={objective(wd, X, mu, cfg, prev, penalty):.10f} | "
                f"two-pass max|d|={np.abs(two_s - two_d).max():.2e} names {int((two_s > 1e-4).sum())}/{int((two_d > 1e-4).sum())}"
            )
        # scipy SLSQP on the 25-name pass-2 problem (c), an independent solver
        sel = np.flatnonzero(two_s > 1e-4)
        Xs = window_returns(prep, row, np.isin(np.arange(len(el)), sel), cfg)
        sig = SkLedoitWolf().fit(Xs.to_numpy()).covariance_
        mu_all = expected_returns(np.nan_to_num(score_percentile(momentum(prep, row, cfg), el), nan=0.5), gb_ic(), cross_sectional_dispersion(prep, row, el, cfg))
        mus = mu_all[sel]
        w0 = np.full(len(sel), 1 / len(sel))
        res = minimize(
            lambda w, mus=mus, sig=sig: -(mus @ w - cfg.risk_aversion * w @ sig @ w), w0,
            jac=lambda w, mus=mus, sig=sig: -(mus - 2 * cfg.risk_aversion * sig @ w),
            bounds=[(0, cfg.cap)] * len(sel), constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}],
            method="SLSQP", options={"ftol": 1e-14, "maxiter": 1000},
        )
        print(f"{prep.ret.index[row].date()} scipy-SLSQP vs skfolio on the selected {len(sel)} names (c, no penalty): "
              f"max|d|={np.abs(res.x - mean_variance(Xs, mus, cfg, None, 0.0, cfg.cap)).max():.2e} (SLSQP success={res.success})")

    print("== (c) equal-weight benchmark, monthly returns, engine vs plain pandas (gross)")
    fn_a = make_weight_fn("a", prep, cfg)
    gross = run_backtest(prep, cfg, fn_a, costs=False)
    lvl = prep.level
    dates = prep.ret.index
    ex = [r + cfg.exec_delay for r in rows]
    end = len(dates) - 1
    diffs = []
    for k in range(len(rows)):
        e0 = ex[k]
        if e0 > end:
            break
        e1 = ex[k + 1] if k + 1 < len(ex) and ex[k + 1] <= end else end
        elig = prep.has_history.iloc[rows[k]]
        pandas_ret = (lvl.iloc[e1][elig] / lvl.iloc[e0][elig]).mean() - 1.0
        nav = gross.nav
        engine_ret = nav.loc[dates[e1]] / nav.loc[dates[e0]] - 1.0
        diffs.append(abs(pandas_ret - engine_ret))
    print(f"{len(diffs)} months, max|engine - pandas| = {max(diffs):.2e}")

    print("== (d) momentum: vectorised vs alpha_nodes.kernels.returns.skip_return")
    for row in picks:
        cols = list(np.flatnonzero(prep.has_history.iloc[row].to_numpy())[:40])
        print(f"{dates[row].date()} max|d| over 40 names = {momentum_kernel_check(prep, row, cfg, cols):.2e}")


if __name__ == "__main__":
    main()
