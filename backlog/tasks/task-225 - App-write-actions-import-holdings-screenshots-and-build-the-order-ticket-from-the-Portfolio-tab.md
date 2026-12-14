---
id: TASK-225
title: >-
  App write actions: import holdings screenshots and build the order ticket from
  the Portfolio tab
status: Done
assignee: []
created_date: '2026-12-13T03:57:18Z'
updated_date: '2026-12-14T01:22:51Z'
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
- [x] #1 POST import returns a reviewable draft and POST confirm writes the holdings and returns the new ticket view, both calling the CLI's functions only
- [x] #2 A locked store gives 409 and a missing key 400; every other route stays read-only; frontend.md records the scoped write-action exception
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_0bfbb63a42d5, worktree task-225

ruling: serve --config <campaign.yaml> enables the write actions (store records no config path); cli.py serve_command + operations.md approved outside Files

round 1 sent: 6 findings + 2 doc notes

user ruling: IG never shows cash with positions; account value is always entered by the user (app input required, CLI message, routine says orders --account-value)

round 2 sent: 2 findings (StoreLocked doc, 409 around save calls)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: the app's first write actions, scoped to two POST routes on the Portfolio tab. Holdings import takes 1 to 5 PNG/JPEG screenshots (count, size and magic-byte checks before any model call), returns a HoldingsDraftView with a draft_id, and writes nothing. Confirm builds the ticket in memory from the confirmed holdings, then writes holdings YAML, aliases, provenance and the ticket, and returns the ticket view. Both reuse the TASK-224/221 functions (read_positions, match_positions, cross_check, confirm, save_import, build_orders, save_ticket). Enabled by `alpha-nodes serve --config <campaign.yaml>`; without it both POSTs answer 400. StoreLocked gives 409 STORE_BUSY inside the two routes. A ticket appends a notice that the campaign events route streams. Account value: IG never shows cash beside positions, so there is no suggestion unless a screen printed cash or an account value in the base currency; confirm answers 400 without one and never falls back to the configured value (the CLI says to pass --account-value). Generated contracts, route mirrors and bundle updated. Full suite 3048 passed, 2 skipped; ruff, pyright and pnpm typecheck clean.

Rounds: 3 (round 1: 6 findings plus the user's account-value ruling; round 2: 2 findings (StoreLocked doc, 409 around the save calls); round 3 delta checked clean by the coordinator).
Verdict: ready for human review.

Open points:
1. serve --config (coordinator ruling, approved outside Files): the store records no config path. TASK-154 item 9 (accounts and portfolio lineage) plans to remove the need for it.
2. Ticket notices go in <store>/campaigns/<id>/notices.jsonl, guarded by an in-process threading lock (single-process server assumed). An already-ended stream on a finished campaign won't see a notice; the confirming tab uses the response. TASK-222 may want another mechanism.
3. A StoreLocked after save_import leaves holdings written with no ticket (409, draft kept, rerun the confirm). Atomic confirm is planned in TASK-154 item 9.
4. build_ticket_view(ticket, base_currency='GBP') defaulted keyword; the confirm route passes the config's.
5. Trading day = the app clock's UTC date. Status codes: 400 count/type/mismatch/no account value, 413 size, 422 failed read, 404 unknown/expired draft, 409 store busy.
6. Files outside the list (needed for green checks): cli.py serve_command, operations.md, events/sink.py, server/generic.py, web/finance/__init__.py, generated contracts.ts, UI route mirrors, BUILD_INFO.json, and test support. The account-value fix also changed TASK-224's holdings_import.account_value_of and CLI message.
7. The UI (TASK-222) must always show the account-value input and render the draft's note.

Landed 7cb0233..7cb0233 on main
<!-- SECTION:FINAL_SUMMARY:END -->
