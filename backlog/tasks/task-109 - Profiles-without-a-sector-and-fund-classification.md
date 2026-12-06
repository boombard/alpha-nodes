---
id: TASK-109
title: Profiles without a sector, and fund classification
status: In Review
assignee: []
created_date: '2026-12-05T23:03:34Z'
updated_date: '2026-12-06T00:34:30Z'
labels:
  - finance
dependencies: []
references:
  - documentation/design/finance.md
priority: medium
type: bug
ordinal: 105000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
In `.lensgraph/sources.duckdb`, 117 of the latest stored profiles have no sector, so `listing_screen` excludes them, and none maps to the canonical `Investment Funds` industry (TASK-91). Two groups are visible:
- **UK investment trusts and funds** ("HgCapital Trust Ord", "Monks Ord", "Mercantile Ord", "HICL Infrastructure PLC Ord", "Polar Capital Glb Healthcare Ord"). Yahoo gives them no sector. They should be classified as funds, so quality_value excludes them deliberately rather than by accident.
- **Large US operating companies** (Microsoft, Walmart, Disney, Apple, Boeing). They should have a sector, so their stored profile is probably an old or incomplete payload (15 rows are still normaliser v1).

Provider-neutral contracts: the taxonomy is canonical (`sectors.py`), and Yahoo's labels are mapped in the adapter.

## Approach
1. **Investigate offline.** From the stored raw responses, find what Yahoo returns for each group: `quoteType`, `category`, `fundFamily`, `legalType`, `industry`, sector-like fields, the name pattern. Count the causes.
2. **Map funds in the adapter.** Use the most reliable raw signal (prefer a typed field over a name pattern; use a name pattern like " Ord" plus trust/fund words only as a documented last resort) to set canonical industry `Investment Funds`. Leave sector None, or use a canonical value if one fits; decide and document which. Bump the profile normaliser version.
3. **Stale payloads.** For operating companies whose raw payload lacks a sector, list them and give the operator step: renormalise, or re-fetch if the raw response itself is incomplete. Don't fetch live in this task.

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/profile.py`, `packages/alpha_nodes/src/alpha_nodes/sectors.py` (only if a canonical value is added), `documentation/design/finance.md`
- Tests: `packages/alpha_nodes/tests/test_yf_profile.py`, `packages/alpha_nodes/tests/fixtures/yfinance/` (add recorded profile payloads for an investment trust if none exists)

## Steps
- [ ] Investigation (Approach 1); write the counts into finance.md Live findings.
- [ ] Failing tests first: an investment trust payload maps to `Investment Funds`; an operating company is unchanged.
- [ ] Implement; bump `PROFILE_NORMALISER_VERSION`; note the renormalise step.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `fix(alpha_nodes): classify funds and explain sector-less profiles (TASK-109)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The causes of the sector-less stored profiles are reported with counts per cause
- [ ] #2 Closed-end funds and investment trusts map to the canonical Investment Funds industry in the yfinance adapter where the raw payload allows it, with tests on recorded payloads
- [ ] #3 Operating companies that lack a sector only because of a stale or incomplete stored payload are listed with the operator step that fixes them (renormalise or re-fetch)
- [ ] #4 finance.md describes the mapping and the remaining gaps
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
Worker: dispatch ctx_61e455b5fe14, worktree task-109

round 2 sent (after review-done, user request): sector from primary listing for IOB lines; previous head 5f1f58f

round 3 sent: 3 findings (head cfd1cda)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker: funds classified as Investment Funds (ETF/MUTUALFUND quoteType; trusts via absent profile block + fund word in name). 117 of 760 latest profiles lacked a sector: 75 UK trusts/investment companies, 41 London IOB lines of US/EU operating companies, 1 LIN.DE. Raw payloads lack sector (not stale), so renormalise won't fix the operating companies. PROFILE_NORMALISER_VERSION 6; dry-run: 71 Investment Funds, 46 still sector-less. pytest 1743 passed, ruff and pyright clean.
Rounds: 1. Verdict: NO FINDINGS.
Open points: operator runs store.renormalise('profile','yfinance') after landing; 4 trusts (AAS.L, JEMI.L, JMGI.L, UKW.L) stay unclassified; 3i Group and Molten Ventures classified as funds; 41 IOB lines need a follow-up task to take sector from the primary listing.
<!-- SECTION:FINAL_SUMMARY:END -->
