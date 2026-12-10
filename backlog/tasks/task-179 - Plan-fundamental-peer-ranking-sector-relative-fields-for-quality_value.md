---
id: TASK-179
title: 'Plan: fundamental peer ranking (sector-relative fields for quality_value)'
status: Done
assignee: []
created_date: '2026-12-10T06:41:53Z'
updated_date: '2026-12-10T08:38:44Z'
labels:
  - plan
  - peer-ranking
dependencies:
  - TASK-178
  - TASK-169
ordinal: 175000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Plan (coordinator work, done only when the user asks) for ranking fundamentals ratios among sector peers as descriptive context for `quality_value` (user ruling 2026-12-10). It follows the lens-research pass on sector-relative quality, and comes after M10.

Starting points, from the 2026-12-10 discussion:
- Reuse unchanged: `percentile_among`/`quartile_of` (M10.3), the generic `PeerDistribution`/`PeerGroup` contracts keyed by field name with an optional index (M10.4), and `rank_in_chain` (M10.5).
- Peer set: sector within the screen's region; chain sector@region -> sector@wider region -> no rank. Region-wide some sectors are below MIN_PEERS_DEFAULT (M7 screen: 14 Utilities, 19 Energy). Sector and region taxonomies are canonical and mapped in adapters (provider abstraction).
- Rank ratios only (margins, ROIC level and spread, op_margin_floor, capex intensity, FCF conversion, growth, valuation yields); solvency and dilution (interest cover, loss_years, share_count_cagr) keep absolute triggers; currency levels (owner earnings) are not ranked. Final field list from the research note.
- Each peer uses its latest period known at the effective date (spread up to ~15 months); banks and insurers drop out (quality_value abstains on them).
- Ranks are evidence for quality_value, not a stance map; the stance rule does not change. Any lab test is US-only (EDGAR point-in-time).
- Cost: fundamentals for every screen member (~600 in the M7 screen) under the yfinance rate limit, refreshed every 7 days; a shared-scope node producing a PeerDistribution with no index.

Research done (TASK-178, `documentation/research/sector-relative-quality.md`, Recommendation for TASK-179): the field list, peer set, fallback and fiscal alignment come from there.
Flag review done 2026-12-10 (user rulings, committed with TASK-178): high_leverage is interest cover < 3 only; inconsistent_earnings is loss_years only; accounting_concern split, low_cash_conversion added; stretched_valuation and the price_to_value stance step dropped. The plan decides whether sector percentiles of the valuation yields should inform a valuation step again (it is off until validated), and whether D/E or FCF conversion get a sector-percentile flag.
Also in scope (folded from the research note, proposed task 3): the `interest-cover` glossary entry and prompt note state the EBIT basis (operating income over interest expense) and that rating-agency bands are on EBITDA.

Output: milestone and detailed tasks in backlog/, design section in design/finance/lenses.md.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Plan done: milestone m-15 (M15 Fundamental peer ranking) with TASK-181 (contracts) -> {TASK-182 shared node, TASK-183 rank nodes} -> TASK-184 (quality_value + configs; needs TASK-170) -> TASK-185 (demo gate). Design section: design/finance/lenses.md, Fundamental peer ranking (M15). Rulings for approval: no valuation stance step from yield ranks; no sector-percentile flags for D/E or FCF conversion; peer chain sector@UN region -> sector@screen (only when the screen spans regions) -> no rank; financials excluded; peers older than 18 months excluded; peer period spread reported at the demo gate (period_age_days), not as a lens field. Interest-cover EBIT basis folded into TASK-181 (glossary) and TASK-184 (prompts). TASK-180 now depends on TASK-182 and TASK-183.
<!-- SECTION:FINAL_SUMMARY:END -->
