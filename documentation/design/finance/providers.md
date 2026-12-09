# Finance providers and data quality

Providers (yfinance, EDGAR), the yfinance screen that builds `listings`, profile repairs (primary listing, fund classification), fetching and throttling, data-quality principles and quirks, provider fallback, point-in-time and currency rules, and known data limitations. Measured evidence is in `documentation/research/yfinance-live-findings.md`; operator steps in `documentation/operations.md`.

## Providers

- **`YFinanceProvider`**: prices, profile, fundamentals (no filing dates → `pit_reliable=false`), news (recent only), screen (`yf.screen` + `EquityQuery`, countries e.g. `GB`, `DE`, `FR`, `NL`, `CH`, `SE`).
  - The only place that knows yfinance column names, quirks, throttling, retry and error classification.
  - Must classify: rate-limit → backoff/retry; unknown ticker → `empty`; repeated connection failure → `GlobalFailure`.
  - See "yfinance fetching and throttling" below for how it declares capabilities.
- **`EdgarProvider`**: US fundamentals from SEC XBRL "company facts" (has filing dates → `pit_reliable=true`), and 10-K text sections. It must send a descriptive User-Agent as SEC requires. That value comes from local config/env, not committed (fundamentals.md, Providers).
- Provider per dataset is chosen in run config: `providers: {prices: yfinance, fundamentals: [edgar, yfinance]}`. A list means fallback order, and the provider used is recorded per fact.
- Adding a provider = one adapter class + one mapping per dataset it supports.
- Fetch nodes are **generic**: one `DatasetFetch(dataset="prices")` node type parameterised by dataset, not a node class per provider × dataset.

### yfinance screen (listings)

