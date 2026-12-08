---
id: TASK-142
title: 'GB cost study: does any momentum spread survive stamp duty?'
status: To Do
assignee: []
created_date: '2026-12-08T12:25:15Z'
labels: []
dependencies:
  - TASK-136
ordinal: 138000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
In the M9 lab, costs (50 bps stamp duty on buys) decide whether any GB quartile spread survives. Test a long-only variant with a holding band at 6 to 12 months. Follow-up 6. Source: documentation/research/signal-lab-momentum.md section 7 (TASK-136).
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
