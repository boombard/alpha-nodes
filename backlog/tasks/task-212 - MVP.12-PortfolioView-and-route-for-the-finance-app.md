---
id: TASK-212
title: MVP.12 PortfolioView and route for the finance app
status: In Progress
assignee: []
created_date: '2026-12-12T05:21:10Z'
updated_date: '2026-12-13T03:37:18Z'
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
- [ ] #1 PortfolioView gives held rows, not-held accepted names with reasons, summary, evidence and notes from the latest stored portfolio
- [ ] #2 No portfolio gives a typed empty state with the build command
- [ ] #3 Route, schema and generated TS types updated; the server never fetches; frontend.md Views updated
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_08ecc2450ba0, worktree task-212

round 1 sent: 5 findings
<!-- SECTION:NOTES:END -->
