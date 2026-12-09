---
id: TASK-155
title: Terminal-return rule for delisted names in the signal lab
status: To Do
assignee: []
created_date: '2026-12-09T02:18:25Z'
labels:
  - finance
  - sketch
dependencies: []
references:
  - documentation/research/signal-lab-survivorship.md
  - documentation/design/finance/evaluation.md
type: feature
ordinal: 151000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Sketch, parked (user, 2026-12-09: no paid data for the foreseeable future; park the delisted-data path). From TASK-145, proposed task 2.

**Problem.** `forward_returns` (`kernels/cross_section.py`) gives a series that ends a NaN forward return, so a name that delists drops out of the cross-section at the point of death and its final loss is never counted. Today this is harmless because yfinance serves no delisted names, but any delisted data would be mishandled. That data could come from our own archive of monthly snapshots, once names in it die, or from a paid source.

**Sketch.** At a name's last bar, give its last forward return an explicit terminal return, or flag it as an excluded delisting. Choose the return by delisting reason where the reason is known: performance-related delistings get a negative fill, and acquisitions keep the last price. Count these names in `PanelCoverage`. The rule goes in design/finance/evaluation.md (Signal lab conventions).

**Before planning.**
- Confirm the fills (about -30% NYSE/AMEX and about -55% Nasdaq) and the delisting codes they apply to against Shumway (1997) and Shumway and Warther (1999). The TASK-145 note has these only as secondary figures.
- Rebase onto TASK-148 to 150, which change `models.py` and `forward_returns`.

**Unpark when** the archive holds names that have since delisted, or a delisted-data source is approved.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
