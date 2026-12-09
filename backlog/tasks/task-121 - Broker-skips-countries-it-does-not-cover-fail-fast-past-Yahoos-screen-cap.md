---
id: TASK-121
title: Broker skips countries it does not cover; fail fast past Yahoo's screen cap
status: Done
assignee: []
created_date: '2026-12-07T09:37:04Z'
updated_date: '2026-12-08T08:56:17Z'
labels:
  - finance
dependencies: []
references:
  - documentation/design/finance/universe.md
ordinal: 117000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A campaign with `regions: [europe]` and `broker: ig_uk_share_dealing` failed before any draw (user, 2026-12-07, `scratch/m8_modified.yaml`):

`SourceUnavailable: listings for FR from yfinance failed: ScreenError: screen 'FR': collected 10000 quotes, Yahoo reported 27606`

Two causes:

1. **A broker with no venue in a country still fetches the whole country.** `ListingScreen.listing_entities` (TASK-88) falls back to `CC` when the broker lists no MIC there. Every row of that screen is then excluded by the broker check (`exchange not offered by <broker>`), so the fetch cannot add a member. It only costs time, and it fails outright on a large country. `ig_uk_share_dealing` has four European venues (XLON, XETR, XAMS, XWBO), so `europe` screened about 40 countries whole.
2. **Yahoo's screen serves at most 10,000 results.** The walk stops at offset 10,000, while the reported `total` (27,606 for FR) stays put. The drift check then raises a `ScreenError` that names the gap but not the cause. The GB live findings already saw an empty page at offset 10,000 with the total unchanged.

Fix:
- **Broker skips uncovered countries.** With a broker, a selected country where the broker lists no MIC is not fetched. `listing_entities` returns `[]` for it, and the snapshot gets the note `broker <name> offers no venue in <CC>` (one note per country, sorted, in the hash like the other notes). Without a broker, the whole country is still fetched. This reverses the TASK-88 fallback; say so in design/finance/universe.md (Brokers, and Universe campaign step 1b).
- **Clear failure past the cap.** `fetch_screen` reads `total` from the first page. When it exceeds `YAHOO_SCREEN_MAX_RESULTS` (10,000, a named constant documented as observed live on FR, 2026-12-07), it raises `ScreenError` at once, without walking the rest. The message names the entity, the total and the cap, and suggests a broker or a venue entity (`CC:MIC`). It stays an `error`, never a partial `ok`.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/universe.py` (`listing_entities`, the snapshot notes)
  - `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/screen.py` (`YAHOO_SCREEN_MAX_RESULTS`, early `ScreenError`)
  - `packages/alpha_nodes/tests/test_universe.py` (replace `test_listing_entities_falls_back_to_country_when_broker_offers_none`)
  - `packages/alpha_nodes/tests/test_yf_screen.py`
  - `documentation/design/finance/universe.md` (Brokers; yfinance screen: Pages, Page size and caps; Universe campaign step 1b)

## Steps
- [ ] Read design/finance/universe.md (Brokers, the yfinance `listings` screen section, Universe campaign) and the TASK-88 code in `universe.py` and `screen.py`.
- [ ] Test first: with `broker="ig_uk_share_dealing"`, `listing_entities("PT") == []`. A snapshot over `countries=["GB", "PT"]` with that broker fetches only `GB:XLON` and has the note `broker ig_uk_share_dealing offers no venue in PT`. Without a broker, the whole country is still requested (the existing test stays). A fake screen whose first page reports `total` 27,606 raises `ScreenError` naming the cap after one page request. A total of exactly 10,000 still walks normally.
- [ ] Implement. Expected: PASS.
- [ ] Update design/finance/universe.md. Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `fix(alpha_nodes): broker skips uncovered countries; fail fast past Yahoo's screen cap (TASK-<n>)`.

Out of scope: splitting a large whole-country screen by exchange to get under the cap (a follow-up if a broker-less large country is ever needed); changing `brokers.yaml`; any live network call.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 With a broker, a selected country where the broker lists no MIC is not fetched and adds the snapshot note 'broker <name> offers no venue in <CC>'; without a broker the whole country is still fetched
- [x] #2 fetch_screen raises ScreenError after the first page when Yahoo's total exceeds YAHOO_SCREEN_MAX_RESULTS (10,000), naming the entity, total and cap; a total at the cap walks normally
- [x] #3 design/finance/universe.md describes both and records that the TASK-88 whole-country fallback for brokers is reversed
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
Worker: dispatch ctx_550a3463ab8a, worktree task-121
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: the broker now skips a country where it offers no venue and records a note ("broker ig_uk_share_dealing offers no venue in PT"); the whole-country fallback from TASK-88 is gone. The yfinance screen fails after the first page when `total` is above Yahoo's cap, naming the entity, total, cap and CC:MIC. design/finance/providers.md and design/finance/universe.md updated (Brokers; yfinance Page size and caps; Universe campaign step 1b). Single commit 50fbfbf. Worker ran the full suite (2116 passed), ruff and pyright, all clean.

Rounds: 1. The reviewer returned NO FINDINGS.

Verdict: ready to land.

Open points (rulings the reviewer accepted):
- Note order in snapshot.notes: broker-skip notes, then not-covered, then fetch notes. The order is deterministic but changes the snapshot hash.
- Two existing tests changed to match the new behaviour: test_tolerance_scales_with_total (now total 10,000) and test_listing_screen_broker_excludes_with_reason (XLIS row moved into the GB:XLON screen).
- The cap check runs on the first page only; the existing drift check catches a total that changes on later pages.

Landed 7e876a4..7e876a4 on main
<!-- SECTION:FINAL_SUMMARY:END -->
