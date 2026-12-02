---
id: TASK-84
title: >-
  M7.7a Geography reference: ISO countries, UN M49 levels, MIC to country, named
  regions
status: Done
assignee: []
created_date: '2026-12-02T00:31:55Z'
updated_date: '2026-12-02T01:26:05Z'
labels:
  - finance
milestone: m-6
dependencies: []
references:
  - documentation/design/finance.md
type: feature
ordinal: 84000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A provider-neutral geography reference for the finance domain: every country's ISO code and name, its UN M49 region and sub-region, exchange MIC to country, and **named regions**, i.e. user-meaningful groupings of countries (EU + UK, Japan, North America, Australasia, EMEA...). It is built from public data, generated once and committed (so tests stay offline), and validated on load. It is standalone: nothing uses it until TASK-85 (M7.7b).

**Terminology (user, 2026-12-02).** The current code says "region" where it means a country, which is confusing. From here on:
- **country**: an ISO 3166-1 alpha-2 code, always **upper case** (`GB`, `JP`). Nothing else is called a country.
- **UN region / UN sub-region**: the UN M49 geographic levels (`Europe` / `Northern Europe`). They are always prefixed `un_` in names and attrs and are never called just "region".
- **region**: a *named set of countries* defined in `regions.yaml` (`eu_uk`, `japan`, `north_america`). That is the only meaning of "region".
- **listing country**: the country of a listing's exchange (MIC → country). It decides region membership (user, 2026-12-02).
- **company country**: the issuer's country as the profile reports it (`ProfileSchema.country`). It is used only by the home-listing de-dup rule and as information.

