---
id: TASK-109
title: Profiles without a sector, and fund classification
status: Done
assignee: []
created_date: '2026-12-05T23:03:34Z'
updated_date: '2026-12-06T03:39:42Z'
labels:
  - finance
dependencies: []
references:
  - documentation/design/finance/providers.md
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
- Modify: `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/profile.py`, `packages/alpha_nodes/src/alpha_nodes/sectors.py` (only if a canonical value is added), `documentation/design/finance/providers.md`
- Tests: `packages/alpha_nodes/tests/test_yf_profile.py`, `packages/alpha_nodes/tests/fixtures/yfinance/` (add recorded profile payloads for an investment trust if none exists)

## Steps
- [ ] Investigation (Approach 1); write the counts into documentation/research/yfinance-live-findings.md Live findings.
- [ ] Failing tests first: an investment trust payload maps to `Investment Funds`; an operating company is unchanged.
- [ ] Implement; bump `PROFILE_NORMALISER_VERSION`; note the renormalise step.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `fix(alpha_nodes): classify funds and explain sector-less profiles (TASK-109)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The causes of the sector-less stored profiles are reported with counts per cause
- [x] #2 Closed-end funds and investment trusts map to the canonical Investment Funds industry in the yfinance adapter where the raw payload allows it, with tests on recorded payloads
- [x] #3 Operating companies that lack a sector only because of a stale or incomplete stored payload are listed with the operator step that fixes them (renormalise or re-fetch)
- [x] #4 design/finance/providers.md describes the mapping and the remaining gaps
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
Worker: dispatch ctx_61e455b5fe14, worktree task-109

round 2 sent (after review-done, user request): sector from primary listing for IOB lines; previous head 5f1f58f

round 3 sent: 3 findings (head cfd1cda)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker (round 1): funds classified as Investment Funds (ETF/MUTUALFUND quoteType; trusts need an absent profile block plus a fund word in the name). Of 760 stored profiles, 117 lacked a sector: 75 UK trusts or investment companies, 41 London IOB lines of US/EU operating companies, 1 LIN.DE. Their raw payloads lack the sector (they are not stale).
Worker (round 2, user request): a fetch-time primary-listing lookup in the yfinance adapter. One Yahoo Search by longName; same-name EQUITY candidates, up to 4 .info probes, confirmed by website host; all candidates must agree, else null. The result is stored in the raw payload as primary (symbol, sector, industry). The normaliser fills sector/industry only when the listing has none and is not a fund, with provenance repair 'sector_from_primary:<SYMBOL>'. Live check: 0QYP.L -> MSFT (Technology), LIN.DE -> LIN (Basic Materials). PROFILE_NORMALISER_VERSION 7.
Round 3: a bad candidate (404, tz-missing, empty info, no currency) is skipped, while retryable failures propagate. An empty search is a retryable error, not a cached no-match. A genuine no-match is cached for the 90-day TTL (documented). The worker rejected "own symbol missing = error" with evidence: Yahoo search never returns 0XXX.L lines. Accepted.
Rounds: 3 review rounds (1: none; 2: 3 findings; 3: resolved). Head 40d3fa3. pytest 1763 passed, ruff and pyright clean. Verdict: accepted.
Open points (operator, after landing):
1. Run store.renormalise('profile','yfinance') for the fund classification.
2. Re-fetch the 41 IOB lines plus LIN.DE (the lookup is fetch-time; renormalise cannot reach it), by deleting their coverage rows or waiting for the TTL. No CLI exists to force a profile re-fetch, and that path is untested; a possible follow-up.
3. AAS.L, JEMI.L, JMGI.L and UKW.L stay unclassified. 3i Group and Molten Ventures are classified as funds.

Landed eb47f4c..eb47f4c on main
<!-- SECTION:FINAL_SUMMARY:END -->
