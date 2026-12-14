---
id: TASK-233
title: 'Execution 3a: order-ticket page route, draft review fields and UI fixtures'
status: Done
assignee: []
created_date: '2026-12-14T01:33:36Z'
updated_date: '2026-12-14T02:41:27Z'
labels:
  - portfolio
  - web
milestone: m-17
dependencies:
  - TASK-225
ordinal: 226000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Description

This is the server side the Portfolio tab's orders section needs (TASK-222 B and C). It adds:
- one read-only GET, `OrderTicketPage`: the latest ticket view (or none), the CLI route, and whether the in-app import
  can run;
- the fields the review table needs on the TASK-225 contracts;
- quantity corrections on confirm;
- the three glossary entries;
- the vitest fixtures;
- a demo server, backed by a FunctionModel, for the user's browser reviews of B and C.

The GET only reads JSON files (`latest_ticket`, `get_portfolio`). It never fetches or writes, so the read-only rule
of frontend.md holds for it.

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

- **Route.** `ORDERS = "/api/campaigns/{campaign_id}/orders"` (GET) returns `OrderTicketPage`. A malformed or unknown
  campaign gives 404, through the same `check_id` and `campaign_ids()` check as the POST routes. It is mounted in
  `holdings_router`, which holds the config.
- **Base currency of the GET.**
  - It comes from the ticket's own portfolio: `get_portfolio(root, campaign_id, ticket.portfolio_id).spec.base_currency`.
    This is exact and does not depend on `--config`. No `"GBP"` default.
  - A ticket whose portfolio file is gone gives 404, naming the portfolio.
- **CLI route.** `commands` always holds the two lines below, with `{config}` set to the `serve --config` path, or
  the literal `<config>` without one (as `BUILD_COMMAND` does):
  - `alpha-nodes holdings import <screenshots> --config {config} --campaign {campaign_id}`
  - `alpha-nodes orders {config} --campaign {campaign_id} --account-value <total from IG>`
