# yfinance live findings

Moved out of `documentation/design/finance.md` (measured 2026-11-25 to 2026-12-08, yfinance 1.8.0). Evidence behind the rules in `documentation/design/finance/providers.md`; the design files keep the rules and link here.

## Live findings (yfinance screen)

**Live findings** (recorded 2026-11-30, yfinance 1.8.0, countries `GB` and `CH`; the only network use
of this task):

- **Market-cap filter currency.** `intradaymarketcap` filters in the **quote currency, not USD**, and
  for minor-unit currencies in the minor unit: with `gt 1e9` on `GB`, AFP.L (quoted in GBp, `marketCap`
  10.0m GBP = 1.0e9 pence) and BCG.L (EUR 1.0e9) both pass. A single USD floor therefore cannot be
  expressed server-side, and the screen's `marketCap` field itself is in the major unit.
- **Page size and caps.** 250 per page. **Yahoo serves at most 10,000 results per screen**
  (`YAHOO_SCREEN_MAX_RESULTS`, observed live on `FR`, 2026-12-07: the walk stopped at offset 10,000
  while `total` stayed 27,606; a page at offset 10,000 was empty on `GB` too). `fetch_screen` reads
  `total` from the first page and, when it exceeds the cap, raises `ScreenError` at once (naming the
  entity, total and cap, and suggesting a broker or a venue entity `CC:MIC`); it is an `error`, never
  a partial `ok`. A total at the cap walks normally. `GB` (5,795) paged in full, with offsets up to 5,750. Paging by `ticker`
  gave no duplicate symbols and no missing ones (collected equals `total` in both countries).
- **Country sizes.** `GB`: 5,795 listings (24 pages); `CH`: 601 (3 pages). `GB` includes foreign
  lines quoted on London venues (JPY, USD, EUR, CHF, SEK...): 2,129 GBp, 1,486 EUR, 1,191 USD of 5,795.
  Venues by symbol suffix in `GB`: `.L` 3,416, `.XC` 1,415, `.IL` 917, `.AQ` 47. `CH` is all `.SW`
  (563 CHF, 38 USD).
- **Quote fields.** Each quote has dozens of fields; the ones read are `symbol`, `longName` /
  `shortName`, `currency` (as quoted, e.g. `GBp`), `regularMarketPrice`, `marketCap` (int, major
  unit) and `averageDailyVolume3Month`. Gaps are common: in `GB`, `marketCap` is null on 2,353 of
  5,795 quotes, volume missing on 483, `longName` on 267; in `CH`, 331 / 309 / 301 of 601. Price and
  currency were always present. The payload keeps only these fields. No sector or country field.
- **Floor decision: none.** A full country is 3 to 24 requests, so the fetch has no server-side floor
  and no `WorkItem` param; a floor in local currency would be wrong across currencies anyway. If a
  country ever needs one, it must be a `WorkItem` param (part of the cache key).
- **Venue screens (live 2026-12-05, TASK-88).** One run of the venue-scoped screen for each MIC
  `ig_uk_share_dealing` offers in GB, DE, NL and AT, all with drift 0: `GB:XLON` 3,475 quotes (14
  pages, 8 s), `DE:XETR` 2,381 (10 pages, 7 s; recorded as the fixture: 2,344 EUR, 36 USD, 1 CHF;
  1,237 have no market cap, 899 are at or above 300m), `NL:XAMS` 377 (2 pages, 1 s), `AT:XWBO` 7,995
  (32 pages, 17 s: Vienna lists many foreign lines under the Austrian region). Whole-country `DE`
  (about 77k quotes, mostly Frankfurt and Stuttgart lines) took about 10 minutes. The Yahoo exchange
  codes accepted per region are in yfinance's `EQUITY_SCREENER_EQ_MAP["exchange"]`: `LSE`, `GER`,
  `AMS`, `VIE` for these four.
