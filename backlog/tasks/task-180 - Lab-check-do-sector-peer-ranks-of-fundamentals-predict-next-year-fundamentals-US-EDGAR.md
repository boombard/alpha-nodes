---
id: TASK-180
title: >-
  Lab check: do sector peer ranks of fundamentals predict next-year
  fundamentals? (US, EDGAR)
status: To Do
assignee: []
created_date: '2026-12-10T07:10:46Z'
updated_date: '2026-12-11T03:47:10Z'
labels:
  - finance
  - sketch
  - peer-ranking
dependencies:
  - TASK-182
  - TASK-183
  - TASK-187
ordinal: 176000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Sketch, deferred (user, 2026-12-10), no milestone. From documentation/research/sector-relative-quality.md, proposed task 4. On US EDGAR point-in-time fundamentals, measure how far the TASK-179 sector percentiles differ from raw levels (rank correlation, quintile overlap, sector concentration of the top quintile) and whether they predict next-year operating margin, ROIC and loss years better than the levels. Return sorts only as a sanity check: a 12-15 year US sample cannot show that ranks beat levels for returns (see the note, Evidence 6). Non-US fundamentals are not point-in-time and stay out. Output: a research note; no lens change.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
