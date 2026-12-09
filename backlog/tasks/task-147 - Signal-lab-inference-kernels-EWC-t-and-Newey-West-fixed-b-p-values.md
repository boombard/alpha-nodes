---
id: TASK-147
title: 'Signal lab inference kernels: EWC t and Newey-West fixed-b p-values'
status: Done
assignee: []
created_date: '2026-12-09T00:23:15Z'
updated_date: '2026-12-09T02:58:30Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-144
references:
  - documentation/research/signal-lab-inference.md
type: feature
ordinal: 143000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
First of the TASK-144 follow-ups (planned in TASK-146; research note documentation/research/signal-lab-inference.md, sections 3 and 7 item 2). This task adds kernels only. Nothing calls them yet; TASK-148 switches the lab over.

**Decision (user, 2026-12-09):** the lab's headline test becomes the LLSW (Lazarus, Lewis, Stock, Watson 2018) equal-weighted cosine (EWC) t, referred to Student t_nu. A Newey-West t with the LLSW bandwidth and a fixed-b p-value stays beside it as the secondary test. Constants are from the July 14 2018 manuscript ("har_JBES_v8", Zotero `~/Zotero/storage/3KHHMILH/`), accepted as the JBES version. TASK-152 rechecks them against the published text.

Formulas (note section 7 item 2; LLSW eq. 3, 4 and 12, footnote 3):
- EWC: `nu = floor(0.4 n^(2/3))`. With `e = x - mean(x)` and `t = 1..n`, `Lambda_j = sqrt(2/n) * sum_t cos(pi j (t - 1/2) / n) e_t` for `j = 1..nu`, `omega = mean_j Lambda_j^2`, `t_ewc = mean(x) / sqrt(omega / n)`. Two-sided p from Student `t_nu`. Under iid normal data the t is exactly `t_nu`.
- NW, LLSW bandwidth: `S = max(ceil(1.3 sqrt(n)), horizon)`, lags `= S - 1` (our Bartlett weights `1 - k/(lags+1)` are `1 - k/S`). The `horizon` floor keeps the old overlap safeguard (`lags >= h - 1`), which LLSW don't derive. Returned as `max(1, min(S - 1, n - 1))`.
- NW fixed-b reference: LLSW give no table, and the fixed-b law depends on `b = S/n` only. Simulate it: `FIXED_B_REPS` iid N(0,1) series of length `n`, each through the same estimator as `newey_west_t(x, lags, small_sample=False)`, seeded `FIXED_B_SEED`. The note's values: 2.26 at n = 144 (lags 15), 2.19 at n = 288 (lags 22).

