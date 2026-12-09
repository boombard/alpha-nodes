---
id: TASK-86
title: M7.7c Broker exchange allow-list for listing_screen (IG UK share dealing)
status: Done
assignee: []
created_date: '2026-12-02T01:18:54Z'
updated_date: '2026-12-05T08:33:30Z'
labels:
  - finance
milestone: m-6
dependencies:
  - TASK-84
  - TASK-85
references:
  - documentation/design/finance/universe.md
type: feature
ordinal: 86000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Limit a universe to what a broker account can buy, using a fixed per-account **list of exchanges** (user, 2026-12-02). It deliberately does **not** track tradability stock by stock. A listing on an allowed exchange counts as tradable; anything else is excluded with a counted reason. IG's quirks are recorded in design/finance/universe.md, not modelled.

**The account (user, 2026-12-02): IG UK share dealing.** The IG public API does not support share dealing ("Stockbroking not supported for Public API users"), so the list comes from the platform's share-dealing Exchanges filter:

| IG filter label | MIC |
|---|---|
| London Stock Exchange | XLON |
| Xetra | XETR |
| Euronext Amsterdam | XAMS |
| Vienna Stock Exchange - Cash Market | XWBO |
| Australian Stock Exchange Ltd | XASX |
| NASDAQ OMX NASDAQ Basic NYSE | XNYS |
| NASDAQ OMX NASDAQ Basic Amex | XASE |
| NASDAQ OMX - NASDAQ BASIC | XNAS |

**Left out: "Euronext Access Brussels"** (MLXB). It is only the small-company segment of Euronext Brussels; AB InBev, on the main market, is not offered. Yahoo's `.BR` suffix cannot tell the segments apart, so Brussels is not allowed at all.

**Matching.** A listing is allowed when its MIC, or its operating MIC from the TASK-84 MIC table, is on the list. So Nasdaq's segments (XNGS, XNMS, XNCM) count as XNAS.

**Quirks for design/finance/universe.md** (record them; do not model them):
- **Per stock, not per exchange.** Some big names are not offered at all (LVMH, AB InBev).
- **Foreign companies' Xetra lines.** Some are offered in EUR (Novo Nordisk, Nestlé, shown as exchange "IBIS" = Xetra). Not all are: LVMH is not. A foreign company's Xetra line that passes the filters may therefore not be buyable.
- **Exchanges missing from the filter.** Some are offered anyway (Neste on Helsinki, "HEX").
- **IG's "Country Code" is the company's country**, not the exchange's.
- **Some lines show no prices** but can still be bought.

Spot-checks were done 2026-12-02. Check a shortlisted name on the platform before dealing.

