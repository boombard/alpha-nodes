# Finance frontend (milestone 8)

Status: designed 2026-12-05 (brainstorm with the user). Not built. Supersedes core.md
"Reporting: run view" and the parked sketches TASK-23 (live run view) and TASK-65 (glossary in
the browser). Today's M8 (as-of runs and lens backtests) becomes M9.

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
   (data quality and provenance). "Back to campaign" and previous/next walk the campaign table's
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
- Comparing campaigns side by side; backtest views (M9 has its own report).
- Multi-user hosting or authentication. It is a local app on localhost.

## Anti-goals (failure even if it works)

- **Showing data the campaign did not see as if it had.** A company page shows what the campaign
  gathered and marks the rest "not fetched at this stage". It never fetches, never backfills from
  later runs, and never shows a blank where "not fetched" or "failed" is the truth (user; consistent
  with the no-placeholder rule).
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
- **DuckDB has one writer process.** The campaign loop holds `index.duckdb` only briefly between
  runs, and `arun` holds it for a run's duration. The server must never block or break a running
  campaign. Live data comes from an append-only events log; anything read from the index must
  tolerate the lock (open briefly, read-only, retry).
- Old campaigns and runs (recorded before this milestone, with no events log) must still open,
  built from the index and blobs alone.
- MUI (and MUI X community edition only), React, TypeScript, Vite, pnpm: as `lensgraph-ui` today.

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
| F3 | Show only what the campaign gathered; mark the rest "not fetched at this stage" | user |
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

## The design

### Where things live

```
packages/
  lensgraph/                     # loses view/, report writing, `lensgraph report`; gains the observer hook
  alpha_nodes/src/alpha_nodes/
    web/                         # everything frontend in Python
      views/                     # GENERIC: run and campaign view models + builders (no finance imports)
      events/                    # GENERIC: event models, observer -> JSONL sink, reader/reducer
      finance/                   # FINANCE: CompanyView, campaign table columns, statements layout
      server/                    # FastAPI app: generic routes + finance routes, static bundle
      app/                       # committed built bundle (index.html) + BUILD_INFO.json
  alpha-nodes-ui/                # React app (pnpm)
    src/
      generic/                   # GENERIC: theme, cite drill-down, claim/verdict cards, plan graph,
                                 #   grids, live store + reducer, data client, glossary components
      pages/                     # FINANCE: home, campaign, company (tabs), run, glossary
```

The module names are a proposal; the builder may rename. What is fixed: generic modules and folders
import nothing from finance ones, and a test (Python: an import check like lensgraph's; TS: an
ESLint `no-restricted-imports` rule or equivalent) enforces it.

### Lensgraph: the only addition is an observer hook (F8)

The executor and the campaign loop live in `lensgraph`, so `alpha_nodes` can only see progress if
lensgraph calls out. Add a no-op-by-default observer protocol, passed into `arun` and `acampaign`:
run started (with the plan graph), node started and finished (with the `NodeResult`), run finished;
campaign started (with config and snapshot hash), batch drawn, decision made, batch finished,
campaign finished. Callbacks receive existing lensgraph models only; there are no event models,
sinks or files in lensgraph. Observer exceptions must not break a run (log and continue). The
`lensgraph` CLI accepts no observer; `alpha_nodes` wires one in through its own entry points (below).

### Removal from lensgraph

Remove `packages/lensgraph-ui/`, `lensgraph.view` (models, schema, build, app bundle), report
writing in `lensgraph run` and `lensgraph campaign` (`--no-report`, `report:` config), the
`lensgraph report` command, `test_view*.py`, the Playwright toy e2e, and the M5/M6 e2e tests'
report assertions. `RunView`'s generic parts (summary, plan graph, dossiers, cite resolution,
`CitedView` with `display`, `TableData`, `LineChart` as a chart value) move to
`alpha_nodes.web.views`, not deleted. `lensgraph.citations`/`lineage` (`resolve_citation`) and
`lensgraph.glossary` (`Glossary.export`) stay in lensgraph: they are core, not frontend. core.md's
"Reporting: run view" section is replaced by a pointer here, and overview.md D10 is updated.

**Ordering (F16):** the removal is the milestone's last step, after the new app shows a run at
parity with today's run view (summary, plan graph, candidate pages, cite drill-down). Until then
`lensgraph run` keeps writing reports, so there is never a gap with no viewer.

### How campaigns get run with events

`lensgraph campaign` writes no events (no observer). The finance entry point is an `alpha-nodes`
CLI (click, as lensgraph's) with `serve`, `campaign` and `run` commands (F17); `campaign` and
`run` call `acampaign` / `arun` with the events observer, then do what the lensgraph commands do. `runs/*.yaml` work
unchanged with either CLI; only campaigns started through `alpha-nodes` show live progress.
A campaign started through `lensgraph campaign` still appears (built from the index once it
finishes, and as "running, no live data" while it runs).

### Events log (live progress)

- Append-only JSON lines per campaign and per run under the store:
  `<store>/campaigns/<id>/events.jsonl`, `<store>/runs/<run_id>/events.jsonl`. Pydantic event
  models with generated TS types. Readable from any process while written; survives crashes.
- **Invariant** (from TASK-23): folding all of a campaign's (run's) events over an empty view gives
  exactly the view built from the index and blobs after it finishes. Tested in Python; the TS
  reducer is tested against the same fixtures. For a campaign the invariant covers `CampaignView`
  (funnel, strata, shortfall, draws, decisions, cost), not `CampaignTable` or `CompanyView`.
