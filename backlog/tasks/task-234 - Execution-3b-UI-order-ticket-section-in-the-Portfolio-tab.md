---
id: TASK-234
title: 'Execution 3b: UI order ticket section in the Portfolio tab'
status: Done
assignee: []
created_date: '2026-12-14T01:33:37Z'
updated_date: '2026-12-14T02:41:41Z'
labels:
  - portfolio
  - ui
milestone: m-17
dependencies:
  - TASK-233
ordinal: 227000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Description

The Portfolio tab shows the campaign's latest order ticket, so the user can work from the screen while placing orders
on IG. With no ticket, it shows the CLI route. The drop zone comes in C.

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

- **Placement.** `Orders` renders in `PortfolioBody` after the summary facts. It is absent with `PortfolioEmpty`.
- **Ticket layout:**
  - Facts: trading day (`as_of`), account value, cash left, worst-case cash (`TermLabel`, `terms.worst_case_cash`),
    total cost, turnover.
  - Shortfall alert: `severity="warning"` listing `shortfall` when it is non-empty.
  - The placement note as body text.
  - Orders `DataTable` (label "Orders"), in step order with sorting off. Columns: Step; Side (chip, sell
    `error`-coloured, buy `success`); Symbol (company page link); Shares (copy icon); Limit level (`level_display`,
    copy icon, header `TermLabel` to `terms.level`); Offset (`TermLabel` to `terms.offset`); Close; Expiry; Flags
    (chips).
  - Then "Not traded" (skipped, with reasons) and Notes.
- **Stale ticket.** When `ticket.portfolio_id !== summary.portfolio_id`, an info alert names both ids.
- **No ticket.** The text "No order ticket yet for this portfolio. Build one from the command line:", then each of
  `page.commands` as a code line with a copy button. No order table and no placeholder rows.
- **Shared copy controls.** `CopyButton` moves from `Portfolio.tsx` to `pages/shared/CopyButton.tsx`, beside a new
  `CopyIconButton` (an icon button with an `aria-label`) and `CommandLine` (a code span plus a copy button; the
  portfolio empty state uses it too).

## Interfaces

Consumes (A):
- `ORDERS` in `routes.ts`;
- `OrderTicketPage`, `OrderTicketView`, `OrderRowView`, `SkippedOrderView` in `contracts.ts`;
- fixtures `orders-page.json` and `orders-page-empty.json`;
- `useJson`, `routePath`, `DataTable`, `Facts`, `TermLabel`, `companyHref`.

Produces:
- `pages/campaign/Orders.tsx`: `export function Orders(props: { campaignId: string; portfolioId: string }): JSX.Element`.
  It fetches `OrderTicketPage` and keeps `ticket` in state, so C can replace it after a confirm.
- `pages/campaign/OrderTicket.tsx`:
  - `export function OrderTicket(props: { ticket: OrderTicketView; terms: Record<string, string>; campaignId: string; portfolioId: string }): JSX.Element`
  - `export function levelText(row: OrderRowView): string`
- `pages/shared/CopyButton.tsx`:
  - `CopyButton({ text, label })`
  - `CopyIconButton({ text, label })`
  - `CommandLine({ command, testId? })`
- `tests/unit/helpers/fixture.ts`: `loadOrdersPage(): OrderTicketPage` and `loadOrdersPageEmpty(): OrderTicketPage`.

## Files

- Create:
  - `packages/alpha-nodes-ui/src/pages/campaign/Orders.tsx`
  - `packages/alpha-nodes-ui/src/pages/campaign/OrderTicket.tsx`
  - `packages/alpha-nodes-ui/src/pages/shared/CopyButton.tsx`
  - `packages/alpha-nodes-ui/tests/unit/pages/orders.test.tsx`
- Modify:
  - `packages/alpha-nodes-ui/src/pages/campaign/Portfolio.tsx` (render `Orders`; use the shared copy controls)
  - `packages/alpha-nodes-ui/tests/unit/helpers/fixture.ts`
  - `packages/alpha-nodes-ui/tests/unit/pages/portfolio.test.tsx` (`stubApi` also serves the orders route)
  - the committed bundle (rebuild)
  - `documentation/design/frontend.md` (App: the orders section, as built)

## Steps

1. Read design/frontend.md (App, Portfolio tab), `Portfolio.tsx`, `DataTable.tsx`, `TermLabel`, the portfolio tests
   and the fixtures from A.
