---
id: TASK-209
title: MVP.9 Constrained long-only mean-variance optimiser (cvxpy)
status: In Progress
assignee: []
created_date: '2026-12-12T05:21:07Z'
updated_date: '2026-12-13T01:06:20Z'
labels:
  - finance
  - portfolio
milestone: m-16
dependencies:
  - TASK-203
  - TASK-206
ordinal: 203000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16; this is M13.5 (library-evaluation-portfolio.md sections 6 to 8). A thin cvxpy model of the one long-only mean-variance problem, our own code; skfolio and scipy are oracles only. M13's backtest calls the same function each month.

## Decisions taken in planning (user, 2026-12-12)
- Problem: maximise `mu'w - risk_aversion * w' Sigma w - c_buy'(w - w0)^+ - c_sell'(w0 - w)^+` subject to `sum(w) = 1`, `0 <= w <= max_weight`, and per-sector `sum(w[sector]) <= sector_cap` when set. `w0` = current weights (zeros for a fresh account). Costs are fractions (bps / 1e4) per name by listing country; the flat fee is handled in the trade list as a minimum trade, not in the QP.
- Cardinality: two-pass heuristic from the spike (solve; keep the `max_names` largest weights; re-solve on that set). Not optimal, documented.
- Risk term from `numpy.linalg.cholesky` of `Sigma` (the spike's finding F1: scipy#26388 breaks `scipy.linalg.cholesky(lower=True)` on this machine class), with a tiny ridge if not positive definite (stated, tested).
- Feasibility is checked before solving: if `max_weight * n < 1`, or with a sector cap, `sum over sectors of min(sector_cap, max_weight * n_sector) < 1`, raise `InfeasibleConstraints` naming the binding limit and the sectors. A cap is never relaxed silently.
- Any solver status other than `optimal` raises `OptimiserFailed(status)`. Weights below 1e-6 are zeroed and the rest renormalised (stated).
- A `sector` of None counts as its own sector `"unknown"` for the cap.
- cvxpy goes in a new `portfolio` dependency group included in the default sync (like `notebooks`), version pinned per the library evaluation, imported lazily so `alpha-nodes serve` and the lenses never import it.

## Files
- Create: `packages/alpha_nodes/src/alpha_nodes/portfolio/optimise.py`, `packages/alpha_nodes/tests/portfolio/test_optimise.py`
- Modify: `pyproject.toml` (`portfolio` group, default-groups), `uv.lock`, `documentation/design/finance/portfolio.md` (Optimiser section)

## Interfaces
- Produces:
  - `class OptimiserResult(BaseModel)`: `weights: np.ndarray`, `status: str`, `objective: float`, `binding: list[str]` (e.g. `"max_weight:ABC"`, `"sector_cap:Technology"`, `"max_names"`), `ex_ante_vol_annual: float`
  - `optimise_mean_variance(mu: np.ndarray, cov_monthly: np.ndarray, *, sectors: Sequence[str | None], current: np.ndarray, buy_cost: np.ndarray, sell_cost: np.ndarray, risk_aversion: float, max_weight: float, max_names: int, sector_cap: float | None) -> OptimiserResult`
  - `check_feasible(n: int, sectors: Sequence[str | None], *, max_weight: float, sector_cap: float | None) -> None` (raises `InfeasibleConstraints`)
- Consumes: `InfeasibleConstraints`, `OptimiserFailed` (contracts).

## Steps
1. Read library-evaluation-portfolio.md 5.3 and 6 and the spike (`spikes/m13-portfolio/portfolios.py`, `crosscheck.py`).
2. Tests first: `test_weights_long_only_budget_and_cap`, `test_sector_cap_binds`, `test_max_names_two_pass`, `test_infeasible_cap_raises_with_sectors` (e.g. 3 names, 25% cap), `test_infeasible_sector_cap_raises` (every name in one sector), `test_status_not_optimal_raises`, `test_matches_scipy_slsqp_oracle` (three seeded problems without costs; weights within 1e-4, objective stated), `test_cost_term_reduces_turnover` (from a non-zero `w0`), `test_scale_invariance_without_costs` (`mu*c`, `risk_aversion*c` gives the same weights), `test_non_pd_cov_ridged`, `test_cvxpy_not_imported_by_web_or_lenses` (import `alpha_nodes.web` and the lenses in a subprocess; `cvxpy` not in `sys.modules`).
3. Implement.
4. portfolio.md Optimiser section: the problem, the heuristic, feasibility, failure modes.
5. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
True cardinality (MIP); turnover limit as a hard constraint (penalty only); Black-Litterman, CVaR, robust risk (portfolio-optimisation-methods.md: not now).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 optimise_mean_variance solves the stated problem with cap, sector cap, cost penalty and two-pass max names
- [ ] #2 Infeasible caps raise InfeasibleConstraints naming the limit; non-optimal status raises OptimiserFailed
- [ ] #3 Weights match a scipy SLSQP oracle within 1e-4 on three seeded problems
- [ ] #4 cvxpy is in a portfolio dependency group and never imported by the web app or lenses
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_f80e7608fc7b, worktree task-209

worker stopped: Claude weekly usage limit (resets 2026-12-12T22:00Z); worktree left as is

round 1 sent: 2 findings; user ruling: keep pyright exclude of spikes/, record why
<!-- SECTION:NOTES:END -->
