---
id: TASK-222
title: 'Execution 3c: UI drop-in holdings import and review in the Portfolio tab'
status: Done
assignee: []
created_date: '2026-12-13T03:48:19Z'
updated_date: '2026-12-14T02:41:53Z'
labels:
  - portfolio
  - ui
milestone: m-17
dependencies:
  - TASK-234
ordinal: 215000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Description

This is the in-app monthly flow. In the Orders section of the Portfolio tab, the user:
1. drops screenshots of their IG positions;
2. reviews and fixes the parsed rows (symbol, skip, quantity);
3. enters the account value, which IG never shows beside positions;
4. accepts.

Accept posts the confirm action (TASK-225 and A), and the new ticket replaces the shown one. Nothing is written before
Accept.

## Shared decisions (A, B, C)

- **Where in the app.**
  - The orders section is part of the Portfolio tab. It comes right after the summary facts and before the charts,
    with the heading "Orders".
  - It renders only when a portfolio is stored. With `PortfolioEmpty`, the tab shows the build command as today.
  - Reason: confirm runs `build_orders`, which needs a stored portfolio, so the drop zone would only lead to a 400.
- **No live update.**
  - The section fetches `OrderTicketPage` when the tab mounts (`useJson`, as the tab does today). After a confirm,
    the section shows the ticket from the POST response.
  - It does not subscribe to the campaign event stream. A finished campaign's stream has already ended, so it would
    not see `ticket_saved` notices anyway (TASK-225 open point 2).
  - A ticket built with the CLI shows up on the next visit to the tab.
- **Stale ticket.**
  - The ticket can belong to an older portfolio: `ticket.portfolio_id` differs from the `PortfolioView`
    `summary.portfolio_id` the tab already holds.
  - The section then shows an info alert: the ticket was built for portfolio X, the latest is Y; import the holdings
    again, or run `alpha-nodes orders`, to re-size it.
  - No extra server field is needed.
- **Account value** (user ruling 2026-12-14).
  - The input is always shown. It is prefilled only from `suggested_account_value.raw`, never from the
    `PortfolioView` or the config.
  - The draft's `account_value_note` is always rendered under it.
  - Accept is disabled until the input parses to a number > 0. Commas are allowed, e.g. "50,000".
- **Review before writing.**
  - Nothing is posted to confirm before the user clicks Accept.
  - Accept is disabled while any row has no symbol and is not skipped.
  - `value_mismatch` and `no_quote` rows do not block Accept, but are highlighted. A summary line above Accept names
    them ("2 rows flagged: check them before accepting").
- **Skipping a row** drops it from the holdings, so the ticket treats the position as not held and may buy it again.
  The skip control says so in its tooltip and in the row once skipped.
- **Quantity correction** (scope: "correct a quantity").
  - The confirm contract today only takes symbol edits and skips. Task A adds `quantities` (`name_shown` -> corrected
    quantity) to `HoldingsConfirmRequest`, `apply_edits`, `confirm` and the provenance record.
  - Reason: without it, the only fix for a misread quantity is skip, which makes the ticket re-buy the position.
  - An edited row shows an "edited" chip. Its value check is not re-run.
  - This depends on open question 1. If the user drops it, remove the `quantities` items from A and C.
- **Symbol picker.**
  - An MUI `Autocomplete` (`freeSolo`) over the campaign's screen members. The members come in the draft view
    (`HoldingsDraftView.members`, added in Task A), because `CampaignTable` holds only the drawn names.
  - A typed symbol that is not a member is accepted (trimmed, upper-cased), with the helper text "not in this
    campaign's screen". Held names such as an ETF are matched only this way (TASK-224 live check).
  - A pick for a row that already has a symbol re-maps it (sent as an edit). The alias file learns every pick, as the
    CLI's does.
- **Review table component.** The review table is a plain MUI `Table`, not `DataTable`. It holds editable inputs, and
  DataGrid cell keyboard handling (space, arrows) fights an Autocomplete and a number field. The ticket and the
  other read-only grids stay on `DataTable`.
