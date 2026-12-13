---
id: TASK-212
title: MVP.12 PortfolioView and route for the finance app
status: Done
assignee: []
created_date: '2026-12-12T05:21:10Z'
updated_date: '2026-12-13T03:48:12Z'
labels:
  - finance
  - web
milestone: m-16
dependencies:
  - TASK-211
ordinal: 206000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16. A read-only **`PortfolioView`** for the finance app: the latest stored `PortfolioResult` of a campaign, formatted for the UI, and its route. Follows design/frontend.md (Views: pydantic, schema-hashed, TS-generated; values formatted with raw values alongside; the server never fetches).

## Decisions taken in planning
- One row per held name (weight > 0): symbol, name, listing country, region, sector, weight, `mu` (annualised for display), composite, contribution per signal, flags (`prior_used`, `no_rank:*`, `ic_unmeasured:*`), the trade (side, shares, value, cost) if any. Accepted-but-not-held names in a second list with the reason (dropped: no composite / no returns / not chosen by the optimiser).
- Summary: formation date, policy, names held, ex-ante volatility, cash, sector weights, region weights, total trade cost and turnover, binding constraints.
- Evidence table: signal, market, status (measured / prior / unmeasured), IC, source, window end. Notes verbatim (survivorship, priors).
- No portfolio yet: a typed empty state carrying the CLI command to build one (`alpha-nodes portfolio <config> --campaign <id>`), not a 404.
- Glossary terms link from column headers (the contracts' entries).

## Files
- Create: `packages/alpha_nodes/src/alpha_nodes/web/finance/portfolio.py`, `packages/alpha_nodes/tests/web/test_finance_portfolio.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/web/finance/models.py` (view models), `packages/alpha_nodes/src/alpha_nodes/web/finance/routes.py` (route), `packages/alpha_nodes/src/alpha_nodes/web/routes.py` (`PORTFOLIO` path), `packages/alpha_nodes/src/alpha_nodes/web/schema.py` and the generated TS types/schema hash as the existing views do, `packages/alpha_nodes/tests/web/make_ui_fixtures.py` (a portfolio fixture for the UI tests), `documentation/design/frontend.md` (Views: PortfolioView)

## Interfaces
- Produces: `PortfolioView`, `PortfolioRow`, `PortfolioSummary`, `EvidenceRow`, `PortfolioEmpty` (view models); `build_portfolio_view(campaign_id: str, store_root: Path, campaigns: CampaignReader) -> PortfolioView | PortfolioEmpty`; `GET /api/campaigns/{campaign_id}/portfolio` (exact path following `routes.py` conventions).
- Consumes: `latest_portfolio` (build task), the campaign snapshot attrs for names/regions, the server's cache and change notices as the other finance routes use them.

## Steps
1. Read design/frontend.md (Views, Server), web/finance/table.py and routes.py for conventions.
2. Tests first: `test_portfolio_view_rows_and_summary`, `test_not_held_accepted_names_listed_with_reason`, `test_evidence_rows_show_prior_status`, `test_empty_state_has_build_command`, `test_route_returns_view_and_empty`, `test_view_contract_schema_hash_updated` (the existing contracts test pattern), `test_server_never_fetches_for_portfolio`.
3. Implement; regenerate the schema/TS types the way the repo does.
4. frontend.md Views section.
5. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
The UI page (next task); building a portfolio from the app (CLI only in the MVP).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 PortfolioView gives held rows, not-held accepted names with reasons, summary, evidence and notes from the latest stored portfolio
- [x] #2 No portfolio gives a typed empty state with the build command
- [x] #3 Route, schema and generated TS types updated; the server never fetches; frontend.md Views updated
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
Worker: dispatch ctx_08ecc2450ba0, worktree task-212

round 1 sent: 5 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-212 summary (coordinator)

Worker summary: PortfolioView and the route GET /api/campaigns/{campaign_id}/portfolio. The view reads the campaign's latest stored portfolio and shows held rows (symbol, name, country, region from the snapshot `un_region` attr, sector, weight, monthly mu, composite, per-signal contributions, flags, the trade with fractional-aware shares_display) and accepted-but-not-held names with a reason. The summary covers formation date, policy, ex-ante volatility, cash, sector and region weights, costs, turnover and binding constraints, plus evidence rows showing prior status. With no portfolio, the empty state (kind=empty) shows the build command; an unknown campaign gives 404. There is a glossary terms map. The server never fetches. Contract schema, contracts.ts, UI fixtures and BUILD_INFO are regenerated.

Rounds: 2. Round 1 had 5 findings (region from un_region, shared note constants pinning the build/view coupling, the refresh story in frontend.md, a docstring wrap, mu_monthly as Shown); all fixed. Checks: pytest -m '' 2885 passed, 1 skipped; ruff, pyright and the UI typecheck clean.
Verdict: good.

Open points / rulings:
- The note constants (DROPPED_NOTE, NO_COMPOSITE_WHY, NO_RETURNS_GAPS_WHY) live in portfolio/models.py, since importing build.py from the web layer would pull in alpha_nodes.evaluation and break test_boundary. build.py's note text is unchanged.
- The portfolio route is not cached and emits no change notice (a portfolio can be built after the campaign finished). The UI fetches on navigation and explicit reload; a campaign held by a running store gives 503 with no cached fallback. TASK-213 builds on this.
- Files outside the list: generated contracts.ts, fixtures, BUILD_INFO.json, web/finance/__init__.py, test_web_contracts.py, test_ui_fixtures.py, and the constants in portfolio/models.py and build.py.

Landed cca4821..cca4821 on main
<!-- SECTION:FINAL_SUMMARY:END -->
