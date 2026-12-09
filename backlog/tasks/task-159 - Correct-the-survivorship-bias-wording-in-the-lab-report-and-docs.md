---
id: TASK-159
title: Correct the survivorship-bias wording in the lab report and docs
status: Done
assignee: []
created_date: '2026-12-09T02:22:17Z'
updated_date: '2026-12-09T03:11:58Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-145
  - TASK-148
references:
  - documentation/research/signal-lab-survivorship.md
type: bug
ordinal: 155000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Fix the one-sided survivorship statements in the signal lab (TASK-145 note, documentation/research/signal-lab-survivorship.md, section 7 proposed task 1). User decision 2026-12-09: no paid data, so this wording is the lasting caveat on every lab report.

**Problem.** Two places contradict each other, and both are one-sided:
- `SURVIVORSHIP_NOTE` in `evaluation/run.py` says survivorship "understates a momentum spread".
- `signal-lab-momentum.md` section 2 (Limits) says the spread "is overstated".

The TASK-145 note, checked against the full papers, finds two effects pulling in opposite directions:
- Dropping delisted losers understates the spread (US evidence: Eisdorfer 2008).
- Names that are in the universe because they did well afterwards overstate it (Henker, Henker and Huynh 2010).

The net sign of the spread is unknown. The long-only top bucket is likely overstated by the second effect, though its size is not measured.

**Decided text** (verbatim from the note, section 7 item 1; keep it unless TASK-148 changed the neighbouring notes' style):
"Survivorship bias: universes are today's listings, or names that are in the universe because they did well afterwards, such as today's largest companies. In US evidence, dropping delisted losers understates a momentum spread, while including names because they did well afterwards overstates it; the evidence does not say which wins here, so the sign of the spread is unknown. The long-only top bucket is likely overstated by the second effect; the size is not measured. See documentation/research/signal-lab-survivorship.md."

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/run.py` (`SURVIVORSHIP_NOTE` only)
  - `packages/alpha_nodes/tests/evaluation/test_run.py`
  - `documentation/research/signal-lab-momentum.md`:
    - section 2 Limits, the *Survivorship* bullet only;
    - a one-line pointer to the survivorship note in section 7 item 2.
  - `documentation/design/finance/providers.md` and `documentation/design/finance/evaluation.md`:
    - Known data limitations, the *Survivorship bias* bullet: point to the note and to parked TASK-156, instead of "until a delisted-securities source is added".
    - Evaluation, the *Known bias* bullet: replace "Delisting handling is TASK-39, planned in M12" with the parked tasks TASK-155 to 158 and the free-data decision.
    - Signal lab conventions, the *Universe* bullet: "survivorship-biased (direction: see the note)".

## Steps
- [ ] Rebase check: TASK-148 rewrote the notes in `run.py`. If the text there differs from what is quoted here, edit the current text on the base branch.
- [ ] Write the failing test `test_survivorship_note_states_both_directions`. It asserts that the note contains "understates", "overstates", "unknown", "top bucket" and "US evidence", and names the research note path.
- [ ] Change `SURVIVORSHIP_NOTE`. Update any other test that pins the old text.
- [ ] Edit the docs listed under Files.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `fix(alpha_nodes): two-sided survivorship note in the lab report (TASK-159)`.
- [ ] `worker_done` with the test output.

## Out of scope
- Any delisting data, terminal-return rule or sensitivity grid (TASK-155, TASK-160).
- Rewriting other research notes' conclusions (TASK-151 re-reads them).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 SURVIVORSHIP_NOTE is the decided text: both directions, net sign of the spread unknown, top bucket likely overstated with size not measured, citing the survivorship research note
- [x] #2 signal-lab-momentum.md Limits no longer says the spread is overstated
- [x] #3 design/finance/providers.md and design/finance/evaluation.md survivorship bullets point to the note and the parked tasks TASK-155..158, not to TASK-39 or M12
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
Worker: dispatch ctx_a77f4959dc2c, worktree task-159
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-159 review summary

Worker summary: SURVIVORSHIP_NOTE in evaluation/run.py now holds the decided two-sided text: bias runs both ways, the net sign of the spread is unknown, the top bucket is likely overstated by an unmeasured amount, and the note cites the survivorship research note. signal-lab-momentum.md Limits no longer calls the spread overstated. The design/finance/providers.md and design/finance/evaluation.md survivorship bullets point to the note and the parked TASK-155..158, with no TASK-39 or M12 left in them. One commit, be3af2f. Worker's checks: pytest -m '' 2247 passed, ruff clean, pyright 0 errors.

Rounds: 1 (OPS check clean; the reviewer reported no findings).
Verdict: ready to land.

Open points (wording only, cheap to change):
- The note was written as the decided text verbatim, because the run.py base text matched the quoted pre-TASK-148 text only in spirit.
- The new test was not run red first (the old note lacked "overstates", so it would have failed).
- Item 2 of section 7 in signal-lab-momentum.md also says the work stays parked (TASK-155..158).
- The branch is 1 behind main and overlaps TASK-149 on run.py, test_run.py and design/finance/evaluation.md, so expect a small rebase on landing.

Landed 01960b3..01960b3 on main
<!-- SECTION:FINAL_SUMMARY:END -->
