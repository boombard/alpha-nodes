# Finance frontend (milestone 8)

Status: built (M8; designed 2026-12-05 with the user, planned the same day in TASK-93: F19-F23
and the M8 tasks). `lensgraph-ui`, `lensgraph.view` and report writing were removed in TASK-106. Supersedes design/core/artifact-store.md
"Reporting: run view" and the parked sketches TASK-23 (live run view) and TASK-65 (glossary in
the browser). Today's M8 (as-of runs and lens backtests) becomes M9. The e2e (`pnpm -C packages/alpha-nodes-ui e2e`,
TASK-107) is built; the live demo gate is run with the user (results in the TASK-107 report).

## Intent and why

M7 made campaigns real: hundreds of companies drawn, gated in stages, accepted or rejected. What
the user has to look at them with is a text report and one static report folder per batch run,
each showing lens verdicts and cites with no company context (a candidate is a ticker). The user
needs to **assess campaigns as a human, from a financial perspective**: which companies were
accepted and why, what the rejected ones looked like, whether the data behind a decision is
trustworthy, and what each number means.

So the frontend becomes a **finance app** (not a generic lens viewer): campaign first, with
company pages as drill-downs, a glossary, and live progress while a campaign runs. Writing it for
finance directly means pages say "a company page has these tabs, read from these outputs" instead
of building a generic layout/renderer registry. That keeps the code simpler.

## Goals

1. **Home**: every campaign (running, finished, aborted) with its brief, strata, status,
   accepted/target, evaluated, cost and start time; runs that belong to no campaign listed
   underneath, collapsed.
2. **Campaign page**: brief and config, stage funnel, shortfall with reasons, a sector × country
   grid (accepted / evaluated), and a sortable, filterable table of every drawn company with finance
   columns (name, sector, country, USD market cap, P/E, ROIC, momentum, …), stance, outcome and the
   deciding rule. Filters: accepted, rejected, all drawn. Secondary tabs: batches and runs, cost and
   LLM calls.
