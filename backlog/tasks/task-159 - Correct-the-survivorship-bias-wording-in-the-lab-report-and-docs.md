---
id: TASK-159
title: Correct the survivorship-bias wording in the lab report and docs
status: To Do
assignee: []
created_date: '2026-12-09T02:22:17Z'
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
- `signal-lab-momentum.md` section 2 (Limits, line 51) says the spread "is overstated".

The TASK-145 note finds that two effects pull in opposite directions. Dropped delisted losers understate the spread (Eisdorfer 2008). Universes chosen by later success (top N by today's market cap, the pinned US 99) overstate it (Henker and Henker). The evidence cannot say which effect wins here, so the net sign of the spread is unknown. The long-only top bucket (winners) is overstated either way.

**Decided text** (from the note; keep it verbatim unless TASK-148 changed the neighbouring notes' style):
"Survivorship bias: universes are today's listings, or names picked for their later success. Dropped delisted losers understate a momentum spread; selection on later success overstates it, and the evidence does not say which wins here, so the sign of the spread is unknown. The long-only top bucket (winners) is overstated. See documentation/research/signal-lab-survivorship.md."

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/run.py` (`SURVIVORSHIP_NOTE` only)
  - `packages/alpha_nodes/tests/evaluation/test_run.py`
  - `documentation/research/signal-lab-momentum.md` (section 2 Limits, the *Survivorship* bullet only; also add a one-line pointer to the survivorship note in section 7 item 2)
  - `documentation/design/finance.md`:
    - Known data limitations, the *Survivorship bias* bullet: point to the note and to parked TASK-156 instead of "until a delisted-securities source is added".
    - Evaluation, the *Known bias* bullet: replace "Delisting handling is TASK-39, planned in M12" with the parked tasks TASK-155 to 158 and the free-data decision.
    - Signal lab conventions, the *Universe* bullet: "survivorship-biased (direction: see the note)".

## Steps
- [ ] Rebase check: TASK-148 rewrote the notes in `run.py`. Edit the current text on the base branch, not the text quoted here, if they differ.
- [ ] Write the failing test: `test_survivorship_note_states_both_directions` asserts that the note says "understate", "overstates", "unknown" and "top bucket", and names the research note path.
- [ ] Change `SURVIVORSHIP_NOTE`. Update any other test that pins the old text.
- [ ] Edit the docs listed under Files.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `fix(alpha_nodes): two-sided survivorship note in the lab report (TASK-159)`.
- [ ] `worker_done` with the test output.

## Out of scope
Any delisting data, terminal-return rule or sensitivity grid (TASK-155, TASK-160). Rewriting other research notes' conclusions (TASK-151 re-reads them).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 SURVIVORSHIP_NOTE states both directions, that the net sign of the spread is unknown, and that the top bucket is overstated, citing the survivorship research note
- [ ] #2 signal-lab-momentum.md Limits no longer says the spread is overstated
- [ ] #3 finance.md survivorship bullets point to the note and the parked tasks TASK-155..158, not to TASK-39 or M12
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
