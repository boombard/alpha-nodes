---
id: TASK-230
title: Lab runs of season_1y and the other signals for DE, NL and AT
status: To Do
assignee: []
created_date: '2026-12-13T10:27:18Z'
labels: []
dependencies:
  - TASK-227
ordinal: 223000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
From documentation/research/mvp-continental-weight.md (TASK-227): continental composites should carry the same four signals as GB. Combine with the existing NL/AT momentum follow-up. Needs Files/Steps before it can start.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
