---
id: TASK-115
title: Exclude secondary lines from the listing screen
status: In Progress
assignee: []
created_date: '2026-12-06T03:34:16Z'
updated_date: '2026-12-06T04:06:49Z'
labels:
  - finance
dependencies:
  - TASK-109
references:
  - documentation/design/finance.md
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
4. **Docs.** finance.md Universe campaign: a new step before de-duplication, `secondary_of` in the exclusion reasons, and the `profile` dataset row. State that a later task may keep a secondary line when its main listing can't be bought (see the parked follow-up).

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/datasets.py`, `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/profile.py`, `packages/alpha_nodes/src/alpha_nodes/universe.py`, `documentation/design/finance.md`
- Tests: `packages/alpha_nodes/tests/test_yf_profile.py`, `packages/alpha_nodes/tests/test_universe.py`

## Steps
- [ ] Failing tests first: the normaliser sets `primary_listing` from a payload with a primary (reuse the TASK-109 fixtures for `0QYP.L` and `LIN.DE`) and leaves it null otherwise; the screen excludes a secondary line as `secondary_of MSFT` when `MSFT` is not in the screen and when it is; a listing with no primary is unaffected and still goes through `dedupe_listings`.
- [ ] Implement; bump `PROFILE_NORMALISER_VERSION`.
- [ ] Update finance.md.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `feat(alpha_nodes): exclude secondary lines from listing_screen (TASK-<n>)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 ProfileSchema has a nullable primary_listing field, filled by the yfinance adapter from the resolved main listing, with the normaliser version bumped
- [ ] #2 listing_screen excludes every listing whose profile names a different primary_listing, with reason secondary_of <SYMBOL>, whether or not the main listing is in the screen
- [ ] #3 Listings without a primary_listing are unaffected and still de-duplicated by the home-listing rule
- [ ] #4 finance.md Universe campaign describes the step and the new exclusion reason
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
Worker: dispatch ctx_309f9fc431f5, worktree task-115

round 1 sent: 1 finding (head 0b2167d)

round 2 sent: user ruling, additive column migration in duckdb_store.py (Files extended), head 5f4c3c7

round 3 sent: 1 finding (scope information_schema lookup), head 6c5719b
<!-- SECTION:NOTES:END -->
