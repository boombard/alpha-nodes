---
id: TASK-177
title: Company page price section runs trend, volatility and drawdown itself
status: To Do
assignee: []
created_date: '2026-12-10T06:24:04Z'
updated_date: '2026-12-10T08:44:40Z'
labels:
  - peer-ranking
dependencies:
  - TASK-165
ordinal: 173000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
After TASK-165, price_behaviour no longer takes trend. After TASK-170 (ranked price_behaviour), it no longer takes volatility or drawdown either. So no campaign stage runs the Trend, Volatility or Drawdown nodes, and the company page price section (web/finance/price.py PRICE_NODES) shows not_fetched, with no charts, for campaign candidates. User ruling 2026-12-10: accept not_fetched in TASK-165 and TASK-170, and fix it here.

Scope:
- Make the price section obtain trend, volatility and drawdown itself (not through a lens input), and restore the trend assertions in tests/web/test_finance_company.py.
- Regenerate the UI fixtures (packages/alpha-nodes-ui/fixtures, via tests/web/make_ui_fixtures.py). They are stale from before TASK-165: the old absolute-band claims, and ASML.AS as the price-gate reject where the generator now uses SAP.DE.
- Update the UI tests: vitest company.test.tsx, and Playwright tests/e2e/app.spec.ts. Line 62 expects the old "12-1 month total return" claim instead of the ranked claim. Line 66 uses ASML.AS as the price reject instead of SAP.DE.
- Rebuild the bundle if needed.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
