---
id: TASK-143
title: >-
  Signal lab stats: explain the NW t vs the spike; show the spread t next to the
  IC t
status: In Progress
assignee: []
created_date: '2026-12-08T12:25:15Z'
updated_date: '2026-12-08T13:55:50Z'
labels:
  - finance
  - signal-lab
dependencies:
  - TASK-136
type: feature
ordinal: 139000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Two follow-ups on signal-lab statistics (signal-lab-momentum.md section 7, items 7 and 8; TASK-136).

**1. Lab NW t vs the spike.** In the spike cross-check (signal-lab-momentum.md section 6: US pinned 99, `mom_12_1`, market ranking, pre_2009), the means agree. But the lab's 1m spread NW t is 1.95 against the spike's 1.85. TASK-136 expected the lab to be about 0.3 % lower, from the small-sample factor `n/(n-1)`. Find out why, and fix it only if it is a lab bug.
- The spike code is in git: `git show 4351d94:spikes/m9-signal-lab/lab.py` (and `run_spike.py`, `bench.py`, `universe.py`). Read it there; don't restore it to the tree.
- Compare step by step, on the same US pinned panel (`--offline` on the shared store):
  - formation dates and how they are counted (`n`)
  - which dates are absent, and why
  - the per-date spread series
  - the NW lag
  - the small-sample factor
  - the kernel (Bartlett weights)
- Find the first step where the two diverge, and quantify each step's effect on the t. A throwaway script in the scratchpad is fine; commit only the findings.
- If the cause is a lab defect (e.g. a wrong `n`, a lag rule that doesn't match finance.md, a misaligned series), fix it test-first in the kernel or metric that owns it, and update finance.md. If the cause is a legitimate difference (e.g. the spike used another calendar or lag), document it and change no code. If the cause would need a convention change (e.g. a different lag rule), `ask` the coordinator. TASK-144 is researching the inference method, so don't change the convention here.
- Write the findings into signal-lab-momentum.md section 6: replace "I did not isolate the cause" with the cause and the numbers. Mark section 7 item 7 done, pointing to TASK-143.

**2. Spread t next to IC t in a summary.**

**Decision (user, 2026-12-08):** the text report gains a per-market summary block. The IC t and the quartile-spread t often disagree, and the long signal tables hide that.
- In `render_text`, per market, after the coverage and before the signal tables: `-- <market> summary (market ranking) --`. It has one line per signal and horizon. For each period (`all`, then `spec.periods`), it shows `IC (NW t)` and `spread % (NW t)` side by side, plus a final `flag` column.
- `flag` is `disagree` when, in any period, exactly one of `|IC t|` and `|spread t|` is >= 2, or both are >= 2 with opposite signs. Otherwise it is blank. The threshold of 2 is a constant in `report.py` with a comment saying it is a display threshold, not a significance rule (TASK-144 covers hurdles).
- Market ranking only (sector rows stay in the tables). Undefined values print `-`. Existing tables are unchanged.
- finance.md, Signal lab "Running it": the report description mentions the summary block and the flag rule.
- Mark signal-lab-momentum.md section 7 item 8 done, pointing to TASK-143.

**Store turn:** before any lab run on the shared store, `ask` the coordinator for the store turn, even for `--offline` runs. DuckDB allows one writer and no readers alongside it, and other workers may be fetching into the same file. Tell the coordinator when you're done.

## Interfaces
- `evaluation/report.py`: `_summary_table(rows: list[MetricRow], spec: LabSpec, market: str) -> list[str]` (private), and `DISAGREE_T = 2.0`. No model changes.
- Any fix from part 1 stays inside the existing kernel or metric signatures. A signature change is an `ask`.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/report.py` (`render_text` and the new summary; not `_signal_table`)
  - `packages/alpha_nodes/tests/evaluation/test_report.py`
  - `documentation/design/finance.md` (Signal lab "Running it": the summary; a convention bullet only if part 1 fixes a defect)
  - `documentation/research/signal-lab-momentum.md` (section 6 cause; section 7 items 7 and 8)
  - Only if part 1 finds a defect: `packages/alpha_nodes/src/alpha_nodes/kernels/inference.py` or `packages/alpha_nodes/src/alpha_nodes/evaluation/metrics.py`, and its test file (`packages/alpha_nodes/tests/test_kernels_inference.py` or `packages/alpha_nodes/tests/evaluation/test_metrics.py`)

## Steps
- [ ] Part 1: the investigation (steps above). If it is a defect, write the failing test, then the fix.
- [ ] Write the failing report tests:
  - `test_summary_block_per_market`: order, one line per signal and horizon, market ranking only
  - `test_summary_flags_disagree_one_significant`
  - `test_summary_flags_disagree_opposite_signs`
  - `test_summary_no_flag_when_both_agree`
  - `test_summary_undefined_prints_dash`
  - `test_signal_tables_unchanged`
- [ ] Implement the summary block.
- [ ] Update finance.md and signal-lab-momentum.md.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `feat(alpha_nodes): lab report summary with IC and spread t side by side; NW t vs spike explained (TASK-143)`. If part 1 fixed a defect, commit it separately first: `fix(alpha_nodes): <what> (TASK-143)`.
- [ ] `worker_done` with the test output and the cause of the t difference, with numbers.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The cause of the lab vs spike NW t difference is found and quantified in signal-lab-momentum.md section 6; a lab defect, if any, is fixed test-first
- [ ] #2 render_text prints a per-market summary (market ranking) with IC and spread NW t side by side and a disagree flag
- [ ] #3 Existing signal tables are unchanged; finance.md describes the summary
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
Worker: dispatch ctx_79b82fc89447, worktree task-143

store turn granted to TASK-143 (offline run)

store turn released by TASK-143
<!-- SECTION:NOTES:END -->
