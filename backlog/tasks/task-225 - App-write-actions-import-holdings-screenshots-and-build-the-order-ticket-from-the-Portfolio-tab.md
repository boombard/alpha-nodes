---
id: TASK-225
title: >-
  App write actions: import holdings screenshots and build the order ticket from
  the Portfolio tab
status: In Progress
assignee: []
created_date: '2026-12-13T03:57:18Z'
updated_date: '2026-12-14T01:17:49Z'
labels:
  - portfolio
  - ui
milestone: m-17
dependencies:
  - TASK-224
ordinal: 218000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Follow-up to TASK-219 (user, 2026-12-13). Server side of the in-app monthly flow: the user drops screenshots of their IG positions in the Portfolio tab, reviews the parsed holdings, accepts them, and gets the sell and buy order ticket at once. The UI is in TASK-222. This task adds the app's first **write actions**, a change to design/frontend.md: so far the server only reads and never fetches.

## Decisions
- **Scoped exception to the read-only server.** Only the portfolio actions below write or call out: they call the model (holdings import, TASK-224) and fetch latest closes (the orders step, TASK-221). Every other route stays read-only. frontend.md records the exception and why (the user's request; the actions only call the same functions as the CLI, with no logic of their own).
- **Store lock.** The actions open the source store for writing only while they run. If a campaign or CLI run holds the lock (`StoreLocked`), they return a 409 with a "store busy, try when the run finishes" message. They never wait and never fall back to stale data silently. `--offline` mode is not exposed.
- **Credentials.** `serve` still starts without an API key. The import action checks `require_credentials(["dev"])` per request and returns a 400 naming the variable.
- **Flow.**
  1. `POST .../holdings/import` (multipart, 1 to 5 images, each at most 10 MB, PNG or JPEG) returns a `HoldingsDraftView` with a `draft_id`.
  2. `POST .../holdings/confirm` (`draft_id`, per-row symbol edits or skips, account value) applies `confirm`, writes the holdings YAML and provenance as the CLI does, runs `build_orders` and returns the stored ticket's view.
  
  Drafts are kept in the server's memory for 1 hour. Images are not stored, only their hashes.
- **Change notices.** A new ticket emits the existing change notice, so an open Portfolio tab refetches.
- **Holdings file location.** The config's `holdings:` path. `serve` knows the campaign, not the config file, so the action needs the config path. Resolve it from the campaign's stored config path if the store records one. Otherwise the coordinator decides with the user before dispatch (open point).

## Interfaces
- Consumes: TASK-224 (`read_positions`, `match_positions`, `cross_check`, `confirm`, `save_import`), TASK-221 (`build_orders`, `save_ticket`), TASK-212 (route and view conventions).
- Produces: `HoldingsDraftView`, `DraftRowView`, `OrderTicketView` (view models, schema-hashed, TS-generated like the others), the two POST routes, and `build_ticket_view(ticket) -> OrderTicketView` (also used by the GET of the latest ticket in TASK-222).

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/web/server/app.py`, `packages/alpha_nodes/src/alpha_nodes/web/routes.py`, `packages/alpha_nodes/src/alpha_nodes/web/finance/routes.py`, `packages/alpha_nodes/src/alpha_nodes/web/finance/models.py`, `packages/alpha_nodes/src/alpha_nodes/web/schema.py` and the generated TS types
- Create: `packages/alpha_nodes/src/alpha_nodes/web/finance/holdings.py`, `packages/alpha_nodes/tests/web/test_finance_holdings.py`
- Modify: `documentation/design/frontend.md` (Server: the write-action exception; Views: the new views)

## Steps
1. Tests first (FunctionModel, offline store fixtures, server test client): `test_import_returns_draft`, `test_import_rejects_too_many_or_too_large_images`, `test_import_missing_key_400`, `test_confirm_writes_holdings_and_returns_ticket`, `test_confirm_unknown_or_expired_draft_404`, `test_store_locked_409`, `test_other_routes_still_read_only` (no write or fetch on the GET routes), `test_ticket_change_notice_emitted`.
2. Implement.
3. Docs; `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.

## Out of scope
- The React UI (TASK-222). Auth: the server binds to localhost as today.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 POST import returns a reviewable draft and POST confirm writes the holdings and returns the new ticket view, both calling the CLI's functions only
- [ ] #2 A locked store gives 409 and a missing key 400; every other route stays read-only; frontend.md records the scoped write-action exception
<!-- AC:END -->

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
Worker: dispatch ctx_0bfbb63a42d5, worktree task-225

ruling: serve --config <campaign.yaml> enables the write actions (store records no config path); cli.py serve_command + operations.md approved outside Files

round 1 sent: 6 findings + 2 doc notes

user ruling: IG never shows cash with positions; account value is always entered by the user (app input required, CLI message, routine says orders --account-value)

round 2 sent: 2 findings (StoreLocked doc, 409 around save calls)
<!-- SECTION:NOTES:END -->
