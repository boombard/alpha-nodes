---
id: TASK-103
title: M8.10 Home and Campaign pages
status: Done
assignee: []
created_date: '2026-12-05T14:30:21Z'
updated_date: '2026-12-06T13:40:55Z'
labels:
  - finance
milestone: m-8
dependencies:
  - TASK-102
  - TASK-98
references:
  - documentation/design/frontend.md
type: feature
ordinal: 99000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Home and Campaign pages of the finance app. Home lists every campaign (running, stalled, finished, aborted) and, collapsed underneath, the runs that belong to no campaign. The Campaign page has an overview (brief and config, stage funnel, shortfall, sector x country grid), the companies table with filters, a batches & runs tab and a cost & LLM calls tab, all live while the campaign runs. Spec: `documentation/design/frontend.md`, Goals 1, 2 and 6; App; milestone M8.

**Design rules:**
- Pages render what the views carry: formatted `display` strings, raw values only for sorting. No TS formatter beyond the carried `format.ts` helpers for plain numbers.
- **Home** (`#/`): campaigns table from `/api/campaigns` (`CampaignListItem`: brief purpose, strata, status chip with the `SourceNote` state, accepted / target, evaluated, cost, start time), newest first; a collapsed "Runs outside campaigns" section from `/api/runs` filtered to `campaign_id == null`. A 503 shows "store busy, retrying" (the data client handles it).
- **Campaign** (`#/campaigns/<id>`, tab in the path: `overview`, `companies`, `runs`, `cost`):
  - overview: brief and config (YAML-like key/value view of `config`), funnel (`StageCount` bars), shortfall list with reasons, stop reason, snapshot members / excluded / notes, and the sector x listing-country grid of accepted / evaluated counts (rows and columns from the table rows' `sector` and `listing_country` cells);
  - companies: MUI X DataGrid (community) of `CampaignTable` with its declared columns, the row's outcome, deciding stage, rule and reason; filter chips accepted / rejected / all drawn; quick search, column filters and sort in the URL (generic `listState`); a row opens the company page (TASK-104) with the list state carried;
  - runs: batches with their runs (stage, status, cost), each linking to `#/runs/<run_id>`;
  - cost: totals and per-run LLM cost and tokens.
- **Live:** `useLiveView` on the campaign view and the table (both refetched on a campaign change notice). Not-fetched and failed cells show their state, not blanks.
- The table's order function is the generic `orderedIds` with the campaign table's column specs (`src/pages/campaign/columns.ts`), exported for the company page's previous/next.

## Files
- Create:
  - `packages/alpha-nodes-ui/src/pages/Home.tsx`
  - `packages/alpha-nodes-ui/src/pages/campaign/`: `CampaignPage.tsx`, `Overview.tsx`, `Funnel.tsx`, `StrataGrid.tsx`, `Companies.tsx`, `Runs.tsx`, `Cost.tsx`, `columns.ts`
  - `packages/alpha-nodes-ui/tests/unit/pages/home.test.tsx`, `tests/unit/pages/campaign.test.tsx`
  - `packages/alpha-nodes-ui/fixtures/{campaigns,campaign-view,campaign-table}.json`
- Modify:
  - `packages/alpha-nodes-ui/src/App.tsx`, `src/router.ts` (home and campaign routes; the runs list moves under home), `src/pages/Runs.tsx` (removed or folded into Home)
  - `packages/alpha_nodes/tests/web/make_ui_fixtures.py`, `packages/alpha_nodes/tests/web/test_ui_fixtures.py` (the new fixtures)
  - `packages/alpha_nodes/src/alpha_nodes/web/app/index.html`, `BUILD_INFO.json` (rebuilt)

## Interfaces
Consumes: `getJson`, `useLiveView`, `orderedIds`, `listNeighbours`, `SourceChip`, generated types (TASK-102); `CampaignListItem`, `CampaignView`, `CampaignTable`, `RunListItem` (TASK-95); fixtures built with `build_campaign_view` (TASK-97) and `build_campaign_table` (TASK-98).

Produces:
```ts
// src/pages/campaign/columns.ts
export function campaignColumnSpecs(table: CampaignTable): ColumnSpec<CampaignRow>[]
export function orderedCompanyIds(table: CampaignTable, state: ListState): string[]
// src/router.ts additions
export function campaignHref(id: string, tab?: "overview" | "companies" | "runs" | "cost", list?: ListState): string
export function companyHref(campaignId: string, candidate: string, list?: ListState): string
```

## Steps
- [ ] Write the failing tests (vitest, fixtures):
  - `home.test.tsx`: campaigns listed newest first with accepted/target and cost; a stalled campaign shows "stalled"; campaign-less runs collapsed and expandable; StoreBusy shows the retry note
  - `campaign.test.tsx`: overview shows funnel counts and shortfall reasons; grid cell counts equal accepted/evaluated per sector x country; companies filter chips (accepted / rejected / all) change row counts; sort by a numeric column orders by raw values with missing last; a not-fetched cell shows "not fetched"; runs tab links to run pages; live: a change notice refetches the view and the table once
  - `orderedCompanyIds` equals the grid's row order for a filter + sort state
- [ ] Run `pnpm -C packages/alpha-nodes-ui test`. Expected: FAIL.
- [ ] Implement; regenerate fixtures; `pnpm bundle`; commit the bundle.
- [ ] Run `pnpm -C packages/alpha-nodes-ui test`, `typecheck`, `uv run pytest -q`, ruff, pyright. Expected: PASS. Check it in a browser against `alpha-nodes serve` on a store with a campaign.
- [ ] Commit: `feat(alpha-nodes-ui): home and campaign pages (TASK-<n>)`.

Out of scope: the company page (TASK-104), glossary links (TASK-105), starting or stopping campaigns (non-goal).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Home lists campaigns newest first with status, accepted/target, evaluated, cost and start, and collapsed campaign-less runs
- [x] #2 Campaign overview shows brief, config, funnel, shortfall, snapshot counts and the sector x country grid
- [x] #3 The companies tab is a DataGrid of CampaignTable with accepted/rejected/all filters and list state in the URL
- [x] #4 Batches & runs and cost tabs link runs and show LLM cost
- [x] #5 A change notice refetches the campaign view and table; not-fetched cells show their state
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_965438981daf, worktree task-103

round 1 sent: 2 findings (head 0b61df7)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-103 review summary (M8.10 Home and Campaign pages)

Worker: the Home page and the Campaign page (Overview, Companies, Runs and Cost tabs) are built on fixtures, with live refetch on change notices. All 5 ACs are covered by vitest tests. Commits: 57cef05 (failing tests and fixtures), 0b61df7 (implementation, docs, bundle) and f39a408 (round 1 fixes). Head f39a408.

Rounds: 2.
- Round 1, 2 findings, both fixed in f39a408. (1) Quick search now matches the shown display text: ColumnSpec gained an optional text function, and the grid and orderedIds share one predicate. Sort and filters stay on raw values. (2) finalStageOf(view) is exported from columns.ts, finalStage is a required argument of orderedCompanies and orderedCompanyIds, and inferFinalStage is removed. The Interfaces signature change is recorded in the frontend.md As built note.
- Round 2: no findings.

Verdict: approved by review. Worker checks: vitest 114, typecheck and lint clean, pytest 1948, ruff and pyright clean, bundle rebuilt.

Open points for the human:
- No browser check yet. Only jsdom tests ran, because the serve command (TASK-100) isn't on this branch. Do a browser check once 100 and 103 have both landed.
- Company route not parsed (owned by TASK-104). A row click lands on home until TASK-104. Route page 'runs' renamed 'home', runsHref renamed homeHref.
- TASK-104 must call orderedCompanyIds(table, state, finalStageOf(view)), because the third argument is now required.
- The Cost tab shows per-run cost only. CampaignRunView carries no tokens, so showing tokens would need a contract field.
- campaigns.json includes a synthetic stalled running campaign, built in make_ui_fixtures.py. runs.json and run-view.json weren't regenerated, to avoid timestamp churn.
- The worker also changed files outside the Files list for the runs→home rename and doc sync: frontend.md, README.md, generic/listOrder.ts, boundaries.test.ts, helpers/fixture.ts, runPages.test.tsx and router.test.ts.

Landed 179f65e..179f65e on main
<!-- SECTION:FINAL_SUMMARY:END -->
