---
id: TASK-141
title: Total-return basis for pct_above_ma_200 and ma_slope_200_20
status: To Do
assignee: []
created_date: '2026-12-08T12:25:14Z'
labels: []
dependencies:
  - TASK-136
ordinal: 137000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
These two are the strongest technical components in GB and DE in the M9 lab. Compute them on a total-return basis (price-behaviour.md section 7, task 2) and compare with the price-only results. Follow-up 4. Source: documentation/research/signal-lab-momentum.md section 7 (TASK-136).
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
