---
id: TASK-222
title: 'Execution 3: order ticket in the Portfolio tab'
status: To Do
assignee: []
created_date: '2026-12-13T03:48:19Z'
labels:
  - portfolio
  - ui
dependencies:
  - TASK-213
  - TASK-221
ordinal: 215000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Planned in TASK-219 (2026-12-13). Show the latest order ticket for the campaign's portfolio in the finance app's Portfolio tab (TASK-213), so the user can work from the screen while placing orders on IG. Rolling-wave sketch: the coordinator details Files and Steps once TASK-213 and the orders step have landed.

## Scope
- Extend `PortfolioView` (TASK-212) with an optional ticket: `latest_ticket` for the campaign, or none. No placeholder data: with no ticket, the section shows the exact `alpha-nodes orders ...` command to create one.
- The Portfolio tab gets an "Orders" section in placement order (sells, then buys), with the same columns as the CLI printout: side, symbol, shares, limit level and display unit, expiry, flags. Above it go the as_of date, account value, cash left, worst-case cash and any shortfall warning. Below it go skipped trades and notes.
- A copy button per row for the shares and the level, since the user types both into the IG ticket.
- MUI and `DataTable`, glossary links on headers (add glossary entries for "marketable limit" and "limit offset" if missing), review in a real browser.

## Out of scope
- Marking orders as filled or editing holdings in the app.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
