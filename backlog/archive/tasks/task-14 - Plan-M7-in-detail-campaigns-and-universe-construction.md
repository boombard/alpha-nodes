---
id: TASK-14
title: 'Plan M7 in detail: campaigns and universe construction'
status: Done
assignee: []
created_date: '2026-11-23T08:03:32Z'
updated_date: '2026-11-30T09:15:24Z'
labels:
  - plan
  - sketch
milestone: m-6
dependencies:
  - TASK-57
references:
  - documentation/design/core.md
  - documentation/design/finance.md
type: task
ordinal: 14000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
**Acceptance on two numbers (noted 2026-11-24):** the dossier carries `direction` (what the lenses say) and `evidence_share` (how much of the panel's possible evidence arrived); `overall_stance` is their product. Write acceptance rules on both, e.g. `direction >= 0.5 and evidence_share >= 0.5`, rather than one floor on the product, which silently mixes the two.

**Acceptance and review (decided 2026-11-24; see design/core/campaigns.md, Campaigns, and Assessment brief and post-panel review):** the acceptance policy is deterministic. The `DossierReviewer` runs only on candidates that passed acceptance and can turn them into reject or **refer** (needs human review), never promote. Quotas count accepted only. Per-stratum stats add "rejected by review" and "referred" with reasons, and the shortfall report lists referrals. Apply the brief through population filters, strata and acceptance rules first; the reviewer handles fit judgements that need reading.

**Live view (noted 2026-11-24):** TASK-23 sketches a live run/campaign screen (observer hook, event log, d3 graph). Decide whether it lands in M7.

Sketched tasks:
- M7.1 contracts (lensgraph): `CampaignSpec`, `Quotas`, `Stage`, `Budget`, `Population` protocol, stratum key and policy registries, campaign record models.
- M7.2 allocation (deficit / Beta-prior pass rate, budget caps, seeded draws) as pure, property-tested logic. [parallel]
- M7.3 campaign loop over staged partial runs + shortfall report + persistence of draws/decisions. [parallel]
- M7.4 `yfinance_screen` population (full paginated screen over UK + European regions, USD thresholds via fx, sector from profile, de-duplicate dual listings via profile ISIN/primary listing) + finance universe campaign + report section.

Design refs: design/core/campaigns.md (Campaigns), finance.md (Universe campaign).

## How to do this task (coordinator/Opus, not a worker)
1. Re-read the milestone file, the design sections listed, and the code as it now stands.
2. Create this milestone's tasks with `backlog task create` in the format of task-1 to task-9:
   - Description sections: Files, Interfaces (Consumes/Produces with exact signatures), Steps (TDD, with test names and assertions), Out of scope.
   - Single-line ACs, `--dep` edges, the milestone, and labels.
   - The first task is a `contracts` task when the milestone introduces new shared interfaces.
   - Tasks that run concurrently touch disjoint files.
3. Re-point the next "Plan M…" task's dependency at this milestone's final task.
4. Get the human's approval of the new tasks before starting any of them.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Plan TASK-39 (delisted detection) with universe construction: dead tickers otherwise error on every top-up and can trip the yfinance error breaker.

Planned 2026-11-30: TASK-73..80. User rulings: finance reviewer in the demo but no refer outcome (reject only); home-listing de-dup; CLI + JSON output (no campaign UI page, TASK-23 stays parked); TASK-39 parked for M8 (noted on TASK-15). Claude's calls: stages are cumulative lens sets (no stage 0; filters in the snapshot); stratum = candidate attr; sector from profile for every screened listing; liquidity as min_adv_usd; hypothesis added as a dev dep.

User 2026-11-30: sector, strata and regions must be agnostic to yfinance. Canonical SECTORS list owned by alpha_nodes and mapped in each adapter (TASK-75); listings entity = ISO country code; population renamed listing_screen and reads datasets only (TASK-79/80).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
M7 planned as TASK-73..80 (approved by the user 2026-11-30). Wave 1: 73, 75, 76; then 74 + 79, 77, 78, 80 (demo gate). TASK-15 now depends on TASK-80.
<!-- SECTION:FINAL_SUMMARY:END -->
