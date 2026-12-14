---
id: TASK-222
title: 'Execution 3: drop-in holdings and order ticket in the Portfolio tab'
status: To Do
assignee: []
created_date: '2026-12-13T03:48:19Z'
updated_date: '2026-12-14T01:13:39Z'
labels:
  - portfolio
  - ui
milestone: m-17
dependencies:
  - TASK-225
ordinal: 215000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Planned in TASK-219 and widened on 2026-12-13 (user): the in-app monthly flow. In the Portfolio tab (TASK-213) the user drops screenshots of their IG positions, reviews and corrects the parsed holdings, accepts them, and sees the sell and buy order ticket at once. They then work from the screen while placing orders on IG. This is a rolling-wave sketch: the coordinator details Files and Steps once TASK-213 and TASK-225 have landed.

## Scope
- **Drop zone.** One to five PNG or JPEG files, posted to the import action (TASK-225). While the model reads them, the tab shows a progress state. Errors are shown with their message: store busy, missing API key, the read failed after retries.
- **Review table.** One row per parsed position, showing the name as IG shows it, the matched symbol, quantity, IG value, value at the latest close, and status (`ok`, `unmatched`, `value_mismatch`, `no_quote`). Rows that are not `ok` are highlighted. The user can pick a symbol for an unmatched row (autocomplete over the campaign's screen members), skip a row, correct a quantity, and edit the account value. "Accept" is disabled while any row is unresolved, and sends the confirm action.
- **Ticket.** The latest ticket for the campaign's portfolio, via a GET of `OrderTicketView`, which `build_ticket_view` from TASK-225 serves. Orders are shown in placement order (sells, then buys) with the same columns as the CLI printout: side, symbol, shares, limit level with display unit, expiry and flags. Above them: the as_of date, account value, cash left, worst-case cash and any shortfall warning. Below them: skipped trades and notes. Each row has copy buttons for the shares and the level.
- **No ticket yet.** With no ticket, the drop zone is shown along with the `alpha-nodes holdings import ...` and `alpha-nodes orders ...` commands as the CLI route. No placeholder data.
- MUI and `DataTable`, glossary links on headers (add entries for "marketable limit" and "limit offset" if missing), and a review in a real browser with a synthetic screenshot and a FunctionModel-backed server fixture (no real account data).

## Out of scope
- Marking orders as filled. Editing holdings outside the import flow.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
User ruling 2026-12-14: IG never shows cash with positions, so the Portfolio tab always asks for the account value (an input, prefilled only if a screen printed it); confirm without it is refused (TASK-225).
<!-- SECTION:NOTES:END -->
