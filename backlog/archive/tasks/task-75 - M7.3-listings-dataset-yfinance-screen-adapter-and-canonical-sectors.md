---
id: TASK-75
title: M7.3 listings dataset, yfinance screen adapter and canonical sectors
status: Done
assignee: []
created_date: '2026-11-30T09:05:30Z'
updated_date: '2026-11-30T11:11:37Z'
labels:
  - finance
milestone: m-6
dependencies: []
references:
  - documentation/design/finance.md
type: feature
ordinal: 75000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A `listings` dataset and a yfinance screen fetch: the full paginated equity screen of one region (not the top-N by volume), cached through the source store so a population snapshot is replayable offline. Spec: `documentation/design/finance/universe.md` (Universe campaign; Providers; yfinance fetching and throttling); core.md Source store. Independent of the core campaign tasks.

**Provider-agnostic contracts (user, 2026-11-30): sector, strata and regions must not depend on yfinance.**
- **Canonical sectors.** `alpha_nodes/sectors.py` owns `SECTORS`, a finance-owned list of 11 GICS-style sector names. `ProfileSchema.sector` is checked `isin=SECTORS` (nullable). The yfinance profile adapter maps Yahoo's sector names onto it with an explicit dict. An unmapped name becomes null with a quality reason (`unmapped_sector:<raw>`), never a guess. Bump the profile normaliser version and renormalise; say in worker_done that stored profiles need `renormalise`. A paid feed later maps its own taxonomy onto the same list, so quotas, strata and `exclude_sectors` never change with the provider.
- **Region = ISO 3166 alpha-2 country code** (lower case, e.g. `gb`, `ch`) as the `listings` entity. The adapter translates it to whatever the provider's screen needs (for Yahoo, its region code).
- Rewrite design/finance/README.md "Sector taxonomy" (currently "yfinance's sector names") to say this.

**One sanctioned live recording:** run the fixture recorder once for regions `gb` and `ch` (only sanctioned network use). Record what you find out in finance.md:
- whether Yahoo's `intradaymarketcap` screen filter is in USD or local currency;
- the page size and any total-result cap;
- the shape of the quote fields;
- how many listings a region returns.

Use what you find to decide whether the fetch needs a coarse server-side floor. If it does, the floor is a `WorkItem` param, so it is part of the cache key. Exact filtering happens in the population (M7.7), not here.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/datasets.py`: `ListingSchema`, `LISTINGS`, added to `DATASETS`
  - `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/provider.py`: `listings` capability, dispatch, normaliser version
  - `packages/alpha_nodes/tests/yf_replay.py` (screen replay)
  - `documentation/design/finance/README.md`: Datasets table + a "yfinance screen" subsection under Providers. Do not edit the Universe campaign section; M7.7 owns it.
- Modify (sectors): `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/profile.py` (sector mapping, normaliser version), `ProfileSchema` in `datasets.py`
- Create: `packages/alpha_nodes/src/alpha_nodes/sectors.py`, `packages/alpha_nodes/providers/yfinance/screen.py`, recorded fixtures under `packages/alpha_nodes/tests/fixtures/yfinance/screen/`
- Test: `packages/alpha_nodes/tests/test_yf_screen.py`, extend `packages/alpha_nodes/tests/test_yf_profile.py`

## Interfaces
Consumes: `Dataset`, `WorkItem`, `FetchOutcome`, `RawResponse`, `NormalisedMeta`, `YFinanceProvider`, `symbol_mic`, `units.py` currency helpers, `MONEY`/`MONEY_PER_SHARE`/`COUNT` units.

Produces:
```python
# datasets.py
class ListingSchema(pa.DataFrameModel):
    symbol: Series[str]; name: Series[str] = pa.Field(nullable=True)
    exchange: Series[str]            # MIC (via symbol_mic), like ProfileSchema.exchange
    currency: Series[str]            # as quoted (may be GBp; the population converts)
    price: Series[float] = pa.Field(gt=0, nullable=True, metadata=_unit(MONEY_PER_SHARE))
    market_cap: Series[float] = pa.Field(gt=0, nullable=True, metadata=_unit(MONEY))
    avg_volume_3m: Series[float] = pa.Field(ge=0, nullable=True, metadata=_unit(COUNT))
