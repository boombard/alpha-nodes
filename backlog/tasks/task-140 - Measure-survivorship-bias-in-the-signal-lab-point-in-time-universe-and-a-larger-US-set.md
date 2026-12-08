---
id: TASK-140
title: >-
  Measure survivorship bias in the signal lab: point-in-time universe and a
  larger US set
status: To Do
assignee: []
created_date: '2026-12-08T12:25:14Z'
labels: []
dependencies:
  - TASK-136
ordinal: 136000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M9 lab universes are current listings only (US is 99 hand-picked survivors), so momentum spreads are overstated and the post-2009 US zero and the vol_252 sign flip after 2009 can't be trusted. Add a point-in-time or delisting-aware universe, starting with the US, and a broader US screen; rerun and recheck the vol_252 sign before any low-volatility scoring decision. Covers follow-ups 2, 3 and 5. Source: documentation/research/signal-lab-momentum.md section 7 (TASK-136).
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