`listings` is one full, paginated equity screen per country, or per venue of a country (`yfinance.screen` with an `EquityQuery("eq", ["region", <yahoo screen code>])`, and for a venue `and` an `eq`/`is-in` on `exchange`; "region" and "exchange" are Yahoo's words, used only here), stored as a `YFScreenPayload` through the source store, so a population snapshot is replayable offline and not refetched inside its 7-day TTL. Code: `providers/yfinance/screen.py`; fixtures: `tests/fixtures/yfinance/screen/` (GB, CH, DE:XETR).

- **Country and venue.** The `listings` entity is an upper-case ISO 3166 alpha-2 code, or `CC:MIC` (an ISO 10383 MIC that belongs to that country; `parse_listings_entity`); lower case or any other malformed entity is an `error` naming it. `YAHOO_SCREEN_COUNTRY` maps the country to the code Yahoo's screen filter takes (identical for every country Yahoo lists, but explicit). `YAHOO_SCREEN_EXCHANGE` (in `screen.py`, next to the suffix and US exchange tables) maps a MIC to the Yahoo `exchange` code(s) the screen takes (XLON LSE, XETR GER, XAMS AMS, XWBO VIE, US MICs the inverse of `YAHOO_US_EXCHANGE_MIC`, and the other `SUFFIX_MIC` venues); the screen is the country filter `and` the exchange. A real country Yahoo does not list, or a MIC with no mapping, is `empty` (no request is made), which the population reports as a `listings not covered: <entity>` note.
- **Pages.** `size=250` (Yahoo's maximum; `yf.screen` refuses more), `sortField="ticker"` ascending so offsets stay stable across the walk. Pages are requested until the offset reaches the reported `total`.
- **Result cap.** Yahoo serves at most 10,000 results per screen (`YAHOO_SCREEN_MAX_RESULTS`). `fetch_screen` reads `total` from the first page and, when it exceeds the cap, raises `ScreenError` at once (naming the entity, total and cap, and suggesting a broker or a venue entity `CC:MIC`); it is an `error`, never a partial `ok`. A total at the cap walks normally.
- **Tolerant count.** Yahoo's `total` moves while a long walk runs. Symbols are de-duplicated across pages; the gap between the symbols collected and the last `total` is the payload's `drift`, accepted up to `max(5, 0.5% of total)` (`drift_tolerance`). A non-zero drift is an `ok` outcome whose message (`count drift <n>`) is in the attempt log, and the population turns it into a snapshot note. An empty page ends the walk, even an early one: if the gap is then within the tolerance the screen is `ok` with that drift (a deliberate choice, since the total can move while the screen runs dry), and beyond it `ScreenError`. Symbol-less quotes are skipped before the de-duplication, so they never count as collected.
- **All or nothing.** A page that fails makes the whole item an error (classified like any yfinance call: rate limit, unreachable, else retryable `error`); a gap beyond the tolerance is an `error` too (`ScreenError`). Neither is ever cached or stored as a partial `ok`. A country or venue with no quotes is `empty`.
- **Normalisation.** Quotes without a symbol are dropped; a repeated symbol keeps its first occurrence. The exchange is the MIC of the symbol's Yahoo suffix (`symbol_mic`). A suffix we do not map (Cboe `.XC`, Aquis `.AQ`, LSE International `.IL`) makes the row `rejected` (`unknown_exchange_suffix:<suffix>`, empty exchange): stored, counted by `stats`, hidden from the default read. Missing or non-positive price, market cap and volume are null, never 0. Currency stays as quoted, and `market_cap` is converted into that unit: Yahoo's `marketCap` is in the major unit even for a GBp quote, so the adapter multiplies it by the minor-unit divisor; the population converts to USD.
- **Not here.** Exact filtering (USD market cap, sector, de-duplication of cross-listings) is the population's job. Listings carry no sector: Yahoo's screen quotes have none, so sector comes from `profile` after the cheap filters (universe.md, Universe campaign).
- **Floor decisions: none.** The market-cap filter (`intradaymarketcap`) is in the quote currency, and in the minor unit for minor-unit currencies, so no server-side USD floor can be expressed. No server-side floor on size either: the longest venue screen took 17 s, a server floor would drop quotes with no market cap (their `no market cap` exclusions would vanish from the counts), and the adapter does not know `min_mcap_usd`. If a floor is ever needed it must be a `WorkItem` param (part of the cache key). Evidence: research/yfinance-live-findings.md, Live findings.

**yfinance MICs.** `SUFFIX_MIC` covers `.AX` (XASX) and `.VI` (XWBO). US symbols have no suffix, so the listings adapter takes the MIC from the screen quote's `exchange` code: `NYQ` -> XNYS, `NMS`/`NGM`/`NCM` -> XNAS, `ASE` -> XASE. An OTC (`PNK`, `OID`...), unknown or missing code makes the row `rejected` (`unknown_exchange:<code>`), so an OTC line (e.g. Nestlé's NSRGY ADR) never reads as tradable. Stored data from before v3 needs a re-fetch, not only a renormalise (operations.md, Stale stored data).

**Primary-listing lookup** (normaliser v7). A listing that has no sector and no industry, is not a fund and has a `longName` takes both from the company's primary listing, because Yahoo gives no sector or industry on the London `0XXX.L` International Order Book lines (and some profile-less payloads such as `LIN.DE`).

- At fetch time (`YFinanceProvider._primary_listing`) the adapter runs one Yahoo `Search` by `longName`, keeps EQUITY quotes whose `longname` equals ours (case and punctuation ignored, the listing itself excluded), skips symbols with an exchange suffix `symbol_mic` does not know, probes `.info` of up to four, and `choose_primary` keeps those with a sector and, where both have a website, the same host. They must agree on sector and industry; a disagreement (a different company with the same name) or no match gives no primary and the sector stays null.
- The result is stored in the raw payload (`YFProfilePayload.primary`: symbol, Yahoo sector, Yahoo industry), mapped like the listing's own labels (`YAHOO_SECTORS`, `canonical_industry`, so a bank's line becomes industry `Banks`), and recorded in `repairs` as `sector_from_primary:<symbol>` so the dossier shows where it came from. A listing's own sector or industry is never overwritten, and funds are never looked up.
- **Failures vs. no match.** A failed search, an empty search result (a real name finds at least its primary line, so an empty list is a Yahoo glitch), and a rate-limit, auth or connection failure while probing a candidate are classified, retryable fetch errors and nothing is stored. A candidate whose own `.info` has a per-symbol verdict against it (404, unknown symbol, empty info, no currency) is skipped and the listing still fetches. A search result that omits the listing's own symbol is not an error: Yahoo's search never returns the `0XXX.L` lines.
- **A genuine no-match is stored**: the profile is `ok` with `primary` null and is cached for the 90-day profile TTL like any other, so it is not retried before the TTL expires or the entity is expired.
- The lookup is a fetch step, so `renormalise` does not reach it (operations.md, Recipes, refetching sector-less profiles). Cost: up to 1 search plus 4 `.info` calls per eligible listing.
- `primary_listing` (normaliser v8) is what the Universe campaign's secondary-line exclusion reads (universe.md).

