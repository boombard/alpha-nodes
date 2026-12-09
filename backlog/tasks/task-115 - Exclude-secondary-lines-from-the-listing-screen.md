---
id: TASK-115
title: Exclude secondary lines from the listing screen
status: Done
assignee: []
created_date: '2026-12-06T03:34:16Z'
updated_date: '2026-12-06T07:31:24Z'
labels:
  - finance
dependencies:
  - TASK-109
references:
  - documentation/design/finance/universe.md
priority: medium
type: feature
ordinal: 111000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A secondary line is a listing whose company's main listing is elsewhere, for example Microsoft's London line `0QYP.L` (main listing `MSFT`) or Linde's Xetra line `LIN.DE` (main listing `LIN`). `listing_screen` must always exclude secondary lines, with reason `secondary_of <SYMBOL>`. There is no campaign switch (user ruling, 2026-12-06).

Why: the home-listing rule (`dedupe_listings`) only groups listings that are inside the screen, and only when they share an ISIN or a normalised name. In a UK campaign `MSFT` is never screened, so `0QYP.L` stays as a UK member. Even when the home country is screened, grouping is unreliable: the recorded profiles carry no ISIN, Yahoo's names differ per line (`MICROSOFT CORP MICROSOFT ORD`, `MICROSOFT CORP. R`), and `LIN.DE` has no company country. Until TASK-109, these lines were left out only by accident, because they had no sector. TASK-109 gives them their main listing's sector, so without this task they would enter campaigns.

TASK-109 resolves the main listing at fetch time (yfinance adapter, `YFProfilePayload.primary`) for profiles that have no sector, and records it only as a `sector_from_primary:<SYMBOL>` repair. This task makes it a canonical profile field and uses it in the screen.

## Approach
1. **Canonical field.** Add `primary_listing: Series[str]` (nullable) to `ProfileSchema`: the symbol of the company's main listing when it is a different listing, else null. Docstring: provider-neutral meaning; the yfinance adapter fills it from `YFProfilePayload.primary`. Bump `PROFILE_NORMALISER_VERSION`. Stored payloads with a resolved primary pick the field up through renormalise.
2. **Screen.** In `ListingScreen`, at the profile step, a profile with `primary_listing` set and different from its own symbol becomes `Exclusion(reason="secondary_of <SYMBOL>")`. Check it before the sector checks, so the reason says why. This holds whether or not the main listing is in the screen: if it is, it represents the company; if not, the company is out of scope.
3. **Fallback stays.** `dedupe_listings` still runs on the survivors for dual listings without a resolved primary (Shell, Unilever).
4. **Docs.** design/finance/universe.md Universe campaign: a new step before de-duplication, `secondary_of` in the exclusion reasons, and the `profile` dataset row. State that a later task may keep a secondary line when its main listing can't be bought (see the parked follow-up).

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/datasets.py`, `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/profile.py`, `packages/alpha_nodes/src/alpha_nodes/universe.py`, `documentation/design/finance/universe.md`
- Tests: `packages/alpha_nodes/tests/test_yf_profile.py`, `packages/alpha_nodes/tests/test_universe.py`

## Steps
- [ ] Failing tests first: the normaliser sets `primary_listing` from a payload with a primary (reuse the TASK-109 fixtures for `0QYP.L` and `LIN.DE`) and leaves it null otherwise; the screen excludes a secondary line as `secondary_of MSFT` when `MSFT` is not in the screen and when it is; a listing with no primary is unaffected and still goes through `dedupe_listings`.
- [ ] Implement; bump `PROFILE_NORMALISER_VERSION`.
- [ ] Update design/finance/universe.md.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `feat(alpha_nodes): exclude secondary lines from listing_screen (TASK-<n>)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 ProfileSchema has a nullable primary_listing field, filled by the yfinance adapter from the resolved main listing, with the normaliser version bumped
- [x] #2 listing_screen excludes every listing whose profile names a different primary_listing, with reason secondary_of <SYMBOL>, whether or not the main listing is in the screen
- [x] #3 Listings without a primary_listing are unaffected and still de-duplicated by the home-listing rule
- [x] #4 design/finance/universe.md Universe campaign describes the step and the new exclusion reason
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
Worker: dispatch ctx_309f9fc431f5, worktree task-115

round 1 sent: 1 finding (head 0b2167d)

round 2 sent: user ruling, additive column migration in duckdb_store.py (Files extended), head 5f4c3c7

round 3 sent: 1 finding (scope information_schema lookup), head 6c5719b
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary:
- ProfileSchema gains primary_listing (nullable). It is filled by normalise_profile from the yfinance payload's primary, and is null when that is absent or equals the listing's own symbol. PROFILE_NORMALISER_VERSION goes from 7 to 8.
- listing_screen excludes a secondary line with "secondary_of <SYMBOL>" before the sector checks, whether or not the main line is in the screen. Listings with no primary are still handled by dedupe_listings.
- design/finance/universe.md: new Universe campaign step 4 (Secondary lines), with dedupe renumbered to 5 as the fallback.
- Store upgrade (user ruling): DuckDBSourceStore now adds any schema column an existing facts table lacks. It uses a portable ALTER TABLE ADD COLUMN, additive only, with the information_schema lookup scoped to current_schema and current_catalog. The upgrade path for an existing store is now: reopen, then renormalise. design/core/source-store.md, Source store, documents the additive columns.

Rounds: 3.
- Round 1: the stated upgrade path ("renormalise") did not work, because an old facts_profile never gained the column. Fixed per the user's ruling, with an additive-column migration in lensgraph (Files extended to duckdb_store.py, test_source_store.py and design/core/source-store.md).
- Round 2: the column lookup was not scoped to the store's own schema. Scoped and tested (the new test fails without the fix).
- Round 3: no findings.

Verdict: ready to land. Worker reports pytest 1786 passed, ruff and pyright clean.

Rulings / open points:
- The conftest.py profile_frame fixture gained the new column, outside the original Files list (one line).
- Payloads fetched before v7 have no primary field and need a re-fetch; renormalise cannot recover it.
- Real store: after landing, reopen, then run `lensgraph sources renormalise profile yfinance --config RUN.yaml` (TASK-111's command).
- Column types still come from _duckdb_type (for example DOUBLE), which predates this task. They will need mapping at the Postgres milestone.
- Overlaps with TASK-111 (landed) in duckdb_store.py and design/core/source-store.md. Expect an easy rebase.

Landed c905b4c..c905b4c on main
<!-- SECTION:FINAL_SUMMARY:END -->