3. **Company page** (drill-down from a campaign row): a header plus tabs (user's pick, layout B).
   Header: name, ticker, venue, country, sector, currencies, key metrics, data date, business
   summary, and a verdict strip (outcome, overall stance, each lens's stance and confidence, review
   flags). Tabs: Overview, Financials (annual statements laid out like a filing), Price (price and
   value charts), Verdicts & claims (claims with cite drill-down into the other tabs), Review, Data
   (data quality and provenance). The campaign breadcrumb link and previous/next walk the campaign table's
   current order, with "12 of 87".
4. **Run page**: the existing run view (summary, plan graph, candidate pages, cite drill-down),
   carried over into the new app and reached from a campaign's batches tab or from home.
5. **Glossary**: a Glossary page (grouped by category, searchable, KaTeX maths, draft/verified
   badge) and, everywhere a metric is labelled (campaign table headers, statement line items, cited
   values, claims), a link to its entry with the entry's summary on hover.
6. **Live progress**: a running campaign shows as running on home, and its campaign page fills in
   as batches land (funnel, grid, table, counters for evaluated, accepted and cost).
7. **Served app**: `alpha-nodes serve [--store DIR]` starts a local server and opens the app.

## Non-goals (this milestone)

- **Starting, stopping, resuming or editing anything from the app.** It is a viewer (user).
- **Standalone report folders** (open from `file://`, no server). Removed (user).
- A cross-campaign company index. Campaign first: a company is reached through a campaign. A
  "where else did this company appear" search is a cheap later addition.
- Comparing campaigns side by side; backtest views (M9 and M12 have their own reports).
- Multi-user hosting or authentication. It is a local app on localhost.

## Anti-goals (failure even if it works)

- **Showing data the campaign did not see as if it had.** A company page shows what the campaign
  gathered and marks the rest "not fetched at this stage". It never fetches, never backfills from
  later runs, and never shows a blank where "not fetched" or "failed" is the truth (user; consistent
  with the no-placeholder rule). A node no stage ran may be computed by the viewer only if it is a
  deterministic calc or transform node, its inputs are frames this company's runs stored `ok`, and it
  uses the run's node params. It is marked computed by the viewer (`SectionStatus.derived`), is never
  cited (cites come from stored outputs only), and a node that ran and failed is never recomputed.
- Finance concepts leaking back into `lensgraph`.
- A second formatter or unit table in TypeScript. Values arrive formatted from Python (as RunView's
  `display` does today); the UI sorts on raw values.
- Generic pieces entangled with finance pages, so that extracting them later would be a rewrite.
- LLM text rendered as HTML (it stays text, as today).

## Constraints

- Hard rules from CLAUDE.md and overview.md stand: `lensgraph` never imports `alpha_nodes` or
  contains finance; pydantic-first; tests never hit the network or a real LLM.
- **All frontend code moves to `alpha_nodes`** (user): view models, view building, the events
  log, the server, the app. `lensgraph` keeps no view, event or server code.
- **Component-centric** (user): generic pieces live in their own modules and folders with no
  finance imports, behind small typed interfaces, so they can be pulled out into a generic package
  one day by moving them, not rewriting them. This applies to Python as well as TypeScript.
- **Python users never need Node**: the built bundle is committed into the `alpha_nodes` package,
  with a Python test that the bundle matches the UI sources (as `test_view_app.py` does today).
- **Contract drift is a test failure**: every view model the app reads has a JSON Schema and
  generated TypeScript types, with the schema-hash check pattern `RunView` uses today.
- **The server must never block or break a running campaign.** With M14 (F24) the run index and
  the source store are Postgres databases that any process reads while another writes, so the server
  reads live state straight from them and never waits or is refused (design/core/artifact-store.md,
  Run index on Postgres). The earlier DuckDB single-writer lock, the read-only opens and
  `StoreLocked` (superseded, F19) were removed in TASK-246.
- Old campaigns and runs (recorded before this milestone, with no events log) must still open,
  built from the index and blobs alone.
- MUI (and MUI X community edition only), React, TypeScript, Vite, pnpm: as the former `lensgraph-ui` used.

## Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | Turn `lensgraph-ui` into a shared component library; a finance app imports it; generic serve and events in `lensgraph` | Clean generic/finance split without plugins, but two UI packages and a library boundary to maintain |
| B | One app with domain plugins (finance registers pages, tabs, column sets) | Needs the general layout/renderer registry the user wants to avoid; finance code bundled into a lensgraph-owned build blurs the hard rule |
| **C** | **A standalone finance app; `lensgraph-ui` removed** | Quickest and simplest. Lensgraph loses its viewer, and generic UI pieces are kept generic by discipline (folders and imports), not by a package boundary |

**Chosen: C** (user). The user then also moved the Python view layer, events and server into
`alpha_nodes`, keeping things component-centric so a generic layer can be extracted later if
another domain ever needs it.

## Decisions

| # | Decision | By |
|---|---|---|
| F1 | Finance app, campaign first, company pages as drill-downs | user |
| F2 | Company page = header + tabs | user |
| F3 | Show only what the campaign gathered: stored outputs, or deterministic calc nodes the viewer re-runs on this company's stored inputs (marked as computed by the viewer); mark the rest "not fetched at this stage" | user (amended 2026-12-12) |
| F4 | View only, with live progress | user |
| F5 | No standalone report folders; a served app | user |
| F6 | Approach C: standalone finance app, `lensgraph-ui` removed | user |
| F7 | All frontend (views, events, server, app) in `alpha_nodes`; component-centric for later extraction | user |
| F8 | Lensgraph gains only a no-op observer hook (below) | Claude's call |
| F9 | Useful `lensgraph-ui` code is carried over as the new app's starting point, not rewritten | Claude's call |
| F10 | New milestone M8 "Finance frontend"; old M8 → M9; TASK-23 and TASK-65 rewritten into it | Claude's call |
| F11 | Profile data (incl. business summary) fetched by the campaign's population step counts as gathered | Claude's call |
| F12 | Glossary snapshot stored with each campaign and run, as a sidecar file (no index schema change) | Claude's call |
| F13 | A company's outputs come from the run of its last decision | Claude's call (builder check) |
| F14 | Live granularity: campaign pages update per decision and batch; company data fills in once its run finishes | Claude's call (builder check) |
| F15 | A "running" campaign with no recent activity shows as "stalled" | Claude's call (builder check) |
| F16 | `lensgraph-ui` and `lensgraph.view` are removed only after the new app reaches run-view parity | Claude's call (builder check) |
| F17 | `alpha-nodes run` is in scope (same observer, live run page) | Claude's call (builder check) |
| F18 | Only campaigns started with `alpha-nodes campaign` get an events log | Claude's call |
| F19 | (Superseded by F24.) Storage stays DuckDB for M8; nothing reads a DuckDB file another process holds; live data comes only from events logs. A transactional database (Postgres) is a later, separate milestone | user (planning, 2026-12-05) |
| F20 | An events log is a complete record: a run's log answers the run-index reads, a campaign's log the campaign reads (`RunReader` / `CampaignReader`), so each view has one builder over those protocols, fed by the index or by the log | Claude's call (planning) |
| F21 | No TypeScript reducer: the server streams change notices and the app refetches the affected view | Claude's call (planning) |
| F22 | (The read-only open is gone: F24, TASK-246.) Lensgraph also gains read-only index access and read methods (`open_read_only`, run and campaign listings, campaign rows) and the reader protocols: storage API, not frontend | Claude's call (planning) |
| F23 | Observer callbacks pass records as the index stored them (read back after the write), so log and index readers return equal records; there is no node-started event | Claude's call (planning) |
| F24 | With M14 (overview D30) the server reads the run index and source store live, including while a campaign writes; events logs stay only as the change trigger for server-sent events and as the source for campaigns and runs that have no index rows. `StoreLocked`, `StoreBusy` and its 503, the lock retries, read-only opens, the index-or-log choice and the store-busy 409 go (supersedes F19 and the DuckDB parts of F15 and F22) | user (2026-12-14, TASK-154) |

## The design

### Where things live

```
packages/
  lensgraph/                     # loses view/, report writing, `lensgraph report`; gains the observer hook
  alpha_nodes/src/alpha_nodes/
    web/                         # everything frontend in Python
      views/                     # GENERIC: run and campaign view models + builders (no finance imports)
      events/                    # GENERIC: event models, observer -> JSONL sink, tolerant reader, log readers
      finance/                   # FINANCE: CompanyView, campaign table columns, statements layout
      server/                    # FastAPI app: generic routes + finance routes, static bundle
      app/                       # committed built bundle (index.html) + BUILD_INFO.json
  alpha-nodes-ui/                # React app (pnpm)
    src/
      generic/                   # GENERIC: theme, cite drill-down, claim/verdict cards, plan graph,
                                 #   grids, live hook (change notices -> refetch), data client, glossary components
      pages/                     # FINANCE: home, campaign, company (tabs), run, glossary
```

The module names are a proposal; the builder may rename. What is fixed: generic modules and folders
import nothing from finance ones, and a test (Python: an import check like lensgraph's; TS: an
ESLint `no-restricted-imports` rule or equivalent) enforces it.

### Lensgraph: an observer hook (F8) and index reads (F22)

The executor and the campaign loop live in `lensgraph`, so `alpha_nodes` can only see progress if
lensgraph calls out. Add a no-op-by-default observer, passed into `arun` and `acampaign`: run
started (its `RunInfo`, stored config and plan graph), node finished (the `NodeResult`), run
finished (`RunInfo` and the run's `LLMCall`s); campaign started and finished (the stored
`CampaignRecord`), draws recorded, run linked (`CampaignRunLink`), decisions recorded. Each
callback fires right after the matching index write and passes what the index stored, read back
(F23), so a log of the callbacks answers the same reads as the index. There is no node-started
event: `RunView` has no "running" node status. Callbacks receive lensgraph models only; there are
no event models, sinks or files in lensgraph. Observer exceptions must not break a run (log and
continue). The `lensgraph` CLI accepts no observer; `alpha_nodes` wires one in through its own
entry points (below).

The index also gains what a viewer needs (F22): `DuckDBRunIndex.open_read_only` (superseded: removed with the DuckDB backend, TASK-246; F24), `list_runs`, `list_campaigns`,
`campaign_record`, `campaign_draws`, `campaign_decisions` and `campaign_runs`, and two read
protocols in `lensgraph.store.base`: `RunReader` (`run_info`, `run_config`, `plan_graph`,
`node_results`, `llm_calls`) and `CampaignReader` (`campaign_record`, `campaign_draws`,
`campaign_decisions`, `campaign_runs`). The run view builder reads through `RunReader` only.

### Removal from lensgraph

Remove `packages/lensgraph-ui/`, `lensgraph.view` (models, schema, build, app bundle), report
writing in `lensgraph run` and `lensgraph campaign` (`--no-report`, `report:` config), the
`lensgraph report` command, `test_view*.py`, the Playwright toy e2e, and the M5/M6 e2e tests'
report assertions. `RunView`'s generic parts (summary, plan graph, dossiers, cite resolution,
`CitedView` with `display`, `TableData`, `LineChart` as a chart value) move to
`alpha_nodes.web.views`, not deleted. `lensgraph.citations`/`lineage` (`resolve_citation`) and
`lensgraph.glossary` (`Glossary.export`) stay in lensgraph: they are core, not frontend.
core/artifact-store.md's "Reporting: run view" section is replaced by a pointer here, and overview.md D10 is updated.

**Ordering (F16):** the removal is the milestone's last step, after the new app shows a run at
parity with today's run view (summary, plan graph, candidate pages, cite drill-down). Until then
`lensgraph run` keeps writing reports, so there is never a gap with no viewer.

### How campaigns get run with events

