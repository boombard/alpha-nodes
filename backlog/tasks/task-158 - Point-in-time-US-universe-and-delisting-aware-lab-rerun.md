---
id: TASK-158
title: Point-in-time US universe and delisting-aware lab rerun
status: To Do
assignee: []
created_date: '2026-12-09T02:18:38Z'
labels:
  - finance
  - sketch
dependencies:
  - TASK-155
  - TASK-156
references:
  - documentation/research/signal-lab-survivorship.md
type: feature
ordinal: 154000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Sketch, parked (user, 2026-12-09). From TASK-145, proposed task 8.

**Idea.** Add a lab population `pit_top_n_by_mcap`: at each formation date, the top N names by that day's market cap among the names listed then, including those that later delisted. Then rerun the US study beside the survivor-only TASK-140 run, so the difference between the two is the measured bias. The result goes in a research note, and answers whether the post-2009 US result is real.

**Window.** From 1998 on Sharadar, or from 1990 on Norgate. With Sharadar, the 1995 to 1997 formation dates are lost.

**Needs** TASK-156 (a delisted-data source) and TASK-155 (the terminal-return rule). For the lab, this supersedes TASK-39; TASK-39 stays about topping up the store.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