**Fund classification** (normaliser v6). In order: Yahoo's own industry label always wins (`Closed-End Fund - *` maps to `Investment Funds`); then `quoteType` ETF or MUTUALFUND (typed); then, as a last resort, an EQUITY payload with none of `sector`, `industry`, `longBusinessSummary`, `country` whose name has a fund word (`Ord`, `Trust`, `Invmt`, `Investment(s)`, `Inv.`, `Fund`). The name alone is never enough, so an operating company whose payload has a profile block is never reclassified. The rule is a heuristic: it also catches investment companies such as 3i Group Ord and Molten Ventures Ord, which `quality_value` excluding them is consistent with. A few funds with no fund word stay sector-less; accepted. Stored profiles from before v6 need a renormalise (operations.md, Stale stored data).

**Sector-less profiles.** An EQUITY profile with no sector and no industry in the raw payload has one of three causes, each handled by a rule above: UK investment trusts and companies with no typed field (fund classification), London `0XXX.L` lines of US and European operating companies (primary-listing lookup), and a profile-less payload of an operating company (same lookup). The counts are in research/yfinance-live-findings.md, Sector-less profiles.

### yfinance fetching and throttling

Researched 2026-11-25 by reading the yfinance 1.8.0 source; checked against recorded fixtures (research/yfinance-live-findings.md, Verified by recorded fixtures; fixture notes in `packages/alpha_nodes/tests/fixtures/yfinance/README.md`). All of this lives inside `YFinanceProvider`; the core only sees the declared capabilities (design/core/source-store.md, Source store).

- **Pin `yfinance==1.8.0`** with the `[repair]` extra. Fail at startup if `curl_cffi` is unavailable (`HAS_CURL_CFFI`, in `yfinance._http`); otherwise yfinance silently falls back to plain `requests`, which Yahoo may block. Don't pass a `requests_cache` session (rejected).
- **No batching: declare `max_batch=1`.** `yf.download`/`yf.Tickers` still make one chart request per ticker in a thread pool, force one date range for all tickers, and toggle global error-hiding state per ticker (racy). Only prices have a chart endpoint; profile, statements and news are per ticker anyway.
- **Calls**: a fresh `Ticker(sym).history(start=, end=, auto_adjust=False, actions=True, repair=True)` per work item, via `asyncio.to_thread` under the core limiter. Set `yf.config.debug.hide_exceptions = False` once. `auto_adjust=False` is required: the adjusted default rewrites past closes on every dividend, which breaks append-only facts. The per-request timeout is the `timeout=` argument of `history`.
- **Caches**: `yfinance.cache.set_cache_location(<store dir>/yfinance)` before any fetch (tz, cookie and ISIN caches move together). Sharing it across processes is *unverified*.
- **Profile cost**: `.info` costs 2 requests and `fast_info` is not cheaper (it pulls 1y of prices). Take trading currency and exchange timezone from each chart response's `history_metadata`; fetch `.info` only for sector, shares, `financialCurrency`, ISIN, with the 90-day profile TTL. The profile ISIN is a hint, never a join key. The first trade date is `firstTradeDateMilliseconds`.
- **Exceptions** (the store is append-only and never refetches a covered range, so a response that is probably a glitch is `error`, never `ok`):
  - `YFRateLimitError`, HTTP 401/403 and any message containing "Invalid Crumb" or "Unauthorized" → `rate_limited` (an auth failure is provider-wide).
  - `YFTzMissingError` → unknown ticker → `empty`. An unknown symbol first answers a bare `HTTPError 404` (status on `exc.response`); both are `empty`, the 404 is not left to retries. HTTP 404 is `empty` only for a symbol with no known timezone (first sight), `error` for a known one.
  - `YFPricesMissingError` is raised both for unknown tickers and for a valid ticker with no bars in the range: `empty` when no timezone is known; with a known timezone, `ok` with an empty payload only if the exchange calendar has no session in the interval (weekend, holiday), else `error` ("no bars for a range with N sessions"). Accepted cost: a delisted ticker topped up past its last bar raises `SourceUnavailable` every run (delisting is M12 work, TASK-39).
  - An unknown exchange suffix is `empty`, never raised.
  - `.info` for an unknown symbol is a non-empty stub dict: no `currency` in `.info` is therefore classified `empty`.
