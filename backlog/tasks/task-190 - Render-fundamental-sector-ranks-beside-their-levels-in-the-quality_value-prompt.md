---
id: TASK-190
title: >-
  Render fundamental sector ranks beside their levels in the quality_value
  prompt
status: To Do
assignee: []
created_date: '2026-12-11T04:27:18Z'
labels: []
dependencies: []
ordinal: 186000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Prompt dump from the live run (2026-12-11, 10 names): the ten M15 sector ranks reach quality_value, but each is rendered as 9 separate blocks (~70 lines: field, fallback, note, peer_count, peer_set, percentile, quartile...) sorted alphabetically away from the level it ranks. The design rule is "the prompt reads each level beside its sector rank" (design/finance/lenses.md, Fundamental peer ranking, Lens use). Effect: only 19 of 198 claims across 30 calls mention a rank, peer or sector; most claims restate levels only. The blocks also cost tokens (user message ~11k chars).

Task: render the ranks compactly beside their levels (one table: field | value | sector percentile | quartile | peers | peer set or note), keep each rank citable, check the token saving and the share of claims that use ranks in a small live check (blinded-check script approach: compare before/after on the same 10 names). Ranks still do not move the stance by themselves (yield ranks never).
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