2. Write the tests first (vitest, fixtures, `stubApi` extended with `/orders`). In `orders.test.tsx`:
   - "the orders section shows the ticket facts and the orders in placement order": the facts show `as_of`, the
     account value, cash left and worst-case cash display. The grid rows read step 1..n, and every sell comes before
     every buy.
   - "shares and level copy buttons copy the plain values": clicking `Copy level for <symbol>` writes `levelText(row)`
     to the clipboard; clicking `Copy shares for <symbol>` writes `shares_display`.
   - "levelText strips the unit and thousands separators": "1,234.50 GBp" gives "1234.50", "12.30 USD" gives "12.30".
   - "a shortfall shows a warning with its notes": a warning alert contains `shortfall[0]`.
   - "skipped trades and notes are listed".
   - "the level, offset and worst-case cash headers link to their glossary entries": the hrefs end with
     `/glossary/marketable-limit`, `/limit-offset` and `/worst-case-cash`.
   - "with no ticket the CLI commands are shown with copy buttons and there is no orders grid".
   - "a ticket built for another portfolio shows a stale notice naming both ids".
   - "an empty portfolio shows no orders section and makes no orders request" (the `fetch` mock is never called with
     the orders path).
   - The existing portfolio tests stay green; the empty-state command still copies.
3. Implement. Then `pnpm -C packages/alpha-nodes-ui test`, `typecheck`, `lint` and `bundle`; the Python
   bundle-freshness test passes.
4. Browser check (Demo step below, steps 1 and 2). Attach screenshots to the worker report: a ticket in light and
   dark mode, and the no-ticket state.
5. frontend.md App. Then `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.

## Demo (user's browser review)

1. `uv run python packages/alpha_nodes/tests/web/serve_orders_demo.py --port 8765 --with-ticket`, then open the printed
   Portfolio tab URL.
   - The Orders section sits under the summary: sells before buys, GBp levels, Day expiry, the `no range` chip and the
     shortfall warning.
   - Click the copy icons and paste somewhere: the level has no unit or commas.
   - Follow a header's glossary link.
2. Restart without `--with-ticket`. The no-ticket text and the two commands show, with copy buttons, and no table.

## Out of scope

The drop zone, the review and the confirm (C). Live updates. Marking fills. A "copy whole ticket" button.

Plan: TASK-222 planning session, 2026-12-14 (user: keep quantity correction; two UI tasks B then C).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The Portfolio tab shows the latest order ticket under the summary: facts, shortfall warning, orders in placement order with side, symbol, shares, level with unit, offset, close, expiry and flags, then skipped trades and notes
- [x] #2 Each order row copies its shares and its plain level; the level, offset and worst-case cash headers link to the glossary
- [x] #3 With no ticket the CLI commands are shown (copyable) and no placeholder data; a ticket for an older portfolio is marked stale
- [x] #4 pnpm test, typecheck, lint and bundle pass; bundle committed; screenshots in the worker report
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
Worker: dispatch ctx_8d59121cdc9e, worktree task-234

round 1 sent: 5 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: Orders section under the Portfolio tab's summary facts. It shows the latest ticket's facts (as of, account value, cash left, worst-case cash with a shortfall warning), the orders in placement order (sells first) with copy buttons for the shares and the plain level (no unit or separators, as IG takes them), skipped trades and notes, and a stale notice when the ticket was built for another portfolio. With no ticket it shows the CLI commands with copy buttons. An empty portfolio makes no orders request. Glossary links on the level, offset and worst-case cash headers. The shared CopyButton moved out of Portfolio.tsx and resets "Copied" after 2 s; each CLI command has its own accessible name. Orders keeps the shown ticket in state (OrdersLoaded, setTicket) for TASK-222's confirm. pnpm 191 passed, typecheck, lint, bundle committed; pytest 3075 passed, 2 skipped; ruff, pyright clean.

Rounds: 2 (round 1: 5 findings (column memo, Copied reset, per-command labels, unused portfolioId prop, ticket in state); round 2 delta checked clean by the coordinator).
Verdict: ready for the user's browser review.

Open points:
1. USER BROWSER REVIEW pending: in the task-234 worktree run `uv run python packages/alpha_nodes/tests/web/serve_orders_demo.py --port 8765 --with-ticket` (and without --with-ticket for the no-ticket state), open http://127.0.0.1:8765/#/campaigns/campaign-toy/portfolio.
2. The worker's screenshots came from committed fixtures via Playwright route interception (the demo server was broken at the time; fixed in TASK-233).
3. vitest timed out on unrelated tests under heavy machine load with default workers; all pass with --maxWorkers=3.
4. setTicket is marked `void setTicket` until TASK-222 uses it.

Landed 21e732f..21e732f on main
<!-- SECTION:FINAL_SUMMARY:END -->
