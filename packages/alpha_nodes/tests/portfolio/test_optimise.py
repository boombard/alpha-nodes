"""Tests for the constrained long-only mean-variance optimiser (design/finance/portfolio.md, Optimiser)."""

from collections.abc import Callable

import numpy as np
import pytest
from alpha_nodes.portfolio import optimise
from alpha_nodes.portfolio.models import InfeasibleConstraints, OptimiserFailed
from alpha_nodes.portfolio.optimise import (
    OptimiserResult,
    check_feasible,
    optimise_mean_variance,
)
from scipy.optimize import minimize

Problem = Callable[..., dict]


@pytest.fixture
def make_problem() -> Problem:
    """Seeded problem: n names, random PD monthly covariance, mu of a few percent, no costs."""

    def make(n: int = 12, seed: int = 0, n_sectors: int = 3, **overrides) -> dict:
        rng = np.random.default_rng(seed)
        a = rng.normal(size=(n, n + 5))
        cov = a @ a.T / (n + 5) * 0.004 + np.eye(n) * 0.001
        problem = {
            "mu": rng.normal(0.01, 0.01, size=n),
            "cov_monthly": cov,
            "sectors": [f"S{i % n_sectors}" for i in range(n)],
            "current": np.zeros(n),
            "buy_cost": np.zeros(n),
            "sell_cost": np.zeros(n),
            "risk_aversion": 1.0,
            "max_weight": 0.3,
            "max_names": n,
            "sector_cap": None,
        }
        problem.update(overrides)
        return problem

    return make


def _utility(w: np.ndarray, p: dict) -> float:
    """The task's objective, evaluated in numpy (costs included)."""
    buy = p["buy_cost"] @ np.maximum(w - p["current"], 0)
    sell = p["sell_cost"] @ np.maximum(p["current"] - w, 0)
    return float(p["mu"] @ w - p["risk_aversion"] * w @ p["cov_monthly"] @ w - buy - sell)


def test_weights_long_only_budget_and_cap(make_problem):
    p = make_problem(n=12, max_weight=0.2)
    res = optimise_mean_variance(**p)
    assert isinstance(res, OptimiserResult)
    assert res.status == "optimal"
    assert res.weights.shape == (12,)
    assert res.weights.min() >= 0.0
    assert res.weights.sum() == pytest.approx(1.0, abs=1e-9)
    assert res.weights.max() <= 0.2 + 1e-6
    assert res.ex_ante_vol_annual == pytest.approx(
        np.sqrt(12 * res.weights @ p["cov_monthly"] @ res.weights)
    )
    assert res.objective == pytest.approx(_utility(res.weights, p))
    assert any(b.startswith("max_weight:") for b in res.binding)


def test_sector_cap_binds(make_problem):
    p = make_problem(n=12, max_weight=0.3, sector_cap=0.4)
    # make sector S0 very attractive so the unconstrained optimum overweights it
    p["mu"] = np.where(np.arange(12) % 3 == 0, 0.05, 0.0)
    res = optimise_mean_variance(**p)
    s0 = res.weights[np.arange(12) % 3 == 0].sum()
    assert s0 == pytest.approx(0.4, abs=1e-6)
    assert "sector_cap:S0" in res.binding
    uncapped = optimise_mean_variance(**{**p, "sector_cap": None})
    assert uncapped.weights[np.arange(12) % 3 == 0].sum() > 0.4 + 1e-3


def test_max_names_two_pass(make_problem):
    p = make_problem(n=20, max_weight=0.3, max_names=4)
    res = optimise_mean_variance(**p)
    assert (res.weights > 0).sum() <= 4
    assert res.weights.sum() == pytest.approx(1.0, abs=1e-9)
    assert "max_names" in res.binding
    first_pass = optimise_mean_variance(**{**p, "max_names": 20})
    kept = np.argsort(-first_pass.weights)[:4]
    assert set(np.flatnonzero(res.weights)) == set(kept)  # pass 2 re-solves on pass 1's top names


def test_infeasible_cap_raises_with_sectors(make_problem):
    p = make_problem(n=3, max_weight=0.25, n_sectors=2)
    with pytest.raises(InfeasibleConstraints, match="max_weight") as err:
        optimise_mean_variance(**p)
    assert "S0" in str(err.value) and "S1" in str(err.value)


