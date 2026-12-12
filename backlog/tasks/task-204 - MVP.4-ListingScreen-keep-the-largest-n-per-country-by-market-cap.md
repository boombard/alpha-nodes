---
id: TASK-204
title: 'MVP.4 ListingScreen: keep the largest n per country by market cap'
status: Done
assignee: []
created_date: '2026-12-12T05:20:41Z'
updated_date: '2026-12-12T06:10:13Z'
labels:
  - finance
  - universe
milestone: m-16
dependencies: []
ordinal: 198000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16. The MVP screen is GB, DE, NL, AT plus the US on the IG venues. With the European floors (USD 300m market cap, USD 1m ADV) the US screen is thousands of names, and the fundamentals peer node fetches every screen member. The lab solved this outside the screen (`MarketSpec.top_n_by_mcap`, evaluation/models.py). This task puts a **per-country top-n by market cap** on `ListingScreen` itself, so the population and both peer screens (which reuse the same screen params) agree.

## Decisions taken in planning (user, 2026-12-12)
- `ListingScreen.top_n_by_mcap: dict[str, int] = {}`: for each listed country, keep its largest n members by USD market cap after every other filter (floors, broker venues, sectors, dedupe). Countries not in the dict are unchanged. The MVP uses `{US: 500}`.
- A member cut by it goes to `excluded` with reason `below top <n> by market cap in <country>`.
- Validation: keys must be in `selected_countries`; values >= 1.
- `screen_label` (nodes/peers.py) mentions the cut, so peer-distribution memo salts and labels change with it (the salt already dumps the screen params).

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/universe.py`, `packages/alpha_nodes/src/alpha_nodes/nodes/peers.py` (`screen_label` only), `documentation/design/finance/universe.md` (screen params)
- Test: `packages/alpha_nodes/tests/test_universe.py`, `packages/alpha_nodes/tests/test_peer_distribution.py` (label only)

## Interfaces
- Produces: `ListingScreen.top_n_by_mcap: dict[str, int]`.
- Consumes: `ListingScreen.snapshot`, `selected_countries`, `screen_label` (existing).

## Steps
1. Tests first: `test_top_n_by_mcap_keeps_largest_per_country`, `test_top_n_by_mcap_other_countries_untouched`, `test_top_n_by_mcap_applies_after_floors_and_dedupe`, `test_top_n_by_mcap_excluded_reason`, `test_top_n_by_mcap_unknown_country_rejected`, `test_screen_label_mentions_top_n`.
2. Implement (ties on market cap: by symbol).
3. universe.md: the param, the order of filters, the lab's equivalent.
4. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
Other countries or brokers; changing the lab's `top_n_by_mcap` (it stays as it is).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 ListingScreen.top_n_by_mcap keeps each listed country's largest n members after all other filters
- [x] #2 Cut members are excluded with a reason; unknown countries are rejected
- [x] #3 screen_label mentions the cut; universe.md documents it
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
Worker: dispatch ctx_132ca89e1ebf, worktree task-204

round 1 sent: 3 findings (head 4f71074); ruling: empty top_n_by_mcap keeps memo salts stable
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-204 review summary

Worker summary: ListingScreen.top_n_by_mcap (country -> n) keeps the largest n listings per listing_country by market cap, cut right after floors and dedupe (ListingScreen._cut_top_n); ties go to the lower symbol; other countries untouched; dropped names get an exclusion reason; unknown country or n < 1 rejected (model_validator, needs selected_countries()). screen_label gains "top_n_by_mcap=GB:50,US:500" (sorted) only when set. universe.md step 6, the exclusion-reason list and the params example updated. All 3 ACs met. Full suite 2681 passed, 1 skipped; ruff and pyright clean.

Rounds: 2. Round 1: 3 findings (revert unrelated ruff reflows; empty top_n_by_mcap was changing every peer memo salt; test for it). Round 2: resolved, NO FINDINGS.

Verdict: ready for human review.

Open points:
1. Coordinator ruling: an empty top_n_by_mcap must not change existing memo keys. Done with a model_serializer(mode="wrap") on ListingScreen that drops the empty key; both peer salts (peers.py, fundamental_peers.py) keep their keys. Test pins it for peers.py only (fundamental_peers.py was outside Files; same dump).
2. The campaign id hashes the raw population params dict, so a spec that writes top_n_by_mcap: {} explicitly gets a new campaign id; omitting it keeps ids stable. Reviewer judged acceptable.
3. Missing market cap is already excluded by the floors ("no market cap") before the cut.
4. Tests were written with the code in one commit (no observed red step).
5. The last full suite ran just before a ruff import-order auto-fix in universe.py; test_universe.py and pyright were re-run after (landing reruns checks if needed).

Landed 9f417f7..9f417f7 on main
<!-- SECTION:FINAL_SUMMARY:END -->