- **`import_note`.**
  - The first reason the import cannot run: no config (`NEEDS_CONFIG`); a config error (its message); no `holdings:`
    path (the existing message); or a missing `dev` credential (the variable's name, from `require_credentials`).
  - None when the import can run. `import_enabled` is `import_note is None`.
  - Checking the credential here makes no call: it only reads the environment.
- **Shortfall split, DRY.**
  - New `orders.split_notes(notes)` returns `(shortfall, other)`: the notes starting "worst case", then the rest,
    with `PLACEMENT_NOTE` dropped.
  - `render_ticket` and `build_ticket_view` both use it. `OrderTicketView` gains `shortfall: list[str]`, and its
    `notes` no longer carry those lines.
- **`value_at_close`.**
  - `cross_check` records the quantity x latest close it compared against: `DraftRow.value_at_close`, in the row's
    value currency and unit (pence for a GBp row), taken from `_expected_value`.
  - `DraftRowView.value_at_close` shows it with the row's currency. None for an unmatched row, a `no_quote` row, or
    a row with no comparable currency.
- **Members for the picker.** `HoldingsDraftView.members: list[SymbolOption]` holds the campaign's screen members
  (symbol, name), sorted by symbol, from `hi.campaign_members`, which the import route already loads.
- **Quantity corrections.**
  - `HoldingsConfirmRequest.quantities: dict[str, PositiveFloat] = {}`, keyed by `name_shown`. A value <= 0 is a 422
    from FastAPI validation.
  - `apply_edits` replaces a row's quantity and sets its note to "quantity corrected from <old>".
  - `confirm` raises `HoldingsImportError` (400) for a quantity keyed by a name the draft does not have, and for a
    quantity on a skipped row.
  - `save_import` records `"quantities"` in the provenance JSON.
  - The CLI is unchanged (empty default).
- **Fixtures** (written by `make_ui_fixtures.py` with the real builders; no model call):
  - `orders-page.json`: a hand-built `OrderTicket` saved for the fixture portfolio. It has a sell in GBp, a buy in
    USD with the `no range` flag, one skipped trade, a negative worst-case cash with its shortfall note, and one
    other note. Import enabled.
  - `orders-page-empty.json`: no ticket. Import disabled, because it is built with `config=None`.
  - `holdings-draft.json`: built from a hand-built `HoldingsDraft`. It has one row of each status (`ok`,
    `unmatched`, `value_mismatch`, `no_quote`), no suggested account value with the IG note, and three members.
  - `routes.json` and `glossary.json` are regenerated.
- **Demo server** (test support, not shipped):
  - `tests/web/serve_orders_demo.py` builds the toy store, its portfolio and a config with a `holdings:` path in a
    new temp dir (or `--dir`). It writes a synthetic PNG (the test `IMAGE` bytes, no account data) there.
  - It patches `holdings_import.default_registry` with a `FunctionModel` that waits `--delay` seconds (default 2, so
    the progress state is visible). The model answers scripted rows: one `ok`, one unmatched non-member, one
    `value_mismatch`, one `no_quote`.
  - It patches `portfolio.build.open_sources` with the seeded toy sources.
  - It serves `create_app(root, config=..., clock=fixed)` with uvicorn on 127.0.0.1, and prints the Portfolio tab
    URL and the PNG path.
  - Flags: `--no-config` (import disabled), `--with-ticket` (saves one ticket first).
  - It builds the store by importing the portfolio conftest outside pytest, as `make_ui_fixtures.py` does. Fixture
    bodies it needs move into plain functions that the fixtures call, with no behaviour change.

## Interfaces

Consumes:
- TASK-225: `holdings_router`, `build_ticket_view`, `build_draft_view`, `Draft`, `NEEDS_CONFIG`, `PROFILE`.
- TASK-221: `latest_ticket(store_root, campaign_id) -> OrderTicket | None`.
- `get_portfolio(store_root, campaign_id, portfolio_id) -> PortfolioResult`.
- TASK-224: `apply_edits`, `confirm`, `save_import`, `cross_check`, `campaign_members`.

Produces (Python):
- `alpha_nodes.web.routes.ORDERS = "/api/campaigns/{campaign_id}/orders"  # OrderTicketPage`
- `alpha_nodes.web.finance.models`:
  - `class SymbolOption(_ViewModel): symbol: str; name: str`
  - `class OrderTicketPage(_ViewModel): campaign_id: str; ticket: OrderTicketView | None; commands: list[str];
    import_enabled: bool; import_note: str | None; max_images: int; max_image_mb: int; terms: dict[str, str]`
  - `DraftRowView.value_at_close: Shown`
  - `HoldingsDraftView.members: list[SymbolOption]`
  - `HoldingsConfirmRequest.quantities: dict[str, PositiveFloat] = {}`
  - `OrderTicketView.shortfall: list[str]`
- `alpha_nodes.web.finance.holdings`:
  - `ORDERS_TERMS: dict[str, str] = {"level": "marketable-limit", "offset": "limit-offset", "worst_case_cash": "worst-case-cash"}`
  - `import_unavailable(config: Path | None) -> str | None`
  - `cli_commands(campaign_id: str, config: Path | None) -> list[str]`
  - `build_orders_page(campaign_id: str, store_root: Path, config: Path | None) -> OrderTicketPage`
  - `build_draft_view(draft_id: str, entry: Draft, base_currency: str, members: Mapping[str, str]) -> HoldingsDraftView`
    (adds `members`)
  - the GET handler in `holdings_router`
- `alpha_nodes.portfolio.orders.split_notes(notes: Sequence[str]) -> tuple[list[str], list[str]]`
- `alpha_nodes.portfolio.holdings_import`:
  - `DraftRow.value_at_close: float | None = None`
  - `apply_edits(draft, edits, quantities: Mapping[str, float] = {}) -> HoldingsDraft`
  - `confirm(draft, edits, quantities: Mapping[str, float] = {}) -> list[Holding]`
  - `save_import(..., quantities: Mapping[str, float] = {})`
- Test support: `tests/web/serve_orders_demo.py`, with
  `build_demo_app(root: Path, patch: Callable[[str, object], None], *, config: bool = True, with_ticket: bool = False, delay_s: float = 0.0) -> tuple[FastAPI, str, Path]`
  (app, campaign id, PNG path) and a `main()` CLI with `--port --dir --delay --no-config --with-ticket`.

Produces (TS, generated or mirrored):
- `contracts.ts`: `OrderTicketPage`, `SymbolOption` and the new fields.
- `routes.ts`: `ORDERS`, added to `ROUTES`.
- Fixtures `orders-page.json`, `orders-page-empty.json`, `holdings-draft.json`.

## Files

- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/web/routes.py`
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/holdings.py`
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/models.py`
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/__init__.py` (exports, schema list)
  - `packages/alpha_nodes/src/alpha_nodes/web/schema.py` (if the model list lives there)
  - `packages/alpha_nodes/src/alpha_nodes/portfolio/holdings_import.py`
  - `packages/alpha_nodes/src/alpha_nodes/portfolio/orders.py` (`split_notes`; `render_ticket` uses it, output unchanged)
- Create: `packages/alpha_nodes/src/alpha_nodes/glossary/{marketable-limit,limit-offset,worst-case-cash}.md`
- Tests:
  - Modify: `packages/alpha_nodes/tests/web/test_finance_holdings.py`,
    `packages/alpha_nodes/tests/portfolio/test_holdings_import.py`,
    `packages/alpha_nodes/tests/portfolio/test_orders.py`, `packages/alpha_nodes/tests/web/test_ui_fixtures.py`,
    `packages/alpha_nodes/tests/web/make_ui_fixtures.py`, `packages/alpha_nodes/tests/portfolio/conftest.py` (fixture
    bodies to plain functions, only as far as the demo needs)
  - Create: `packages/alpha_nodes/tests/web/serve_orders_demo.py`, `packages/alpha_nodes/tests/web/test_orders_demo.py`
- Generated or mirrored UI files (no hand logic):
  - `packages/alpha-nodes-ui/src/generic/types/contracts.ts` (`pnpm gen:types`)
  - `packages/alpha-nodes-ui/src/generic/data/routes.ts` (`ORDERS`)
  - `packages/alpha-nodes-ui/fixtures/{orders-page,orders-page-empty,holdings-draft,routes,glossary}.json`
  - the committed bundle `packages/alpha_nodes/src/alpha_nodes/web/app/*` (rebuild)
- Docs:
  - `documentation/design/frontend.md`: Server gets the GET orders route, read-only; Views gets `OrderTicketPage`,
    `SymbolOption` and the new fields.
  - `documentation/design/finance/portfolio.md`: Holdings import gets quantity corrections and `value_at_close`.

## Steps

1. Read design/frontend.md (Server, Views), `web/finance/holdings.py`, `models.py`, `portfolio/orders.py`
   (`render_ticket`) and `holdings_import.py` (`cross_check`, `apply_edits`, `confirm`, `save_import`).
2. Write the tests first (FunctionModel only, seeded toy sources, server `TestClient`; reuse the module's `client`,
   `store` and `model_says` fixtures).
   - `test_orders_page_without_ticket_lists_cli_commands`: 200; `ticket is None`; both commands contain the campaign
     id and the config path; `import_enabled` is True; `max_images == 5` and `max_image_mb == 10`; `terms` equals
     `ORDERS_TERMS`.
   - `test_orders_page_serves_the_latest_ticket_view`: confirm twice on two clock days, then GET. `ticket.ticket_id`
     is that of `latest_ticket(...)`, and the payload equals
     `build_ticket_view(latest, <portfolio's base currency>).model_dump(mode="json")`.
   - `test_orders_page_base_currency_from_the_ticket_portfolio`: a portfolio built with `base_currency="EUR"` gives
     `ticket.base_currency == "EUR"`, without `--config`.
   - `test_orders_page_ticket_without_its_portfolio_404`.
   - `test_orders_page_import_disabled_without_config`: `create_app(store)` gives `import_enabled` False,
     `import_note == NEEDS_CONFIG`, and commands that contain `<config>`.
   - `test_orders_page_import_disabled_without_key`: with `ANTHROPIC_API_KEY` removed, `import_note` names the
     variable.
   - `test_orders_page_unknown_campaign_404`.
   - Extend `test_other_routes_still_read_only`: `routes.ORDERS` is among the GETs checked (no fetch, no model call,
     store tree unchanged). The POST-only set stays exactly the two write routes.
   - `test_draft_view_lists_members_and_value_at_close`: the members are sorted by symbol with names. An `ok` row's
     `value_at_close.raw` equals quantity x close in its currency. An unmatched row has `value_at_close.raw is None`.
   - `test_confirm_applies_quantity_corrections`: the holdings YAML has the corrected quantity; the provenance
     JSON's `"quantities"` equals what was sent.
   - `test_confirm_rejects_a_nonpositive_quantity_422` and
     `test_confirm_quantity_for_an_unknown_or_skipped_row_400_writes_nothing`.
   - `test_ticket_view_splits_shortfall_from_notes`: `shortfall` holds the "worst case" notes; `notes` holds neither
     those nor the placement note.
   - In `test_holdings_import.py`:
     - `test_cross_check_records_value_at_close`, covering a GBp row in pence;
     - `test_apply_edits_overrides_quantity`;
     - `test_confirm_sums_corrected_quantities_per_symbol`.
   - In `test_orders.py`: `test_split_notes_separates_shortfall_and_drops_placement`, and the existing
     `render_ticket` tests unchanged and passing.
   - `test_orders_terms_resolve_in_the_glossary`: every `ORDERS_TERMS` id is a finance glossary entry.
   - `test_ui_fixtures.py`: the three new fixtures validate against `OrderTicketPage` / `HoldingsDraftView`.
     `holdings-draft.json` has one row of each status, and `orders-page.json` has a non-empty `shortfall`.
   - `test_orders_demo.py`: `build_demo_app(tmp_path, monkeypatch.setattr)` with `TestClient`. GET orders has no
     ticket and import enabled. POST import with the PNG gives a draft with all four statuses. POST confirm (a symbol
     for the unmatched row, account value) gives 200, with orders sells first. Not `e2e` (no subprocess, no uvicorn);
     if setup exceeds the budget, use `slow_ok` with a reason.
3. Implement. Regenerate: `pnpm -C packages/alpha-nodes-ui gen:types`, then
   `uv run python packages/alpha_nodes/tests/web/make_ui_fixtures.py`. Add `ORDERS` to `routes.ts`. Then
   `pnpm -C packages/alpha-nodes-ui test`, `typecheck` and `bundle`.
4. Smoke the demo by hand: `uv run python packages/alpha_nodes/tests/web/serve_orders_demo.py --port 8765`. Then
   `curl` the orders route (200, no ticket). Report the printed URL.
5. Docs (frontend.md Server and Views; portfolio.md Holdings import). Then `uv run pytest -m ""`,
   `uv run ruff check`, `uv run pyright`.

## Out of scope

The React UI (B, C). Live ticket updates. Accounts, a DB, an atomic confirm (TASK-154 item 9). Marking fills.
Re-running the value check after a quantity correction.

Plan: TASK-222 planning session, 2026-12-14 (user: keep quantity correction; two UI tasks B then C).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 GET `/api/campaigns/{id}/orders` serves `OrderTicketPage`: the latest ticket view (base currency from its portfolio) or none, the CLI commands, and whether the import can run with the reason; it reads files only
- [x] #2 The draft view carries the campaign members and each row's value at the latest close; confirm accepts per-row quantity corrections and records them in the provenance
- [x] #3 Shortfall notes are split from the other ticket notes by one helper shared with the CLI printout; glossary entries exist for marketable limit, limit offset and worst-case cash
- [x] #4 The UI fixtures, contracts, route mirror and bundle are regenerated; `serve_orders_demo.py` serves a FunctionModel-backed app that imports and confirms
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
Worker: dispatch ctx_99d684977ea4, worktree task-233

round 2 sent: demo server 500s on GET campaign (invalid CampaignConfig), found by TASK-234
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: read-only GET /api/campaigns/{id}/orders -> OrderTicketPage (latest ticket view with base currency from its portfolio, or none; CLI commands; import_enabled/import_note; upload limits; glossary terms); draft view gains campaign members and value_at_close per row; confirm accepts per-row quantity corrections (positive, known non-skipped rows only) recorded in provenance; split_notes shared by render_ticket and build_ticket_view; glossary entries marketable-limit, limit-offset, worst-case-cash; orders fixtures, contracts.ts, routes.ts and bundle regenerated; serve_orders_demo.py (FunctionModel, seeded toy store, no key or network) for the browser reviews of TASK-234 and TASK-222. Full suite 3075 passed, 2 skipped; ruff, pyright, pnpm test/typecheck/bundle clean.

Rounds: 2 (round 1 review: one nit; round 2, found by TASK-234's worker: the demo server answered 500 on GET campaign (invalid stored CampaignConfig); fixed with a valid config via write_campaign(config=...), test_demo_serves_every_get_the_portfolio_tab_loads, curl smoke of 8 API paths all 200; nit fixed).
Verdict: ready for human review.

Open points:
1. The demo was smoke-tested with curl, not loaded in a headless browser.
2. portfolio/conftest.py fixture bodies became plain functions (toy_cost_model, toy_signal_specs, toy_evidence, ...) so the demo and make_ui_fixtures can call them.
3. import_note reuses require_credentials' message (names ANTHROPIC_API_KEY); tests expecting import_enabled script a registry.
4. Fixtures use the placeholder config path 'campaign.yaml'; orders-page-empty's campaign_id is rewritten to the fixture campaign.
5. make_ui_fixtures regenerates every fixture: churn in unrelated fixtures (timestamps, plus fixtures that were stale against the models: levels, draw, score). BUILD_INFO.json and test_web_contracts.py MINIMAL changes are required.
6. Demo no_quote row comes from a seeded feed that skips one symbol for the app's sources only.
7. Demo: `uv run python packages/alpha_nodes/tests/web/serve_orders_demo.py --port 8765 [--with-ticket]`, then http://127.0.0.1:8765/#/campaigns/campaign-toy/portfolio (the screenshot PNG path is printed at start).

Landed 2177415..2177415 on main
<!-- SECTION:FINAL_SUMMARY:END -->