`lensgraph campaign` writes no events (no observer). The finance entry point is the `alpha-nodes`
CLI (click, as lensgraph's; F17, F18):

- `alpha-nodes run CONFIG` and `alpha-nodes campaign CONFIG` take the same arguments and options
  as the lensgraph commands except `--no-report`. Both call the one implementation, extracted
  into public `lensgraph.cli.execute_run` / `execute_campaign` (optional `observer`; the
  lensgraph commands call them with none, so their output and exit codes are unchanged), with a
  `FinanceObserver` (the `EventSink` that also writes a glossary snapshot on `run_started` /
  `campaign_started`, F12). Output and exit codes (0, 2 config error, 3 aborted) are the
  lensgraph commands'; no static report is written (F5); the last line is
  `view: alpha-nodes serve --store <root>`.
- `alpha-nodes serve [--store DIR] [--host 127.0.0.1] [--port 8765] [--no-open]` runs
  `uvicorn.run(create_app(root), ...)` and opens the browser at the app URL once the server
  accepts connections, unless `--no-open`. The store root (`lensgraph.cli.store_root`, shared by
  both CLIs) is `--store`, else `LENSGRAPH_STORE_ROOT`, else `.lensgraph`.

`runs/*.yaml` work unchanged with either CLI; only campaigns started through `alpha-nodes` show
live progress. A campaign started through `lensgraph campaign` still appears (built from the
index, live while it runs).

### Events log (live progress)

- Append-only JSON lines per campaign and per run under the store:
  `<store>/campaigns/<id>/events.jsonl`, `<store>/runs/<run_id>/events.jsonl`. Pydantic event
  models (one per observer callback). Readable from any process while written; survives crashes.
  A campaign's runs each get their own run log.
- **Logs are complete records (F20):** `EventLogRunReader` implements `RunReader` from a run's
  log and `EventLogCampaignReader` implements `CampaignReader` from a campaign's log. Every view
  is built by one builder over those protocols plus the blob store (always readable), so a view
  built from a log and one built from the index are the same code path.
- **Invariant** (from TASK-23, restated): for a finished run or campaign, the log reader and the
  index reader return equal records, so every view built from either is equal. Tested in Python
  on a toy run, a toy campaign and the replayed finance campaign. There is no TS reducer (F21).
- **Granularity (F14, revised by F19/F20):** campaign events are per draw batch, decision batch
  and linked run; run events are per finished node, plus the run's LLM calls at its end. A
  running campaign's page, its table (finance columns of companies whose run has finished) and
  its company pages are built from the index and blobs while it runs (from the logs before M14).
  Before M14 the profile (business summary, venue, currencies) shows "unavailable while the campaign
  runs (source store in use)" until it finishes; with M14 it is read live (F24).
- **Ordering and restarts:** each event carries a per-log sequence number; the reader ignores a
  truncated final line. Restarting a campaign id discards its index rows (as today), so the
  `alpha-nodes` entry point also starts a fresh events log for it (and a run log is restarted on
  its run's start).
- **Which source wins (F15, revised by F24):** the index is authoritative for any campaign (run)
  it has a row for, running or finished; it is read live while the campaign writes. A campaign
  (run) with a log and no index row (one recorded before the index had it) is built from its log.
  A running campaign started without a log (F18) is still served from the index; the log only adds
  the live change notices. Views of finished campaigns and runs are cached by the server (keyed by
  id and finish time) to save rebuilding them, not as a fallback. If the index (or, for a log-only
  campaign, the log) shows no activity for a threshold (a named constant, 10 minutes), home shows
  "stalled (last activity <time>)" instead of "running". A hard-killed campaign never gets a
  finish row or event, so this is how it becomes visible. (Before M14 the index was read only
  when it could be opened read-only and said the campaign was not running; otherwise the log.)
- **Live updates (F21):** the server watches a running campaign's and run's logs and streams
  change notices (server-sent events: the log and its new last sequence number); the app refetches
  the affected view, throttled. Home lists campaigns from the index plus any campaign directory
  with a log and no index row.

### Views (contracts)

All pydantic, schema-hashed, TS-generated. Values reach the UI formatted (unit-aware `display`)
alongside raw values for sorting.

- **`CampaignListItem`** (home rows) and **`CampaignView`** (generic): config and brief, funnel per
  stage, per-stratum stats, shortfall, draws and decisions, run ids, cost, status. Built from a
  `CampaignReader` (index or log, F20), the snapshot blob and each linked run's `RunReader` (for
  cost). Per-stratum targets and pass rates are computed in Python with lensgraph's allocation
  functions from the snapshot, config and decisions, so running, aborted and finished campaigns
  share one path; for a finished `ok` campaign they equal the `CampaignResult` blob's (tested).
- **`CampaignTable`** (finance): one row per drawn company with the finance columns. Columns come
  from that company's run outputs where the stage that produces them ran, else the snapshot attrs
  (name, sector, countries, USD market cap and ADV from the listing screen), else "not fetched".
  The column set is one declared list in `web/finance` (metric = result model field + glossary
  term), not hand-written per page.
- **`CompanyView`** (finance), per (campaign, company):
  - **which run (F13):** the run named by the company's last `CandidateDecision` (its deepest
    stage). Lens stages are cumulative, so that run holds every lens-stage node the company went
    through, earlier stages as cache hits; a node stage's run holds only its own nodes (and their
    dependencies), so readers take each node's output from the company's deepest run that has it
    (`company_run` names the last one; `merged_results` in `web/finance/sections.py` merges across
    the company's decision runs, and `CompanyView` must use that same helper, not its own copy). A
    company drawn but not yet decided has no run yet: header from snapshot attrs only. The dossier,
    and so `overall_stance`, is the exception: it is read from the last run only, so a node-stage
    reject has no stance. Restarts discard old rows, so there is never more than one candidate
    history;
  - header: snapshot attrs, plus the profile (name, venue, currencies, business summary) read
    with the source store's read-only `query(..., as_of=<snapshot date>)`, never `ensure`, so the
    server can never fetch (F11: the population step fetched it, so it was gathered). The snapshot
    itself holds only the listing-screen attrs (name, sector, countries, exchange, USD market cap
    and ADV);
  - verdict strip: decisions for this company, the dossier's overall stance, each lens's stance and
    confidence, review flags; the stage that stopped it;
  - financials: the annual fundamentals frame from the run that fetched it, pivoted to line items ×
    fiscal years, in the reporting currency with a scale (millions), source provider and period ends,
    and the existing caveats (thin history, older-period fallbacks, `field_periods`) attached to the
    affected cells;
  - price: total return, moving averages and drawdowns from the price calc outputs (trend,
    the price nodes (momentum, price_chart, trend, volatility, drawdown) are recomputed from the stored prices when the run did not store
    them; see CompanyView, Price); valuation
    history (P/E, earnings yield) when the valuation stage ran; benchmark overlay only if a benchmark
    series exists in the run's outputs (no new fetch);
  - verdicts and claims: the run view's dossier with cites resolved, each cite also naming the
    tab and anchor where that value is shown;
  - review: the `DossierReview`;
  - data: suspect rows, FX conversions applied, providers and fetch dates for each dataset used;
  - before M14, while the source store is held by a running campaign, the profile part of the
    header has status `unavailable` with the reason (F19); the snapshot attrs still show. With M14
    the profile is read live (F24);
  - every section has a status: `ok`, `not_fetched` (with the stage that would have fetched it),
    `failed` (with the node error), or `unavailable` (data exists but its store is held by another
    process; with the reason; no longer produced after M14). Derivation: the section's source nodes are looked up in that
    run's `node_results` (failure is data, so a failed node's `NodeResult` carries its error); a
    node absent from the run is `not_fetched`, and the stage that would have run it is the first `k`
    whose stage runs it: a node stage (`Stage.nodes`) that lists the node or depends on it, or a lens stage whose
    `CampaignSpec.stage_lenses(k)` includes a lens depending on it (from the plan graph). A section sourced from a
    node a node stage computes is therefore attributed to that earlier stage, not to the first lens stage.
    Gate decisions read a partial dossier, so an early reject still has a stance from the lenses
    that ran; lenses that did not run are listed as "not run (stage k)".
