---
id: TASK-85
title: >-
  M7.7b Select listings by named region and listing country; fix region/country
  terminology
status: Done
assignee: []
created_date: '2026-12-02T00:32:01Z'
updated_date: '2026-12-05T02:03:49Z'
labels:
  - finance
milestone: m-6
dependencies:
  - TASK-79
  - TASK-84
references:
  - documentation/design/finance.md
type: feature
ordinal: 85000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Use the geography reference (TASK-84) in listings and in the `listing_screen` population, and remove the region/country conflation from the code (terminology in TASK-84 and design/finance/README.md "Geography"). Region membership is decided by the **listing country**, the exchange's country (user, 2026-12-02).

**Changes:**
- **`listings` entity is a country**, upper-case ISO alpha-2 (`GB`, was `gb`). The fixtures and stored entities are re-keyed (renormalise/re-store; note it in the task's final summary). The yfinance adapter's `YAHOO_REGION` becomes `YAHOO_SCREEN_COUNTRY` (canonical country → Yahoo's screen code, which Yahoo calls "region"; that word stays inside the adapter).
- **`ListingScreen` selects by region and/or country:**
  - `regions: list[str] = []`: names from `regions()`; unknown names raise.
  - `countries: list[str] = []`: ISO codes; unknown codes raise.
  - `exclude_countries: list[str] = []`.
  - At least one of `regions`/`countries` is required.
  - The selection is the union, resolved to countries, minus `exclude_countries`, sorted.
- **Uncovered countries.** A selected country that the listings provider cannot screen is not an error for the whole snapshot. It is reported: `PopulationSnapshot` gets a generic `notes: list[str] = []` (lensgraph; it is part of the hash), with one note per uncovered country, `listings not covered: <CC>`. A real fetch error still propagates. How the store/provider signals "not covered" needs checking against the current error kinds; if there is none, `ask` before inventing one.
- **Membership by listing country.** A listing whose exchange country (`mic_country`) is not in the selection is excluded (`listing country <CC> not selected`). This catches foreign lines inside a country screen.
- **Member attrs** rename `country` to two explicit ones: `listing_country` (from the MIC) and `company_country` (from the profile, may be null). Also add `un_region` and `un_subregion` of the listing country. The other attrs are unchanged.
- **`EXCHANGE_COUNTRY` is deleted.** `dedupe_listings` uses `mic_country` (input column `country` renamed `company_country`; the rule is unchanged).
- **`YAHOO_COUNTRIES`** maps Yahoo names to codes via `countries()` names, plus an explicit alias dict only for names Yahoo spells differently from M49 (e.g. "United Kingdom" vs M49's long form, "Czech Republic" vs "Czechia", "Hong Kong" vs "China, Hong Kong SAR", "South Korea"...). Unmapped names stay null + `suspect` (`unmapped_country:<raw>`). PROFILE_NORMALISER_VERSION +1.
- **Docs.** In finance.md, replace every "region" that means a country. The Universe campaign YAML example becomes `params: {regions: [eu_uk], min_mcap_usd: ..., ...}`.

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/universe.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/{screen.py, profile.py}`, `packages/alpha_nodes/src/alpha_nodes/datasets.py` (listings entity docs/validation)
- Modify: `packages/lensgraph/src/lensgraph/campaign/models.py` (`PopulationSnapshot.notes` only)
- Modify: `documentation/design/finance.md`, `documentation/design/core.md` (snapshot notes, one line)
- Modify: `packages/alpha_nodes/tests/{test_universe.py, test_yf_screen.py, test_yf_profile.py}`, screen fixtures (re-keyed), `yf_replay.py`/`conftest.py` only if needed
- Test: `packages/lensgraph/tests/` (snapshot notes in hash)

## Interfaces
Consumes: TASK-84 `countries`, `resolve_region`, `mic_country`, `is_country`; TASK-79 `ListingScreen`, `dedupe_listings`.

Produces:
```python
class ListingScreen(Population):
    name: ClassVar[str] = "listing_screen"
    regions: list[str] = []; countries: list[str] = []; exclude_countries: list[str] = []
    min_mcap_usd: float; min_adv_usd: float; exclude_sectors: list[str] = []
    def selected_countries(self) -> list[str]      # resolved, sorted
class PopulationSnapshot:  # + notes: list[str] = []
def dedupe_listings(listings: pd.DataFrame) -> tuple[pd.DataFrame, list[Exclusion]]
    # input columns: symbol, name, exchange, isin, company_country, adv_usd
```
Member attrs: sector, listing_country, company_country, un_region, un_subregion, exchange, mcap_usd, adv_usd, name.

## Steps
- [ ] Write the failing tests:
  - `test_selection_union_minus_excludes` (regions [eu_uk] + countries [JP] − [IE])
  - `test_unknown_region_or_country_raises`, `test_requires_region_or_country`
  - `test_uncovered_country_is_a_note_not_an_error`
  - `test_foreign_line_excluded_by_listing_country`
  - `test_member_attrs_listing_and_company_country`
  - `test_listings_entity_upper_case` (lower case rejected)
  - `test_yahoo_country_aliases` (each alias resolves; unmapped stays suspect)
  - the existing de-dup tests, migrated to `company_country`
- [ ] Run the targeted tests. Expected: FAIL.
- [ ] Implement; re-key fixtures.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): select listings by named region and listing country (TASK-85)`.

Out of scope: stratifying by region (strata stay `sector`); company-country-based membership; MSCI/FTSE classification.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 listings entity is an upper-case ISO country; YAHOO_REGION renamed YAHOO_SCREEN_COUNTRY; fixtures re-keyed
- [x] #2 ListingScreen selects by regions and/or countries minus exclude_countries; unknown names/codes raise
- [x] #3 Membership is by listing country (MIC); foreign lines in a country screen are excluded with a counted reason
- [x] #4 Uncovered countries appear as snapshot notes, not errors; PopulationSnapshot.notes is in the hash
- [x] #5 Member attrs carry listing_country, company_country, un_region, un_subregion; EXCHANGE_COUNTRY removed
- [x] #6 No code or doc uses 'region' to mean a country outside the yfinance adapter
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
Worker: dispatch ctx_9f0b6fb3deab, worktree task-85. Started alongside TASK-77 despite shared core.md (user accepted the overlap; converge resolves).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker: ListingScreen selects by regions/countries minus exclude_countries (union resolved to countries, sorted); membership by listing country (mic_country); uncovered countries become PopulationSnapshot.notes ('listings not covered: CC', part of the hash); member attrs listing_country, company_country, un_region, un_subregion; EXCHANGE_COUNTRY removed (dedupe uses mic_country + company_country); YAHOO_REGION -> YAHOO_SCREEN_COUNTRY; listings entity upper-case, fixtures re-keyed screen_GB/screen_CH; YAHOO_COUNTRIES = M49 names + alias dict, PROFILE_NORMALISER_VERSION 4; finance.md + one core.md line. Commits 214fae8, 967bda3, 1b28448. pytest 1489 passed, ruff and pyright clean.
Review: 1 round, 3 findings, all resolved (provider.py docstrings; record_yfinance_fixtures.py takes upper-case countries; unknown-MIC reason 'unknown listing country (exchange <MIC>)'). provider.py and scripts/record_yfinance_fixtures.py are outside Files: coordinator authorised.
Verdict: approve.
Open points: (a) Ruling: 'not covered' signal invented without asking (the task said ask): fetch_screen returns an empty payload for an ISO country Yahoo cannot screen; a truly empty screen gets the same note. Coordinator accepted. (b) YFScreenPayload.region renamed to country: stored raw screen payloads need re-storing. (c) Real stores: re-store listings entities (upper case) and renormalise profiles (v4). (d) core.md is also edited by TASK-77 (separate hunks); converge resolves.

Landed dcbd0ca..dcbd0ca on main (squashed; rebased cleanly onto TASK-77, 1520 tests passed).
<!-- SECTION:FINAL_SUMMARY:END -->
