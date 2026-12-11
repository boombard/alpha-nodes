# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The same pass-1 mean-variance problem in PyPortfolioOpt and Riskfolio-Lib, against a tight direct cvxpy solve.

`uv run --with skfolio==1.15.13 --with pyportfolioopt==1.6.0 --with packaging --with riskfolio-lib==7.4.1 \
     python spikes/m13-portfolio/other_optimisers.py`
One problem per formation date: maximise `mu'w - lambda w'Sigma w`, long-only, budget 1, cap 10 %, over every eligible name,
Sigma = scikit-learn Ledoit-Wolf on the monthly-scaled 252-day window (the library's own shrinker is compared too).
`packaging` is added because PyPortfolioOpt imports it without declaring it (research note).
"""

import time

import numpy as np
import pandas as pd
from common import (
    SpikeConfig,
    cross_sectional_dispersion,
    expected_returns,
    gb_ic,
    momentum,
    prepare,
    score_percentile,
)
from crosscheck import direct_cvxpy
from portfolios import window_returns


def main() -> None:
    """Solve the problem at three formation dates with each library and print the weight differences."""
    import riskfolio as rp
    from pypfopt import EfficientFrontier, risk_models
    from sklearn.covariance import LedoitWolf

    cfg = SpikeConfig()
    prep = prepare(cfg)
    for k in (10, 120, 230):
        row = prep.formation_rows[k]
        el = prep.has_history.iloc[row].to_numpy()
        X = window_returns(prep, row, el, cfg)
        idx = np.flatnonzero(el)
        pct = score_percentile(momentum(prep, row, cfg), el)
        mu = expected_returns(np.nan_to_num(pct, nan=0.5), gb_ic(), cross_sectional_dispersion(prep, row, el, cfg))[idx]
        ref = direct_cvxpy(X, mu, cfg, None, 0.0, cfg.cap)
        sigma = LedoitWolf().fit(X.to_numpy()).covariance_
        print(f"-- {prep.ret.index[row].date()} n={len(mu)}")

        t = time.perf_counter()
        cov_pf = risk_models.CovarianceShrinkage(X, returns_data=True, frequency=1).ledoit_wolf()
        print(f"PyPortfolioOpt ledoit_wolf (constant_variance) vs sklearn: max|d|={np.abs(cov_pf.to_numpy() - sigma).max():.2e}")
        ef = EfficientFrontier(pd.Series(mu, index=X.columns), pd.DataFrame(sigma, index=X.columns, columns=X.columns), weight_bounds=(0, cfg.cap))
        ef.max_quadratic_utility(risk_aversion=2 * cfg.risk_aversion)  # its utility is mu'w - (delta/2) w'Sigma w
        w = np.array(list(ef.clean_weights(rounding=None).values()))
        print(f"PyPortfolioOpt max|w - ref|={np.abs(w - ref).max():.2e} ({time.perf_counter() - t:.2f}s)")

        t = time.perf_counter()
        port = rp.Portfolio(returns=X)
        port.mu = pd.DataFrame(mu[None, :], columns=X.columns)
        port.cov = pd.DataFrame(sigma, index=X.columns, columns=X.columns)
        port.upperlng = cfg.cap
        port.sht = False
        out = port.optimization(model="Classic", rm="MV", obj="Utility", l=cfg.risk_aversion, hist=True)
        if out is None:
            print("Riskfolio: no solution")
            continue
        for scale, lab in ((1.0, "l=lambda"), (2.0, "l=2*lambda")):
            out2 = port.optimization(model="Classic", rm="MV", obj="Utility", l=scale * cfg.risk_aversion, hist=True)
            print(f"Riskfolio {lab}: max|w - ref|={np.abs(out2['weights'].to_numpy() - ref).max():.2e}")
        print(f"Riskfolio ({time.perf_counter() - t:.2f}s total for 3 solves)")


if __name__ == "__main__":
    main()
