---
id: TASK-143
title: >-
  Signal lab stats: explain the NW t vs the spike; show the spread t next to the
  IC t
status: To Do
assignee: []
created_date: '2026-12-08T12:25:15Z'
labels: []
dependencies:
  - TASK-136
ordinal: 139000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
TASK-136 expected the lab's NW t (small-sample factor) to be about 0.3% lower than the spike's; it isn't (1m spread t about 0.10 higher). Find the cause (NW lag rule, small-sample factor, formation calendar). Also report the quartile-spread NW t next to the IC t in the lens-facing summary, since they often disagree. Follow-ups 7 and 8. Source: documentation/research/signal-lab-momentum.md section 7 (TASK-136).
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