- **Settled tail**: when the requested interval reaches into the last 3 settled sessions and the payload lacks bars for some of them at its end, `settled_through` is capped at the last bar date, so the missing tail stays a gap and is asked again next run. A last bar older than those 3 sessions (suspended, delisted) does not cap. Fx applies the same rule to weekdays (fx does not trade at weekends, and its settled date, the previous UTC day, can land on one); a weekend-only fx range with no bars is an `ok` empty interval.
- **Truncated history**: if the first bar is more than 5 sessions after the first session on or after `max(request start, metadata firstTradeDate)`, the outcome is `error` ("history truncated"), since Yahoo sometimes answers a long request with only its recent part. Prices only.
- **Settled cut-off**: Yahoo returns a live bar for today while the market is open. Settled = last trading day before today in the exchange's timezone, or today once the exchange's close + 30 min has passed.
- **Top-ups and repair**: a short top-up window gives `repair=True` little context. When a top-up shows a new split/dividend, refetch a wider window (3–6 months) for that ticker.
- **Zero volume, not missing sessions, is the no-trade signal** for illiquid names: Yahoo keeps a bar for every session with the close carried forward. LSE bars come back in GBp with yfinance's own `Repaired?` flag true on most rows, so `yf_price_repair` is common there and is not by itself a quality signal.
- **Starting rate-limit policy** (Yahoo publishes no limits; tune from the attempt log): concurrency 4, ~2 requests/s with burst 4, provider-wide pause on rate limit with backoff 30/60/120/240 s + jitter, `GlobalFailure` after 3 consecutive rate-limit episodes, 5 consecutive connection failures, 5 consecutive `error` outcomes (`max_consecutive_errors`) or 20 consecutive `empty` outcomes (`max_consecutive_empty`) across distinct entities; `yf.config.network.retries = 2`, 15 s timeout. Unknown tickers are `empty` with a ~7-day TTL. Yahoo blocks are per IP and last ~1.5–24 h, so stopping beats hammering. The limiter's one-request-per-item assumption undercounts (a history fetch costs 3-5 requests on first sight, 1-2 warm; a profile 3-4, then 2); weighting it is TASK-37.

### Data quality: yfinance quirks and how we handle them

Five principles:

