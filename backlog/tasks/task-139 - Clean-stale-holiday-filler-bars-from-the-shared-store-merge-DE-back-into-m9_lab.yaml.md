---
id: TASK-139
title: >-
  Clean stale holiday filler bars from the shared store; merge DE back into
  m9_lab.yaml
status: To Do
assignee: []
created_date: '2026-12-08T12:25:13Z'
labels: []
dependencies:
  - TASK-136
ordinal: 135000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The shared store /Users/guy/projects/alpha-nodes/.lensgraph still holds yfinance price rows fetched before TASK-138 with holiday filler bars: XETR 182 bars in 47 symbols, XWBO 72 in 6 of 6, XPAR 1 in 1 (GB and US clean). The store is append-only, so renormalising can't drop them. Decide between deleting those rows and rebuilding, do it, then move DE back onto the shared store and fold runs/m9_lab_de.yaml into runs/m9_lab.yaml. Campaigns share the store, so the cleanup needs the user's sign-off. Source: documentation/research/signal-lab-momentum.md section 7 (TASK-136).
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
