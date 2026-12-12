---
id: TASK-206
title: >-
  MVP.6 Portfolio kernels: unit score, blend, dispersion, Ledoit-Wolf,
  base-currency returns
status: Done
assignee: []
created_date: '2026-12-12T05:21:03Z'
updated_date: '2026-12-12T06:27:27Z'
labels:
  - finance
  - kernels
  - portfolio
milestone: m-16
dependencies:
  - TASK-203
ordinal: 200000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16; this is M13.4 (library-evaluation-portfolio.md section 8) extended with the blend and FX kernels. Atomic numpy kernels with their own tests (project rule: finance maths = numpy kernels, then pandas adapters, then nodes). No pandas, no pydantic in this module.

## Decisions taken in planning
- Score: `z = (pct - 0.5) * sqrt(12)` (unit variance for uniform percentiles); NaN percentile gives z = 0 (neutral, never filled by a model). Sign -1 uses `1 - pct`.
- Blend for one market: base coefficients `b_k = ic_k` for `weighting="ic"` (signals treated as close to uncorrelated; the regression blend `R b = IC` is M13), `1` for `"equal"`; only signals with status `measured` or `prior` and `ic > 0` are admitted (signs are fixed in advance, never flipped by an estimate). Shrink: `b = (1 - delta) b + delta * mean(b) * 1` over admitted signals. Prior cap: if `sum(b[prior]) > cap * sum(b)`, scale the prior coefficients down so the share equals the cap.
- Scale: `D` = mean over `n_windows` non-overlapping trailing windows of the cross-sectional standard deviation of window simple returns (names with a full window only); `mu = D * s`.
- Ledoit-Wolf: constant-variance target, mean-centred, matching scikit-learn's `LedoitWolf` (dev dependency, oracle only) to 1e-12; returns the shrunk covariance and the shrinkage.
- Base-currency returns: `(1 + r_local) * (1 + r_fx) - 1`, where `r_fx` is the return of the base-currency value of one unit of the listing currency.

## Files
- Create: `packages/alpha_nodes/src/alpha_nodes/kernels/portfolio.py`, `packages/alpha_nodes/tests/test_kernels_portfolio.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/kernels/__init__.py` (exports, if the package re-exports), `documentation/design/finance/portfolio.md` (Kernels section), `pyproject.toml` and `uv.lock` (add pinned `scikit-learn` to the `dev` group as the test oracle; it is not a dependency of any package today)

## Interfaces
- Produces:
  - `unit_score(pct: np.ndarray, sign: int = 1) -> np.ndarray`
  - `blend_coefficients(ic: np.ndarray, admitted: np.ndarray, is_prior: np.ndarray, *, weighting: str, shrink_to_equal: float, max_prior_weight: float) -> np.ndarray` (zeros for non-admitted)
  - `composite(z: np.ndarray, b: np.ndarray) -> np.ndarray` (`(N, K) @ (K,)`; a row with every z missing gives NaN, so the caller can tell "no signal" from "neutral")
  - `return_dispersion(levels: np.ndarray, window: int, n_windows: int) -> float` (`levels` `(T, N)` total-return index, NaN = no bar)
  - `ledoit_wolf(returns: np.ndarray) -> tuple[np.ndarray, float]` (`(T, N)`, no NaN; raises `ValueError` on NaN or T < 2)
  - `to_base_returns(local: np.ndarray, fx: np.ndarray) -> np.ndarray`
- Consumes: `kernels._validate` helpers (`as_panel`, `check_window`).

## Steps
1. Tests first: `test_unit_score_uniform_has_unit_variance`, `test_unit_score_nan_is_zero_and_sign_flips`, `test_blend_ic_proportional`, `test_blend_shrink_to_equal_endpoints` (delta 0 and 1), `test_blend_prior_cap_binds_and_keeps_share`, `test_blend_excludes_nonpositive_ic_and_unadmitted`, `test_composite_all_missing_row_nan`, `test_return_dispersion_known_values`, `test_return_dispersion_skips_partial_windows`, `test_ledoit_wolf_matches_sklearn` (1e-12, several seeded shapes incl. N > T), `test_ledoit_wolf_rejects_nan`, `test_to_base_returns_compounds`, `test_scale_invariance_hint` (mu x c is c x mu: a sanity test for the policy later).
2. Implement.
3. portfolio.md Kernels section: each formula, NaN rules, the oracle.
4. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
Loading data; the regression blend and time-averaged `R` (M13); own-volatility scaling (M13 arm); optimisation.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 kernels/portfolio.py provides the six kernels in Interfaces, numpy only
- [x] #2 Blend admits only measured or prior signals with positive IC, shrinks to equal and caps prior weight
- [x] #3 ledoit_wolf matches scikit-learn LedoitWolf to 1e-12; scikit-learn pinned in the dev group only
- [x] #4 portfolio.md Kernels section documents each formula and NaN rule
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_ae4b43762eb7, worktree task-206

round 1 sent: 3 findings (repo-wide reformat revert, sklearn pin, pyright)

round 2 sent: 1 findings (ledoit_wolf p==1 shrinkage)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-206 review summary

Worker summary: six pure-numpy portfolio kernels in alpha_nodes/kernels/portfolio.py (unit_score, blend_coefficients, composite, return_dispersion, ledoit_wolf, to_base_returns), exported from kernels/__init__, with tests in tests/test_kernels_portfolio.py and a Kernels section in design/finance/portfolio.md. Ledoit-Wolf matches scikit-learn LedoitWolf to 1e-12 (covariance and shrinkage, incl. N > T and a single asset); scikit-learn==1.9.1 added to the dev group only as the oracle (the version already locked transitively; uv.lock +2 lines). All 4 ACs met. Full suite 2725 passed, 1 skipped; ruff and pyright clean.

Rounds: 3. Round 1: 3 findings (a repo-wide ruff reformat of ~185 files reverted; scikit-learn pin moved from a 1.7.2 downgrade to 1.9.1; pyright errors gone with them). Round 2: 1 finding (single-asset shrinkage 0 as scikit-learn). Round 3: resolved.

Verdict: ready for human review. The branch history contains the reformat commit and its revert; squashed to one commit.

Open points:
1. return_dispersion uses the sample std (ddof=1); windows with fewer than 2 names or beyond the history are skipped; none usable gives NaN.
2. Prior cap: with no non-prior signal the prior coefficients are left unscaled (their share cannot change); cap = 0 drops them.
3. NaN IC is not admitted to the blend.
4. composite treats a NaN z as 0; a row with every score NaN gives NaN ("no signal").
5. The Files list named documentation/design/finance/pyproject.toml and uv.lock; the root files were meant and used.

Landed 0b314a1..0b314a1 on main
<!-- SECTION:FINAL_SUMMARY:END -->