LISTINGS = Dataset(name="listings", frame_schema=ListingSchema, key_columns=("symbol",), axis="none",
                   ttl=timedelta(days=7), empty_ttl=timedelta(days=7))   # entity = ISO 3166 alpha-2 country, e.g. "gb"
# sectors.py
SECTORS: tuple[str, ...]   # canonical, provider-neutral sector names
# providers/yfinance/screen.py
class YFScreenPayload(BaseModel): region: str; total: int; quotes: list[dict[str, Any]]   # only the fields we normalise
def fetch_screen(region: str, *, page_size: int, session: Any = None) -> YFScreenPayload   # every page, or raises
def normalise_listings(payload: YFScreenPayload) -> pd.DataFrame
```
Semantics:
- **All or nothing.** A page that fails mid-way makes the whole item an `error` (retried, never cached), never a partial `ok`. If the pages collected don't match `total`, that is an error too.
- A region with no quotes is `empty`. An unknown region code is `error`, with a message naming it.
- Quotes without a symbol are dropped. A duplicate symbol across pages is kept once (the first).
- The yfinance quirks stay in the adapter; the dataset contract stays provider-neutral (provider abstraction rule: a paid feed must be able to replace yfinance).
- No glossary entries: listings never reach an AI lens.

## Steps
- [ ] Record fixtures (gb, ch) with the recorder, then write the failing tests:
  - `test_screen_replay_gb_normalises` (rows > 0, schema valid, MIC exchange, symbols unique)
  - `test_screen_paginates_until_total` (fake session with 3 pages)
  - `test_screen_page_failure_is_error_not_partial`
  - `test_screen_short_count_is_error`
  - `test_screen_empty_region_is_empty`, `test_unknown_region_is_error`
  - `test_listings_through_source_store_cached` (second `get` makes no provider call)
  - `test_listings_dataset_registered`
  - `test_profile_sector_mapped_to_canonical` (parametrised over every Yahoo sector name in the map)
  - `test_profile_unmapped_sector_is_null_with_reason`
  - `test_profile_schema_rejects_non_canonical_sector`
- [ ] Run `uv run pytest packages/alpha_nodes/tests/test_yf_screen.py -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): listings dataset and yfinance screen (TASK-75)`.

Out of scope: USD filters, sector, de-duplication and the population (M7.7); other providers.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 LISTINGS dataset (entity = region) is registered; screen fixtures for gb and ch recorded once and replayed
- [x] #2 Screen paginates to the reported total; a failed page or short count is an error, never a partial ok
- [x] #3 Listings are cached through the source store (second get makes no provider call)
- [x] #4 finance.md records the live screen findings (mcap filter currency, page size, caps, region sizes)
- [x] #5 Profile sector is a canonical SECTORS name mapped in the yfinance adapter; unmapped names are null with a reason; listings entity is an ISO country code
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
Worker: dispatch ctx_3b4b5f6d0304, worktree task-75 (Orca run run_786c981897fd)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
listings dataset (ListingSchema, LISTINGS: entity = ISO alpha-2 region, key symbol, TTL 7d) and yfinance screen (providers/yfinance/screen.py: YAHOO_REGION explicit map, paginated fetch_screen 250/page sorted by ticker, all-or-nothing with ScreenError on short count, normalise_listings with injected mic); canonical SECTORS (alpha_nodes/sectors.py), YAHOO_SECTORS map in the profile adapter, unmapped -> null + unmapped_sector:<raw>, ProfileSchema.sector isin SECTORS; PROFILE_NORMALISER_VERSION 2 -> stored profiles need renormalise after landing. Live recording 2026-11-30 (gb 5,795, ch 601): intradaymarketcap filters in quote currency (minor unit for GBp), page size 250, no cap; no server-side floor. Recorder: record_yfinance_fixtures.py --screen gb ch. 1374 passed, ruff/pyright clean. Review: 1 round (recorder screen mode, mic param instead of lazy import), resolved. Accepted outside Files: test_datasets.py, test_yf_provider.py, test_glossary_finance.py (dataset set), record_yfinance_fixtures.py. Verdict: good to land; 2 commits (716d83d, 11929cd), squash on landing. Open: gb .XC (1,415) / .IL (917) / .AQ (47) rows are rejected as unknown_exchange_suffix (ruling pending); 1 MB gb fixture.

Landed 9da04f1..9da04f1 on main (squashed). Stored profiles still need renormalise (normaliser v2).
<!-- SECTION:FINAL_SUMMARY:END -->
