---
id: TASK-177
title: Company page price section runs the Trend node itself
status: To Do
assignee: []
created_date: '2026-12-10T06:24:04Z'
labels:
  - peer-ranking
dependencies:
  - TASK-165
ordinal: 173000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
After TASK-165, price_behaviour no longer takes trend, so no campaign stage runs the Trend node and the company page price section (web/finance/price.py PRICE_NODES) shows trend as not_fetched for campaign candidates. User ruling 2026-12-10: accept not_fetched in TASK-165, fix later. Make the price section obtain Trend itself (not via a lens input) and restore the trend assertions in tests/web/test_finance_company.py.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
