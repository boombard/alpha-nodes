---
id: TASK-144
title: >-
  Research: best practice for horizons and overlapping returns in signal-lab IC
  and spread tests
status: In Progress
assignee: []
created_date: '2026-12-08T13:20:40Z'
updated_date: '2026-12-08T13:57:10Z'
labels:
  - research
  - signal-lab
dependencies:
  - TASK-136
type: spike
ordinal: 140000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Use /lens-research (it wraps /quant-research for a method we already implement) to work out the best way for the signal lab to evaluate a signal across horizons when the forward returns overlap. The lab currently uses h = 1, 3, 6, 12 months on monthly formation dates. Start from the problem, not from our current method. Any approach is in scope, including changing what we measure, how we sample dates, or how we test significance.

Context: about 25 to 30 years of monthly formation dates per market (GB, DE, US), cross-sections of 80 to 350 names (up to about 1000 for the broad US screen), several signals × horizons × rankings × periods per run. The results feed lens design (M10, M12) for a long-only personal account (the default use case in documentation/research/README.md).

Questions:
1. How should significance be tested for overlapping multi-period returns with about 25 years of monthly data, and how reliable are the available approaches?
2. How should horizons be compared fairly?
3. What IC, ICIR and t levels does the literature treat as convincing, including multiple-testing hurdles?
4. Which small-sample issues matter here, and how are they handled?

Only after the evidence, compare with the current implementation:
- `kernels/cross_section.py`: `rank_ic`, `forward_returns`
- `kernels/inference.py`: `nw_lag`, `newey_west_t`
- `evaluation/metrics.py`: `tstats`
- finance.md, Signal lab, Conventions (Inference)
- the M9 results in documentation/research/signal-lab-momentum.md

Related: TASK-143 (lab NW t vs the spike; the spread t next to the IC t), which may land first. Read its findings in signal-lab-momentum.md section 6 if it has.

**Output:** a research note following the template in documentation/research/README.md (Note template), adapted to an evaluation method: a verdict per question, where our method departs from best practice (the gap table), and proposed changes as numbered proposed tasks with the files involved. Changes are proposed, not implemented, and not created in the backlog. Glossary changes only if the note's sources verify an existing entry (e.g. a rank-IC or Newey-West entry, if one exists).

## Files
- Create: `documentation/research/signal-lab-inference.md`
- Modify (only if verified): glossary entries under `packages/alpha_nodes/src/alpha_nodes/glossary/` that the note's sources verify

## Steps
- [ ] Run /lens-research on "signal-lab inference across horizons with overlapping returns". Answer questions 1 to 4 from the evidence before reading our code.
- [ ] Extract our spec with `file:line` references, then write the gap table and the verdicts.
- [ ] Quick checks on free data (Ken French library) only if one settles a question cheaply. Say what was run.
- [ ] Write the note and any glossary upgrades.
- [ ] Run `uv run pytest -m ""` (glossary coverage tests), `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `docs(research): signal-lab inference across horizons and overlapping returns (TASK-144)`.
- [ ] `worker_done` with the verdicts and the proposed tasks, one line each.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 documentation/research/signal-lab-inference.md answers questions 1 to 4 from the evidence before comparing with our code
- [ ] #2 The note has a gap table against kernels/inference.py, kernels/cross_section.py and evaluation/metrics.py with file:line references
- [ ] #3 Proposed changes are listed as tasks with files, not implemented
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
Worker: dispatch ctx_c25d807a95f9, worktree task-144

round 1 sent: 5 findings (head f5256a6)
<!-- SECTION:NOTES:END -->
