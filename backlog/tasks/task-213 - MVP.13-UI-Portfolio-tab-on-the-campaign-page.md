---
id: TASK-213
title: 'MVP.13 UI: Portfolio tab on the campaign page'
status: Done
assignee: []
created_date: '2026-12-12T05:21:11Z'
updated_date: '2026-12-13T03:58:24Z'
labels:
  - ui
  - web
milestone: m-16
dependencies:
  - TASK-212
ordinal: 207000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16. A **Portfolio tab** on the campaign page of the finance app, showing the `PortfolioView`. Follows design/frontend.md (App) and the existing campaign page (`packages/alpha-nodes-ui/src/pages/campaign/`): MUI, `DataTable`, ECharts via `generic/EChart.tsx`, glossary links on headers, no placeholder data.

## Decisions taken in planning
- Tab order: after Companies. URL state like the other tabs.
- Top: summary facts (formation date, policy, names, ex-ante volatility, cash, total cost, turnover, binding constraints), then a horizontal bar chart of weights coloured by sector, and sector and region weight bars.
- Holdings table: the `PortfolioRow` columns; contributions per signal as small signed numbers; flags as chips (a `prior` chip is visually distinct and explained by its glossary entry); a row links to the company page.
- Trade list table (copyable: a button copies "side, shares, symbol" lines as text for manual entry at the broker).
- Accepted-but-not-held list with reasons; evidence table; notes.
- Empty state shows the build command from `PortfolioEmpty`, copyable.

## Files
- Create: `packages/alpha-nodes-ui/src/pages/campaign/Portfolio.tsx` (and small subcomponents beside it if needed), its test file in the package's test layout
- Modify: `packages/alpha-nodes-ui/src/pages/campaign/CampaignPage.tsx` (tab), the data hook/API client module the other campaign tabs use, the committed bundle in `packages/alpha_nodes/src/alpha_nodes/web/app` (rebuild), `documentation/design/frontend.md` (App: the tab)

## Interfaces
- Consumes: the generated TS types for `PortfolioView` / `PortfolioEmpty` and `GET /api/campaigns/{campaign_id}/portfolio` (previous task), the UI fixture from `make_ui_fixtures.py`.

## Steps
1. Read design/frontend.md (App), CampaignPage.tsx, Companies.tsx, generic/EChart.tsx, DataTable.tsx.
2. Tests first (vitest, fixture-driven): renders summary and holdings from the fixture; prior chip shown for a prior-flagged row; trade copy button produces the expected text; empty state shows the command; row link goes to the company page.
3. Implement; `pnpm -C packages/alpha-nodes-ui test`, `typecheck`, `bundle`; the Python bundle-freshness test passes.
4. Browser check against the e2e store with a built toy portfolio (`uv run alpha-nodes serve`); attach screenshots of the tab (with data and empty) to the worker report.
5. frontend.md App section.
6. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
Editing weights or holdings in the app; building a portfolio from the app; charts of history (M13).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The campaign page has a Portfolio tab with summary, weight chart, holdings, trade list, evidence and notes
- [x] #2 Prior-based contributions are visibly flagged; the trade list copies as text; empty state shows the command
- [x] #3 pnpm test, typecheck and bundle pass; bundle committed; screenshots in the worker report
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
Worker: dispatch ctx_d3b33356d05f, worktree task-213

round 1 sent: 3 findings

round 2 sent: 1 finding (sector palette wraps after 6)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-213 summary (coordinator)

Worker summary: a Portfolio tab on the campaign page, after Companies. It shows summary facts, a names weight chart (one stacked series per sector, with a legend), sector and region weight bars, holdings (rows link to the company page; flags as chips, with the prior chip distinct and linking to glossary information-coefficient-prior), the trade list with a copy button (side, shares_display, symbol lines), not-held names with reasons, evidence and notes. The empty state shows the copyable build command. Data is fetched when the tab mounts (navigation or browser reload), with no live update; a busy store shows "Store busy, retrying".

Rounds: 3. Round 1 had 3 findings (prior glossary id via the view's terms map, readable sector colours with shared map and legend, docstring); round 2 had 1 (palette wrapped after 6 colours: now a fixed 12-colour sector palette with golden-angle hues beyond). All fixed. Restacked onto main after TASK-212 landed.
Checks: pnpm test 180 passed; typecheck and eslint clean; bundle rebuilt; pytest -m '' 2885 passed, 1 skipped; ruff and pyright clean.
Verdict: good.

Screenshots (from hand-built fixture stores, not a real campaign build): /private/tmp/claude-501/-Users-guy-orca-workspaces-alpha-nodes-task-213/ea9fa868-1946-476e-8535-fabc5ec55797/scratchpad/portfolio-multi.png (three sectors; taken before the 12-colour palette), portfolio-data.png, portfolio-empty.png.

Open points / rulings:
- The sector palette is fixed hex mid-tones rather than the theme palette; check it reads well in dark mode in the browser.
- Region bars are neutral grey, so they don't read as sectors.
- The signal contribution column headers are plain signal ids (no glossary link), by coordinator ruling.
- Files outside the list: EChart.tsx (BarChart registration), routes.ts, router.ts, test helpers, the bundle, generated contracts.ts and fixtures, and web/finance terms (the one `prior` key).

Landed 3392af0..3392af0 on main
<!-- SECTION:FINAL_SUMMARY:END -->
