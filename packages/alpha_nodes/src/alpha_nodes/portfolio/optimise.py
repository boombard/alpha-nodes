"""Constrained long-only mean-variance optimiser: one thin cvxpy model (design/finance/portfolio.md, Optimiser).

`optimise_mean_variance` solves the single problem the portfolio step needs, for the MVP live run and
for M13's monthly backtest alike:

    maximise  mu'w - risk_aversion * w'Sigma w - c_buy'(w - w0)^+ - c_sell'(w0 - w)^+
    subject to  sum(w) = 1,  0 <= w <= max_weight,  sum(w[sector]) <= sector_cap,
                sum(w[region]) <= region_cap  (each when set)

All inputs are numpy arrays in one consistent unit (monthly returns, monthly covariance; costs are
fractions of traded value). skfolio and scipy are test oracles only. `cvxpy` is imported lazily inside
the solve, so importing this module (or the web app and the lenses) never loads it.
"""

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict

from alpha_nodes.portfolio.models import InfeasibleConstraints, OptimiserFailed

UNKNOWN_SECTOR = "unknown"
"""Sector label for names whose sector is None; they share one cap, as a sector of their own."""

UNKNOWN_REGION = "unknown"
"""Region label for names whose region is None; they share one cap, as a region of their own."""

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
    `max_weight:3` (a name index), `sector_cap:Technology`, `region_cap:Europe`, `max_names` (the second pass dropped names).
    `ex_ante_vol_annual` is `sqrt(12 * w'Sigma w)`.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    weights: np.ndarray
    status: str
    objective: float
    binding: list[str]
    ex_ante_vol_annual: float


def _labels(groups: Sequence[str | None], unknown: str) -> list[str]:
    """Map None to the shared `unknown` label (a sector or region of its own)."""
    return [unknown if g is None else g for g in groups]


def _listing(labels: list[str]) -> str:
    """`"A (2 names), B (1 names)"` for the feasibility messages."""
    return ", ".join(f"{g} ({labels.count(g)} names)" for g in sorted(set(labels)))


def _resolve_caps(
    labels: list[str], default: float | None, overrides: Mapping[str, float] | None = None
) -> dict[str, float]:
    """Cap per group present in `labels`: its override, else `default`; groups with neither are uncapped (absent)."""
    out: dict[str, float] = {}
    for g in sorted(set(labels)):
        cap = (overrides or {}).get(g, default)
        if cap is not None:
            out[g] = cap
    return out


def _check_group_room(
    kind: str, caps: Mapping[str, float], labels: list[str], max_weight: float, listings: str
) -> None:
    """Raise unless the groups can hold 100%: `min(cap_g, max_weight * n_g)` summed over the groups."""
    if not caps:
        return
    room = sum(min(caps.get(g, np.inf), max_weight * labels.count(g)) for g in set(labels))
    if room < 1 - _FEASIBILITY_TOLERANCE:
        shown = ", ".join(f"{g} {c:.1%}" for g, c in caps.items())
        raise InfeasibleConstraints(
            f"{kind}_cap ({shown}; with max_weight {max_weight:.1%}) lets the {kind}s "
            f"hold at most {room:.1%} < 100%; {listings}"
        )


def _group_constraints(w: Any, labels: list[str], caps: Mapping[str, float]) -> list[Any]:
    """cvxpy constraints `sum(w[group]) <= cap_g` for each capped group."""
    arr = np.array(labels)
    return [w[np.flatnonzero(arr == g)].sum() <= cap for g, cap in caps.items()]


def _group_binding(kind: str, w: np.ndarray, labels: list[str], caps: Mapping[str, float]) -> list[str]:
    """`<kind>_cap:<group>` for each capped group whose weight sits on its cap."""
    arr = np.array(labels)
    return [f"{kind}_cap:{g}" for g, cap in caps.items() if w[arr == g].sum() >= cap - _BINDING_TOLERANCE]


