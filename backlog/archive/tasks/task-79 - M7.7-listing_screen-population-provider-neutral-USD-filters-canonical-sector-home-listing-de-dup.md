---
id: TASK-79
title: >-
  M7.7 listing_screen population (provider-neutral): USD filters, canonical
  sector, home-listing de-dup
status: Done
assignee: []
created_date: '2026-11-30T09:05:33Z'
updated_date: '2026-12-02T00:38:18Z'
labels:
  - finance
milestone: m-6
dependencies:
  - TASK-73
  - TASK-75
references:
  - documentation/design/finance.md
type: feature
ordinal: 79000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The `listing_screen` population (provider-neutral: it reads the `listings`, `profile` and `fx` datasets through the source store, whichever provider the config wires to them): the full screened UK + European listing set, filtered in USD, with sector from `profile`, and dual listings de-duplicated by the home-listing rule. After M7.1 (TASK-73) and M7.3 (TASK-75). Spec: `documentation/design/finance/universe.md`, Universe campaign (rewritten here); core.md Campaigns.

**Decisions (TASK-14 planning, 2026-11-30):**
- **Sector comes from `profile` for every screened listing** (cached 90 days through the source store). The first snapshot of about 2,000 listings at the yfinance limit of 2/s is about 15–20 minutes; later ones hit the cache. Sector is known before any draw, which avoids alpha-capture's no-op sector filter.
- **Liquidity is `min_adv_usd`**, the 3-month average daily traded value in USD (`avg_volume_3m × price × usd_per_unit`), not a share count. Market cap is converted from the quote currency the same way. Pence quotes (GBp/GBX) go through `units.py`.
- **Dual listings, home-listing rule (user):**
  - Group listings by a valid ISIN from `profile` where present, else by normalised name (casefold, punctuation stripped, a fixed list of legal suffixes removed: plc, ag, sa, se, nv, ab, asa, spa, oyj, as).
  - In each group of 2+, keep the listing whose exchange country (MIC -> ISO country map for the screened regions) equals `profile.country`. If none or several match, keep the highest `adv_usd`; ties go to symbol order.
  - Dropped listings become `Exclusion(reason="duplicate_of <symbol>")`.
  - The ISIN groups listings only; it is never a join key for data. Update the finance.md wording.
- **Exclusion reasons**, each one counted: "no market cap", "below min_mcap_usd", "below min_adv_usd", "no fx rate for <ccy>", "no profile", "no sector", "duplicate_of <symbol>", "excluded sector".

## Files
- Create: `packages/alpha_nodes/src/alpha_nodes/universe.py` (`ListingScreen`, `dedupe_listings`, MIC -> country map)
- Modify: `documentation/design/finance/universe.md` (Universe campaign section: the new YAML shape with cumulative lens stages, no stage 0, `min_adv_usd`, de-dup rule, sector from profile, no refer; the ISIN wording in Providers / Known data limitations)
- Test: `packages/alpha_nodes/tests/test_universe.py` (replayed listings + profile + fx fixtures; small fake listings frames for the de-dup unit tests)
- Modify only if needed: `packages/alpha_nodes/tests/yf_replay.py`, `packages/alpha_nodes/tests/conftest.py`

## Interfaces
Consumes (M7.1/M7.3): `Population`, `PopulationSnapshot`, `Exclusion`, `LISTINGS`/`ListingSchema`, `SECTORS`. Nothing in `universe.py` imports from `providers/`. Earlier: `SourceStore.get`/`ensure`, the `profile` and `fx` datasets, `fx_symbol`, `units.py` currency helpers, `is_valid_isin`.

Produces:
```python
class ListingScreen(Population):
    name: ClassVar[str] = "listing_screen"
    regions: list[str] = Field(min_length=1)   # ISO 3166 alpha-2, lower case
    min_mcap_usd: float = Field(ge=0); min_adv_usd: float = Field(ge=0)
    exclude_sectors: list[str] = []   # validated against SECTORS (unknown names raise)
    async def snapshot(self, services: Mapping[str, Any]) -> PopulationSnapshot
def dedupe_listings(listings: pd.DataFrame) -> tuple[pd.DataFrame, list[Exclusion]]
    # input columns: symbol, name, exchange, isin, country, adv_usd; pure
EXCHANGE_COUNTRY: dict[str, str]   # MIC -> ISO 3166 alpha-2 for the screened regions
```
Semantics:
- `sector` is always a canonical `SECTORS` name, so strata and quotas don't depend on the provider.
- Members are `CandidateRef(id=symbol, attrs={"sector", "country", "exchange", "mcap_usd", "adv_usd", "name"})`, sorted by id.
- The USD filters use the latest stored fx rate on or before the snapshot date (one fx fetch per currency).
- Profile fetches use `ensure` (batched, throttled) for the listings that pass the USD filters, so profiles are fetched only for listings that can be drawn.
- A provider `GlobalFailure` propagates; per-listing failures become exclusions.
- The snapshot is deterministic for a given store state: the same store gives the same hash.

