---
id: TASK-178
title: >-
  Lens research: sector-relative quality and value fields (peer ranks vs
  absolute thresholds)
status: Done
assignee: []
created_date: '2026-12-10T06:41:49Z'
updated_date: '2026-12-10T07:10:59Z'
labels:
  - research
  - peer-ranking
dependencies: []
ordinal: 174000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Lens-research pass (lens-research skill) on sector-relative quality before any fundamentals peer ranking is planned (user ruling 2026-12-10).

The `quality_value` lens reads raw fundamentals against absolute flag thresholds (e.g. debt_to_equity > 2). An 8% operating margin is top quartile in food retail and bottom quartile in software, so the AI lens has to guess what a level means. The question is whether peer-relative (sector) ranks are better founded than absolute levels, and for which fields.

Questions to answer from the evidence:
- Which quality and value ratios are better read relative to industry/sector peers than in absolute terms (margins, ROIC level and spread, op_margin_floor, capex intensity, FCF conversion, growth, valuation yields), and which should keep absolute triggers (interest cover, loss_years, share_count_cagr)?
- Peer set: industry vs sector granularity; sector within region vs within country; minimum peer counts used in the literature; fallback practice.
- Fiscal-year misalignment across peers (latest period known at the effective date, spread up to ~15 months): does the literature handle it, and how?
- Evidence on sector-neutral quality/value as a return signal vs descriptive context only; what a US-only (EDGAR, point-in-time) lab test could show; UK/EU fundamentals are not point-in-time (yfinance, ~4 years, pit_reliable=false).
- Financials (banks, insurers): excluded today by quality_value's abstain rule; confirm.

Output: a research note in documentation/research/, glossary entries upgraded where verified, and a recommendation that feeds the "Fundamental peer ranking" plan task. No code.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Research note in documentation/research/ answers each question above with source reliability
- [x] #2 Recommendation lists fields to rank vs keep absolute, peer set and fallback chain, and fiscal-year handling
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
Note: documentation/research/sector-relative-quality.md (two quant-research passes, Sonnet subagents). No glossary entry upgraded (relative-vs-absolute question; definitional sources mostly abstract-only). User approved the recommendation; flag review done in the same change (prompts, QUALITY_VALUE_FLAGS, tests, design/finance/lenses.md); interest-cover basis folded into TASK-179; lab check is TASK-180 (deferred). Full run: 2414 passed; ruff and pyright clean.
<!-- SECTION:NOTES:END -->