- **Size floor decision (TASK-88): none.** `GB:XLON`, `DE:XETR` and `AT:XWBO` exceed 10 pages, but
  the longest venue screen took 17 s, so there is nothing to save. A server-side `intradaymarketcap`
  floor would also drop quotes with no market cap from the snapshot (their `no market cap`
  exclusions would vanish from the counts), and the adapter does not know `min_mcap_usd`, so no
  fixed bound can promise never to drop a listing the exact USD filter would keep. Revisit only
  with a `WorkItem` param.

## Sector-less profiles

- **Sector-less profiles (offline, stored raw responses, 2026-12-06, TASK-109).** Of 760 stored profiles
  (one latest raw response per listing), 117 have no sector, and every one is
  `quoteType` EQUITY with no `sector` and no `industry` in the *raw* payload. None is stale: all 117 are
  v4 or later and re-normalising changes nothing for them. Causes:
  - **75 UK investment trusts and companies** (all `.L`, 83 to 103 fields, no `sector`, `industry`,
    `country`, `longBusinessSummary` or address): Yahoo has no typed field for them (`category`,
    `fundFamily` and `legalType` are absent too). 71 are classified `Investment Funds` by
    `classify_industry` (sector stays null); 4 stay unclassified because their name has no fund word
    (`AAS.L` Aberdeen Asia Focus PLC, `JEMI.L`, `JMGI.L`, `UKW.L` Greencoat UK Wind).
  - **41 London lines of US and European operating companies** (`0QYP.L` Microsoft, `0R1W.L` Walmart,
    `0QZO.L` Disney, `0R2V.L` Apple, `0BOE.L` Boeing, and Nokia, Sanofi, ASML: 38 US, 3 other). The
    payload is full (140 to 154 fields, with country and business summary) but Yahoo gives no sector or
    industry on these `0XXX.L` International Order Book lines, so `renormalise` alone cannot fix them.
    Fixed at fetch time by the primary-listing lookup (design/finance/providers.md, Primary-listing lookup; normaliser v7).
  - **1 operating company with a profile-less payload** (`LIN.DE`, Linde plc): no sector, no fund word.
    Same lookup (Linde's primary line is `LIN`).
  The stored v1 profiles carry Yahoo's own sector names and need `renormalise`
  (`store.renormalise("profile", "yfinance")`), as does everything after the v6 bump to pick up the
  fund classification: the 71 funds above only become `Investment Funds` after it.
- **Primary-listing lookup, live record (2026-12-06).** `0QYP.L` resolves to `MSFT` (Technology, Software - Infrastructure), `LIN.DE` to `LIN` (Basic Materials, Specialty Chemicals). Cost: up to 1 search plus 4 `.info` calls per eligible listing (about 46 of 760 stored profiles, 4 of them funds with no fund word that find no match). New dry-run counts could not be taken offline: they depend on live search results, and only the two recorded cases (Microsoft, Linde) were run. Yahoo's search never returns the `0XXX.L` lines (the recorded Microsoft search has `MSFT` and its foreign lines, not `0QYP.L`).
- **Fund classification gaps.** The name heuristic also catches investment companies such as 3i Group Ord and Molten Ventures Ord, which `quality_value` excluding them is consistent with. The remaining gaps are the 4 funds above, and operating companies whose primary listing the lookup cannot confirm.

## Secondary UK venues (TASK-79)

Recorded `GB` screen of 5,795 quotes: `.L` 3,416 mapped; `.XC` Cboe 1,415; `.IL` LSE International 917; `.AQ` Aquis 47. `.AQ`: 35 rows have a market cap, the largest about 650k GBP, so none could pass a realistic `min_mcap_usd`. `.XC`/`.IL`: foreign companies' secondary lines quoted in EUR/CHF/SEK, whose home listings are screened under their own country (DE, FR, CH...); mapping them would add hundreds of lines that de-duplication removes again.

## Holiday filler bars

Seen live 2026-12-08: 726 of 759 suspect GB bars. 30 FTSE large caps from 2003: zero volume on 720, flat bars equal to the previous close on 657. Filler bars appear before 2006 on XLON, XETR, XWBO, and on 2011-04-29.

## Verified by recorded fixtures (yfinance fetching and throttling)

Recorded 2026-11-25 with yfinance 1.8.0; see `packages/alpha_nodes/tests/fixtures/yfinance/README.md`.

- The cache setter is `yfinance.cache.set_cache_location`, and `HAS_CURL_CFFI` is in
  `yfinance._http`. The per-request timeout is the `timeout=` argument of `history`
  (`config.network` has only `proxy` and `retries`).
- An unknown symbol first answers a bare `HTTPError 404` (status on `exc.response`), and
  `YFTzMissingError` only after yfinance has cached the missing timezone (third call). Both
  are classified `empty`; the 404 is not left to retries.
- `YFPricesMissingError` for a weekend range on a known symbol is raised with the timezone
  known, giving an `ok` empty interval.
- LSE bars come back in GBp, with yfinance's own `Repaired?` flag true on most rows, so
  `yf_price_repair` is common there and is not by itself a quality signal.
- (TASK-32, canary run 2026-11-25) `.info` has no `firstTradeDateEpochUtc`; the first trade
  date is `firstTradeDateMilliseconds`. `Ticker.isin` is `"-"` for most non-US symbols and
  was wrong for ASML.AS (an `AR...` ISIN), so the profile ISIN is a hint, never a join key.
  `financialCurrency` differs from the trading currency for BP.L, HSBA.L (USD), VOD.L (EUR)
  and ALCLS.PA (USD). An ETF (VUSD.L) has no `sharesOutstanding`, so it is `suspect`.
- **Request counts** (canary, live): a history fetch costs 3-5 HTTP requests on a symbol's
  first sight and 1-2 once caches are warm; `repair=True` adds 2 requests for GBp symbols
  (3 vs 1) and none for AAPL. A profile (`.info` + `.isin`) costs 3-4 first sight and 2 warm.
  The limiter's one-request-per-item assumption undercounts; TASK-37 should weight it.
- Four concurrent workers over 11 symbols (prices and profile), both with freshly relocated
  tz/cookie cache files (cold) and warm, raised no "database is locked", crumb or rate-limit
  errors. A brand-new process's very first concurrent request is not covered.
- Yahoo answers `.info` for an unknown symbol with a non-empty stub dict; no `currency` in
  `.info` is therefore classified `empty`. Illiquid LSE names (Braime Group, BMT.L: 213 of 506
  bars at zero volume) keep a bar for every session with the close carried forward, so
  missing sessions is not the no-trade signal there; zero volume is.

## Quirk-table evidence

- Ratios in percent vs fraction: alpha-capture fixture `metrics_aapl.json` (`debt_to_equity` 102.63 = 1.03x scored as extreme leverage by its `fundamentals.py`/`growth.py`); yfinance reports 2025-26 (`dividendYield` now a percent, `trailingAnnualDividendYield` a fraction).
- GBp/GBX: yfinance #280, #2866, #2924; `fast_info.market_cap` 100x bug (PR #3047, Nov 2026); alpha-capture fixture HSBA.L.
- Reporting vs trading currency: yfinance #1976 (maintainer: use `financialCurrency`), PR #2632 (open).
- Price history errors: yfinance price-repair docs; #2621, #2964. Statement columns: #2584. Few periods: #1747 (confirmed 2026-11-26: every canary statement has 5 yearly columns, BP.L's balance sheet 4, the oldest 85-98% NaN, so exactly 4 annual periods survive the 70% rule). Empty statement frames: #2790/#2791. `.info` staleness: #2042 (weak).
- Capex sign: verified 2026-11-26, `Capital Expenditure` is negative on all nine canaries.
- Illiquid names: BMT.L has runs of 9 identical zero-volume closes and Yahoo carries the close forward, so fixtures show no single missing sessions.
- Screener omits sector: alpha-capture `universe/AGENTS.md`. No scale flag for thousands/millions: none found in alpha-capture history or yfinance issues.