## Steps
- [ ] Write the failing tests:
  - `test_snapshot_replay_members_have_sector_and_usd_attrs`
  - `test_usd_filters_convert_pence` (a GBp quote's mcap and adv in USD)
  - `test_exclusion_reasons_counted` (parametrised over each reason)
  - `test_dedupe_by_isin_keeps_home_listing`, `test_dedupe_by_name_when_no_isin`, `test_dedupe_no_home_match_keeps_most_liquid`, `test_dedupe_ties_by_symbol`
  - `test_snapshot_deterministic_hash`
  - `test_exclude_sectors_unknown_name_raises`
  - `test_population_with_fake_listings_provider` (a non-yfinance fake provider for listings/profile/fx gives the same snapshot shape)
  - `test_profiles_only_fetched_after_usd_filters` (counting fake store)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/test_universe.py -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): listing_screen population (TASK-79)`.

Out of scope: delisted detection (TASK-39, parked for M8); stratifying by anything other than sector; the campaign config and e2e (M7.8).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 ListingScreen snapshot members carry sector, country, exchange, mcap_usd and adv_usd; pence quotes are converted
- [x] #2 Every excluded listing has a counted reason; profiles are fetched only after the USD filters
- [x] #3 dedupe_listings applies the home-listing rule (ISIN, else normalised name; home country, else most liquid; ties by symbol)
- [x] #4 design/finance/universe.md Universe campaign rewritten to the M7 shape (cumulative stages, min_adv_usd, de-dup, no refer)
- [x] #5 universe.py imports nothing from providers/; a fake non-yfinance provider yields the same snapshot shape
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
Worker: dispatch ctx_4fad3a30bdd7, worktree task-79 (Orca run run_8460d33c4346)

Round 2 sent 2026-12-01 (user ruling): add clock to the SourceStore protocol; universe.py reads services['sources'].clock directly.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
alpha_nodes/universe.py: ListingScreen population (`listing_screen`; regions alpha-2, min_mcap_usd, min_adv_usd, exclude_sectors validated against SECTORS). It applies USD filters using the latest fx rate on or before the store clock's today, ensures profiles only for USD survivors, counts every exclusion reason, and de-duplicates with dedupe_listings (ISIN, else normalised name; keep the home-country listing, else the most liquid, ties by symbol). Also EXCHANGE_COUNTRY. Profile country is now ISO alpha-2, mapped in the yfinance adapter (YAHOO_COUNTRIES; unmapped -> null + suspect; PROFILE_NORMALISER_VERSION 3; ProfileSchema.country must be two upper-case letters). design/finance/universe.md Universe campaign rewritten. .AQ/.XC/.IL stay unmapped, with counts in Known data limitations (coordinator ruling: .AQ is 47 micro-caps; .XC/.IL are foreign secondary lines). 1438 passed, ruff/pyright clean.

Review: 2 rounds. Round 1 found a units bug from TASK-75: Yahoo's screen `marketCap` is in the major unit for GBp quotes, while ListingSchema says caps are in the quoted unit, so GBp caps came out 100x too small in USD. Fixed in the adapter (multiply by the minor-unit divisor; LISTINGS_NORMALISER_VERSION 2), with a replay magnitude test (BP.L, AZN.L at USD 50-400bn). Round 1 also removed the wall-clock fallback. Round 2 (user ruling): `clock: Clock` is now declared on the SourceStore protocol (design/core/source-store.md Source store bullet), and universe.py reads `services["sources"].clock` directly. Accepted outside Files: providers/yfinance/profile.py, providers/yfinance/screen.py, datasets.py, lensgraph/sources/base.py, core.md, test_yf_profile.py, test_yf_screen.py. User ruling: the quality_value lens sees alpha-2 country codes (one-time AI cache miss).

Verdict: good to land; 4 commits (3c2b455, a0eeddd, f2add06, 1b192d0), squash on landing. Open: after landing, renormalise stored profiles (v3) and listings (v2); reference.py keeps its own wall-clock fallback.

Landed 29362de on main (squash of 4 commits, rebased onto f10258a; 1438 passed, ruff/pyright clean on the rebased tree). Follow-ups: renormalise stored profiles (v3) and listings (v2); geography rework in TASK-84/TASK-85.
<!-- SECTION:FINAL_SUMMARY:END -->
