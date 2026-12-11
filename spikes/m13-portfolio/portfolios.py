# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The four spike portfolios as weight functions, and the skfolio mean-variance wrapper.

(a) equal-weight universe, (b) equal-weight top 20 by 12-1 momentum, (c) mean-variance, (d) (c) with a
turnover penalty. The expected-return formula is `mu_i = IC * dispersion * (pct_i - 0.5) * sqrt(12)`
(common.expected_returns). Cardinality (at most 25 names) is a two-pass heuristic, see `solve_two_pass`.
"""

import warnings
from collections.abc import Callable

import cvxpy as cp
import numpy as np
import pandas as pd
from common import (
    MONTH,
    Prepared,
    SpikeConfig,
    WeightFn,
    cross_sectional_dispersion,
    expected_returns,
    gb_ic,
    momentum,
    score_percentile,
)
from skfolio import RiskMeasure
from skfolio.moments import LedoitWolf
from skfolio.moments.expected_returns import BaseMu
from skfolio.optimization import MeanRisk, ObjectiveFunction
from skfolio.prior import EmpiricalPrior

SOLVER_PARAMS = {"tol_gap_abs": 1e-12, "tol_gap_rel": 1e-12, "tol_feas": 1e-12}
"""Clarabel tolerances. skfolio's default (gap 1e-9) leaves weights up to 6e-3 off a flat-valley optimum (research note)."""


def patch_scipy_cholesky() -> None:
    """Work around scipy issue #26388: on Apple Accelerate `scipy.linalg.cholesky(lower=True)` (1.18.0, 1.18.1) leaves
    junk in the unused triangle, so skfolio's `safe_cholesky` returns a wrong risk factor. Zero the other triangle.
    """
    import scipy.linalg as sla

    original = sla.cholesky

    def cholesky(a, lower=False, overwrite_a=False, check_finite=True):
        out = original(a, lower=lower, overwrite_a=overwrite_a, check_finite=check_finite)
        return np.tril(out) if lower else np.triu(out)

    sla.cholesky = cholesky


class FixedMu(BaseMu):
    """skfolio expected-return estimator that returns a precomputed vector (our score x IC tilt)."""

    def __init__(self, mu: np.ndarray | None = None) -> None:
        self.mu = mu

    def fit(self, X, y=None) -> "FixedMu":
        """Store the vector as `mu_`; `X` is ignored."""
        self.mu_ = np.asarray(self.mu, dtype=float)
        return self


def window_returns(prep: Prepared, row: int, cols: np.ndarray, cfg: SpikeConfig) -> pd.DataFrame:
    """Trailing `cov_window` daily returns of the columns, scaled by sqrt(21) so moments are monthly.

    Ledoit-Wolf shrinkage is invariant to a common scale, so scaling the input scales the covariance by 21.
    """
    block = prep.ret.iloc[row - cfg.cov_window + 1 : row + 1, np.flatnonzero(cols)]
    return block * np.sqrt(MONTH)


