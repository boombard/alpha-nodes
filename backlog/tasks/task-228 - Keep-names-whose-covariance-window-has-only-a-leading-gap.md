---
id: TASK-228
title: Keep names whose covariance window has only a leading gap
status: To Do
assignee: []
created_date: '2026-12-13T10:27:16Z'
labels: []
dependencies:
  - TASK-227
ordinal: 221000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
From documentation/research/mvp-continental-weight.md (TASK-227): HAVAS.AS (listed 2024-12-16) has 103 of 104 weekly returns; a leading NaN is not filled by ReturnsMatrix.complete(), so the loader drops it despite meeting the stated minimum. Use the common history instead of dropping it (portfolio/returns.py). Needs Files/Steps before it can start.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
