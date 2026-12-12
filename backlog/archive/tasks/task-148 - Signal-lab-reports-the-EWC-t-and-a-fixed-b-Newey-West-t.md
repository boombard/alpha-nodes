---
id: TASK-148
title: Signal lab reports the EWC t and a fixed-b Newey-West t
status: Done
assignee: []
created_date: '2026-12-09T00:23:16Z'
updated_date: '2026-12-09T03:07:14Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-147
  - TASK-141
  - TASK-142
references:
  - documentation/research/signal-lab-inference.md
type: feature
ordinal: 144000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Switch the signal lab's significance tests to the kernels from TASK-147 (TASK-146 plan; research note documentation/research/signal-lab-inference.md, section 7 item 2).

**Decision (user, 2026-12-09):** for every per-date series (IC, spread, top excess):
- **headline:** the EWC t with `nu = ewc_dof(n)` and its two-sided p-value from Student `t_nu`
- **secondary:** the Newey-West t with `lags = llsw_nw_lag(n, horizon)`, `small_sample=False`, with its fixed-b p-value and fixed-b 5 % critical value
- the naive t stays, as the foil

The old lag rule (`nw_lag`, Wooldridge `4 (n/100)^(2/9)` widened to `h - 1`) and the reading against 1.96 go away. A non-overlapping (every h-th date) cross-check is not built, in reports or tests (user ruling).

## Interfaces
Consumes: `ewc_dof`, `ewc_t`, `ewc_p`, `llsw_nw_lag`, `newey_west_t`, `nw_fixed_b_p`, `nw_fixed_b_crit`, `naive_t` (`alpha_nodes.kernels.inference`).
Produces:
- `evaluation.models.TStats` (frozen) fields, in this order:
  `mean`, `t_naive`, `t_ewc`, `p_ewc`, `ewc_dof: int | None`, `t_nw`, `p_nw`, `nw_crit`, `nw_lag: int | None`, `n: int`.
  `t_nw` is now the LLSW-bandwidth NW t without the small-sample factor; `p_nw` and `nw_crit` are fixed-b. With `n < 2` everything but `n` is None. When `ewc_dof(n) == 0` the three EWC fields are None. An undefined t gives a None t and p.