- **Granularity (F14):** campaign events are per draw, decision and batch; run events are per node
  (so a running run's plan graph colours in). Observer callbacks pass only existing lensgraph
  models, so finance columns and company pages are not built from events: a company's table row
  shows its snapshot attrs and decisions as they arrive, and its finance columns and company page
  fill in from the index once its run has finished (the campaign loop releases the index between
  runs).
- **Ordering and restarts:** each event carries a per-log sequence number; the reader ignores a
  truncated final line. Restarting a campaign id discards its index rows (as today), so the
  `alpha-nodes` entry point also starts a fresh events log for it.
- **Which source wins (F15):** the index's campaign status is authoritative once it is not
  `running`; then the view is built from the index and the log is not read. While the index says
  `running`, the view comes from the log (or from the index alone if there is no log, F18). If the
  log (or, without a log, the index) shows no activity for a threshold (a named constant, e.g. 10
  minutes), home shows "stalled (last activity <time>)" instead of "running". A crashed campaign
  never gets a `finish_campaign` row, so this is how it becomes visible.
- The server streams new events as server-sent events; the app's store applies them with the
  reducer.

### Views (contracts)

All pydantic, schema-hashed, TS-generated. Values reach the UI formatted (unit-aware `display`)
alongside raw values for sorting.

- **`CampaignListItem`** (home rows) and **`CampaignView`** (generic): config and brief, funnel per
  stage, per-stratum stats, shortfall, draws and decisions, run ids, cost, status. Built from the
  `campaigns*` tables and the `CampaignResult` blob; for a running campaign, from events.
- **`CampaignTable`** (finance): one row per drawn company with the finance columns. Columns come
  from that company's run outputs where the stage that produces them ran, else the snapshot attrs
  (name, sector, countries, USD market cap and ADV from the listing screen), else "not fetched".
  The column set is one declared list in `web/finance` (metric = result model field + glossary
  term), not hand-written per page.
- **`CompanyView`** (finance), per (campaign, company):
  - **which run (F13):** the run named by the company's last `CandidateDecision` (its deepest
    stage). Stages are cumulative, so that run holds every node the company went through, earlier
    stages as cache hits. A company drawn but not yet decided has no run yet: header from snapshot
    attrs only. Restarts discard old rows, so there is never more than one candidate history;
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
  - price: total return, moving averages and drawdowns from the price calc outputs; valuation
    history (P/E, earnings yield) when the valuation stage ran; benchmark overlay only if a benchmark
    series exists in the run's outputs (no new fetch);
  - verdicts and claims: the run view's dossier with cites resolved, each cite also naming the
    tab and anchor where that value is shown;
  - review: the `DossierReview`;
  - data: suspect rows, FX conversions applied, providers and fetch dates for each dataset used;
  - every section has a status: `ok`, `not_fetched` (with the stage that would have fetched it),
    or `failed` (with the node error). Derivation: the section's source nodes are looked up in that
    run's `node_results` (failure is data, so a failed node's `NodeResult` carries its error); a
    node absent from the run is `not_fetched`, and the stage that would have run it is the first `k`
    whose `CampaignSpec.stage_lenses(k)` includes a lens depending on it (from the plan graph).
    Gate decisions read a partial dossier, so an early reject still has a stance from the lenses
    that ran; lenses that did not run are listed as "not run (stage k)".
- **`RunView`** (generic, moved from lensgraph): unchanged contract, served per run.
- **Glossary**: `GlossaryExport` from `lensgraph.glossary`. At campaign/run start, the
  `alpha-nodes` entry point stores the export as a blob keyed by its `content_hash` and writes the
  hash to a sidecar file next to the events log (`<store>/campaigns/<id>/glossary.json`,
  `<store>/runs/<run_id>/glossary.json`; F12, no index schema change in lensgraph), so old
  campaigns show the definitions they ran with. The
  Glossary page shows the current glossary; links from a campaign resolve to its snapshot.
  Old campaigns without a snapshot use the current glossary, marked as such.

### Server

FastAPI + uvicorn (new `alpha_nodes` dependencies). Read-only JSON routes, roughly: campaigns list,
campaign view, campaign table, company view, run list and run view, glossary (current and by
hash), SSE event streams for a running campaign or run; plus the static bundle at `/`. Generic and
finance routes are separate routers. Binds to 127.0.0.1 by default. The builder fixes exact paths.

### App

React + TypeScript + MUI, hash or history routing (builder's choice; history needs the server to
serve `index.html` for app routes). Pages: Home, Campaign (with tabs), Company (header + tabs),
Run (carried-over run view: summary, plan graph, candidate), Glossary. Carried over from
`lensgraph-ui` into `src/generic/` (F9): theme and status colours, `CitedValue`, `Cites`, `Facts`,
`DataTable`, `LineChartView`, the plan graph (`graph/`, `FlowCanvas`, `CandidateGraph`), list state
in the URL and `orderedCandidateIds` (generalised to the campaign table), format helpers. Tests
come across with the code (vitest unit tests; one Playwright e2e against a served fixture store).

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
  short-lived copy), as long as the campaign is never blocked.
- The exact finance column list and statement line-item order (from existing result models and
  `AnnualFundamentalsSchema`; glossary terms give the labels).
- Chart details (MUI X Charts as today).
- Task breakdown and ordering beyond F16 (rolling-wave: the milestone plan task details it).
- The stalled-activity threshold value.
