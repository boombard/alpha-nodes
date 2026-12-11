---
id: TASK-194
title: >-
  Share-count trend: fall back to shares outstanding when diluted shares are
  missing
status: To Do
assignee: []
created_date: '2026-12-11T04:31:32Z'
labels: []
dependencies: []
ordinal: 190000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run feedback (2026-12-11): cash_generation.share_count_cagr is null for every European candidate, so the brief's "avoid heavy dilution" priority can never be assessed (pilot 1: 19 of 19 reviews raised evidence_gap for it). Cause: it is computed from shares_diluted, which the yfinance store holds for 40 of 4650 fundamentals rows; shares_outstanding is present in 4095.

User ruling: fall back to shares_outstanding when shares_diluted is not reported, with a field note saying which basis was used (never mix bases within one CAGR window without saying so; prefer one basis for the whole window). Update the glossary entry and design/finance/fundamentals.md. Also decide (ask the user) whether a lens component should measure dilution, since the reviewer will no longer read raw evidence (see the reviewer redesign task): design/core/review.md says a priority that needs measuring becomes a deterministic lens component.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