- **Uploads.**
  - Dropping or choosing files stages them as a list (name, size, remove button). They are posted only when the user
    clicks "Read N screenshots", since each read is a paid model call.
  - The client checks count, type and size against `OrderTicketPage.max_images` and `max_image_mb`. The server
    serves these limits, so they are not duplicated in the client.
  - The server checks again. No thumbnails are shown.
- **Errors** show the server's `detail` verbatim, with a prefix by status:
  - 409: "Store busy: a campaign or CLI run holds the store. Try again when it finishes." The draft is kept, so
    Accept can be retried.
  - 404 on confirm: "This draft has expired (drafts last one hour). Drop the screenshots again." The view resets.
  - 400 (missing key, no `--config`, wrong count or type), 413 and 422 (the read failed): the detail as is.
- **Import disabled.**
  - The server reports why the import cannot run: no `--config`, a config with no `holdings:` path, or a missing API
    key (`OrderTicketPage.import_note`).
  - The drop zone is then shown disabled, with that note and the CLI commands. The ticket, if any, still shows.
- **Copying.** Each order row has icon buttons that copy the shares (`shares_display`) and the level. The level text
  is the display value without the unit and without thousands separators ("1,234.50 GBp" -> "1234.50"), so it can be
  pasted into IG's price box.
- **Glossary.**
  - Three new entries (category `portfolio`, status `draft`, `fields: []`): `marketable-limit`, `limit-offset`,
    `worst-case-cash`. Their text comes from design/finance/portfolio.md, Orders.
  - The ticket headers (limit level, offset, worst-case cash) link to them through `OrderTicketPage.terms`.
  - No investor or source names (prompt-neutrality rule).

---

## Decisions

All from "Decisions taken in planning" above. The C-specific ones:

