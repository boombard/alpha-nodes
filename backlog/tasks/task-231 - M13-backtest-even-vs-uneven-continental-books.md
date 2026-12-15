---
id: TASK-231
title: 'M13: backtest even vs uneven continental books'
status: To Do
assignee: []
created_date: '2026-12-13T10:27:18Z'
updated_date: '2026-12-15T02:43:35Z'
labels: []
dependencies:
  - TASK-227
ordinal: 224000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
From documentation/research/mvp-continental-weight.md (TASK-227): compare max_weight 0.10 vs 0.07 and top_n_equal before changing any default (user kept 0.10 on 2026-12-13). Needs Files/Steps before it can start.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-15: answered by the M13 demo gate TASK-266 (arms max_weight_0.07 and top_n_equal against base); close this when TASK-266 lands.
<!-- SECTION:NOTES:END -->
