"""Constrained long-only mean-variance optimiser: one thin cvxpy model (design/finance/portfolio.md, Optimiser).

`optimise_mean_variance` solves the single problem the portfolio step needs, for the MVP live run and
for M13's monthly backtest alike:

    maximise  mu'w - risk_aversion * w'Sigma w - c_buy'(w - w0)^+ - c_sell'(w0 - w)^+
    subject to  sum(w) = 1,  0 <= w <= max_weight,  sum(w[sector]) <= sector_cap  (when set)

All inputs are numpy arrays in one consistent unit (monthly returns, monthly covariance; costs are
fractions of traded value). skfolio and scipy are test oracles only. `cvxpy` is imported lazily inside
the solve, so importing this module (or the web app and the lenses) never loads it.
"""

from collections.abc import Sequence
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict

from alpha_nodes.portfolio.models import InfeasibleConstraints, OptimiserFailed

UNKNOWN_SECTOR = "unknown"
"""Sector label for names whose sector is None; they share one cap, as a sector of their own."""

ZERO_WEIGHT = 1e-6
"""Weights below this are zeroed and the rest renormalised (solver noise, not positions)."""

MONTHS_PER_YEAR = 12
"""Annualisation of the monthly covariance for `ex_ante_vol_annual`."""

_FEASIBILITY_TOLERANCE = 1e-9
_BINDING_TOLERANCE = 1e-6
_MAX_RIDGE_STEPS = 12