- **Flow states.** `idle` (drop zone) -> `staged` (file list) -> `reading` (`LinearProgress`, "Reading N screenshots,
  this can take a minute") -> `review` (draft) -> `confirming` -> back to `idle`.
  - On success, `onTicket(ticket)` runs and a snackbar says "Holdings saved; order ticket built".
  - On failure the flow returns to the state it came from, with an error alert. A 404 on confirm returns to `idle`.
- **Placement.**
  - With a ticket, the drop zone is a compact "Import holdings from screenshots" area above the ticket.
  - With no ticket, it replaces B's text: "No order ticket yet. Drop your IG positions screenshots here, or use the
    command line:", followed by the commands.
  - With import disabled, the zone is disabled and `import_note` shows in an info alert, still with the commands.
- **Review table** (plain MUI `Table`, `aria-label="Parsed holdings"`). One row per draft row:
  - Name as shown (`row_text` in a tooltip).
  - Symbol: an Autocomplete over `members` (label "SYMBOL, Name"), `freeSolo`. The matched symbol is prefilled, with
    `matched_by` as a caption.
  - Quantity: a number field, prefilled. A change is recorded in `quantities` and marks the row with an "edited" chip.
  - IG value, with its currency.
  - Value at close (`value_at_close`).
  - Gap.
  - Status: a chip, `ok` default, `unmatched` error, `value_mismatch` / `no_quote` warning, with `note` as its title.
  - Skip: a toggle. Its tooltip reads "Drops this position from your holdings: the ticket will treat it as not held."
  - A row that is not `ok` gets `data-status` and a tinted background. A skipped row is struck through.
- **Pure helpers** (exported, unit-tested):
  - `unresolvedRows(rows, choices) -> string[]`: names with no symbol that are not skipped;
  - `flaggedRows(rows, choices) -> string[]`: `value_mismatch` / `no_quote` rows not skipped and not re-mapped;
  - `parseAmount(text) -> number | null`;
  - `confirmBody(draft, choices, accountValue) -> HoldingsConfirmRequest`. `edits` holds one entry per changed
    symbol (picked) or skip (null). `quantities` holds only the changed ones.
  - `choices` is a `Record<name_shown, { symbol?: string; skip?: boolean; quantity?: number }>`.
- **Client.** Add to `generic/data/client.ts`:
  - `class ApiError extends Error { status: number; detail: string }`;
  - `postJson<T>(path, body): Promise<T>`;
  - `postForm<T>(path, field, files: File[]): Promise<T>`.
  - A non-2xx answer throws `ApiError`. `detail` is FastAPI's `detail` string, or the `msg`s of a validation 422
    list joined with "; ".
  - Generic code: it carries no finance terms (the ESLint boundary holds).

## Interfaces

Consumes:
- A: `HOLDINGS_IMPORT`, `HOLDINGS_CONFIRM`;
- `HoldingsDraftView`, `DraftRowView`, `HoldingsConfirmRequest`, `SymbolOption`, `OrderTicketPage`, `OrderTicketView`;
- fixture `holdings-draft.json`;
- B: `Orders`, `OrderTicket`, `CommandLine`.

Server contract (TASK-225 and A):
- `POST /api/campaigns/{campaign_id}/holdings/import`: multipart, field `images` repeated 1 to 5 times; returns
  `HoldingsDraftView`. Errors: 400 count/type/key/config, 413 size, 422 read failed, 409 store busy.
- `POST /api/campaigns/{campaign_id}/holdings/confirm`: JSON
  `{draft_id, edits: {name_shown: symbol|null}, quantities: {name_shown: number}, account_value: number}`; returns
  `OrderTicketView`. Errors: 400 unresolved row, no account value or bad quantity key; 404 unknown or expired draft;
  409 store busy; 422 validation.

Produces:
- `generic/data/client.ts`:
  - `ApiError`
  - `postJson<T>(path: string, body: unknown): Promise<T>`
  - `postForm<T>(path: string, field: string, files: File[]): Promise<T>`
- `pages/campaign/HoldingsImport.tsx`:
  `export function HoldingsImport(props: { campaignId: string; page: OrderTicketPage; onTicket: (t: OrderTicketView) => void }): JSX.Element`
- `pages/campaign/DraftReview.tsx`:
  - `export function DraftReview(props: { draft: HoldingsDraftView; busy: boolean; error: string | null; onAccept: (body: HoldingsConfirmRequest) => void; onCancel: () => void }): JSX.Element`
  - `unresolvedRows`, `flaggedRows`, `parseAmount`, `confirmBody`
- `tests/unit/helpers/fixture.ts`: `loadHoldingsDraft(): HoldingsDraftView`.

## Files

- Create:
  - `packages/alpha-nodes-ui/src/pages/campaign/HoldingsImport.tsx`
  - `packages/alpha-nodes-ui/src/pages/campaign/DraftReview.tsx`
  - `packages/alpha-nodes-ui/tests/unit/pages/holdingsImport.test.tsx`
- Modify:
  - `packages/alpha-nodes-ui/src/generic/data/client.ts`
  - `packages/alpha-nodes-ui/tests/unit/generic/client.test.ts`
  - `packages/alpha-nodes-ui/src/pages/campaign/Orders.tsx` (render `HoldingsImport`; `onTicket` replaces the ticket)
  - `packages/alpha-nodes-ui/tests/unit/helpers/fixture.ts`
  - `packages/alpha-nodes-ui/tests/unit/pages/orders.test.tsx` (the no-ticket text now includes the drop zone)
  - the committed bundle (rebuild)
- Docs:
  - `documentation/design/frontend.md`: App, the import flow, as built.
  - `documentation/operations.md`: the monthly routine gains the app route,
    `uv run alpha-nodes serve --config runs/<campaign>.yaml`, then the Portfolio tab: drop, review, account value,
    Accept.

## Steps

1. Read design/frontend.md (Server, Write actions; App), `holdings.py` (status codes), and `Orders.tsx` and
   `OrderTicket.tsx` from B.
2. Write the tests first. Use vitest with `fetch` stubbed per route and method, and `userEvent.upload` for files.
   - `client.test.ts`:
     - "postJson sends JSON and returns the body";
     - "postForm sends each file under the field";
     - "a non-2xx answer throws ApiError with the detail";
     - "a validation 422 joins the messages".
   - `holdingsImport.test.tsx`:
     - "files are staged, not posted, until Read is clicked": no POST after the upload.
     - "more than max_images files, or a non-image, are refused without a request".
     - "reading shows progress, then the review table with every parsed row": the progress bar is visible while the
       POST is pending, then the table has one row per `draft.rows`.
     - "rows that are not ok are marked with their status and note": a `data-status` attribute per non-ok row, and
       the note in the chip title.
     - "the account value input is empty, the IG note is shown, and Accept is disabled without a value": also check
       that the `PortfolioView` account value is not in the input.
     - "a suggested account value prefills the input" (fixture mutated).
     - "Accept is disabled until every unmatched row has a symbol or is skipped".
     - "picking a member resolves an unmatched row; a typed non-member symbol is accepted upper-cased".
     - "skipping a row explains that it is dropped from holdings".
     - "a corrected quantity is marked edited and sent in quantities".
     - "flagged rows are named above Accept".
     - "Accept posts draft id, edits, quantities and account value, then shows the returned ticket": the body equals
       `confirmBody(...)`, and the grid shows the response's orders.
     - "nothing is posted to confirm before Accept".
     - "a 409 on confirm shows store busy and keeps the review for a retry".
     - "a 404 on confirm says the draft expired and returns to the drop zone".
     - `test.each` over 400 (missing key), 413 and 422: "an import error shows the server's message".
     - "with import disabled the drop zone is disabled and shows the note and the commands".
   - Unit tests of `unresolvedRows`, `flaggedRows`, `parseAmount` ("50,000" gives 50000; "", "0", "-5" and "abc"
     give null) and `confirmBody` (only changed quantities; a skip gives `null`).
3. Implement. Then `pnpm -C packages/alpha-nodes-ui test`, `typecheck`, `lint` and `bundle`; the Python
   bundle-freshness test passes.
4. Browser check (Demo below). Attach screenshots to the worker report: the drop zone, reading, the review with all
   four statuses, the ticket after Accept, and import disabled.
5. Docs. Then `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.

## Demo (user's browser review)

1. `uv run python packages/alpha_nodes/tests/web/serve_orders_demo.py --port 8765` (synthetic store, FunctionModel; no
   account data, no real model call). Open the printed Portfolio tab URL.
   - Orders shows "No order ticket yet", the drop zone and the two CLI commands.
2. Drop the printed `synthetic-positions.png`. Then:
   - it is staged;
   - click Read: a progress bar shows for about 2 s;
   - the review table has an `ok` row, an unmatched row (red), a `value_mismatch` row and a `no_quote` row (amber),
     each with its note;
   - the account value is empty, with the note "IG screens don't show cash: enter the account value";
   - Accept is disabled.
3. Fix the rows:
   - pick a symbol for the unmatched row from the autocomplete (or type one that is not a member);
   - change one quantity (the "edited" chip shows);
   - hover Skip to read its warning;
   - type `50,000` as the account value. Accept becomes enabled, with the flagged rows named above it.
4. Accept. The ticket shows at once (sells first) and a snackbar confirms. Reload the page: the same ticket is shown
   (GET).
5. Drop the PNG again, fix the rows and enter a value, then wait over an hour or restart the demo server before
   accepting. You get the "draft expired" message and the drop zone.
6. Restart with `--no-config`. The drop zone is disabled, with "start the server with `alpha-nodes serve --config
   ...`", and the commands show.

## Out of scope

- Marking orders as filled.
- Editing holdings outside the import flow.
- Accounts, a DB or an atomic confirm (TASK-154 item 9).
- Live updates from the event stream.
- Re-running the value check in the browser after an edit.
- Thumbnails of the screenshots.
- A Playwright spec for the flow: vitest covers the logic, and the user reviews in the browser.

Plan: TASK-222 planning session, 2026-12-14 (user: keep quantity correction; two UI tasks B then C).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Dropping 1 to 5 PNG/JPEG screenshots stages them; Read posts them, shows progress, then the review table with name, symbol, quantity, IG value, value at close, gap and status, non-ok rows highlighted with their note
- [x] #2 The user can pick or type a symbol, skip a row (with the not-held warning) and correct a quantity; Accept is disabled while a row is unresolved or the account value is missing
- [x] #3 The account value input is always shown, prefilled only from the draft's suggestion, with the draft's note; it is never taken from the portfolio or config
- [x] #4 Accept posts the confirm action and shows the returned ticket at once; nothing is written before Accept; 409, 404 (expired draft), 400, 413 and 422 show their messages
- [x] #5 With import disabled the drop zone is disabled and shows why, with the CLI commands; pnpm test, typecheck, lint and bundle pass; bundle committed; screenshots in the worker report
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
User ruling 2026-12-14: IG never shows cash with positions, so the Portfolio tab always asks for the account value (an input, prefilled only if a screen printed it); confirm without it is refused (TASK-225).

Worker: dispatch ctx_75ebf82c3918, worktree task-222

round 1 sent: 4 findings + demo screenshots

round 2 sent (user): units on Close and value at close, lighter row tints; may touch TASK-233/234 files
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: screenshot import and review flow in the Portfolio tab's Orders section. A drop zone stages 1 to 5 PNG/JPEG screenshots, Read posts them with progress, then a review table (name, symbol picker with typed or picked symbol, quantity edit, IG value, value at close, gap, status with note, skip switch with a not-held warning). The account value input is always shown, prefilled only from the draft's suggestion with its note, never from the portfolio or config. Accept is disabled while a row is unresolved, a quantity is not above 0, or the account value is missing. Accept posts the confirm and the returned ticket replaces the shown one (Orders' setTicket); nothing is written before Accept. 409/404/400/413/422 show their messages (404 resets). With import disabled: "No order ticket yet. Use the command line:" with the note and commands. Every explicit pick is sent as an edit so the alias file learns it. pnpm vitest 221 passed (--maxWorkers=3), typecheck, lint, bundle committed; pytest 3076 passed, 2 skipped; ruff, pyright clean.

Rounds: 3 (round 3, user rulings after the screenshots: ticket Close shown in the limit's unit (close_display, e.g. 11,836.13 GBp), review value at close carries its currency, flagged rows tinted at alpha 0.12 with the strong colour on the chip only; this round edits TASK-233/234 files (holdings.py view, OrderTicket.tsx) inside this task's commit; round 1: 4 findings (Cancel stuck, same-symbol pick not sent, empty quantity became 0, misleading disabled text); the fix also caught a symbol-picker bug that re-committed the "SYM, Name" label on blur; round 2 delta reported by the worker with tests).
Verdict: ready for the user's browser review. Screenshots (demo server, headless chromium): /private/tmp/claude-501/-Users-guy-orca-workspaces-alpha-nodes-task-222/4592ba0f-7303-4b74-ac0d-6d341f9127e5/scratchpad/r2-light-1-dropzone.png, r2-light-2-review.png, r2-light-3-ticket.png, r2-dark-2-review.png.

Open points (for the browser review):
1. close_display recovers the pence scale from level_display / level rather than from units.MINOR_UNITS (always consistent with the limit; a nit).
2. pytest 3077 passed, 2 skipped; vitest 222 passed.
3. Not captured: the reading-progress frame and the import-disabled demo (a vitest test covers the disabled state).
4. Skip is an MUI Switch; review state resets via key=draft_id.
5. Demo: `uv run python packages/alpha_nodes/tests/web/serve_orders_demo.py --port 8765 [--with-ticket]` in the task-222 worktree, http://127.0.0.1:8765/#/campaigns/campaign-toy/portfolio.

Landed 1fcb42b..1fcb42b on main
<!-- SECTION:FINAL_SUMMARY:END -->