def test_infeasible_sector_cap_raises(make_problem):
    p = make_problem(n=8, max_weight=0.3, n_sectors=1, sector_cap=0.5)
    with pytest.raises(InfeasibleConstraints, match="sector_cap") as err:
        optimise_mean_variance(**p)
    assert "S0" in str(err.value)


def test_infeasible_max_names_raises(make_problem):
    p = make_problem(n=10, max_weight=0.2, max_names=4)
    with pytest.raises(InfeasibleConstraints, match="max_names"):
        optimise_mean_variance(**p)


def test_none_sector_is_unknown_for_the_cap():
    check_feasible(4, ["A", None, None, "B"], max_weight=0.5, sector_cap=0.5)
    with pytest.raises(InfeasibleConstraints, match="unknown"):
        check_feasible(4, [None] * 4, max_weight=0.5, sector_cap=0.5)


def test_check_feasible_boundary_is_feasible():
    check_feasible(4, ["A", "B", "C", "D"], max_weight=0.25, sector_cap=None)


@pytest.mark.parametrize("field", ["buy_cost", "sell_cost"])
def test_negative_cost_raises_value_error(make_problem, field):
    p = make_problem(n=6)
    p[field] = np.array([0.0, -0.001, 0.0, 0.0, 0.0, 0.0])
    with pytest.raises(ValueError, match="non-negative"):
        optimise_mean_variance(**p)


def test_status_not_optimal_raises(make_problem, monkeypatch):
    monkeypatch.setattr(optimise, "_solve", lambda problem: "infeasible")
    with pytest.raises(OptimiserFailed, match="infeasible"):
        optimise_mean_variance(**make_problem())


def _slsqp(p: dict) -> np.ndarray:
    """Oracle: scipy SLSQP on the cost-free problem."""
    n = len(p["mu"])
    cov, mu, lam = p["cov_monthly"], p["mu"], p["risk_aversion"]
    res = minimize(
        lambda w: -(mu @ w - lam * w @ cov @ w),
        np.full(n, 1 / n),
        jac=lambda w: -(mu - 2 * lam * cov @ w),
        bounds=[(0, p["max_weight"])] * n,
        constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1, "jac": lambda w: np.ones(n)}],
        method="SLSQP",
        options={"ftol": 1e-14, "maxiter": 1000},
    )
    assert res.success
    return res.x


@pytest.mark.parametrize("seed,n,max_weight", [(1, 10, 0.25), (2, 15, 0.15), (3, 25, 0.10)])
def test_matches_scipy_slsqp_oracle(make_problem, seed, n, max_weight):
    p = make_problem(n=n, seed=seed, max_weight=max_weight)
    ours = optimise_mean_variance(**p)
    oracle = _slsqp(p)
    assert np.abs(ours.weights - oracle).max() < 1e-4
    # the objective is flat near the optimum: the two utilities agree far tighter than the weights
    assert abs(ours.objective - _utility(oracle, p)) < 1e-7


def test_cost_term_reduces_turnover(make_problem):
    p = make_problem(n=10, seed=4, max_weight=0.3)
    w0 = np.zeros(10)
    w0[:4] = 0.25
    free = optimise_mean_variance(**{**p, "current": w0})
    costly = optimise_mean_variance(
        **{**p, "current": w0, "buy_cost": np.full(10, 0.01), "sell_cost": np.full(10, 0.01)}
    )
    assert np.abs(costly.weights - w0).sum() < np.abs(free.weights - w0).sum() - 1e-3


def test_scale_invariance_without_costs(make_problem):
    p = make_problem(n=10, seed=5)
    base = optimise_mean_variance(**p)
    c = 7.0
    scaled = optimise_mean_variance(**{**p, "mu": p["mu"] * c, "risk_aversion": c})
    assert np.abs(base.weights - scaled.weights).max() < 1e-5


def test_non_pd_cov_ridged(make_problem):
    p = make_problem(n=6, seed=6)
    v = np.random.default_rng(6).normal(size=(6, 2))
    p["cov_monthly"] = v @ v.T * 0.01  # rank 2: singular, so Cholesky fails without a ridge
    with pytest.raises(np.linalg.LinAlgError):
        np.linalg.cholesky(p["cov_monthly"])
    res = optimise_mean_variance(**p)
    assert res.weights.sum() == pytest.approx(1.0, abs=1e-9)
    assert np.isfinite(res.ex_ante_vol_annual)