**Adapter gaps to close (yfinance):**
- `SUFFIX_MIC` gains `.AX` -> XASX and `.VI` -> XWBO.
- US symbols have no suffix and currently all map to `US_MIC = "XNYS"`. That would let OTC lines through as tradable (e.g. Nestlé's NSRGY ADR, large enough to pass the USD filters). The listings adapter must take the MIC of a US quote from Yahoo's quote exchange code (e.g. NYQ -> XNYS, NMS/NGM/NCM -> XNAS, ASE -> XASE). An OTC/pink code (PNK and similar) or an unknown code is `rejected` (`unknown_exchange:<code>`), like the unmapped suffixes. Check which field the screen quotes carry and what values appear in a replayed or recorded US page; if the field is missing, `ask`. LISTINGS_NORMALISER_VERSION +1 if normalised rows change.

## Files
- Create: `packages/alpha_nodes/src/alpha_nodes/brokers.py` (`Broker`, `brokers()`, `broker_allows`)
- Create: `packages/alpha_nodes/src/alpha_nodes/reference/brokers.yaml` (`ig_uk_share_dealing`, with a `checked` date and the IG labels as comments)
- Modify: `packages/alpha_nodes/src/alpha_nodes/universe.py` (`ListingScreen.broker`)
- Modify: `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/{provider.py, screen.py}` (suffixes; US exchange from the quote)
- Modify: `documentation/design/finance/universe.md` (a "Brokers" subsection with the list and the quirks above; Universe campaign YAML example)
- Test: `packages/alpha_nodes/tests/test_brokers.py`; modify `test_universe.py`, `test_yf_screen.py`; a small US screen fixture if none exists (no network in tests; recording one page is the only sanctioned network use, and only if no fixture has the field)

## Interfaces
Consumes: TASK-84 `mic_country` / MIC table (operating MIC), TASK-85 `ListingScreen`.

Produces:
```python
class Broker(BaseModel):            # frozen
    name: str; description: str; checked: date
    mics: list[str]                 # validated against the ISO 10383 table at load
def brokers() -> Mapping[str, Broker]          # cached, read-only
def broker_allows(broker: str, mic: str) -> bool   # MIC or its operating MIC is listed
class ListingScreen(Population):
    broker: str | None = None       # unknown name raises at validation
```
Exclusion reason: `exchange not offered by <broker>: <MIC>`. It is counted like the others and applied with the cheap filters, before profiles are fetched.

## Steps
- [ ] Write the failing tests:
  - `test_ig_share_dealing_mics` (the eight MICs; MLXB and XBRU not allowed)
  - `test_segment_mic_allowed_via_operating_mic` (XNGS)
  - `test_unknown_mic_in_yaml_raises` (tmp yaml)
  - `test_listing_screen_broker_excludes_with_reason`
  - `test_listing_screen_unknown_broker_raises`
  - `test_broker_filter_before_profiles` (counting fake store)
  - `test_suffix_ax_vi`
  - `test_us_quote_exchange_to_mic` (parametrised NYQ/NMS/NGM/NCM/ASE)
  - `test_us_otc_quote_rejected`
- [ ] Run the targeted tests. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff check, ruff format --check, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): broker exchange allow-list for listing_screen (TASK-86)`.

Out of scope: per-stock tradability (deliberately not modelled); any IG API use; preferring a tradable line in de-dup.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 brokers.yaml defines ig_uk_share_dealing with XLON, XETR, XAMS, XWBO, XASX, XNYS, XASE, XNAS; MICs validated against the ISO 10383 table
- [x] #2 ListingScreen.broker excludes listings on other exchanges with a counted reason, before profiles are fetched; segment MICs match via their operating MIC
- [x] #3 yfinance listings map .AX and .VI, and US quotes get their MIC from the quote's exchange code; OTC/unknown US codes are rejected
- [x] #4 design/finance/universe.md has a Brokers subsection with the IG list, the Brussels omission and the IG quirks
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
Worker: dispatch ctx_bf5de7311de9, worktree task-86

round 1 sent: 4 findings (base b901c05)

round 2 sent (user request): 1 finding (base 7affc36)

round 2 (user request) resolved in dd37d74: geography.py reads and validates mics.csv once (_mic_frame); verdict approve after 3 rounds
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Review summary (coordinator), 3 rounds, verdict: approve.

Round 2 (user request, fixed in dd37d74): geography.py reads and validates mics.csv once (_mic_frame).

Worker summary: brokers.py (Broker, load_brokers, brokers, broker_allows) and reference/brokers.yaml with ig_uk_share_dealing (8 MICs, validated against the ISO 10383 table). ListingScreen.broker excludes with `exchange not offered by <broker>: <MIC>` before the USD filters and profiles; segment MICs match via the operating MIC. yfinance: .AX/.VI suffixes; US quotes take their MIC from Yahoo's `exchange` code (YAHOO_US_EXCHANGE_MIC); OTC/unknown/missing codes are rejected. LISTINGS_NORMALISER_VERSION 2 -> 3. design/finance/universe.md gains a Brokers subsection. Commits b901c05, 7affc36; pytest 1538 passed, ruff and pyright clean.

Round 1 (4 findings, all fixed in 7affc36): MIC loader de-duplicated into geography.operating_mic/is_mic (geography.py added to Files by the coordinator); suffix rule shared via screen.has_exchange_suffix (in screen.py to avoid a circular import); docs say US listings stored before v3 must be fetched again (renormalising rejects them as unknown_exchange:missing); fmt: skip removed.

Open points / rulings for the human:
- Action needed after landing: re-fetch stored US listings (v2 payloads lack `exchange`).
- The worker made one live yf.screen call (2026-12-05) to confirm the `exchange` field; tests use synthetic US quotes, no recorded fixture.
- normalise_listings docstring has an awkward short line ("(`no_currency`). Price, market"). Cosmetic.
- broker_allows raises KeyError for an unknown broker name (ListingScreen validates the name earlier).

Landed 20debcf..20debcf on main
<!-- SECTION:FINAL_SUMMARY:END -->