- `evaluation.metrics.tstats(series: pd.Series, horizon: int) -> TStats` (same signature)
- `evaluation.report`: `DISAGREE_T` is replaced by `DISAGREE_P = 0.05`. In the summary flag, "large" means `p_ewc < DISAGREE_P`. It is still a display threshold, not a significance rule (the multiple-testing bar is TASK-150).
- `kernels.inference.nw_lag` is deleted along with its tests; nothing else may use it (`grep` first).
- `evaluation.run`: `NEWEY_WEST_NOTE` becomes a note that states the tests (EWC `t_nu` headline, NW LLSW bandwidth with fixed-b p, naive t as a foil). Rename the constant to `INFERENCE_NOTE`.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/kernels/inference.py` (delete `nw_lag`), `packages/alpha_nodes/src/alpha_nodes/kernels/__init__.py` (if it exports it)
  - `packages/alpha_nodes/tests/test_kernels_inference.py` (drop the `nw_lag` tests)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py` (`TStats` only)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/metrics.py` (`tstats`)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/report.py` (`_with_t`, `_signal_table` columns, `_disagree`, the summary headers)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/run.py` (the note)
  - `packages/alpha_nodes/tests/evaluation/test_models.py`, `packages/alpha_nodes/tests/evaluation/test_metrics.py`, `packages/alpha_nodes/tests/evaluation/test_report.py`, `packages/alpha_nodes/tests/evaluation/test_run.py`, `packages/alpha_nodes/tests/evaluation/conftest.py` (fixtures that build `TStats`)
  - `documentation/design/finance/evaluation.md` (Signal lab conventions *Inference*; "Every report states ..."; Running it: column names and the flag rule)

## Report layout
- Cells show `mean (EWC t)`, e.g. `0.031 (2.41)`.
- `_signal_table` columns: `ranking, horizon, period, names, IC (EWC t), IC p, nu, IC NW t, IC NW p, lag, t naive, spread % (EWC t), top excess % (EWC t), net %, turnover`. The JSON carries the NW and naive values for the spread and top excess too; the text table shows them for the IC only, to keep the width down.
- Summary block headers: `<period> IC (EWC t)` and `<period> spread % (EWC t)`.
- p-values print with 3 significant digits, `-` when undefined.

## Steps
- [ ] Write the failing tests:
  - `test_tstats_fields`: on a fixed AR(1) series, each field equals its kernel call (`ewc_t(x, ewc_dof(n))`, `newey_west_t(x, llsw_nw_lag(n, h), small_sample=False)`, the fixed-b p and crit, `naive_t`)
  - `test_tstats_short_series_all_none` (n = 1) and `test_tstats_too_short_for_ewc` (n = 3: EWC fields None, NW present)
  - `test_null_rejection_near_nominal` (reproduces check 2 of the note, section 3): seeded null design with 150 names (fewer if needed for speed, and say so), normal monthly returns (6 % vol), an AR(1) signal (phi = 0.9) with no predictive power, 156 formation rows, `h = 12` (so `n = 144`), 300 replications through `forward_returns`, `rank_ic` and `tstats`. Assert the EWC rejection rate (`p_ewc < 0.05`) is in `[0.02, 0.09]` and the NW fixed-b rate (`p_nw < 0.05`) is in `[0.02, 0.11]`. It must run in under about 10 s; if it can't, `ask`.
  - report: `test_signal_table_columns`, `test_cells_show_ewc_t`, `test_summary_flag_uses_ewc_p`, and update the TASK-143 summary tests for the new rule
  - run: `test_notes_state_inference`
- [ ] Implement, then delete `nw_lag`.
- [ ] Run `uv run python scripts/lab_bench.py` and compare it with the TASK-134 budget (3,000 x 30y under 30 s and 3 GB). Each distinct `(n, lags)` costs one fixed-b simulation. If the budget breaks, `ask` before changing `FIXED_B_REPS`.
- [ ] design/finance/evaluation.md: rewrite the *Inference* bullet (both tests, formulas, the h-1 floor as a safeguard not derived by LLSW, the simulated fixed-b reference with reps and seed, the naive t as a foil, and that a non-overlapping cross-check was considered and not built). Update "Every report states ..." (EWC dof and NW lag per row) and Running it (column names, flag rule). Cite the research note and overview D29.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `feat(alpha_nodes): signal lab reports the EWC t and a fixed-b Newey-West t (TASK-148)`.
- [ ] `worker_done` with the test output, the null-rejection rates the test saw, and the lab_bench numbers before and after.

## Out of scope
Rerunning the lab or editing research notes (TASK-151). Tiers and the multiple-testing bar (TASK-150). The horizon profile (TASK-149). Old JSON reports on disk aren't migrated; nothing reads them back.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 TStats carries EWC t/p/dof, NW t/p/crit/lag (LLSW bandwidth, fixed-b) and the naive t; nw_lag is deleted
- [x] #2 A null-rejection test reproducing the note's check 2 (h 12, n 144) keeps EWC within 2-9 % and NW fixed-b within 2-11 %
- [x] #3 The text report shows EWC t as the headline, the IC's NW t and p beside it, and the summary flag uses p_ewc < 0.05
- [x] #4 design/finance/evaluation.md Inference convention rewritten; lab_bench stays within the TASK-134 budget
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
Worker: dispatch ctx_34a4560ce0cd, worktree task-148
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: all 4 ACs met. TStats now carries the EWC t, p and dof, the fixed-b Newey-West t, p, critical value and lag, and the naive t. The old nw_lag kernel is deleted. The report headlines the EWC t, and the summary flag uses the EWC p. design/finance/evaluation.md Inference is rewritten. Single commit 027c281. Full suite 2246 passed; ruff and pyright clean.
Null-rejection test (seeded, 300 reps): EWC 7.7 %, NW fixed-b 10.3 %, against bounds of 2-11 %.
lab_bench: 3000x30y 13.68 s -> 13.47 s (1.04 GB); 500x30y 1.90 s -> 2.89 s (budget 15 s).
Rounds: 1. Reviewer: NO FINDINGS. It confirmed that nothing was lost when the worker accidentally reverted uncommitted edits mid-task and re-applied them.
Verdict: ready to land.
Open points:
- The NW fixed-b rejection rate (10.3 %) sits close to the 11 % cap. The test is deterministic (seeded), but changing the seed, rep count or draw order could push it over. If it trips later, re-check the rate before widening the bound.
- The JSON carries NW and naive t for the spread and the top excess. The text table shows them only for the IC.

Landed 68994a4..68994a4 on main
<!-- SECTION:FINAL_SUMMARY:END -->