def check_feasible(
    n: int,
    sectors: Sequence[str | None],
    *,
    max_weight: float,
    sector_cap: float | None,
    regions: Sequence[str | None] | None = None,
    region_cap: float | None = None,
    region_caps: Mapping[str, float] | None = None,
) -> None:
    """Raise `InfeasibleConstraints` if no long-only budget-1 portfolio meets the caps.

    Run before solving so a cap is never relaxed silently (design/finance/portfolio.md, Optimiser).
    Infeasible when `max_weight * n < 1`, or, with a sector (region) cap, when the most that each
    sector (region) can hold, `min(cap_g, max_weight * n_g)`, sums to less than 1 (a region's cap is
    its `region_caps` entry, else `region_cap`; a region with neither is uncapped). The message
    names the binding limit and the groups with their name counts. Each cap is checked alone; a
    pair that is only jointly infeasible surfaces as `OptimiserFailed` from the solver.
    """
    if len(sectors) != n:
        raise ValueError(f"{len(sectors)} sectors for {n} names")
    if regions is not None and len(regions) != n:
        raise ValueError(f"{len(regions)} regions for {n} names")
    labels = _labels(sectors, UNKNOWN_SECTOR)
    region_labels = _labels(regions, UNKNOWN_REGION) if regions is not None else None
    listings = f"sectors: {_listing(labels)}"
    if region_labels is not None:
        listings += f"; regions: {_listing(region_labels)}"
    if max_weight * n < 1 - _FEASIBILITY_TOLERANCE:
        raise InfeasibleConstraints(
            f"max_weight {max_weight:.1%} x {n} names = {max_weight * n:.1%} < 100%; {listings}"
        )
    _check_group_room("sector", _resolve_caps(labels, sector_cap), labels, max_weight, listings)
    if region_cap is not None or region_caps:
        if region_labels is None:
            raise ValueError("region_cap needs regions")
        caps = _resolve_caps(region_labels, region_cap, region_caps)
        _check_group_room("region", caps, region_labels, max_weight, listings)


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
    region_labels: list[str],
    current: np.ndarray,
    buy_cost: np.ndarray,
    sell_cost: np.ndarray,
    *,
    risk_aversion: float,
    max_weight: float,
    sector_caps: Mapping[str, float],
    region_caps: Mapping[str, float],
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
    constraints += _group_constraints(w, labels, sector_caps)
    constraints += _group_constraints(w, region_labels, region_caps)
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
    w: np.ndarray,
    labels: list[str],
    region_labels: list[str],
    max_weight: float,
    sector_caps: Mapping[str, float],
    region_caps: Mapping[str, float],
    two_pass: bool,
) -> list[str]:
    """The limits the final weights sit on."""
    out = [f"max_weight:{i}" for i in np.flatnonzero(w >= max_weight - _BINDING_TOLERANCE)]
    out += _group_binding("sector", w, labels, sector_caps)
    out += _group_binding("region", w, region_labels, region_caps)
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
    regions: Sequence[str | None] | None = None,
    region_cap: float | None = None,
    region_caps: Mapping[str, float] | None = None,
) -> OptimiserResult:
    """Long-only mean-variance weights under a position cap, sector and region caps, trade costs and a name limit.

    Solves the problem in the module docstring. `current` is the held weights `w0` (zeros for a fresh
    account; it may sum to less than one, the rest being cash); `buy_cost` and `sell_cost` are per-name
    fractions. The flat fee is not here: it is a minimum trade in the trade list.

    Name limit: a two-pass heuristic, not an optimal cardinality solve. Solve over every name; if more
    than `max_names` weights are non-zero keep the `max_names` largest and re-solve on that set. Names
    outside it are sold in full, a cost that does not depend on the weights and is left out of pass 2.

    `regions` (one per name, None = "unknown") is needed with `region_cap`, which limits each
    region's total weight exactly as `sector_cap` does for sectors; `region_caps` (region label ->
    cap) overrides it per region, and a region in neither is uncapped. Caps that sum to exactly one
    over the present regions force that split.

    Raises `InfeasibleConstraints` before solving (see `check_feasible`; also when `max_names` names
    cannot satisfy the caps) and `OptimiserFailed(status)` for any solver status but `optimal`.
    Weights below 1e-6 are zeroed and the rest renormalised, so a cap can be exceeded by that order.
    """
    n = len(mu)
    if risk_aversion < 0 or not 0 < max_weight <= 1 or max_names < 1:
        raise ValueError("need risk_aversion >= 0, 0 < max_weight <= 1 and max_names >= 1")
    if sector_cap is not None and sector_cap <= 0:
        raise ValueError("sector_cap must be positive")
    if region_cap is not None and region_cap <= 0:
        raise ValueError("region_cap must be positive")
    if any(c <= 0 for c in (region_caps or {}).values()):
        raise ValueError("region_caps must be positive")
    if regions is not None and len(regions) != n:
        raise ValueError(f"{len(regions)} regions for {n} names")
    shapes = {np.shape(a) for a in (mu, current, buy_cost, sell_cost)}
    if shapes != {(n,)} or np.shape(cov_monthly) != (n, n):
        raise ValueError(f"mu, current and costs must be ({n},) and cov_monthly ({n}, {n})")

    if np.any(np.asarray(buy_cost) < 0) or np.any(np.asarray(sell_cost) < 0):
        raise ValueError("buy_cost and sell_cost must be non-negative (a negative cost is not convex)")

    labels = _labels(sectors, UNKNOWN_SECTOR)
    region_labels = _labels(regions, UNKNOWN_REGION) if regions is not None else [UNKNOWN_REGION] * n
    check_feasible(
        n, sectors, max_weight=max_weight, sector_cap=sector_cap, regions=regions, region_cap=region_cap,
        region_caps=region_caps,
    )
    if max_names < n and max_names * max_weight < 1 - _FEASIBILITY_TOLERANCE:
        raise InfeasibleConstraints(
            f"max_names {max_names} x max_weight {max_weight:.1%} = {max_names * max_weight:.1%} < 100%"
        )

    factor = _risk_factor(cov_monthly)

    def solve(m: np.ndarray, fac: np.ndarray, idx: np.ndarray) -> np.ndarray:
        """Solve over the names `idx` with this call's limits."""
        lab, reg = [labels[i] for i in idx], [region_labels[i] for i in idx]
        return _solve_once(
            m, fac, lab, reg,
            current[idx], buy_cost[idx], sell_cost[idx],
            risk_aversion=risk_aversion, max_weight=max_weight,
            sector_caps=_resolve_caps(lab, sector_cap),
            region_caps=_resolve_caps(reg, region_cap, region_caps),
        )  # fmt: skip

    w = _clean(solve(mu, factor, np.arange(n)))

    two_pass = int((w > 0).sum()) > max_names
    if two_pass:
        keep = np.sort(np.argsort(-w, kind="stable")[:max_names])
        check_feasible(
            len(keep), [labels[i] for i in keep], max_weight=max_weight, sector_cap=sector_cap,
            regions=[region_labels[i] for i in keep], region_cap=region_cap, region_caps=region_caps,
        )  # fmt: skip
        sub_factor = _risk_factor(np.asarray(cov_monthly)[np.ix_(keep, keep)])
        sub = solve(mu[keep], sub_factor, keep)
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
        binding=_binding(
            w, labels, region_labels, max_weight, _resolve_caps(labels, sector_cap),
            _resolve_caps(region_labels, region_cap, region_caps), two_pass,
        ),
        ex_ante_vol_annual=float(np.sqrt(MONTHS_PER_YEAR * variance)),
    )