1. **Don't ingest Yahoo's derived ratios.** `.info` ratios (debt/equity, dividendYield, P/E, P/B, margins) are where most unit and currency bugs live. Ingest raw ingredients instead: statement line items, prices, dividends, share counts. Compute every ratio in our own calc nodes. This is the guard-rail principle applied to data.
2. **Units and currency are data, not convention.**
   - Each numeric canonical field declares its unit (design/core/glossary-units.md, Units): money and per-share money (prefixed from the row's currency column), shares, a fraction for ratios, count. Every numeric result field declares one too. The units live in `alpha_nodes.units`.
   - Money units are `MONEY` / `MONEY_PER_SHARE` (prefix: the sibling `currency`) and `TRADING_MONEY_PER_SHARE` (prefix: `trading_currency`, used by `ValuationResult.close`). Price results carry their window's trading currency (`PriceWindow.currency`, from the price frame), while `TrendResult.tr_index` and `ma` are levels of the total-return index, a unitless `INDEX_LEVEL` with no currency prefix.
   - Monetary columns are stored in **major units** with an explicit `currency` column.
   - Every instrument carries **two currencies**: `trading_currency` (prices, market cap) and `reporting_currency` (statements; Yahoo's `financialCurrency`). Examples: BP.L trades in GBp and reports in USD; some European listings trade in local currency and report in EUR or USD. `financialCurrency` can differ from the trading currency (BP.L, HSBA.L USD; VOD.L EUR).
   - Calc helpers that combine price-side and statement-side money **must convert through `fx` as of the date**. Mixing currencies raises rather than silently dividing.
3. **Repair what's certain, flag what isn't** (core source-store repairs/checks). Every repair is recorded per row.
4. **Keep raw responses**, so a newly found quirk is fixed by `renormalise`, not by re-downloading.
5. **Pin the yfinance version.** Contract tests run on recorded fixtures of awkward tickers. A separate live *canary* script (not part of the test suite) re-fetches the canaries and diffs invariants, to catch format changes like the `dividendYield` switch.
   - Canary set: BP.L (GBp vs USD reporting), HSBA.L, VOD.L, one `.L` line quoted in USD or EUR, ASML.AS, SAP.DE, NESN.SW (CHF), NOVO-B.CO (DKK), AAPL (US/EDGAR path), one small-cap UK and one small-cap European.

Evidence per quirk (issue numbers, fixtures, counts): research/yfinance-live-findings.md, Quirk-table evidence.

| Quirk | Handling |
|---|---|
| Ratios silently in percent vs fraction (`debt_to_equity` 102.63 = 1.03×; `dividendYield` a percent, `trailingAnnualDividendYield` a fraction) | principle 1: compute ratios ourselves. If a Yahoo ratio is ever ingested, it needs a declared source unit + a cross-check against our own computation |
| GBp/GBX (pence) vs GBP: 100× errors in prices, market cap, dividends (dividends often in pounds while prices are in pence) (yfinance #280, #2866, #2924, PR #3047) | repair: normalise GBp/GBX/ZAc/ILA → major unit using `history_metadata['currency']`. Check: day-over-day close ratio ≈100 or ≈0.01; dividend/price yield > 25% ⇒ suspect |
| Reporting currency ≠ trading currency; Yahoo's own P/B etc. mix them (#1976) | principle 2: two currencies per instrument + fx conversion in calc helpers |
| Price history errors: missing split/dividend adjustment, bad ticks, missing days (#2621, #2964) | fetch with `repair=True`; record the `Repaired?` column as a repair; check trading-day count against an exchange calendar; widen ranges when repairing |
| Statement columns misaligned / oldest period sparse (#2584) | check: period columns >70% NaN in any statement become `rejected` rows (`sparse_period`, recorded, hidden from default reads); check Assets ≈ Liabilities + Equity per period ⇒ suspect |
| Only ~4 annual / ~5 quarterly periods (#1747; confirmed: 4 annual periods survive the 70% rule) | depth-aware coverage (see Known data limitations) |
| Empty statement frames (transient) (#2790/#2791) | classify as `error` (retry), not `empty` |
| Capex reported negative | canonical schema fixes the sign (capex stored positive = cash spent); adapter maps it explicitly; contract test on a canary |
| Share counts: multi-class / dual-listed (`sharesOutstanding` vs `impliedSharesOutstanding`) | check: price × shares vs reported market cap within tolerance ⇒ else suspect |
| Holiday filler bars: Yahoo fills some exchange holidays with a fake bar (before 2006 on XLON, XETR, XWBO; also 2011-04-29) | adapter drops a bar on a non-session day (`markets.is_session`) with zero or missing volume, open = high = low = close = the previous kept bar's close, and no dividend or split (normaliser v3). It is not a bar, so it is not stored; the fetch attempt message records `dropped <n> holiday filler bars` (`filler_bar_days`). A non-session bar with volume, a price change, a dividend or a split stays and is `non_session_bar` suspect. Stores that already hold filler bars keep them until cleaned (operations.md, Recipes, removing holiday filler bars) |
| Duplicate bars (two bars on one local date) | collapse to one row per date: the last with a non-NaN close, carrying non-zero dividends/splits from any row; reason `duplicate_bar` |
| Single missing sessions | reason `missing_sessions:<n>` for n ≥ 1 |
| Split not applied to closes (closes are already split-adjusted, so a correct split shows no jump) | a close/previous close within 3% of 2, 3, 4, 5, 8, 10 or 20, or their inverses: `unadjusted_split` if that day has a split row, else `split_like_jump` |
| Dividend in pounds against pence prices (divided by 100) | 0 < dividend/close < 0.0002 ⇒ `dividend_yield_lt_0.02pct` |
| Stale prices: the same close repeated | a run of ≥ 5 sessions with an identical close **and missing (NaN) volume** ⇒ `stale` on each bar. Zero volume is not stale: illiquid names are genuinely not trading |
| Fx jumps and frozen rates | close/previous > 1.10 or < 1/1.10 ⇒ `fx_jump`; ≥ 5 identical consecutive closes ⇒ `stale` |
| `.info` staleness (#2042, weak) | profile TTL; check `currentPrice` vs latest close |
| Screener omits sector | sector from `profile` dataset (cached), joined before stratification |
| No scale flag for thousands/millions | check anyway: statements net income vs `.info` net income; ratio ≈1e3/1e6 ⇒ rejected |

alpha-capture bugs **not** to port (the logic behind them): a truthiness check turning a real 0 into "missing"; `date.today()` as a fallback period date; a positional concat when `period_ending` is missing; first-writer-wins alias collisions.

### Provider fallback (Claude's call)

- Fallback is **per entity per dataset**. The primary provider is tried. If it reports the entity unsupported or `empty` (e.g. EDGAR for a non-US ticker), the next one is tried.
- There is no per-field or per-period mixing within one entity's dataset slice, so `pit_reliable` is unambiguous per slice.
- Ticker→CIK uses SEC's published ticker map. The XBRL-tag→canonical-line-item mapping is a curated map for the line items the v1 calcs need (fundamentals.md).

### Prices and point-in-time (Claude's call)

- Exchange calendars start in 1990 (`markets.CALENDAR_START`, 1990-01-02), so the source store can serve price history from the early 1990s. No supported MIC has a later own bound. `sessions()` clamps to the calendar's range (empty if wholly outside) rather than raising.
- `known_at` for a price row = that trading date's close. A price is public when it prints, so historical backfills are point-in-time for as-of purposes.
- Store the provider's close, dividends and split ratio. **No adjusted close**: Yahoo's adjusted close rewrites the past on every dividend, which breaks append-only facts. The total-return adjustment is our own calc node. Returns, trend ratios, volatility and drawdown over windows ending at `as_of` use split-adjusted closes and are unaffected by later splits. The v1 price lens is ratio-based, so as-of runs are clean.
- `profile` stores shares outstanding, not market cap; market cap = price × shares is computed (data quality principle 1).
- Calcs that use price *levels* (absolute price filters, market cap = price × shares) must declare `level_based = True`. In as-of runs they warn: yfinance's "close" is already split-adjusted.
- `prices` is therefore `pit_reliable = true` for ratio-based use.

### Currency (Claude's call)

- Providers normalise units (e.g. GBp → GBP).
- Absolute thresholds (market cap, traded value) are expressed in **USD**, using an `fx` dataset (daily FX rates from yfinance) converted point-in-time. USD is kept as the base currency (user, 2026-11-25) even with a UK + Europe focus.
- Cross-country campaigns (UK + several European currencies) need comparable thresholds; local-currency thresholds would make "balanced" meaningless.

### Known data limitations (documented, not solved in v1)

- **Yahoo's secondary UK venues are not mapped** (TASK-79): `.XC` Cboe, `.IL` LSE International and `.AQ` Aquis stay `rejected` (`unknown_exchange_suffix`). `.AQ` rows are too small to pass a realistic `min_mcap_usd`; `.XC`/`.IL` are foreign companies' secondary lines whose home listings are screened under their own country, and de-duplication would remove them again. Revisit if a company is found whose only line is on one of these venues. Evidence: research/yfinance-live-findings.md.
- **UK/European fundamentals have no free point-in-time source wired in** equivalent to EDGAR, and yfinance typically returns only ~4 annual periods (`pit_reliable=false`).
  - Lead (*unverified*): listed UK/EU companies file ESEF iXBRL annual reports; filings.xbrl.org may provide them with filing dates for free, i.e. a possible point-in-time provider for this country.
  - **Decision (user):** run on what's available. `quality_value` declares `desired_periods=8, min_periods=3` on fundamentals. Thin history lowers coverage, and so the lens's weight and the dossier's confidence (design/core/verdicts.md, aggregation). Coverage is unchanged (4 of 8 = 0.5). The yfinance adapter declares `max_history={"fundamentals": 4}` and the lens's depth note names it ("the data source supplies at most 4"), so the model reads the shortfall as a provider limit, not a weakness of the company.
  - Data limits lower conviction and never move the stance or become a claim: the shared `DATA_LIMIT_RULE` (design/core/ai-nodes.md). The model states them in `data_notes`; `thin_history` is a framework flag (fewer items than desired and than the provider's limit), not a model flag.
  - A paid deep-history provider can be added later as one adapter.
  - Fundamentals-based *backtests* are US-only. Price-based backtests work for all countries.
- **EDGAR gaps by industry:** banks, insurers and REITs often lack `total_debt`, `capex` and `interest_expense` under the mapped tags, and banks, insurers and some pharma (JNJ, PFE) report no operating income line. These fields stay None; there is no derivation (revenue minus costs does not reconcile to pre-tax income), so operating margin and interest cover are None for them. Measured on 23 large filers: tests/fixtures/edgar/README.md.
- **Survivorship bias**: `screen` lists only currently trading securities. As-of universes are biased in both directions (direction and size: research/signal-lab-survivorship.md). A delisted-securities source is typically paid and is parked with the no-paid-data decision (TASK-156).
- **Renamed or relisted tickers lose their history** (M9 spike, 2026-12-08): Yahoo serves a renamed company's bars only under the current symbol from the rename or relisting (e.g. GM from 2010), so backtests over old periods miss those years. No symbol-history source is wired in; the signal lab counts such late starts in every report.
- yfinance news covers only recent items. News-dependent lenses can't be backtested (they're AI anyway).
