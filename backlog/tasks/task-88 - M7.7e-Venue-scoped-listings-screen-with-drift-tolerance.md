---
id: TASK-88
title: M7.7e Venue-scoped listings screen with drift tolerance
status: In Progress
assignee: []
created_date: '2026-12-05T09:18:51Z'
updated_date: '2026-12-05T09:32:13Z'
labels:
  - finance
milestone: m-6
dependencies: []
references:
  - documentation/design/finance.md
type: feature
ordinal: 88000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Fetch only the listings a campaign can actually draw from. Today `listings` pages through a country's whole Yahoo equity screen before any filter is applied. For `DE` that is about 77k quotes, mostly foreign lines on Frankfurt and Stuttgart: about 10 minutes of paging. The TASK-80 pilot then failed because Yahoo's reported total moved by 45 during the walk, and the all-or-nothing count check raised `ScreenError`. Spec: finance.md "yfinance screen (listings)" and "Universe campaign"; feedback: provider-neutral contracts, with yfinance quirks kept in the adapter.

The population snapshot stays complete and reproducible: it is still every listing that passes the population's filters. Only the work done to get there shrinks.

## Approach
1. **Venue-scoped listings.** The `listings` entity may be a country (`DE`, as today) or a country plus an ISO MIC (`DE:XETR`). Both are provider-neutral. The yfinance adapter maps the MIC to Yahoo's screen `exchange` code (e.g. XETR to GER) and adds it to the `EquityQuery` with `and`. An unmapped MIC is `empty`, reported like an uncovered country. The mapping lives in the adapter, next to `symbol_mic`.
2. **Population uses it.** When `listing_screen` has a `broker`, it requests one `listings` entity per allowed MIC in each selected country. It requests the whole country only when there is no broker, or the broker allows no MIC there. The exact broker check stays as a backstop. Exclusion counts for broker-excluded venues no longer appear, because those venues are not fetched. Say so in the docs.
3. **Tolerant count.** Keep pages sorted by ticker, de-duplicate by symbol, and accept a drift between collected and `total` of at most max(5, 0.5% of total). Record the drift in the payload, and as a population note when it is non-zero. A larger gap, or an early empty page, is still `ScreenError`.
4. **Optional coarse size floor.** Add one only if a venue-scoped screen is still more than about 10 pages. `intradaymarketcap` filters in the quote currency (minor unit for GBp), so any server-side floor must be a deliberately low bound in the adapter that can never drop a listing the exact USD filter would keep. Record the decision either way.

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/screen.py`, `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/provider.py`, `packages/alpha_nodes/src/alpha_nodes/universe.py`, `documentation/design/finance.md` (yfinance screen, Universe campaign, Geography where the entity is described)
- Tests: `packages/alpha_nodes/tests/test_yf_screen.py`, the listing_screen tests, `packages/alpha_nodes/tests/fixtures/yfinance/screen/` (add a recorded venue-scoped fixture, e.g. `DE:XETR`)

## Steps
- [ ] Failing tests first: entity parsing (`DE`, `DE:XETR`, malformed); a MIC-to-Yahoo exchange query is built; an unmapped MIC is `empty`; drift within tolerance gives `ok` with a recorded drift, beyond it `ScreenError`; duplicate symbols across pages are kept once; `listing_screen` with a broker requests per-MIC entities, and without one the whole country; replay of the recorded fixture.
- [ ] One live check only, to record the `DE:XETR` fixture and the Yahoo exchange codes for the MICs used by `ig_uk_share_dealing` in GB, DE, NL, AT. Note in finance.md Live findings the quote count and page count per venue.
- [ ] Implement; bump the `listings` normaliser version if the payload shape changes.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `feat(alpha_nodes): venue-scoped listings screen with drift tolerance (TASK-88)`.

Out of scope: lazy or partial populations, cross-stratification, the campaign config (TASK-80).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 listings accepts a country or country:MIC entity; the yfinance adapter scopes the screen to the mapped Yahoo exchange, and an unmapped MIC is empty
- [ ] #2 listing_screen with a broker fetches only the allowed venues per selected country
- [ ] #3 Count drift within tolerance is ok and recorded; larger gaps still raise ScreenError; duplicate symbols are kept once
- [ ] #4 A recorded DE:XETR fixture replays offline; finance.md is updated with the live findings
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
Worker: dispatch ctx_fc360bbcbcac, worktree task-88

round 1 sent: 7 findings (OUTSIDE test_universe.py and yf_replay.py accepted: the Files list was vague)

round 2 sent: 1 finding (coordinator reversed round-1 item 4: the operating-MIC expansion fired many empty fetches; a broker list must name each segment instead, documented)
<!-- SECTION:NOTES:END -->
