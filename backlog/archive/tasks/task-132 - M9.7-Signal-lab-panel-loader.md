---
id: TASK-132
title: M9.7 Signal-lab panel loader
status: Done
assignee: []
created_date: '2026-12-08T04:49:57Z'
updated_date: '2026-12-08T08:51:35Z'
labels:
  - finance
milestone: m-9
dependencies:
  - TASK-128
  - TASK-129
references:
  - documentation/design/finance/evaluation.md
  - documentation/design/core/source-store.md
type: feature
ordinal: 128000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The panel loader: from a `MarketSpec` to a `PricePanel` (wide total-return and close frames, sectors, formation dates, coverage), through the source store. It fixes the two remaining spike findings in the loader rather than in the provider (documentation/research/library-evaluation-signal-lab.md, section 5, findings 2 and 3): a symbol with no bars in the requested range must not abort the fetch, and late starts (late listings, renamed tickers) are counted, never silent. Conventions: design/finance/evaluation.md, Evaluation, "Signal lab" (Universe, Formation dates); core.md, Source store.

**Design rules (TASK-127 planning):**
- **Universe.** `population`: `await market.population.snapshot({"sources": store})`, members sorted by `mcap_usd` descending and cut to `top_n_by_mcap`; population exclusions are not repeated, its notes go to `coverage.notes`. `symbols`: the pinned list; `ensure("profile", symbols)` first (a symbol whose profile is `empty` is an exclusion `"no profile"`).
- **Per-symbol interval.** Start = `max(history_start, profile listing_date)` (listing date unknown: `history_start`); end = the store clock's today. A symbol whose listing date is after the end is excluded (`"listed after the history window"`) and never fetched. This is what avoids Yahoo's "no bars for a range with sessions" `error`, which the circuit breaker counts.
- **Fetch.** `ensure("prices", chunk, interval)` in chunks of up to 50 symbols sharing an interval start; if a chunk raises `SourceUnavailable`, retry its symbols one by one and record each failure as `"fetch error: <first 80 chars>"`. `GlobalFailure` propagates (a rerun resumes from the store). The store must be writable unless `offline=True`, in which case nothing is fetched and a missing symbol is `"not stored (offline)"`.
- **Frames.** `total_return(slice.frame)` per symbol (the existing adapter); columns joined on the union of bar dates; a symbol with no rows is `"no bars"`. `late_start` = symbols whose first bar is after `formation_start + bar_tolerance_days`. `suspect_bars` = count of `suspect` bars.
- **Formation dates.** The last session of each month on `calendar_mic` (`markets.sessions`), from `formation_start` to `formation_end`; when `formation_end` is None, the last month-end that is at least one month-end before the last panel bar (so every date has a 1-month forward return).
- Sectors from the profile (`sector`, canonical or None).

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/panel.py`
  - `packages/alpha_nodes/tests/evaluation/test_panel.py`

## Interfaces
Consumes: `LabSpec`, `MarketSpec`, `PricePanel`, `PanelCoverage`, `PanelExclusion`, `PANEL_SCHEMA` and the `price_feed` fixture (contracts task); `markets.sessions` and `CALENDAR_START` (calendar task); `ListingScreen.snapshot`; `SourceStore.ensure/query`, `SourceUnavailable`, `GlobalFailure`; `alpha_nodes.series.total_return`.

Produces:
```python
# evaluation/panel.py
async def load_panel(spec: LabSpec, market: MarketSpec, store: SourceStore,
                     *, offline: bool = False) -> PricePanel
def month_end_sessions(mic: str, start: date, end: date) -> pd.DatetimeIndex   # last session of each month in [start, end]
```

## Steps
- [ ] Write the failing tests (all on the `price_feed` fixture, offline from the network):
  - `test_month_end_sessions` (XLON 2024: 12 dates, e.g. 2024-03-28 for March because of Good Friday)
  - `test_load_panel_pinned_symbols` (frames pass `PANEL_SCHEMA`, tr starts at 1.0 per symbol, sectors filled, coverage counts)
  - `test_listed_after_window_never_fetched` (feed's fetch log has no prices request for it; exclusion reason)
  - `test_listing_date_clips_request_start` (the feed saw a start equal to the listing date)
  - `test_no_bars_symbol_is_exclusion_not_abort` (one symbol with no bars among 8: the other 7 load)
  - `test_chunk_failure_falls_back_per_symbol` (an `error` symbol: the rest load; exclusion carries the message)
  - `test_late_start_counted`
  - `test_population_top_n_by_mcap` (a 6-listing population, top 3 kept, largest first)
  - `test_offline_missing_symbol_reported` (second load offline: stored ones load, an unstored one is `"not stored (offline)"`)
  - `test_formation_end_default_leaves_one_month`
- [ ] Run `uv run pytest packages/alpha_nodes/tests/evaluation/test_panel.py -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): signal-lab panel loader (TASK-<n>)`.

Out of scope: changing the yfinance provider or the store's circuit breakers (if the demo shows the error streak still trips on real data, that is a follow-up); a symbol-history (rename) source; FX conversion (returns are ratios in each listing's own currency); signals and forward returns.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 load_panel builds a PricePanel from a listing_screen population (top_n_by_mcap) or a pinned symbol list, passing PANEL_SCHEMA
- [x] #2 A symbol listed after the window is never fetched; each request starts no earlier than the profile listing date
- [x] #3 A symbol with no bars or a failed fetch is a counted PanelExclusion with its reason and the other symbols load
- [x] #4 Coverage counts late starts and suspect bars; offline loads serve stored symbols and report unstored ones
- [x] #5 month_end_sessions returns the last session of each month on the market calendar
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
Worker: dispatch ctx_04490e1a5436, worktree task-132

round 1 sent: 1 findings

round 2 sent: 1 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: signal-lab panel loader evaluation/panel.py (load_panel, month_end_sessions, default formation end) with 12 tests, plus a Panel loader bullet in documentation/design/finance/evaluation.md (outside Files, accepted: CLAUDE.md requires doc updates in the same change). Commits fda21fb, 949ddcc, e0ffffd, 0f832ec, 699a92d (e0ffffd alone has a failing test, fixed by 0f832ec; squashed on landing). All ACs met per worker; worker reports pytest -m '' 2071 passed, ruff and pyright clean; reviewer reran test_panel.py (12 passed).

Rounds: 3. Round 1: a failing single-symbol chunk was retried per symbol (duplicate request, extra circuit-breaker hit); fixed. The worker also fixed a crash when every symbol in a market is excluded (schema validation needs a column). Round 2: that empty-panel path had no assertions; added test_all_excluded_market_gives_empty_panel. Round 3: NO FINDINGS.

Rulings reviewed (all accepted): profiles ensured for population members, sector falls back to the population attribute; 'no profile' exclusion for pinned symbols online only, offline reports 'not stored (offline)'; month_end_sessions is literal (an explicit mid-month formation_end gives a non-true month-end for that month), the default end uses complete months only; a read-only store with offline=False raises the store's own RuntimeError.

Behaviour note: panels are ragged, not truncated: each symbol is fetched from max(history_start, its listing date), the index is the union of bar dates, and late listings are NaN before listing and counted in late_start.

Open points: none.

Landed 4d4a3fb..4d4a3fb on main
<!-- SECTION:FINAL_SUMMARY:END -->