class OptimiserResult(BaseModel):
    """The optimiser's answer for one formation date.

    `weights` sum to one and are long-only. `objective` is the problem's utility at those weights
    (costs against the full `current` vector included). `binding` names the limits that bind, e.g.
    `max_weight:3` (a name index), `sector_cap:Technology`, `max_names` (the second pass dropped names).
    `ex_ante_vol_annual` is `sqrt(12 * w'Sigma w)`.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    weights: np.ndarray
    status: str
    objective: float
    binding: list[str]
    ex_ante_vol_annual: float


def _sector_labels(sectors: Sequence[str | None]) -> list[str]:
    """Map None to the shared "unknown" sector."""
    return [UNKNOWN_SECTOR if s is None else s for s in sectors]


def check_feasible(
    n: int,
    sectors: Sequence[str | None],
    *,
    max_weight: float,
    sector_cap: float | None,
) -> None:
    """Raise `InfeasibleConstraints` if no long-only budget-1 portfolio meets the caps.

    Run before solving so a cap is never relaxed silently (design/finance/portfolio.md, Optimiser).
    Infeasible when `max_weight * n < 1`, or, with a sector cap, when the most that each sector can
    hold, `min(sector_cap, max_weight * n_sector)`, sums to less than 1. The message names the
    binding limit and the sectors with their name counts.
    """
    if len(sectors) != n:
        raise ValueError(f"{len(sectors)} sectors for {n} names")
    labels = _sector_labels(sectors)
    counts = {s: labels.count(s) for s in sorted(set(labels))}
    listing = ", ".join(f"{s} ({k} names)" for s, k in counts.items())
    if max_weight * n < 1 - _FEASIBILITY_TOLERANCE:
        raise InfeasibleConstraints(
            f"max_weight {max_weight:.1%} x {n} names = {max_weight * n:.1%} < 100%; "
            f"sectors: {listing}"
        )
    if sector_cap is not None:
        room = sum(min(sector_cap, max_weight * k) for k in counts.values())
        if room < 1 - _FEASIBILITY_TOLERANCE:
            raise InfeasibleConstraints(
                f"sector_cap {sector_cap:.1%} (with max_weight {max_weight:.1%}) lets the sectors "
                f"hold at most {room:.1%} < 100%; sectors: {listing}"
            )


def _risk_factor(cov: np.ndarray) -> np.ndarray:
    """Lower-triangular `L` with `L L' = Sigma`, via `numpy.linalg.cholesky`.

    Not `scipy.linalg.cholesky(lower=True)`: scipy#26388 leaves junk in the unused triangle on some
    builds (library-evaluation-portfolio.md 5.3, F1). If `Sigma` is not positive definite a ridge is
    added to the diagonal, starting at 1e-10 of the mean variance and growing tenfold until it factors.
    """
    sym = (cov + cov.T) / 2
    scale = float(np.trace(sym)) / len(sym)
    ridge = 0.0
    step = max(scale, 1e-12) * 1e-10
    for _ in range(_MAX_RIDGE_STEPS):
        try:
            return np.tril(np.linalg.cholesky(sym + ridge * np.eye(len(sym))))
        except np.linalg.LinAlgError:
            ridge = step if ridge == 0.0 else ridge * 10
    raise OptimiserFailed("covariance is not positive definite even with a ridge")


def _solve(problem: Any) -> str:
    """Solve a cvxpy problem with Clarabel and return its status (a seam the tests patch)."""
    import cvxpy as cp

    problem.solve(solver=cp.CLARABEL)
    return str(problem.status)


def _solve_once(
    mu: np.ndarray,
    factor: np.ndarray,
    labels: list[str],
    current: np.ndarray,
    buy_cost: np.ndarray,
    sell_cost: np.ndarray,
    *,
    risk_aversion: float,
    max_weight: float,
    sector_cap: float | None,
) -> np.ndarray:
    """One QP solve over the given names; returns raw weights, raising `OptimiserFailed` unless optimal."""
    import cvxpy as cp

    w = cp.Variable(len(mu))
    utility = (
        mu @ w
        - risk_aversion * cp.sum_squares(factor.T @ w)
        - buy_cost @ cp.pos(w - current)
        - sell_cost @ cp.pos(current - w)
    )
    constraints = [cp.sum(w) == 1, w >= 0, w <= max_weight]
    if sector_cap is not None:
        for sector in sorted(set(labels)):
            members = np.flatnonzero(np.array(labels) == sector)
            constraints.append(cp.sum(w[members]) <= sector_cap)
    problem = cp.Problem(cp.Maximize(utility), constraints)
    status = _solve(problem)
    if status != "optimal" or w.value is None:
        raise OptimiserFailed(status)
    return np.asarray(w.value, dtype=float)


def _clean(w: np.ndarray) -> np.ndarray:
    """Zero weights below `ZERO_WEIGHT` and renormalise to sum one."""
    w = np.where(w < ZERO_WEIGHT, 0.0, w)
    return w / w.sum()


def _binding(
    w: np.ndarray, labels: list[str], max_weight: float, sector_cap: float | None, two_pass: bool
) -> list[str]:
    """The limits the final weights sit on."""
    out = [f"max_weight:{i}" for i in np.flatnonzero(w >= max_weight - _BINDING_TOLERANCE)]
    if sector_cap is not None:
        arr = np.array(labels)
        out += [
            f"sector_cap:{s}"
            for s in sorted(set(labels))
            if w[arr == s].sum() >= sector_cap - _BINDING_TOLERANCE
        ]
    if two_pass:
        out.append("max_names")
    return out


def optimise_mean_variance(
    mu: np.ndarray,
    cov_monthly: np.ndarray,
    *,
    sectors: Sequence[str | None],
    current: np.ndarray,
    buy_cost: np.ndarray,
    sell_cost: np.ndarray,
    risk_aversion: float,
    max_weight: float,
    max_names: int,
    sector_cap: float | None,
) -> OptimiserResult:
    """Long-only mean-variance weights under a position cap, sector cap, trade costs and a name limit.

    Solves the problem in the module docstring. `current` is the held weights `w0` (zeros for a fresh
    account; it may sum to less than one, the rest being cash); `buy_cost` and `sell_cost` are per-name
    fractions. The flat fee is not here: it is a minimum trade in the trade list.

    Name limit: a two-pass heuristic, not an optimal cardinality solve. Solve over every name; if more
    than `max_names` weights are non-zero keep the `max_names` largest and re-solve on that set. Names
    outside it are sold in full, a cost that does not depend on the weights and is left out of pass 2.

    Raises `InfeasibleConstraints` before solving (see `check_feasible`; also when `max_names` names
    cannot satisfy the caps) and `OptimiserFailed(status)` for any solver status but `optimal`.
    Weights below 1e-6 are zeroed and the rest renormalised, so a cap can be exceeded by that order.
    """
    n = len(mu)
    if risk_aversion < 0 or not 0 < max_weight <= 1 or max_names < 1:
        raise ValueError("need risk_aversion >= 0, 0 < max_weight <= 1 and max_names >= 1")
    if sector_cap is not None and sector_cap <= 0:
        raise ValueError("sector_cap must be positive")
    shapes = {np.shape(a) for a in (mu, current, buy_cost, sell_cost)}
    if shapes != {(n,)} or np.shape(cov_monthly) != (n, n):
        raise ValueError(f"mu, current and costs must be ({n},) and cov_monthly ({n}, {n})")

    if np.any(np.asarray(buy_cost) < 0) or np.any(np.asarray(sell_cost) < 0):
        raise ValueError("buy_cost and sell_cost must be non-negative (a negative cost is not convex)")

    labels = _sector_labels(sectors)
    check_feasible(n, sectors, max_weight=max_weight, sector_cap=sector_cap)
    if max_names < n and max_names * max_weight < 1 - _FEASIBILITY_TOLERANCE:
        raise InfeasibleConstraints(
            f"max_names {max_names} x max_weight {max_weight:.1%} = {max_names * max_weight:.1%} < 100%"
        )

    factor = _risk_factor(cov_monthly)

    def solve(m: np.ndarray, fac: np.ndarray, lab: list[str], idx: np.ndarray) -> np.ndarray:
        """Solve over the names `idx` with this call's limits."""
        return _solve_once(
            m, fac, lab, current[idx], buy_cost[idx], sell_cost[idx],
            risk_aversion=risk_aversion, max_weight=max_weight, sector_cap=sector_cap,
        )  # fmt: skip

    w = _clean(solve(mu, factor, labels, np.arange(n)))

    two_pass = int((w > 0).sum()) > max_names
    if two_pass:
        keep = np.sort(np.argsort(-w, kind="stable")[:max_names])
        keep_labels = [labels[i] for i in keep]
        check_feasible(len(keep), keep_labels, max_weight=max_weight, sector_cap=sector_cap)
        sub_factor = _risk_factor(np.asarray(cov_monthly)[np.ix_(keep, keep)])
        sub = solve(mu[keep], sub_factor, keep_labels, keep)
        w = np.zeros(n)
        w[keep] = _clean(sub)

    sigma_w = np.asarray(factor.T @ w)
    variance = float(sigma_w @ sigma_w)
    objective = float(
        mu @ w
        - risk_aversion * variance
        - buy_cost @ np.maximum(w - current, 0)
        - sell_cost @ np.maximum(current - w, 0)
    )
    return OptimiserResult(
        weights=w,
        status="optimal",
        objective=objective,
        binding=_binding(w, labels, max_weight, sector_cap, two_pass),
        ex_ante_vol_annual=float(np.sqrt(MONTHS_PER_YEAR * variance)),
    )