## Interfaces
Produces, in `alpha_nodes.kernels.inference` (all pure numpy/scipy; scipy is already a runtime dependency):
- `FIXED_B_REPS: int = 20_000`, `FIXED_B_SEED: int` (any fixed value, documented)
- `ewc_dof(n: int) -> int`: `floor(0.4 * n ** (2/3))`, clamped to `[0, n - 1]`; 0 means too few dates for the test
- `ewc_t(x: np.ndarray, nu: int) -> float`: NaN if `n < 2`, `ptp == 0`, `nu < 1` or `nu >= n`
- `ewc_p(t: float, nu: int) -> float`: `2 * scipy.stats.t.sf(|t|, nu)`; NaN for a NaN t or `nu < 1`
- `llsw_nw_lag(n: int, horizon: int = 1) -> int`: the rule above
- `nw_fixed_b_null(n: int, lags: int) -> np.ndarray`: the sorted simulated `|t|` draws (length `FIXED_B_REPS`), vectorised over replications (no Python loop over reps), cached per `(n, lags)` with `functools.lru_cache`; the returned array is read-only (`flags.writeable = False`)
- `nw_fixed_b_p(t: float, n: int, lags: int) -> float`: `(#{|t_null| >= |t|} + 1) / (FIXED_B_REPS + 1)`; NaN for NaN t
- `nw_fixed_b_crit(n: int, lags: int, alpha: float = 0.05) -> float`: the `1 - alpha` quantile of the null `|t|`
- A private vectorised helper for the row-wise NW t is fine; it must agree with `newey_west_t`.
Unchanged: `nw_lag`, `naive_t`, `newey_west_t` (TASK-148 retires `nw_lag`).

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/kernels/inference.py`
  - `packages/alpha_nodes/src/alpha_nodes/kernels/__init__.py` (exports, only if the package exports the inference kernels)
  - `packages/alpha_nodes/tests/test_kernels_inference.py`
  - `documentation/design/finance/evaluation.md` (Signal lab: the sentence listing what `alpha_nodes.kernels.inference` holds; no convention change yet)

## Steps
- [ ] Write the failing tests:
  - `test_ewc_dof_rule`: parametrised `(n, nu)`: `(144, 10)`, `(288, 17)`, `(4, 1)`, `(3, 0)`, `(1, 0)`
  - `test_ewc_t_hand_value`: a 6-point series with `nu = 2`, expected value computed in the test with explicit loops from the formula
  - `test_ewc_t_nan_cases`: `n < 2`, constant series, `nu = 0`, `nu >= n`
  - `test_ewc_t_is_t_nu_under_iid_normal`: 5,000 seeded iid N(0,1) series of length 60 (`nu = ewc_dof(60)`); the share with `ewc_p < 0.05` is in `[0.04, 0.06]`
  - `test_ewc_p_matches_scipy`
  - `test_llsw_nw_lag_rule`: parametrised `(n, h, lags)`: `(144, 1, 15)`, `(288, 1, 22)`, `(144, 12, 15)`, `(16, 12, 11)`, `(1, 1, 1)`
  - `test_fixed_b_rows_match_newey_west_t`: the vectorised helper equals `newey_west_t(row, lags, small_sample=False)` on 20 random rows to 1e-12
  - `test_nw_fixed_b_crit_matches_note`: `(144, 15)` within 0.04 of 2.26; `(288, 22)` within 0.04 of 2.19
  - `test_nw_fixed_b_crit_near_normal_with_no_lags`: `(500, 0)` within `[1.93, 2.01]`
  - `test_nw_fixed_b_p_bounds_and_monotone`: in `(0, 1]`, non-increasing in `|t|`, symmetric in the sign of t
  - `test_nw_fixed_b_null_cached_and_read_only`: two calls return the same object; writing to it raises
- [ ] Implement. Keep the whole test file under about 3 s (the fixed-b simulation at n = 288 is one 20,000 x 288 draw).
- [ ] design/finance/evaluation.md: name the new kernels where the inference module is listed.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `feat(alpha_nodes): EWC t and Newey-West fixed-b inference kernels (TASK-147)`.
- [ ] `worker_done` with the full test output and the two simulated critical values.

## Out of scope
Wiring into `TStats`/`tstats`, report columns and the design/finance/evaluation.md Inference convention (TASK-148). Published Kiefer-Vogelsang tables (TASK-152).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 ewc_dof, ewc_t and ewc_p implement the LLSW EWC test and the EWC t is t_nu under iid normal data (test)
- [x] #2 llsw_nw_lag gives max(ceil(1.3 sqrt n), h) - 1 clamped to [1, n-1]
- [x] #3 nw_fixed_b_crit reproduces 2.26 (n 144, lags 15) and 2.19 (n 288, lags 22) within 0.04; the simulation is vectorised, seeded and cached
- [x] #4 design/finance/evaluation.md names the new kernels; nothing else in the lab changes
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
Worker: dispatch ctx_353bec4e4a31, worktree task-147
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: adds ewc_dof/ewc_t/ewc_p, llsw_nw_lag and nw_fixed_b_null/crit/p in kernels/inference.py, exported from kernels/__init__.py; design/finance/evaluation.md names the kernels. 11 new tests. Simulated fixed-b crit 2.231 (n=144, lags=15) and 2.173 (n=288, lags=22), within 0.04 of the note's 2.26/2.19. pytest -m '' 2244 passed, ruff clean, pyright 0 errors. One commit, e136c43.

Rounds: 1. Verdict: NO FINDINGS.

Rulings: FIXED_B_SEED = 20181014 (any fixed value). nw_fixed_b_null drops NaN draws (zero-variance rows, never seen in practice) before sorting.

Open points: nw_fixed_b_p divides by FIXED_B_REPS + 1 rather than null.size + 1. These differ only if a draw is dropped, so it's cosmetic, not worth a round. Both simulated critical values sit slightly below the note's values but within Monte Carlo noise (SE about 0.02); TASK-152 rechecks them against published tables.

Landed 975b100..975b100 on main
<!-- SECTION:FINAL_SUMMARY:END -->
