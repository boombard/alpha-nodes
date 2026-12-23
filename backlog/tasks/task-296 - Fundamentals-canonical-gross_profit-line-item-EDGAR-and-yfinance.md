---
id: TASK-296
title: 'Fundamentals: canonical gross_profit line item (EDGAR and yfinance)'
status: Done
assignee: []
created_date: '2026-12-22T09:43:26Z'
updated_date: '2026-12-23T05:27:09Z'
labels:
  - research
  - valuation
  - signal-lab
milestone: m-18
dependencies: []
ordinal: 281000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Why

The evidence that value works better among profitable firms uses gross profits-to-assets as its profitability
measure. Our fundamentals have no gross-profit line, so the value-within-quality run (TASK-289) can only test
the measure that research did not use. This task adds gross profit as a canonical line item from both providers.
Stored statements gain it by renormalising, without downloading again. The AI lenses that read the statements
will see it too (user ruling 2026-12-22). Plan: `backlog/docs/doc-2 - Value-within-quality-plan.md`.

## Files

- Modify: `packages/alpha_nodes/src/alpha_nodes/datasets.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/providers/edgar/companyfacts.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/fundamentals.py`
- Create: `packages/alpha_nodes/src/alpha_nodes/glossary/gross-profit.md`
- Modify: `documentation/design/finance/fundamentals.md`
- Modify: `documentation/operations.md`
- Test: `packages/alpha_nodes/tests/test_edgar_companyfacts.py`, `packages/alpha_nodes/tests/test_yf_fundamentals.py`, `packages/alpha_nodes/tests/test_fundamentals_store.py`
- Modify: `packages/alpha_nodes/tests/conftest.py`, `packages/alpha_nodes/tests/test_fundamental_calcs.py`, `packages/alpha_nodes/tests/test_fundamental_peers.py`, `packages/alpha_nodes/tests/evaluation/test_fundamental_signals.py` (only where a fixture builds a full fundamentals frame and now needs the column)
- Modify: `packages/alpha_nodes/tests/test_price_vs_fundamentals_lens.py` (evidence shows the column)

## Interfaces

- Produces: `FundamentalsSchema.gross_profit: Series[float]` (nullable, unit MONEY, placed after `revenue`).
- Produces: `TAG_MAP["gross_profit"]` in `providers/edgar/companyfacts.py`; the repair label `derived:gross_profit`.
- Produces: `COMPANYFACTS_NORMALISER_VERSION = "2"`, `FUNDAMENTALS_NORMALISER_VERSION = "4"`.

## Steps

1. **Read the conventions.** design/finance/fundamentals.md (canonical line items, row checks),
   design/core/source-store.md (Facts tables gain columns; Schema hash and divergence), `companyfacts.py`
   (`ItemTags`, `_compose_total_debt`, the `derived:total_liabilities` repair) and yfinance `_ITEMS`.
2. **Pin EDGAR gross profit with failing tests.** On the replay fixtures and a small synthetic company-facts
   document:
   - `GrossProfit` tagged gives that value.
   - Untagged, it is `revenue` minus cost of revenue (`CostOfRevenue`, then `CostOfGoodsAndServicesSold`, then
     `CostOfGoodsSold`), from the same period and filing as the chosen revenue, recorded as `derived:gross_profit`.
   - With no cost-of-revenue tag, or for a bank-like filer, it is null.
   - A tagged value is never mixed with a derived one in a period.

   Run `uv run pytest packages/alpha_nodes/tests/test_edgar_companyfacts.py -n0` and watch the tests fail.
3. **Implement EDGAR.** Add the tag map entry and the derivation beside the existing compositions, then bump the
   normaliser version. Commit.
4. **yfinance.** Test first: the "Gross Profit" row maps to `gross_profit`, and a missing row gives null (not 0).
   Add `("income", ("Gross Profit",))`, bump the version, then commit.
5. **Schema and fixtures.** Add the column to `FundamentalsSchema`. Fix every fixture that builds a full frame
   (grep the test tree for `operating_cash_flow`). Add a store test: a frame without the column fails
   validation, and a store opened on the old schema reports `SourceSchemaMismatch` until upgraded.
6. **Lens evidence.** Assert in `test_price_vs_fundamentals_lens.py` that the rendered fundamentals evidence
   includes `gross_profit` (no lens code change is expected; record in the task notes if one was needed).
7. **Docs.** Add `gross_profit` to the canonical line items in fundamentals.md, with its EDGAR tags,
   the derivation and the yfinance label. Write the glossary entry (status draft, `kind: line_item` as
   the other line items). In operations.md, add the operator steps: `lensgraph sources upgrade --config YAML`
   after landing, then `lensgraph sources renormalise fundamentals edgar|yfinance --config YAML`.
8. **Checks.** `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 An EDGAR filing tagged `GrossProfit` yields it; an untagged one with revenue and cost of revenue yields their difference marked `derived:gross_profit` (companyfacts tests).
- [x] #2 A filer with no gross profit and no cost of revenue has a null `gross_profit`, never 0 (companyfacts and yfinance tests).
- [x] #3 yfinance "Gross Profit" maps to `gross_profit` (yfinance test).
- [x] #4 The price_vs_fundamentals lens evidence shows the `gross_profit` row (lens test).
- [x] #5 operations.md lists the upgrade and renormalise steps for this change.
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
- [x] #6 `uv run pytest -m ""` passes (whole workspace)
- [x] #7 `uv run ruff check` and `uv run pyright` are clean
- [x] #8 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #9 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason
- [x] #10 documentation/design updated in the same change
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_e800a93f818f, worktree task-296

round 1 sent: 2 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-296: Canonical gross_profit line item (EDGAR and yfinance).

Worker summary: `gross_profit` is now a canonical fundamentals column. EDGAR uses the tagged GrossProfit when it exists. Otherwise it derives revenue minus cost of revenue (tags in priority order, with the chosen revenue fallback), and never mixes tagged and derived values within a period. It stays null when either input is missing. The yfinance "Gross Profit" row maps to it, and a missing row is null, not zero. There is a glossary entry, and the price_vs_fundamentals evidence shows the row without any lens code change. The design doc and operations.md are updated: operations.md has the upgrade and renormalise steps and warns that lens re-runs follow. All 5 ACs are met. Checks: pytest -m "" 3613 passed, 3 skipped; ruff and pyright clean.

Rounds: 2. Round 1 had two findings, a garbled normaliser docstring and a missing memo-key/re-run note in lenses.md and operations.md. Both were fixed in round 2.
Verdict: ready for human review.

Open points:
- Operator steps after landing: run upgrade_sources, then renormalise the fundamentals stores. Expect the cached quality_value and price_vs_fundamentals verdicts to miss and re-run, which means live LLM spend.
- The glossary entry uses `kind: money`, not `line_item` as the task said, to match the revenue, operating-income and net-income entries.
- Three test files outside the Files list got mechanical updates: test_quality_value_lens.py (the pinned prompt SHA-256s moved because the glossary row is now in the prompt), test_yf_provider.py (normaliser version 3 -> 4) and web/test_finance_statements.py (column order). lenses.md, also outside the list, got a line approved in review.

Landed 0a21f29c..0a21f29c on main
<!-- SECTION:FINAL_SUMMARY:END -->