def mean_variance(
    X: pd.DataFrame, mu: np.ndarray, cfg: SpikeConfig, prev: np.ndarray | None, penalty: float, max_w: float
) -> np.ndarray:
    """One skfolio mean-variance solve: maximise `mu'w - lambda w'Sigma w`, long-only, budget 1, cap `max_w`.

    Sigma is skfolio's `LedoitWolf` on `X`. With `penalty` > 0, skfolio's `transaction_costs` adds
    `penalty * |w - prev|_1` to the objective. Raises if the solver is not optimal (skfolio's default).
    """
    limit = None
    if cfg.max_turnover is not None and prev is not None and prev.sum() > 1e-9:
        # the limit must allow at least the unavoidable L1 distance to a budget-1 portfolio over these names
        limit = max(cfg.max_turnover, (1.0 - float(prev.sum())) + 0.02)
    prior = EmpiricalPrior(mu_estimator=FixedMu(mu), covariance_estimator=LedoitWolf())
    model = MeanRisk(
        risk_measure=RiskMeasure.VARIANCE,
        objective_function=ObjectiveFunction.MAXIMIZE_UTILITY,
        risk_aversion=cfg.risk_aversion,
        min_weights=0.0,
        max_weights=max_w,
        prior_estimator=prior,
        transaction_costs=penalty,
        previous_weights=prev if penalty > 0 else None,
        # skfolio's own `max_turnover` is a PER-ASSET cap on |dw_i|; a portfolio-level L1 limit is a custom constraint
        add_constraints=(lambda w: cp.norm1(w - prev) <= limit) if limit is not None else None,
        solver="CLARABEL",
        solver_params=SOLVER_PARAMS,
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model.fit(X)
    return np.asarray(model.weights_, dtype=float)


Optimiser = Callable[[pd.DataFrame, np.ndarray, SpikeConfig, "np.ndarray | None", float, float], np.ndarray]
"""(returns window, mu, cfg, previous weights, turnover penalty, cap) -> weights; `mean_variance` or a cross-check twin."""


def solve_two_pass(
    prep: Prepared,
    row: int,
    eligible: np.ndarray,
    drifted: np.ndarray,
    cfg: SpikeConfig,
    penalty: float,
    optimiser: Optimiser = mean_variance,
) -> np.ndarray:
    """Mean-variance weights with at most `max_names` names, as a select-then-resolve heuristic.

    Pass 1 solves over every eligible name (cap `cap`). The `max_names` largest weights are kept and pass 2
    re-solves over just those names (so the cap stays feasible: 25 x 10 % >= 100 %). A true cardinality
    constraint needs a mixed-integer solver (skfolio `cardinality=`, e.g. SCIP) and is not used here.
    """
    ic = gb_ic()
    mom = momentum(prep, row, cfg)
    pct = score_percentile(mom, eligible)
    disp = cross_sectional_dispersion(prep, row, eligible, cfg)
    mu_all = np.where(eligible, expected_returns(np.nan_to_num(pct, nan=0.5), ic, disp), 0.0)
    idx = np.flatnonzero(eligible)
    X = window_returns(prep, row, eligible, cfg)
    w1 = optimiser(X, mu_all[idx], cfg, drifted[idx], penalty, cfg.cap)
    keep = np.argsort(-w1)[: cfg.max_names]
    keep = np.sort(keep[w1[keep] > cfg.min_trade_weight])  # never fill slots with numerical-noise weights
    if keep.size * cfg.cap < 1.0:
        raise ValueError(f"only {keep.size} names above the trade threshold: the {cfg.cap:.0%} cap is infeasible")
    sel = np.zeros_like(eligible)
    sel[idx[keep]] = True
    X2 = window_returns(prep, row, sel, cfg)
    w2 = optimiser(X2, mu_all[sel], cfg, drifted[sel], penalty, cfg.cap)
    out = np.zeros(len(eligible))
    out[sel] = w2
    out[out < cfg.min_trade_weight] = 0.0
    return out / out.sum()


def make_weight_fn(name: str, prep: Prepared, cfg: SpikeConfig) -> WeightFn:
    """Weight function for portfolio `a`, `b`, `c` or `d`; results are cached per formation row."""
    cache: dict[int, np.ndarray] = {}

    def fn(row: int, eligible: np.ndarray, drifted: np.ndarray) -> np.ndarray:
        if row in cache:
            return cache[row]
        n = len(eligible)
        if name == "a":
            w = eligible / eligible.sum()
        elif name == "b":
            mom = np.where(eligible, momentum(prep, row, cfg), -np.inf)
            w = np.zeros(n)
            w[np.argsort(-mom)[: cfg.top_n]] = 1.0 / cfg.top_n
        elif name in ("c", "d", "e"):
            w = solve_two_pass(prep, row, eligible, drifted, cfg, cfg.turnover_penalty if name == "d" else 0.0)
        else:
            raise ValueError(name)
        cache[row] = w
        return w

    return fn