- **`HoldingsDraftView`, `DraftRowView`, `HoldingsConfirmRequest`, `OrderTicketView`** (finance, TASK-225), the
  bodies of the two write routes (Server, Write actions). A draft row carries the printed name, quantity and value,
  the matched symbol with `status` (`ok`, `unmatched`, `value_mismatch`, `no_quote`), `matched_by`, `note`, the
  latest `close` and the `gap`; the draft carries the printed cash and account value, a
  `suggested_account_value` (the printed account value, else printed cash plus the holdings at the closes; None with a note when the screens print neither, as IG's never do) and `expires_at`.
  `OrderTicketView` lists the orders in placement order (`step`, symbol, side, shares, the limit level with its
  display unit, expiry, offset, sizing close, flags), skipped trades, cash left, worst-case cash, total cost,
  turnover and the ticket's other notes. `build_ticket_view(ticket, base_currency)` makes it (the ticket does not
  record its base currency; the default is `PortfolioSpec`'s) and serves the latest-ticket GET. `shortfall` holds
  the "worst case" notes and `notes` the rest (`orders.split_notes`, shared with the CLI printout), neither
  carrying the placement note. A draft row also has `value_at_close` (quantity x close in the printed value's own
  currency and unit, the figure the value check compared with; None when not compared); the draft has `members`
  (`SymbolOption`: symbol and name of the campaign's screen members, sorted) for the review's symbol picker.
  `HoldingsConfirmRequest.quantities` (`name_shown` -> corrected quantity > 0) corrects a misread quantity.
- **`OrderTicketPage`** (finance, TASK-233), at `GET /api/campaigns/{campaign_id}/orders`: the Portfolio tab's
  orders section. `ticket` is the latest stored `OrderTicketView` of that `account` or None (it may belong to an older portfolio than
  the tab's: the client compares `portfolio_id`); `commands` the CLI route (`holdings import`, then `orders`;
  `<config>` stands for the campaign YAML, which the app no longer reads); `account` the `AccountView` the import and
  confirm will use (`?account=<id or name>`, else the portfolio's account, else the store's only one; None when that is ambiguous; an unknown one is a 404; TASK-251); `import_enabled` and `import_note` whether the in-app import can run
  and the first reason it cannot (no stored portfolio for the campaign, a missing `dev` credential);
  `max_images` and `max_image_mb` the upload limits; `terms` the glossary ids of the ticket headers.
- **`BacktestListView` and `BacktestView`** (finance, TASK-267), at `GET /api/backtests` (`routes.BACKTESTS`, stored reports
  newest first: `BacktestListItem` id, config name, creation time, arm names, first and last formation date) and
  `GET /api/backtests/{backtest_id}` (`routes.BACKTEST`; an unknown id is a 404): the Backtests view, read-only (it never runs a
  backtest). `web/finance/backtests.py` reads stored `BacktestReport`s through `backtest.storage` and builds the view from the
  report's frames (`returns_frame`, `weights_frame`), not the spec; the web imports only `backtest.models` and `backtest.storage`
  (a boundary test pins it), so it carries its own copy of the biases text (a test pins it to `backtest.report`). `performance` is the
  stored `PerformanceRow`s; `nav` and `drawdown` map every arm and benchmark to (formation date, net NAV from 1.0 / NAV over its
  running peak minus 1); `holdings` maps each arm to its months, each a list of `HoldingsPosition` (symbol, weight after trading, trade,
  region, sector; a symbol sold in full shows weight 0); `notes` the report's notes; `biases` the standing biases, one cost line per
  distinct cost model and the benchmark note, always shown. UI: `#/backtests` (list) and `#/backtests/<id>` (biases block,
  performance table, NAV chart with a log-scale toggle, drawdown chart, arm picker with a month slider over that arm's holdings and trades).
- **`PortfolioView`** (finance, TASK-212), per campaign at `GET /api/campaigns/{campaign_id}/portfolio`:
  the latest stored `PortfolioResult` (design/finance/portfolio.md) formatted for the app, read from
  the `portfolios` table (`PortfolioStore`; before M14 `<store>/portfolios/<campaign>/`) and the campaign's snapshot attrs only, so the server never
  fetches. Parts: `rows` (one per held name, weight > 0: name, listing country, region, sector,
  weight, `mu` monthly and annualised, composite, contribution per signal, flags, the trade); `not_held`
  (accepted names without weight, with the reason: `no composite score`, `no returns: <why>` or
  `not chosen by the optimiser`, from the build's notes); `summary` (formation date, policy, names held,
  ex-ante volatility, cash, sector and region weights, total trade cost, turnover, binding
  constraints); `evidence` (signal, market, status measured / prior / unmeasured, IC, source, window
  end); `notes` verbatim; `terms` (column key -> glossary id for the headers). Values are `Shown`
  (`raw` + `display`). `Trade.shares` is a float (fractional listings); `shares_display` shows up to 4
  decimals, trailing zeros trimmed. Region is the snapshot's `un_region` attr (the same one the
  sector@un_region peer groups use). With no stored portfolio the route answers 200 with `PortfolioEmpty`
  (`kind: "empty"`, `command`: the CLI line that builds one), not a 404; an unknown campaign is a 404.
  Not cached: the CLI builds a portfolio after the campaign finished, so the campaign's finish time
  cannot key it. Refresh story (for the page, TASK-213): the page fetches on navigation and on an
  explicit reload; there is no live update for portfolios (a new order ticket only grows the campaign stream's `seq`, see Server, Write actions). Before M14 a campaign whose store
  was held by a running process answered 503; with M14 it is always readable (F24). The page is the campaign's Portfolio tab (App).
- **`RunView`** (generic, moved from lensgraph): a copy of `lensgraph.view.models` in
  `alpha_nodes.web.views.models` (lensgraph's stays until removal) with two additions:
  `CitedView.terms` (cited field or table column -> glossary term id) and `RunView.source`.
  Served per run, with `RunListItem` for the runs list.
- **`SourceNote`** (generic, on every view): `origin` (`index` or `log`), `live`, `stalled`
  (running with no activity for `STALL_AFTER`, 10 minutes), `last_activity` and a short `note`
  (None today), so pages can say what they are showing. With M14 (F24) `origin` is `log` only for
  a campaign or run with no index row (TASK-243 kept the field); `live` is a running thing.
- **As built** (TASK-95): models are in `web/views/models.py` (generic), `web/events/models.py`
  (`RunEvent`, `CampaignEvent`, `ChangeNotice`) and `web/finance/models.py` (`CampaignTable`,
  `CompanyView`, `SectionStatus` and the section models). `web/schema.py` is generic and its
  functions require the model list (no default, so no partial schema): `GENERIC_MODELS` there, and
  `alpha_nodes.web.finance.CONTRACT_MODELS` (generic plus finance views) with the bound `contract_schema()`, `schema_hash()` and `main()` (run with
  `python -m alpha_nodes.web.finance`; the UI's gen-types input). `web/routes.py` holds every API
  path as a constant.
- **As built** (TASK-98): `web/finance/sections.py` holds `company_run`, `merged_results` (the
  shared merge over a company's decision runs), `scoped_results`, `stage_needing` and
  `section_status`; `web/finance/table.py` holds `COLUMNS` (snapshot attrs, then `<node>.<field>`
  result model fields; label and term filled from the glossary when the builder runs) and
  `build_campaign_table`. A node column's cell is `ok` with the formatted value, or empty with the
  section-status state; a recorded output whose blob is missing, or that is not the declared result
  model, raises instead of becoming an empty cell; a column whose node no stage runs (e.g.
  `fundamental_trend` in the M7 config) stays `not_fetched` with no stage.
- **As built** (TASK-99): `web/finance/company.py` holds `build_company_view` (and `cite_anchors`),
  `statements.py` `financials_section`, `price.py` `price_section` and `profile.py` `read_profile`.
  - Outputs come from `merged_results`; the dossier, review, verdict strip and `run_id` from the last
    run only, so a node-stage reject shows its final-stage lenses as `not_run` at the stage that
    runs them (including a lens that ran in an earlier run) and its verdicts as `not_fetched` at the
    next lens stage. The strip lists `CampaignSpec.stage_lenses` of the last stage; a lens's
    `confidence` is its verdict's `coverage` (framework-computed; the verdict's `conviction` is a
    label, not a number). `stopped_at` is the last decision's stage, also for an accepted company
    ("review").
  - The profile is read by `read_profile` over an offline `build_source_store(...)` as
    of the campaign's start date; `unavailable` says "source store cannot be opened/read" or "no source
    store" (no `sources` config), `not_fetched` means the
    store holds no profile row.
  - Statements: lines are the `AnnualFundamentalsSchema` columns that carry a unit, values in
    millions and `display` the unscaled amount through `format_value` ("USD 189bn"). A cell's caveats
    are the `quality_reasons` of its period's suspect fetch rows, `<node>.<field> uses this older
    period` for a `field_periods` entry, and `<node>.<field> rests on n of N periods` on every period
    of the result's window for a `field_depth` entry (a result field has no line to attach to).
  - Price: the `price_chart` chart plus the cumulative total return (daily); facts are the scalar
    fields of `momentum`, `trend`, `volatility`, `drawdown` (and `valuation`, `valuation_change`
    when they ran), keyed `<node>.<field>`. No campaign stage runs `trend`, `volatility` or
    `drawdown` since the ranked `price_behaviour` (TASK-165/170), so the section computes them at view
    time from the stored `total_return` frame with the run config's node params
    (`record.config["nodes"]`, defaults when absent), by the node classes themselves
    (`DERIVED_NODES`, `derived_results`); a run that stored one (e.g. `trend` from
    `price_vs_fundamentals`) keeps its stored output, so cites match. `momentum` and `price_chart`
    are derived the same way (no stage runs them either), and `total_return` itself is derived from
    the stored `prices` frame when the run did not store it (`total_return_frame`). The section is
    `ok` when the `total_return` frame is stored or `prices` is; its status `derived` lists the nodes
    the viewer computed (the price tab says so, and so does each such fact's status). It is `failed`
    when a price node ran and failed (never recomputed) or a derived node raises, and `not_fetched`
    (attributed to the stage that fetches prices) when there are no stored prices. The header key
    metrics of derived nodes take the same values, so header and tab agree. Two more fact groups appear when the run has the peer
    nodes (design/finance/lenses.md, Peer ranking): `momentum_rank` (percentile, quartile, peer
    count, peer set, fallback; the ranked field's name and the note are not facts) and `risk_profile`
    (volatility and drawdown percentile, level, peer count, peer set, fallback). Their glossary entries are generic per result model (`PeerRankResult` serves every rank), so the section puts the group name in each label (`PEER_FACT_PREFIX`: "Momentum peer count", "Risk peer count"; a label already starting with it, such as "Risk level", is kept). A run without
    them keeps an `ok` price section. The valuation history is two charts (P/E, earnings
    yield) of `valuation_on` on the day each annual report became known (`period_known_dates`:
    earliest non-rejected `filed_at`, else period end + `FILING_LAG_DAYS`), so each point uses that
    year's own earnings and stays point-in-time; titles say "when each annual report became known".
    Each missing or caveated point carries a `LineChart.notes` entry: the result's `field_notes`
    text, else the plain reason (no price, no FX rate, no usable period), else a note that an older
    period was used. `LineChartView` shows the note in the tooltip and `ChartOrNote` lists
    `<date>: <note>` under the chart (also under "no values to draw"). Computed over the run's
    `prices`, `fundamentals` and `fx`; the valuation status needs those three fetch nodes as well.
  - `anchors` prefer `financials#<line>` (a `annual_fundamentals.<line>` cite), then `price#<fact
    key>`, then `overview#<key metric key>`, else `verdicts#<cited id>`.
  - Data lists the fetch nodes that ran (a failed one with its status); `fx_notes` say the rate
    applied, or that none was found.
- **Glossary**: `GlossaryExport` from `lensgraph.glossary`. At campaign/run start, the
  `alpha-nodes` entry point stores the export as a blob keyed by its `content_hash` and writes the
  hash to a sidecar file next to the events log (`<store>/campaigns/<id>/glossary.json`,
  `<store>/runs/<run_id>/glossary.json`; F12, no index schema change in lensgraph), so old
  campaigns show the definitions they ran with. The
  Glossary page shows the current glossary; links from a campaign resolve to its snapshot.
  Old campaigns without a snapshot use the current glossary, marked as such.
  - **As built** (TASK-105): routes `#/glossary[/<term>]` and `#/campaigns/<id>/glossary[/<term>]`
    (`GET /api/glossary`, `/api/campaigns/<id>/glossary`, `/api/runs/<run_id>/glossary`; the last two
    send `X-Glossary-Origin: snapshot|current`, and the campaign page notes "current glossary (this
    campaign has no snapshot)"). `src/generic/glossary/` holds `GlossaryProvider` (fetch + context by
    scope: campaign page, company page and run pages each wrap theirs; a failed load leaves it empty),
    `TermLabel` (label linked to its entry with the summary as tooltip; plain text when the term is
    null or unknown), `EntryView` and `markdown.tsx` (`react-markdown` + `remark-math` +
    `rehype-katex`, `skipHtml`, relative `<id>.md` links rewritten to glossary routes). Term links
    are on campaign table headers, facts, statement lines and cited fields/columns.
    Run pages have their own glossary page, `#/runs/<run_id>/glossary[/<term>]` (`GET
    /api/runs/<run_id>/glossary`: the run's sidecar snapshot, else the current glossary with the same
    "current glossary (this run has no snapshot)" note, 404 for an unknown run), so a term link on a
    run page opens the same snapshot its tooltip came from. A failed glossary load leaves labels as
    plain text (logged to the console); the Glossary page shows the error.

### Server

FastAPI + uvicorn (new `alpha_nodes` dependencies). Read-only JSON routes (but for the two portfolio write actions below), roughly: campaigns list,
campaign view, campaign table, company view, run list and run view, glossary (current and by
hash), SSE change-notice streams for a running campaign or run; plus the static bundle at `/`. Generic and
finance routes are separate routers. Binds to 127.0.0.1 by default. The builder fixes exact paths.

- **As built** (TASK-100): `web/server/` holds `access.py` (`StoreAccess`, `UnknownId`), `generic.py`
  (`generic_router`), `sse.py` (`change_notices`), `glossary.py` (snapshots) and `app.py` (`create_app`, the only
  module importing both routers); `web/finance/routes.py` holds `finance_router`. `StoreAccess.campaign` and
  `.run` are context managers; an unknown id raises `UnknownId` (a `KeyError`, HTTP 404). `StoreAccess(location, clock)`
  holds one pooled `PostgresRunIndex` (closed on app shutdown) and serves every view from it, running or finished
  (`SourceNote.live` is true while running); only a campaign or run with no index row is built from its log
  (`origin="log"`, `live` while the log says running). Only finished views are cached. There is no `StoreBusy`, 503,
  lock retry or cache fallback (F24, TASK-243). The SSE stream sends a notice at connect and on every growth; `seq` is the total event
  count over the watched logs minus one (a campaign watches its own log and its runs' logs); it ends after the
  main log's finish event. A campaign or run without a log has no events route (404). Run views and the
  campaign table and company routes take their glossary terms from the campaign's (run's) snapshot, else the
  current glossary. `GLOSSARY_SNAPSHOT` finds a snapshot by `content_hash` among the sidecars; the server loads
  the current glossary once at start.

- **Write actions with M14 (TASK-251; design/finance/portfolio.md, Accounts and storage).** Portfolios, tickets,
  holdings snapshots, aliases and notices are read and written through one shared `PortfolioStore` (finance tables
  in the run-index database; `PortfolioAccess` opens it on first use). The next item describes the two POST routes
  in more detail; where it differs from this one, this one wins.
  - `serve` has no `--config` and `create_app(location, *, clock=None)` takes no config: the import's sources come
    from the config stored with the campaign (`build.campaign_config`), the optimiser spec from the campaign's stored
    portfolio, and the base currency, costs and minimum trade from the account. The import answers 400 when the
    campaign has no stored portfolio.
  - The orders GET and both holdings routes take `?account=<id or name>`. Without it the account is the one the
    campaign's newest portfolio was built for (`PortfolioStore.latest_portfolio_account_id`); with no portfolio yet,
    the store's only account (several: the holdings routes answer 400 naming them). The orders GET shows the latest
    ticket saved for that account (`latest_ticket(campaign_id, account_id)`), the no-ticket state when it has none.
    A draft remembers the account it was read for: a confirm for another is a 400.
  - Confirm builds the ticket first, then calls `PortfolioStore.confirm_import`: the holdings snapshot (with the
    account value entered and the import provenance), new aliases, the ticket and a `ticket_saved` notice in one
    transaction. A failure writes nothing (the error is a 500, the draft is kept); there is no store-busy 409.
  - Account routes: `GET /api/accounts` (`list[AccountView]`) and `GET /api/accounts/{account_id}` are reads;
    `PUT /api/accounts/{account_id}` (`AccountUpdate`: name, broker, base currency, minimum trade value, cost
    model, execution spec; all fields, a replace) is the third write action. The nested models validate it: a bad
    one is a 422 and nothing is written; a name another account has is a 409. The UI's account picker and edit view
    use them (TASK-252).
  - Notices: a new `notices` row grows the campaign stream's `seq` as a line in `notices.jsonl` did. The stream
    counts the campaign's rows each poll (`sse.change_notices(notice_count=...)`), never "`seq` greater than the
    last": `notices.seq` is global and concurrent transactions can commit out of order.

- **Write actions (TASK-225), a scoped exception to the read-only server.** Only two POST routes (and, from M14, the account PUT) write or call
  out; every other route stays read-only and never fetches. The orders GET (`routes.ORDERS`, `OrderTicketPage`) is
  one of those: it reads the latest ticket and its portfolio's base currency from the store, with no fetch, no model call
  and no write; a ticket whose portfolio row is gone is a 404 naming the portfolio, the base currency never defaults. They exist at the user's request (the monthly flow:
  drop IG positions screenshots, review the parsed holdings, confirm, get the order ticket) and hold no logic of
  their own: they call the CLI's functions (`holdings_import.read_positions`, `match_positions`, `cross_check`,
  `confirm`, `save_import`; `orders.build_orders_for`, `PortfolioStore.confirm_import`).
  1. `POST /api/campaigns/{id}/holdings/import` (multipart `images`, 1 to 5 PNG or JPEG files of at most 10 MB;
     400 for a wrong count or type, 413 for a size) returns a `HoldingsDraftView` with a `draft_id`; nothing is
     written. Drafts live in the server's memory for 1 hour, images never (only their hashes).
  2. `POST /api/campaigns/{id}/holdings/confirm` (`HoldingsConfirmRequest`: `draft_id`, per-row symbol edits or
     skips, quantity corrections, account value) builds the ticket from the confirmed holdings first (a failure writes nothing), then
     stores the account's holdings snapshot (with provenance), the new aliases and the ticket in one transaction
     (`PortfolioStore.confirm_import`; the CLI's `holdings import` stores the snapshot the same way) and returns an
     `OrderTicketView`. An unknown or expired draft is a 404; rows still without a symbol a 400.
  `--offline` is not exposed. Credentials: `serve` still starts without an API key; the import
  checks the `dev` profile per request and answers 400 naming the variable. The trading day is the server clock's
  UTC date. A new ticket's notice grows the campaign stream's `ChangeNotice.seq` and an open page refetches. A stream
  that already ended on a finished campaign sees nothing: the confirming tab uses the response. Account value: IG's
  positions screen prints no cash or account value, so then no value is suggested (`suggested_account_value` None,
  a note) and confirm answers 400 unless the request sends one; the ticket is never sized on holdings alone or on
  the portfolio's own value. The confirm is atomic (see above); a failure keeps the draft, so confirm again (or run
  `alpha-nodes orders`). Uploads are checked by
  their PNG or JPEG signature, not only the declared type.

### App

React + TypeScript + MUI, hash or history routing (builder's choice; history needs the server to
serve `index.html` for app routes). Pages: Home, Campaign (with tabs), Company (header + tabs),
Run (carried-over run view: summary, plan graph, candidate), Glossary. Carried over from
`lensgraph-ui` into `src/generic/` (F9): theme and status colours, `CitedValue`, `Cites`, `Facts`,
`DataTable`, `LineChartView`, the plan graph (`graph/`, `FlowCanvas`, `CandidateGraph`), list state
in the URL and `orderedCandidateIds` (generalised to the campaign table), format helpers. Tests
come across with the code (vitest unit tests; one Playwright e2e against a served fixture store).

- **As built** (TASK-107): `pnpm -C packages/alpha-nodes-ui e2e` (not part of `pnpm test` or `uv run pytest`)
  builds a store with `packages/alpha_nodes/tests/web/make_e2e_store.py` (the replayed M7 campaign
  recorded through `FinanceObserver`, plus one toy run), serves it with `alpha-nodes serve --no-open`
  on a free port (`tests/e2e/global-setup.ts`), and runs `tests/e2e/app.spec.ts`: home, campaign
  page and filter, accepted company, price-gate reject, a cite's "show in" jump and a glossary link,
  failing on any page or console error.
- **As built** (TASK-102): `packages/alpha-nodes-ui` holds the carried generic code in `src/generic/`
  (theme, format, `CitedValue`, `Cites` (takes `RunView.cited` as a prop), `Facts`, `DataTable`,
  `LineChartView`, `graph/`, `FlowCanvas`, `CandidateGraph`, `listState`, `listOrder`, `SourceChip`,
  `data/{client,routes}.ts`, `live/useLiveView.ts`, generated `types/contracts.ts`) and the finance
  pages in `src/pages/` (`Home`, `campaign/`, `RunSummary`, `RunPlanGraph`, `RunCandidate`). `orderedIds(rows, columns,
  state, id)` is generic over the row type; the run's presets are applied by the page before it
  (`pages/runColumns.ts`), and `ListState.presets` is a plain string list. Hash routes: `#/` (home), `#/campaigns/<id>[/overview|companies|portfolio|runs|cost]`, `#/campaigns/<id>/companies/<candidate>[/financials|price|verdicts|review|data]` (company, TASK-104), `#/runs/<run_id>`, `#/runs/<run_id>/graph`, `#/runs/<run_id>/candidate/<id>`. `useLiveView`
  refetches once per notice burst (one second throttle), closes the stream when the refetched view is not
  live and reconnects with doubling backoff; `useJson` is its no-stream sibling for list pages; there is no
  store-busy state (F24; the server never answers 503 for a busy store). The generic boundary is an ESLint `no-restricted-imports` rule
  (`pnpm lint`, and a vitest test that runs ESLint on `src/generic`). `pnpm gen:types` writes `contracts.ts`
  from `python -m alpha_nodes.web.finance` with the schema hash on line 1. Vitest fixtures are
  `fixtures/{routes,runs,run-view}.json`, written by `tests/web/make_ui_fixtures.py`. The committed bundle is
  `alpha_nodes/web/app/index.html` + `BUILD_INFO.json`, checked by `tests/web/test_web_app.py`. TypeScript is
  pinned to 6.0 until typescript-eslint supports 7.

### Demo gate

1. `uv run alpha-nodes serve` opens the app; home lists past campaigns, including one recorded
   before this milestone, which opens correctly.
2. Start a campaign with `alpha-nodes campaign runs/<universe>.yaml`; watch it fill in live on
   home and on its campaign page.
3. Open an accepted company: header with business summary, statements, charts, claims.
4. Open a company rejected at the price gate: header and Price tab filled, Financials marked
   "not fetched at this stage (rejected at stage 1, price_behaviour)".
5. Follow a claim to its cited number on another tab; follow a metric label to its glossary entry.

## Left to the builder

- Exact module, route and component names; the event model fields beyond those listed.
- Hash vs history routing; how the app reconnects SSE after a server restart.
- How the index is read safely during a running campaign (read-only connect with retry, or a
  short-lived copy), as long as the campaign is never blocked. Settled by F24 with M14: Postgres
  reads never block the writer.
- The exact finance column list and statement line-item order (from existing result models and
  `AnnualFundamentalsSchema`; glossary terms give the labels).
- Chart details (ECharts, tree-shaken, SVG renderer; `generic/EChart.tsx` registers the chart types).
- Task breakdown and ordering beyond F16 (rolling-wave: the milestone plan task details it).
- The stalled-activity threshold value.
- **As built** (TASK-103): `Home` lists campaigns newest first (status chip with the `SourceNote`
  state, accepted / target, evaluated, cost, start) over a collapsed "Runs outside campaigns"
  section that fetches `/api/runs` only when opened. The campaign page loads the view and the table
  with `useLiveView` each (two streams on the campaign's events path, each refetched per notice burst);
  its tabs are in the path and the companies tab's list state (preset chip `accepted` / `rejected`,
  quick search, column filters, sort) is in the hash query. Accepted means the last decision is a pass
  at the final stage (`review` if the config has one, else `acceptance`), as in `CampaignView.accepted`.
  `pages/campaign/columns.ts` has the column specs, `finalStageOf(view)` and
  `orderedCompanyIds(table, state, finalStage)`, which the company page (TASK-104) uses for Previous/Next
  with `finalStageOf(view)` (the third argument is required, which changes the task's Interfaces signature:
  the table alone cannot tell a campaign with a review step but no review decision yet); `companyHref` is defined, the company route is
  parsed by TASK-104. Quick search matches the shown text (the carried `display`, or the status text such as "not fetched"; plain
  columns their text) through `ColumnSpec.text`; sort and filters stay on raw values, and the grid and
  Previous/Next share `orderedRows`. The cost tab shows per-run cost only: `CampaignRunView` carries no token counts.
- **As built** (TASK-213): the campaign page's **Portfolio tab** (after Companies; `#/campaigns/<id>/portfolio`,
  `pages/campaign/Portfolio.tsx`) fetches `PortfolioView` once on opening the tab with `useJson`
  (no live updates; leave and re-enter the tab to refresh). It shows summary facts (formation date,
  policy, names, ex-ante volatility, cash, account value, trade cost, turnover, binding constraints),
  a horizontal bar chart of weights coloured by sector, sector and region weight bars, the Holdings
  grid (one signed contribution column per signal; flags as chips, `prior_used` filled and linking to
  the glossary entry `information-coefficient-prior` (`terms.prior`); the symbol opens the company page), the Trade list with a "Copy trades"
  button (text lines `side, shares, symbol`, `shares_display`, for manual entry at the broker). The Trade list reads
  `PortfolioView.trades`, every stored order in stored order (sells first), not the Holdings rows: a holding with no
  target weight has no row but its full sell is listed, as `sell (exit)`, and copied. Then the
  accepted names not held with reasons, the evidence grid and the notes. `PortfolioEmpty` shows the
  build command with a copy button. `EChart` registers the bar chart type.
- **As built** (TASK-234): the Portfolio tab's **Orders** section (`pages/campaign/Orders.tsx`, `OrderTicket.tsx`)
  sits after the summary facts and renders only when a portfolio is stored (with `PortfolioEmpty`, no orders request
  is made). It fetches `OrderTicketPage` once when the tab mounts (`useJson`; no event-stream subscription, a ticket
  built with the CLI shows on the next visit). A ticket shows the trading day, account value, cash left, worst-case
  cash, cost and turnover, a warning for `shortfall`, the placement note, the Orders grid (step order, sorting off;
  side chip, company link, shares and level each with a copy icon, offset, close, expiry, flags; the level, offset and
  worst-case-cash headers link to the glossary through `terms`), then "Not traded" and the notes. `levelText` copies
  the level without unit and thousands separators ("1,234.50 GBp" -> "1234.50"). A ticket whose `portfolio_id` differs
  from the tab's summary shows an info alert naming both ids. With no ticket the section shows the CLI commands
  (`page.commands`, each with a copy button named "Copy command: <command>") and no table. `CopyButton`, `CopyIconButton` and `CommandLine` live in
  `pages/shared/CopyButton.tsx`. `Orders` loads the page and hands it to an inner component that keeps the shown `ticket` in `useState`, seeded from `page.ticket`; a confirm replaces it with the ticket from the POST response (no refetch).
- **As built** (TASK-222): the import flow (`HoldingsImport.tsx`, `DraftReview.tsx`; `postJson`/`postForm`/`ApiError` in
  `generic/data/client.ts`). States: `idle` -> `staged` (file list; nothing is posted) -> `reading` (progress bar, the
  paid read starts only on "Read N screenshots") -> `review` -> `confirming` -> `idle` (snackbar, `onTicket`). The client
  checks count, type and size against `OrderTicketPage.max_images` / `max_image_mb`. The review is a plain MUI `Table`
  (inputs fight DataGrid keyboard handling): a freeSolo `Autocomplete` over `HoldingsDraftView.members` (a typed non-member
  symbol is accepted upper-cased), a quantity field ("edited" chip), a skip switch (tooltip: the ticket will treat the
  position as not held) and a status chip with the note. The account value input is prefilled only from
  `suggested_account_value.raw`; Accept needs every row resolved or skipped and an amount > 0. `value_mismatch` / `no_quote`
  rows are named above Accept but do not block it. Errors show the server's `detail` and keep the review for a retry (there is no store-busy 409, TASK-251);
  a 404 on confirm resets to the drop zone ("draft expired"). Import disabled: the drop zone is disabled, `import_note` and
  the CLI commands show. Confirm builds its body with `confirmBody` (one edit per changed symbol, `null` for a skip,
  only changed quantities).
- **As built** (TASK-252): accounts in the Portfolio tab's orders section. `AccountPicker.tsx` is a select over
  `GET /api/accounts` (by name) that defaults to the account the orders page reports (`OrderTicketPage.account`) and, on a
  pick, refetches the orders with `?account=<id>`; the import and confirm posts carry the same `?account=`. Its "Edit
  account" button opens `AccountEdit.tsx`, a dialog form over `AccountUpdate`: base currency, minimum trade, FX bps, a
  row per listing country (buy bps, sell bps, flat fee, fractional) with "Add country", and the execution fields
  (range window and multiple, min and max offset bps). Name, broker, the cost `source` and `expiry` pass through. Numbers are
  edited as text; a text that is not a number is a field error and blocks Save, which is also disabled until something
  changes. Save PUTs the whole account (`putJson`); a 422's `loc` becomes the field's message (`ApiError.fields`, keyed by
  the path below `body`, e.g. `cost.buy_bps.GB`), any other error (400, 409) shows the server's `detail` on the form.
  A saved account replaces its copy in the picker without a refetch. Creating or deleting accounts stays CLI only.
- **As built** (TASK-104): `pages/company/` holds `CompanyPage` (live `CompanyView`, the campaign table kept
  live for the order, the campaign view fetched once for `finalStageOf`), `Header` (attrs, profile facts or the
  profile's status text, key metrics, data date, business summary as plain text), `VerdictStrip` (also the shared
  `Gate`, which shows a section's `statusText` instead of an empty table or chart, and `Anchored`), `status.ts`
  (`statusText`), and one component per tab. The route is `#/campaigns/<id>/companies/<candidate>[/<tab>]?<list
  state>`; overview is the default tab and has no path segment (`companyHref(campaignId, candidate, list, tab)`).
  Previous / Next / "k of n" use `orderedCompanyIds(table, list, finalStageOf(view))`. Anchors
  (`<tab>#<anchor>`) become DOM ids `<tab>-<anchor>`: a claim's "show in <tab>" action sets the highlight id, switches
  tab through the hash and scrolls to it; key metrics are in the header, so `overview#` anchors highlight there. A
  `not_fetched` section whose company is not rejected yet says "Not fetched yet (<lenses or stage> at <stage>)".
  The statement is a plain MUI table (rows need ids), not a DataGrid.
  Round 4 (revised 2026-12-12, see Charts below): a chart with no series value is replaced by a note ("no values to draw"),
  never axes alone; price and valuation fact labels are the glossary entry's name when the entry covers only that
  field, else the field humanised with abbreviations (P/E, MA, FX); the header shows each attribute once (snapshot
  attributes a profile fact already shows are dropped); `FinancialsSection.notes` no longer repeats the currency and scale.
  Round 7 (revised 2026-12-12): the header above the tabs is the same on every tab (name, ticker, one line of
  exchange and trading / reporting currencies, the verdict strip); the details (attributes, profile facts, key
  metrics, data date, business summary) are the top of the Overview tab, below the tab bar. The verdict strip stays on every tab. Key metrics exist only in the full header, so an `overview#<key>` cite's "show in Overview"
  action switches to Overview and highlights the metric there.
  Round 7 addendum: key metrics that no stage of the campaign uses (`not_fetched` with no stage) are not shown;
  those that explain a rejection ("Not fetched at this stage ...") stay. The business summary is clamped to three
  lines with a Show more / Show less toggle (plain text). The verdict strip is a headline (outcome chip and one
  sentence, "Passed at review: ..." / "Rejected at stage[1] by metric_gate: ...", a rule equal to its stage said
  once), one row per lens (stance and confidence, or "not run (stage[k])"; lens ids, as the view carries no
  display names) and two facts (overall stance, review flag count). The Overview tab lists section statuses only.
  The scripted reviewer in `tests/m7_replay.py` returns a two-sentence summary with one cited fit and one cited gap
  point, so the Review tab fixture is realistic.

**Company page layout** (2026-12-12): top to bottom, the app bar (breadcrumb `alpha-nodes › Campaign <id> ›
<company>`, whose campaign link is the way back and keeps the list state; Previous / Next icon buttons with "k of n";
source chip; Glossary), the company header with verdict strip, the tabs, then the tab's content. List navigation,
identity and page navigation each sit in their own place, and the tabs sit directly above their content.

**Charts** (2026-12-12): a line chart with more than 40 points gets a zoom / scan bar (and wheel / drag zoom in the
plot); a series with few values draws a marker on each, and a lone value is drawn as a point, not refused. A chart is
replaced by a note only when no series has any value. Long single-line facts on the lens cards (input sufficiency,
components, provenance) are cut with an ellipsis and show in full in a tooltip, so card rows stay shallow.