def test_risk_factor_is_lower_triangular():
    """Guards scipy#26388 (library-evaluation-portfolio.md 5.3): the factor must be exactly lower triangular."""
    rng = np.random.default_rng(7)
    a = rng.normal(size=(60, 80))
    factor = optimise._risk_factor(a @ a.T / 80)
    assert np.array_equal(factor, np.tril(factor))


def test_fresh_account_current_may_sum_to_less_than_one(make_problem):
    p = make_problem(n=8, seed=8, current=np.full(8, 0.05))  # 60% cash held
    res = optimise_mean_variance(**p)
    assert res.weights.sum() == pytest.approx(1.0, abs=1e-9)


def _region_problem(make_problem, **overrides):
    """12 names, regions A/B/C by index, region A (every third name) made very attractive."""
    p = make_problem(n=12, max_weight=0.3, regions=[f"R{i % 3}" for i in range(12)], **overrides)
    p["mu"] = np.where(np.arange(12) % 3 == 0, 0.05, 0.0)
    return p


def test_region_cap_limits_each_region(make_problem):
    p = _region_problem(make_problem, region_cap=0.4)
    res = optimise_mean_variance(**p)
    for r in ("R0", "R1", "R2"):
        assert res.weights[np.array(p["regions"]) == r].sum() <= 0.4 + 1e-6
    free = optimise_mean_variance(**{**p, "region_cap": None})
    assert free.weights[np.arange(12) % 3 == 0].sum() > 0.4 + 1e-3


def test_region_cap_infeasible_raises_naming_regions(make_problem):
    p = make_problem(n=8, max_weight=0.3, regions=["EU"] * 8, region_cap=0.5)
    with pytest.raises(InfeasibleConstraints, match="region_cap") as err:
        optimise_mean_variance(**p)
    assert "EU" in str(err.value)
    with pytest.raises(InfeasibleConstraints, match="unknown"):
        check_feasible(4, [None] * 4, max_weight=0.5, sector_cap=None, regions=[None] * 4, region_cap=0.5)


def test_region_cap_binding_is_reported(make_problem):
    res = optimise_mean_variance(**_region_problem(make_problem, region_cap=0.4))
    assert "region_cap:R0" in res.binding


def test_no_region_cap_matches_previous_weights(make_problem):
    p = _region_problem(make_problem)
    with_regions = optimise_mean_variance(**p)  # regions given, no cap
    without = optimise_mean_variance(**{k: v for k, v in p.items() if k != "regions"})
    assert with_regions.weights == pytest.approx(without.weights)
    assert not any(b.startswith("region_cap") for b in with_regions.binding)


def test_regions_length_must_match(make_problem):
    p = make_problem(n=6, regions=["A"] * 5, region_cap=0.9)
    with pytest.raises(ValueError, match="regions"):
        optimise_mean_variance(**p)


def _three_regions(make_problem, **overrides):
    """15 names, five per region R0/R1/R2, max_weight 0.3 so each region can hold 1.0."""
    return make_problem(n=15, max_weight=0.3, regions=[f"R{i % 3}" for i in range(15)], **overrides)


def _by_region(res, p):
    arr = np.array(p["regions"])
    return {r: float(res.weights[arr == r].sum()) for r in ("R0", "R1", "R2")}


def test_region_caps_override_region_cap_per_region(make_problem):
    p = _three_regions(make_problem, region_cap=0.5, region_caps={"R0": 0.2})
    p["mu"] = np.where(np.arange(15) % 3 == 0, 0.05, 0.0)  # R0 attractive, yet capped at 0.2
    res = optimise_mean_variance(**p)
    got = _by_region(res, p)
    assert got["R0"] == pytest.approx(0.2, abs=1e-6)
    assert max(got["R1"], got["R2"]) <= 0.5 + 1e-6
    assert "region_cap:R0" in res.binding


def test_region_caps_summing_to_one_force_the_split(make_problem):
    p = _three_regions(make_problem, region_caps={"R0": 0.3, "R1": 0.3, "R2": 0.4})
    got = _by_region(optimise_mean_variance(**p), p)
    assert got == pytest.approx({"R0": 0.3, "R1": 0.3, "R2": 0.4}, abs=1e-6)


def test_region_caps_infeasible_names_the_region(make_problem):
    p = _three_regions(make_problem, region_caps={"R0": 0.2, "R1": 0.2, "R2": 0.2})
    with pytest.raises(InfeasibleConstraints, match="region_cap") as err:
        optimise_mean_variance(**p)
    assert "R0 20.0%" in str(err.value) and "R2" in str(err.value)
