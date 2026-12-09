---
id: TASK-151
title: Re-read signal-lab research notes under the new inference
status: In Progress
assignee: []
created_date: '2026-12-09T00:23:27Z'
updated_date: '2026-12-09T05:00:24Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-150
  - TASK-140
  - TASK-141
  - TASK-142
references:
  - documentation/research/signal-lab-momentum.md
type: task
ordinal: 147000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Re-read the signal lab's results under the new inference (TASK-146 plan). TASK-148 (EWC and fixed-b NW), TASK-149 (one-month profile) and TASK-150 (tiers) changed how the lab judges a signal. Before M10 and M12 take signals as inputs, the research notes must say what still holds.

**Decision (user, 2026-12-09): rewrite the notes in place**, not as an addendum. Every claim that rested on a NW t read against 2 is re-stated with the EWC t, p and tier. Say what changed in the note's header (date, TASK-151, "re-read under EWC / fixed-b / multiple-testing tiers"), and keep the old t only where it explains a change (e.g. "was NW t 2.48, EWC t 1.71, exploratory").

Notes in scope: `documentation/research/signal-lab-momentum.md`. Also any of these that exist on main when this task starts, each rerun from its own config:
- `signal-lab-us-broad.md` (TASK-140, `runs/lab_us_broad.yaml`)
- `signal-lab-trend-total-return.md` (TASK-141, `runs/lab_trend_tr.yaml`)
- `signal-lab-gb-costs.md` (TASK-142, `runs/lab_gb_costs.yaml`)
List any that are missing in worker_done.

**Store turn:** before any lab run on the shared store, `ask` the coordinator for the store turn, even for `--offline` runs (one DuckDB writer, no readers alongside). Run offline where the store already holds the data: `uv run alpha-nodes lab <config> --store /Users/guy/projects/alpha-nodes/.lensgraph --offline`. Fetching needs a separate `ask`. Tell the coordinator when you're done. Keep the JSON reports' paths in the notes; the reports stay in the store, not in git.

## Steps
- [ ] Ask for the store turn, then rerun each config (offline). Save the text reports in the scratchpad.
- [ ] For each note, rewrite its readings:
  - **Tables:** NW t columns become EWC t (and p, tier). Keep NW fixed-b t where the note discusses NW.
  - **Verdicts:** every "significant" or "passes t 2" statement is re-judged by tier. State the run's family size N.
  - **Horizons:** wherever the note compares 1m against 12m on raw IC, use the one-month profile (k = 1..12, cum IC).
  - **Long-only:** for the long-only reading, quote the top-excess t from the summary.
- [ ] `signal-lab-momentum.md`: also update its section 7 (follow-ups) for what TASK-147 to 150 settled.
- [ ] `signal-lab-inference.md` section 7: mark items 1 to 6 with their outcome:
  - 1: not built (user ruling)
  - 2: TASK-147 and 148
  - 3: superseded by the profile (no scaling or n_eff)
  - 4: TASK-149
  - 5 and 6: TASK-150
  - 7: TASK-152
- [ ] `signal-lab-inference.md` section 5: add one paragraph saying what the re-read found, e.g. which M9 claims survived. Leave the evidence sections as they are.
- [ ] No code changes. If a rerun shows a lab defect, `ask`.
- [ ] Run `uv run pytest -m ""` (docs only, but confirm a clean tree).
- [ ] Commit: `docs(research): signal-lab notes re-read under EWC, fixed-b NW and multiple-testing tiers (TASK-151)`.
- [ ] `worker_done` with, per note, the claims that changed tier (before and after numbers) and the JSON report paths.

## Files
- Modify: `documentation/research/signal-lab-momentum.md`, `documentation/research/signal-lab-inference.md`, and those of `documentation/research/signal-lab-us-broad.md`, `documentation/research/signal-lab-trend-total-return.md`, `documentation/research/signal-lab-gb-costs.md` that exist

## Out of scope
New signals, configs or code. Survivorship (TASK-145).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Each signal-lab note on main is rerun from its config (store turn) and its readings rewritten in place with EWC t, p, tier and family size
- [ ] #2 Horizon comparisons use the one-month profile; long-only readings quote the top-excess t
- [ ] #3 signal-lab-inference.md section 7 items 1-6 carry their outcome and section 5 says what the re-read found
- [ ] #4 No code changes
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
Worker: dispatch ctx_a2a4e87b6cd9, worktree task-151

round 1 sent: 2 findings

round 2 sent: 2 findings
<!-- SECTION:NOTES:END -->