**Sources** (each recorded with its URL and retrieval date in `reference/README.md`):
- UN Statistics Division M49 "overview" table (https://unstats.un.org/unsd/methodology/m49/overview/). It gives ISO alpha-2, alpha-3, name, region, sub-region and intermediate region per country. Taiwan (`TW`) is not in M49, so it goes in `country_overrides.csv` with region Asia / sub-region Eastern Asia, documented.
- ISO 10383 MIC list (https://www.iso20022.org/market-identifier-codes, CSV). Keep MIC, operating MIC, ISO country and market name for the **active** MICs.
- EU member states (https://european-union.europa.eu/principles-countries-history/eu-countries_en): a 27-code list, dated.
- If a download has a different shape than described here, `ask`; do not substitute an unofficial mirror.

**Named regions** (`regions.yaml`). Each region has `name` (lower snake case), `description`, `include` and optional `exclude`. Entries are country codes (two upper-case letters) or other region names. Built-in base regions are generated, not written by hand: `eu` (the 27), and one per UN region and sub-region (`un_europe`, `un_northern_europe`, `un_eastern_asia`, ...). The shipped examples:
- `uk` = GB; `eu_uk` = eu + GB; `europe` = un_europe; `europe_ex_uk` = un_europe − GB; `nordics` = DK, FI, IS, NO, SE
- `japan` = JP; `north_america` = US, CA; `australia` = AU; `australasia` = AU, NZ
- `emea` = un_europe + un_africa + un_western_asia; `amer` = un_americas; `apac` = un_asia + un_oceania − un_western_asia

Resolution is recursive. An unknown name or code raises, and so does a cycle. The result is a sorted frozenset of country codes.

## Files
- Create: `packages/alpha_nodes/src/alpha_nodes/geography.py` (loaders, `Country`, `Region`, `resolve_region`, `mic_country`)
- Create: `packages/alpha_nodes/src/alpha_nodes/reference/{countries.csv, country_overrides.csv, mics.csv, eu.csv, regions.yaml, README.md}`
- Create: `scripts/build_geography.py` (one-off regenerator; uses the network, never run by tests)
- Modify: `documentation/design/finance.md` (new "Geography" subsection under the taxonomy section, with the terminology above)
- Modify: `packages/alpha_nodes/pyproject.toml` only if package data needs declaring
- Test: `packages/alpha_nodes/tests/test_geography.py`

## Interfaces
Consumes: nothing project-specific (pandas, pandera, pydantic, PyYAML or ruamel if already a dependency; otherwise `ask`).

Produces:
```python
class Country(BaseModel):          # frozen
    code: str                      # ISO alpha-2, upper case
    alpha3: str; name: str
    un_region: str | None; un_subregion: str | None   # None only for Antarctica-like M49 gaps
class Region(BaseModel):           # frozen
    name: str; description: str; include: list[str]; exclude: list[str] = []
def countries() -> Mapping[str, Country]           # cached; validated against a pandera schema
def regions() -> Mapping[str, Region]              # built-in base regions + regions.yaml
def resolve_region(name: str) -> frozenset[str]    # country codes; raises UnknownRegion / RegionCycle
def mic_country(mic: str) -> str | None            # ISO 10383; operating MIC or segment MIC
def is_country(code: str) -> bool
```

## Steps
- [ ] Write `scripts/build_geography.py` and run it once to produce the CSVs. Record the URLs, dates and row counts in `reference/README.md`.
- [ ] Write the failing tests:
  - `test_countries_cover_m49_plus_overrides` (e.g. GB, JP, TW present; upper case; alpha3 three letters)
  - `test_un_levels` (GB → Europe / Northern Europe; JP → Asia / Eastern Asia; AU → Oceania / Australia and New Zealand)
  - `test_example_regions_resolve` (parametrised: eu_uk has 28 codes incl. GB and DE, not CH; north_america == {US, CA}; australasia == {AU, NZ}; japan == {JP}; europe_ex_uk excludes GB; emea contains ZA and AE, not JP)
  - `test_unknown_region_or_code_raises`, `test_region_cycle_raises` (tmp yaml)
  - `test_mic_country` (XLON → GB, XETR → DE, XTKS → JP, XASX → AU, segment MIC resolves; unknown → None)
  - `test_every_regions_yaml_entry_is_known` (validates the shipped file)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/test_geography.py -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): geography reference: countries, UN M49, MICs, named regions (TASK-84)`.

Out of scope: using any of this in listings or the population (TASK-85); MSCI/FTSE development classification; issuer-country-based membership.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 countries() covers every M49 country plus TW, upper-case alpha-2, with UN region and sub-region
- [x] #2 regions.yaml ships eu_uk, uk, europe, europe_ex_uk, nordics, japan, north_america, australia, australasia, emea, amer, apac; all resolve; unknown names and cycles raise
- [x] #3 mic_country resolves operating and segment MICs from the ISO 10383 list
- [x] #4 Reference data is committed with source URLs and dates; tests never touch the network
- [x] #5 finance.md has a Geography subsection defining country, UN region, region, listing country, company country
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
Worker: dispatch ctx_8555d9c03b53, worktree task-84 (Orca run run_dd8bac60ab21)

Round 1 sent 2026-12-02 (37530fd): declare pyyaml, MappingProxyType for cached tables, drop no-op sort, replace the network test with an immutability test.

Round 3 sent 2026-12-02 (user ruling): Central Asia (un_central_asia: KG, KZ, TJ, TM, UZ) moves from apac to emea.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
alpha_nodes/geography.py: countries() (248 UN M49 countries + TW override; upper-case alpha-2, alpha3, name, un_region, un_subregion), regions() (generated eu and un_<level> base regions + regions.yaml: uk, eu_uk, europe, europe_ex_uk, nordics, japan, north_america, australia, australasia, emea, amer, apac), resolve_region (recursive; UnknownRegion, RegionCycle), mic_country (2304 active ISO 10383 MICs, operating and segment), is_country, load_regions(path). The reference CSVs were generated by scripts/build_geography.py (the only network use) and committed with sources, dates and row counts in reference/README.md. finance.md has a Geography subsection with the terminology. pyyaml is a direct alpha_nodes dependency. 1468 passed, ruff/pyright clean.

Review: 3 rounds. Round 1: declare pyyaml; the cached tables are MappingProxyType (read-only test); a no-op sort dropped; a vacuous network test replaced. Round 2: ruff format on the three new files. Round 3 (user ruling): Central Asia (un_central_asia) is in emea and excluded from apac. Worker rulings accepted: resolve_region takes an optional table and load_regions is public (for tmp-yaml tests); country codes in regions.yaml are quoted (a bare NO parses as false); MICs are ACTIVE only; the EU list was scraped from the EU site with a Netherlands alias to the M49 name; AQ has null UN levels.

Verdict: good to land; 4 commits (37530fd, 8bc6b4c, 1f30eb9, 7bdd993), squash on landing. Nothing open.

Landed a01b647..748ac49 on main (rebased onto 45d372f, fast-forward; not squashed by mistake, squash offered to the user; 1468 passed, ruff/pyright clean on 748ac49).
<!-- SECTION:FINAL_SUMMARY:END -->
