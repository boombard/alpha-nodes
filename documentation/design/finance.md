# `alpha_nodes`: the finance domain

Built on `lensgraph`. Its first use is **equity universe construction**: deciding which
tickers belong in a universe and why, with filtering and optimisation downstream.
Stance labels: −2 strong bearish … +2 strong bullish.

**Market focus (user, 2026-11-25): UK and European equities.** Campaigns, demos and
canaries target LSE plus the main European venues (Euronext Paris/Amsterdam/Brussels/
Lisbon/Dublin, Xetra, Milan, Madrid, SIX Swiss, Nasdaq Nordic and Oslo). US tickers stay
supported, mainly so EDGAR can give point-in-time fundamentals backtests. Australia is
dropped.

- Many venues means many trading calendars and timezones: the trading-day check and the
  "settled" cut-off are per exchange (e.g. via `exchange_calendars`: XLON, XPAR, XAMS,
  XETR, XMIL, XMAD, XSWX, XSTO, XCSE, XOSL, XHEL…).
- Many currencies: GBP/GBp, EUR, CHF, SEK, NOK, DKK, PLN. GBp remains the only
  minor-unit repair in scope.
- Dual listings (e.g. Shell, Unilever on `.L` and `.AS`): `profile` records the
  country and ISIN (a grouping hint) so universe construction can de-duplicate one company by the home-listing rule (Universe campaign).

## Datasets (canonical schemas)

Each dataset has one canonical schema (pandera or pydantic) in `alpha_nodes.datasets`.
Every downstream node relies on that schema and never on provider-specific columns.

| Dataset | Coverage axis | Notes |
|---|---|---|
| `prices` | trading date | daily OHLCV + dividends + split ratio, major units, **no adjusted close** (see Prices and point-in-time). ≥10y history needed for 12-1 momentum + 200-day trend + risk |
| `profile` | none (snapshot) | name, country, exchange, currency, sector, industry, primary listing (the main listing's symbol when this row is a secondary line, else null), shares outstanding (**no market cap**: computed as price × shares), listing date, business summary |
| `fundamentals` | none (snapshot, keyed by period and filing) | annual income/balance/cash-flow line items with `period_end`, `filed_at` where available (M6: annual only; see Fundamentals below) |
| `news` | none (snapshot, keyed by item id) | id, published_at, headline, source, url, summary. Providers may only serve recent items; stored items accumulate across fetches |
| `filings_text` | filing date | e.g. 10-K "Business" + "Risk factors" sections (US). **Deferred** (M6 plan): US-only and fragile HTML section extraction; the profile business summary covers every country |
| `listings` | none (snapshot, keyed by symbol; entity = ISO 3166 alpha-2 country, upper case, e.g. `GB`, or `CC:MIC` for one venue of it, e.g. `DE:XETR`) | the full equity screen of one country or venue, the population a campaign draws from: symbol, name, exchange (MIC), currency **as quoted** (may be a minor unit such as `GBp`), price, market cap, 3-month average volume. No sector or country column: sector comes from `profile` (see yfinance screen). TTL 7 days |
| `fx` | date | daily FX rates to USD, for comparable absolute thresholds |

LLM for AI lenses: the `dev` model profile by default (Claude Haiku 5.5, low effort), with
`local` (Ollama) and `quality` (Sonnet 5.5) profiles available. See core.md, Model profiles.

Industry (TASK-91): only the financial industries are canonical (`alpha_nodes.sectors.FINANCIAL_INDUSTRIES`:
Banks, Insurance, Investment Funds); the provider adapter maps its labels onto them (yfinance: `Banks - *`,
`Insurance - *`, `Closed-End Fund - *`, via `canonical_industry`; and funds Yahoo does not label, via
`classify_industry`, TASK-109: see Live findings, "Sector-less profiles"). `ProfileSchema.industry` otherwise
holds the provider's label. A fund's sector stays null: no canonical sector fits it.

Sector taxonomy (user, 2026-11-30): finance owns one canonical, provider-neutral list,
`alpha_nodes.sectors.SECTORS`: the 11 GICS-style names (Communication Services, Consumer
Discretionary, Consumer Staples, Energy, Financials, Health Care, Industrials, Information
Technology, Materials, Real Estate, Utilities). `ProfileSchema.sector` is checked against it
(nullable). Each provider adapter maps its own taxonomy onto the list with an explicit dict
(yfinance: `YAHOO_SECTORS` in `providers/yfinance/profile.py`, e.g. Yahoo's "Technology" ->
"Information Technology", "Financial Services" -> "Financials", "Healthcare" -> "Health Care",
"Basic Materials" -> "Materials", "Consumer Cyclical" -> "Consumer Discretionary", "Consumer
Defensive" -> "Consumer Staples"). A name the dict lacks becomes null and the row `suspect`
with reason `unmapped_sector:<raw>`; it is never guessed. The sector is a stratum key, so quotas,
strata and `exclude_sectors` never change when a paid feed replaces yfinance. Countries follow the
same rule: the `listings` entity is an ISO 3166 alpha-2 country code (upper case), optionally
with an ISO 10383 MIC (`CC:MIC`, e.g. `DE:XETR`: one venue of that country), and the
adapter translates it to whatever the provider's screen needs. `ProfileSchema.country` follows the
same rule: an upper-case ISO 3166 alpha-2 code, mapped by the adapter (yfinance: `YAHOO_COUNTRIES`;
a name the dict lacks becomes null and the row `suspect` with reason `unmapped_country:<raw>`).

### Geography (user, 2026-12-02)

`alpha_nodes.geography` is a provider-neutral reference built from public data (UN M49, ISO 10383
MICs, the EU member list), generated once by `scripts/build_geography.py` and committed under
`alpha_nodes/reference/` with sources and dates in its README. Terms, used consistently:

- **country**: an ISO 3166-1 alpha-2 code, always upper case (`GB`, `JP`). Nothing else is called a country.
- **UN region / UN sub-region**: the UN M49 geographic levels (`Europe` / `Northern Europe`),
  always prefixed `un_` in names and attrs, never called just "region".
- **region**: a *named set of countries* defined in `regions.yaml` (`eu_uk`, `japan`,
  `north_america`, `emea`...). That is the only meaning of "region". Entries are country codes or
  other region names, with optional `exclude`. Built-in base regions are generated: `eu` and one
  `un_<level>` per UN region and sub-region. `resolve_region(name)` returns a frozenset of country
  codes; an unknown name or code raises `UnknownRegion`, a cycle raises `RegionCycle`.
- **listing country**: the country of a listing's exchange (`mic_country`: MIC to country). `operating_mic` and `is_mic` read the same validated MIC table. It decides region membership.
- **company country**: the issuer's country as the profile reports it (`ProfileSchema.country`).
  Used only by the home-listing de-dup rule and as information.

Taiwan is absent from M49 and is added through `country_overrides.csv` (Asia / Eastern Asia).
`ListingScreen` consumes it (Universe campaign).

### Brokers (user, 2026-12-02)

`alpha_nodes.brokers` holds a fixed **list of exchanges per broker account**
(`reference/brokers.yaml`, each with a `checked` date). `ListingScreen.broker` names one: a listing
whose MIC, or whose operating MIC from the ISO 10383 table, is on the list passes (Nasdaq's
segments XNGS, XNMS, XNCM count as XNAS); any other is excluded with the counted reason
`exchange not offered by <broker>: <MIC>`. The check runs with the cheap filters, before profiles
are fetched. Tradability is deliberately **not** tracked stock by stock: a listing on an allowed
exchange counts as tradable. MICs in the file are validated against the MIC table at load; an
unknown broker name raises at validation.

**A broker list must name every venue segment it wants fetched.** `listing_entities` requests
exactly the listed MICs, one `listings` entity each; a list naming only XNYS fetches only
`US:XNYS`, not its segment XASE. The operating-MIC match above is only the backstop on fetched rows,
never a way to widen the fetch (it would add dozens of segment MICs that the provider mostly
cannot screen). A selected country where the broker lists **no** MIC is not fetched at all:
`listing_entities` returns `[]` and the snapshot notes `broker <name> offers no venue in <CC>`.
(TASK-121 reverses the TASK-88 fallback that fetched such a country whole: every row was then
excluded by the broker check, so it only cost time and failed outright on a large country.)
`ig_uk_share_dealing` already names XNYS, XASE and XNAS explicitly.

**`ig_uk_share_dealing`** (IG UK share dealing; the IG public API does not support share dealing,
"Stockbroking not supported for Public API users", so the list is the platform's share-dealing
Exchanges filter; spot-checked 2026-12-02):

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

**Left out: "Euronext Access Brussels"** (MLXB), only the small-company segment of Euronext
Brussels; AB InBev, on the main market, is not offered. Yahoo's `.BR` suffix cannot tell the
segments apart, so Brussels is not allowed at all.

IG quirks, recorded and not modelled:
- **Per stock, not per exchange.** Some big names are not offered at all (LVMH, AB InBev).
- **Foreign companies' Xetra lines.** Some are offered in EUR (Novo Nordisk, Nestlé; exchange shown
  as "IBIS" = Xetra), not all (LVMH is not). A foreign company's Xetra line that passes the filters
  may therefore not be buyable.
- **Exchanges missing from the filter** are sometimes offered anyway (Neste on Helsinki, "HEX").
- **IG's "Country Code" is the company's country**, not the exchange's.
- **Some lines show no prices** but can still be bought.

Check a shortlisted name on the platform before dealing.

**yfinance MICs.** `SUFFIX_MIC` covers `.AX` (XASX) and `.VI` (XWBO). US symbols have no suffix, so
the listings adapter takes the MIC from the screen quote's `exchange` code (live check 2026-12-05:
`NYQ` NYSE, `NMS` NasdaqGS, `PNK`/`OID` OTC Markets): `NYQ` -> XNYS, `NMS`/`NGM`/`NCM` -> XNAS,
`ASE` -> XASE. An OTC (`PNK`, `OID`...), unknown or missing code makes the row `rejected`
(`unknown_exchange:<code>`), so an OTC line (e.g. Nestlé's NSRGY ADR) never reads as tradable.
Stored v2 listings have no `exchange` field (the payload dropped it), so renormalising them under v3
rejects every no-suffix (US) row (`unknown_exchange:missing`), so such rows stored before v3 must be
fetched again; renormalising is not enough. Suffix symbols (e.g. `.VI`) go through `SUFFIX_MIC` and are
not affected. See Operator chores below.

**Operator chores (stale stored data).** Nothing renormalises automatically: the store stamps
`normaliser_version` on write and never compares it on read. `lensgraph sources status --config YAML`
shows rows per version against each provider's current one and flags the stale (`STALE n rows`).
`YAML` is any file with a `sources:` section that wires the finance catalog (a run config or a lab config such as
`runs/m9_lab.yaml`); for listings use
`runs/sources_listings.yaml` (no credentials needed). The chores:

1. **Listings to v4** (done 2026-12-06): `lensgraph sources renormalise listings yfinance --config runs/sources_listings.yaml`
   (offline, from the stored raw responses). It read 5 raw responses and wrote 0 rows, because v4 normalises
   the `AT` snapshot to the same values. The AT rows keep their v3 label, and `status` reports stale 0. AT was
   not rejected, so step 2 was not needed.
2. **If a renormalise rejects the stored rows** (for example `unknown_exchange:missing`, because the old
   payloads lack `exchange`): expire the stored snapshot so the next fetch is live:
   `lensgraph sources expire listings yfinance AT --config runs/sources_listings.yaml`. It keeps the old raw
   responses and versions. Then run the fetch, and repeat step 1. The re-fetch is a live call, so it is the
   operator's step.

## Providers

- **`YFinanceProvider`**: prices, profile, fundamentals (no filing dates →
  `pit_reliable=false`), news (recent only), screen (`yf.screen` + `EquityQuery`, countries
  e.g. `GB`, `DE`, `FR`, `NL`, `CH`, `SE`).
  - The only place that knows yfinance column names, quirks, throttling, retry and
    error classification.
  - Must classify: rate-limit → backoff/retry; unknown ticker → `empty`; repeated
    connection failure → `GlobalFailure`.
  - See "yfinance fetching and throttling" below for how it declares capabilities.
- **`EdgarProvider`**: US fundamentals from SEC XBRL "company facts" (has filing dates →
  `pit_reliable=true`), and 10-K text sections. It must send a descriptive User-Agent as
  SEC requires. That value comes from local config/env, not committed.
- Provider per dataset is chosen in run config:
  `providers: {prices: yfinance, fundamentals: [edgar, yfinance]}`. A list means fallback
  order, and the provider used is recorded per fact.
- Adding a provider = one adapter class + one mapping per dataset it supports.
- Fetch nodes are **generic**: one `DatasetFetch(dataset="prices")` node type
  parameterised by dataset, not a node class per provider × dataset.

### yfinance screen (listings)

`listings` is one full, paginated equity screen per country, or per venue of a country
(`yfinance.screen` with an `EquityQuery("eq", ["region", <yahoo screen code>])`, and for a venue
`and` an `eq`/`is-in` on `exchange`; "region" and "exchange" are Yahoo's words, used only here),
stored as a `YFScreenPayload` through the source store, so a population snapshot is replayable
offline and not refetched inside its 7-day TTL. Code:
`providers/yfinance/screen.py`; fixtures: `tests/fixtures/yfinance/screen/` (GB, CH, DE:XETR).

- **Country and venue.** The `listings` entity is an upper-case ISO 3166 alpha-2 code, or `CC:MIC`
  (an ISO 10383 MIC that belongs to that country; `parse_listings_entity`); lower case or any other
  malformed entity is an `error` naming it. `YAHOO_SCREEN_COUNTRY` maps the country to the code
  Yahoo's screen filter takes (identical for every country Yahoo lists, but explicit).
  `YAHOO_SCREEN_EXCHANGE` (in `screen.py`, next to the suffix and US exchange tables) maps a MIC to
  the Yahoo `exchange` code(s) the screen takes (XLON LSE, XETR GER, XAMS AMS, XWBO VIE, US MICs the
  inverse of `YAHOO_US_EXCHANGE_MIC`, and the other `SUFFIX_MIC` venues); the screen is the country
  filter `and` the exchange. A real country Yahoo does not list, or a MIC with no mapping, is
  `empty` (no request is made), which the population reports as a `listings not covered: <entity>`
  note.
- **Pages.** `size=250` (Yahoo's maximum; `yf.screen` refuses more), `sortField="ticker"` ascending
  so offsets stay stable across the walk. Pages are requested until the offset reaches the reported
  `total`.
- **Tolerant count.** Yahoo's `total` moves while a long walk runs (the TASK-80 pilot on whole-country `DE`,
  about 77k quotes, saw it move by 45 and failed an exact check). Symbols are de-duplicated across pages; the gap
  between the symbols collected and the last `total` is the payload's `drift`, accepted up to
  `max(5, 0.5% of total)` (`drift_tolerance`). A non-zero drift is an `ok` outcome whose message
  (`count drift <n>`) is in the attempt log, and the population turns it into a snapshot note.
  An empty page ends the walk, even an early one: if the gap is then within the tolerance the screen
  is `ok` with that drift (a deliberate choice, since the total can move while the screen runs dry),
  and beyond it `ScreenError`. Symbol-less quotes are skipped before the de-duplication, so they
  never count as collected.
- **All or nothing.** A page that fails makes the whole item an error (classified like any
  yfinance call: rate limit, unreachable, else retryable `error`); a gap beyond the tolerance is an
  `error` too (`ScreenError`). Neither is ever cached or stored as a partial `ok`. A
  country or venue with no quotes is `empty`.
- **Normalisation.** Quotes without a symbol are dropped; a repeated symbol keeps its first
  occurrence. The exchange is the MIC of the symbol's Yahoo suffix (`symbol_mic`). A suffix we do not
  map (Cboe `.XC`, Aquis `.AQ`, LSE International `.IL`) makes the row `rejected`
  (`unknown_exchange_suffix:<suffix>`, empty exchange): stored, counted by `stats`, hidden from the
  default read. Missing or non-positive price, market cap and volume are null, never 0. Currency stays
  as quoted (`listings` v4 adds `mic` and `drift` to the payload; rows are unchanged), and `market_cap` is converted into that unit: Yahoo's `marketCap` is in the major unit even
  for a GBp quote, so the adapter multiplies it by the minor-unit divisor (`listings` v2); the population converts (M7.7).
- **Not here.** Exact filtering (USD market cap, sector, de-duplication of cross-listings) is the
  population's job. Listings carry no sector: Yahoo's screen quotes have none, so sector comes from
  `profile` after the cheap filters, as the Universe campaign says.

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
    Fixed at fetch time by the primary-listing lookup below (normaliser v7).
  - **1 operating company with a profile-less payload** (`LIN.DE`, Linde plc): no sector, no fund word.
    Same lookup (Linde's primary line is `LIN`).
  The stored v1 profiles carry Yahoo's own sector names and need `renormalise`
  (`store.renormalise("profile", "yfinance")`), as does everything after the v6 bump to pick up the
  fund classification: the 71 funds above only become `Investment Funds` after it.
- **Primary-listing lookup (TASK-109 round 2, normaliser v7).** A listing that has no sector and no
  industry, is not a fund and has a `longName` takes both from the company's primary listing. At fetch
  time (`YFinanceProvider._primary_listing`) the adapter runs one Yahoo `Search` by `longName`, keeps
  EQUITY quotes whose `longname` equals ours (case and punctuation ignored, the listing itself excluded),
  skips symbols with an exchange suffix `symbol_mic` does not know, probes `.info` of up to four, and
  `choose_primary` keeps those with a sector and, where both have a website, the same host. They must
  agree on sector and industry; a disagreement (a different company with the same name) or no match gives
  no primary and the sector stays null. The result is stored in the raw payload (`YFProfilePayload.primary`:
  symbol, Yahoo sector, Yahoo industry), mapped like the listing's own labels (`YAHOO_SECTORS`,
  `canonical_industry`, so a bank's line becomes industry `Banks`), and recorded in `repairs` as
  `sector_from_primary:<symbol>` so the dossier shows where it came from. A listing's own sector or
  industry is never overwritten, and funds are never looked up. **Failures vs. no match:** a failed
  search, an empty search result (a real name finds at least its primary line, so an empty list is a Yahoo
  glitch), and a rate-limit, auth or connection failure while probing a candidate are classified,
  retryable fetch errors and nothing is stored. A candidate whose own `.info` has a per-symbol verdict
  against it (404, unknown symbol, empty info, no currency) is skipped and the listing still fetches. A
  search result that omits the listing's own symbol is not an error: Yahoo's search never returns the
  `0XXX.L` lines (the recorded Microsoft search has `MSFT` and its foreign lines, not `0QYP.L`).
  **A genuine no-match is stored**: the profile is `ok` with `primary` null and is cached for the
  90-day profile TTL like any other, so a listing stored at v7 with no match is not retried before the
  TTL expires (or the entity is expired, below). Recorded live once (2026-12-06): `0QYP.L` resolves to `MSFT`
  (Technology, Software - Infrastructure), `LIN.DE` to `LIN` (Basic Materials, Specialty Chemicals).
  **Operator step:** the lookup is a fetch step, so `renormalise` does not reach it: stored payloads have
  no `primary`, and `renormalise` leaves the 41 lines and `LIN.DE` sector-less. They must be re-fetched.
  Profiles are refetched on their own after the 90-day TTL; to do it sooner, list the sector-less
  entities and expire them (`profile` is a snapshot dataset), then run the fetch again:

  ```python
  from pathlib import Path
  from lensgraph.config import RunConfig
  from lensgraph.sources.catalog import build_source_store
  from lensgraph.store.files import FileBlobStore

  root = Path(".lensgraph")  # the store root
  cfg = RunConfig.from_yaml(Path("RUN.yaml"))
  store = build_source_store(cfg.sources, root, FileBlobStore(root / "blobs"), offline=True)
  ids = [e for e in entities  # e.g. the symbols of the candidate listings
         if (f := store.query("profile", e).frame).empty or f["sector"].isna().all()]
  Path("expire.txt").write_text("\n".join(ids))
  store.close()  # the CLI below needs the DuckDB lock
  ```

  `lensgraph sources expire profile yfinance --entities-file expire.txt --config YAML` (after
  `store.close()`). Entities never stored are reported as unknown. Run
  `lensgraph sources renormalise` too, for the v6 fund classification.
  Cost: up to 1 search plus 4 `.info` calls per eligible listing (about 46 of 760 stored profiles, 4 of
  them funds with no fund word that find no match). New dry-run counts could not be taken offline: they
  depend on live search results, and only the two recorded cases (Microsoft, Linde) were run.
- **Fund classification (TASK-109, normaliser v6).** In order: Yahoo's own industry label always wins
  (`Closed-End Fund - *` maps to `Investment Funds`); then `quoteType` ETF or MUTUALFUND (typed); then,
  as a last resort, an EQUITY payload with none of `sector`, `industry`, `longBusinessSummary`,
  `country` whose name has a fund word (`Ord`, `Trust`, `Invmt`, `Investment(s)`, `Inv.`, `Fund`). The
  name alone is never enough, so an operating company whose payload has a profile block is never
  reclassified. The rule is a heuristic: it also catches investment companies such as 3i Group Ord and
  Molten Ventures Ord, which `quality_value` excluding them is consistent with. The remaining gaps are
  the 4 funds above, and operating companies whose primary listing the lookup cannot confirm.

- **M7 pilot run (live 2026-12-05, TASK-80).** `runs/m7_universe.yaml` with the pilot values (10 accepted,
  $0.10 LLM cap, 60 evaluated, batches of 5), dev/Haiku, campaign `campaign-fdcafd57345e`, snapshot
  `e086503e0bbf`. The venue screens (all drift 0, so no snapshot notes): `GB:XLON` 3,472 quotes,
  `DE:XETR` 2,381, `NL:XAMS` 377, `AT:XWBO` 7,994. Snapshot: 607 members (XLON 344, XETR 191, XAMS 53,
  XWBO 19) after 10,505 `no market cap`, 1,820 `below min_adv_usd`, 1,142 `below min_mcap_usd`,
  117 `no sector` and the de-duplications; about 760 profiles were fetched. The first snapshot and the
  whole run took about 10 minutes (the first attempt on whole-country `DE`, before venue scoping, failed
  after 10 minutes). **Outcome: stop reason `budget_cost`, 0 accepted of 40 evaluated, cost $0.10**
  (about $0.0025 per evaluated candidate, two AI lenses; no review call was reached). 9 candidates were
  rejected at the price gate and all 31 that reached acceptance were rejected by `evidence_floor` (most
  directions were negative, the closest 0.44 and 0.34 against the 0.5 floor), so the review never ran.
  The shortfall is `stopped` for 8 strata and `exhausted` for 2. Drift notes: the stored profiles of ten
  listings carry Yahoo's own sector names (`Consumer Defensive`, `Technology`, `Healthcare`,
  `Consumer Cyclical`, `Financial Services`), from before the canonical mapping, so they formed extra
  strata (`Consumer Defensive`, `Financial Services`, `Technology`); renormalising the stored profiles
  fixes that. The pilot says nothing about the full demo gate: a $0.10 cap bought 40 evaluations and the
  `evidence_floor` of direction 0.5 passed none, so the full run needs the floor, the cost cap and the
  quota looked at together. The floor was then lowered to `min_direction: 0.3` (user ruling; 0 of 31 passed
  at 0.5; 2 of 31 would pass at 0.3).

- **M7 pilot run 2 (live 2026-12-05, TASK-80).** Same snapshot (`e086503e0bbf`), pilot values, `min_direction`
  0.3, and `price_vs_fundamentals` parked then (stages: `price_behaviour` gate, then `quality_value` alone), after
  the TASK-89 prompt change (data limits lower conviction, never move a stance); campaign
  `campaign-6ef3418984ef`, dev/Haiku. **Outcome: stop reason `budget_evaluated`, 5 accepted of 60 evaluated,
  cost $0.075** (about $0.0013 per evaluated candidate, review call included). Decisions: 17 rejected at the price gate
  (`lens_gate`), 37 at acceptance (`evidence_floor`), 6 passed acceptance, 1 of those rejected at review
  (`brief_conflict`, ENQ.L: heavy leverage with thin interest cover against the balance-sheet priority).
  Against the first pilot (`campaign-fdcafd57345e`, 40 evaluated, 0 accepted), the direction of the
  candidates that reached acceptance moved from min -1.33, quartiles -0.80 / -0.38 / -0.27, max 0.44 (n 31) to
  min -1.02, quartiles -0.40 / 0.00 / 0.31, max 1.24 (n 43); 11 of 43 clear 0.3 on direction (2 of 31 before)
  and 6 also clear the evidence share. `quality_value` stances went from -2 x7, -1 x19, 0 x4 (n 30) to -2 x7,
  -1 x22, 0 x11, +1 x1 (n 41), so the stance mass moved toward 0 with a single positive. Claims that
  mention a data limit (a rough keyword count: limited, thin, only N, history, periods, sparse and the like,
  which also catches "thin interest cover") were 49 of 150 before and 60 of 205 after, a share of 33% against
  29%; the claims still note the four-period depth but the stances no longer track it as hard. The shortfall
  is `exhausted` for `Consumer Defensive` and `Financial Services` (raw Yahoo sector names from stale
  profiles, still unrenormalised) and `stopped` for Communication Services, Energy and Information
  Technology. Projection: 5 accepted per 60 is about 8%, so a 400-candidate run lands near 33 accepted,
  still under 50.

- **M7 pilot run 3 (live 2026-12-05, TASK-80).** Pilot values and `min_direction` 0.3 as in pilot 2, after the
  quality_value calibration (TASK-89 data-limit rule, TASK-90 owner earnings and guarded ratios, TASK-91
  `data_notes`, abstain on Banks, Insurance and Investment Funds, TASK-92 stance rule) and the profile
  renormalisation to v5 (the raw Yahoo sector names are gone; 10 strata with members plus Utilities); campaign
  `campaign-45dc4bad6ec1`, snapshot `49c7ede03769` (607 members), dev/Haiku, 250 s. **Outcome: stop reason
  `quotas_met`, 10 accepted of 60 evaluated, cost $0.098** (about $0.0016 per evaluated candidate, review
  included; no review rejections). Decisions: 22 rejected at the price gate, 28 at acceptance
  (`evidence_floor`), 10 passed acceptance and review. Pilots 1 / 2 / 3: accepted 0/40, 5/60, 10/60.
  - Direction at acceptance (n 31 / 43 / 38): min -1.33 / -1.02 / -1.16, quartiles -0.80, -0.38, -0.27 /
    -0.40, 0.00, 0.31 / -0.52, 0.13, 0.86, max 0.44 / 1.24 / 1.29; at or above 0.3: 2 / 11 / 16.
  - quality_value stance (pilot 1 / 2 / 3): -2 x7, -1 x19, 0 x4 / -2 x7, -1 x22, 0 x11, +1 x1 /
    -2 x11, -1 x9, 0 x7, +1 x7, +2 x2. Conviction medium / low / high: 21 / 7 / 2, 23 / 16 / 2,
    24 / 11 / 1. Abstentions in pilot 3: 2, both `not applicable to industry 'Banks'` (earlier pilots
    abstained 1 and 2 times, free text on a bond fund and a bank).
  - Guard-rail retries (pilot 3, 36 quality_value calls, 13 of them retried, 16 extra attempts): unknown
    citation ids 8, answer list too long 5 (claims over 5, `data_notes` over 3), data-limit claim 2,
    computed number 1, unknown priority 1. No quality_value node failed after exhausting its retries.
    Three `prices` nodes failed, all Vienna lines (`VOE.VI`, `WIE.VI`, `CAI.VI`) with
    `ValueError: unknown MIC: 'XWBO'`; `alpha_nodes.markets` has no calendar for XWBO, a gap to close
    before Austria is worth including (pilot 2 had one such failure).
  - Flags (pilot 1 / 2 / 3): `thin_history` 30 / 39 / 2 (the framework flag now), `stretched_valuation`
    24 / 27 / 15, `high_leverage` 9 / 16 / 14, `inconsistent_earnings` 15 / 18 / 24,
    `accounting_concern` 1 / 0 / 5, `dilution` 1 / 1 / 0. `data_notes`: 103 over the 36 verdicts (none before).
  - Claims that mention a data limit (the same rough keyword count): 49 of 150 / 60 of 205 / 27 of 180,
    33% / 29% / 15%.
  - Accepted (direction, quality_value stance, conviction): MOON.L Moonpig (1.25; +1 medium; pre-tax ROIC mean
    85%, minimum 35%), AUTO.L Autotrader (0.96; +2 medium; ROIC mean 60%), RKT.L Reckitt (1.00; +2 medium;
    high steady ROIC), SNW.DE Sanofi (0.97; +1 medium; ROIC held in a tight 10-11% band), STEM.L SThree
    (1.02; +1 low; ROIC mean 36%), DCC.L DCC (0.49; -1 medium; steady ROIC, flagged stretched valuation, accepted
    on a strong price_behaviour of +2), SGE.L Sage (0.89; +1 medium; ROIC 21%, flags high leverage), EMG.L Man
    Group (1.08; +1 medium; ROIC mean 24%), CRDA.L Croda (0.61; 0 medium; ROIC 10.7%, no loss years),
    SUPR.L Supermarket Income REIT (0.50; 0 low; two loss years, accepted on price behaviour). The
    last two and DCC are the weak acceptances: direction comes mostly from price_behaviour, not quality.
  - Projection for the full run (607 members): 10 of 38 that reached acceptance, 10 of 60 evaluated (17%),
    so 400 evaluated would give about 65 accepted and about $0.65 of lens cost. The sector balance is the
    limit, not the count: the pass rate per sector runs from 0.07 (Real Estate: 26 drawn for 1 accepted, 30
    members) to 0.67, so the small, low-yield strata (Real Estate, Utilities with 14 members, Energy with 19)
    would fall short of an equal share of 50 (about 4 to 5 each) and report an honest shortfall.
- **M7 pilot run 4 (live 2026-12-05, TASK-80).** Pilot 3 plus the user's quality floor: a `lens_gate` on
  quality_value in stage 2 (`reject_at_or_below: -1`, `reject_abstained: true`) and the "durable profitability"
  priority made explicit ("no loss years in the window and returns on capital well above the cost of capital").
  `campaign-03f825ecb88c`, same snapshot as pilot 3 (`49c7ede03769`), dev/Haiku. Stop reason `budget_evaluated`,
  9 accepted of 60 evaluated, 0.019 USD (52 of the 60 candidates were drawn in pilot 3 too, so their lens calls were
  memo hits and only the reviews and 8 new candidates were paid; the cost is not comparable with pilot 3's 0.098).
  Rejections: 23 at the price gate, 20 at the quality gate (9 at stance -2, 9 at -1, 2 abstained: VLK.AS and
  NBS.L, "not applicable to industry 'Banks'"), 7 at evidence_floor, 1 at review. Offline from pilot 3's stored
  decisions the gate would have rejected only DCC.L (stance -1) of the 10 accepted; the two abstentions were already
  rejected at the evidence floor, so the gate only moves them earlier. Pilot 4 confirms it: DCC.L is out. The
  accepted nine, with quality_value stance: AUTO.L 2, RKT.L 2, EMG.L 1, MOON.L 1, SGE.L 1, SHEL.L 1, SNW.DE 1,
  STEM.L 1 (low conviction), CRDA.L 0. SUPR.L (stance 0 in pilot 3) was not drawn before the evaluation cap; SHEL.L
  is new. The tighter brief produced the first review rejection with a concrete reason: VPK.AS (Energy),
  `brief_conflict`, "the window contains a loss year (2022, ROE -5.64%)". Real Estate again drew 19 candidates and
  accepted none (shortfall 0/1, 30 members). The four Vienna names (VOE.VI, OMV.VI, WIE.VI, CAI.VI) were rejected
  at the price gate because their price nodes failed on the missing XWBO calendar; the calendar was added after
  this run (TASK-80), so the next run prices them.
  Projection (snapshot 607 members): 9 of 60 is 15 percent, so 400 evaluated gives about 60 accepted, but the
  equal quotas still bind: Real Estate, Utilities (14 members) and Energy (19) would fall short, and the gate
  removes candidates without removing their lens cost. The gate trims about 1 in 10 accepted, so expect 50 to 60
  at the full run, close to the demo gate of 50; below it the report states an honest shortfall.

- **price_vs_fundamentals review (TASK-108, 2026-12-06).** Written review of the only stored verdicts, pilot 1
  (`campaign-fdcafd57345e`; the lens was parked in pilots 2 to 4). 29 verdicts with claims out of 31 dossiers.
  - Stance -2 x7, -1 x15, 0 x7, +1 x1 (73% negative); conviction medium 23, low 7. Claims 110 negative, 31
    positive (78%). The prompt called a price run without matching fundamentals "a divergence, not a positive"
    and anchored -2 on "price ran well ahead", with no stance rule.
  - `pe_change` rested on the same fiscal period at both dates when no filing fell between them, so it was
    price movement alone. The model noticed in 7 of 29 verdicts (ULVR, TATE, SEPL, HSBA, GKP); elsewhere it
    scored the move as a re-rating (MICC +189%, DGE +60%) and raised `rerating_despite_deterioration` 10 times.
  - "EPS growth is null" appeared in 22 of 29 verdicts, usually as a negative claim. 18 of 29 had data-limit
    claims (four periods, single valuation period) scored as negative; the prompt had no `data_notes` rule.
  - Currency: valuation fx-converts market cap, so P/E and yields are consistent; 2 verdicts (ULVR, GKP)
    wrote negative claims about GBP prices against EUR or USD financials, but momentum is a percentage.
  - Flags 27 in all: `price_up_fundamentals_down` 13, `rerating_despite_deterioration` 10,
    `derating_despite_improvement` 3, `price_down_fundamentals_up` 1; none had a numeric trigger. Several fired
    on weak premises (a null P/E, FCF growth off a negative base). FEVR.L was scored on FY2024 fundamentals
    against December 2026 prices.
  - Fixes (user ruling): `ValuationChange` v3 (same-period `pe_change` None), a stance rule, `data_notes`,
    null-growth and currency rules, numeric flag triggers, symmetric wording (see lens 3 above).
- **M7 pilot run 5 (live 2026-12-06, TASK-108).** Pilot values and `min_direction` 0.3 with
  `price_vs_fundamentals` back in stage 2 (`[quality_value, price_vs_fundamentals]`, quality gate kept), after
  the fixes above; `campaign-4646d7e6977d`, snapshot `49c7ede03769`, dev/Haiku, run on a copy of the store.
  **Stop reason `quotas_met`, 10 accepted of 50 evaluated, cost $0.090.** 41 price_vs_fundamentals verdicts
  (all `ok`), against 29 in pilot 1.
  - Stance +2 x7, +1 x19, 0 x4, -1 x9, -2 x2 (63% positive, was 73% negative); conviction medium 37, low 4.
    Claims 96 positive, 79 negative (55% / 45%, was 22% / 78%). The skew flipped rather than flattened: the
    lens now leans positive on this sample, since 15 of the 31 that reached stage 2 passed the quality gate,
    so these are quality names. Worth a look at the full run, not a reason to change the prompt yet.
  - `data_notes` on 41 of 41; keyword counts for claims that mention EPS null 0 (was 22), a data limit 2 (was
    18), a currency mismatch 0 (was 2), a same-period re-rating 0 (was 7).
  - Flags 12: `rerating_despite_deterioration` 6, `price_up_fundamentals_down` 3, `derating_despite_improvement`
    3; the flag texts state their trigger (momentum above 20% or `pe_change` beyond 25% on different periods,
    with net income moving the other way), which I read but did not recompute from the inputs; `thin_history` 1.
    Flags per verdict fell from 0.93 to 0.29.
  - Decisions: 19 rejected at the price gate, 16 at the quality gate, 5 at evidence_floor, 10 accepted and
    passed review.
  - **Ruling (user, 2026-12-06): restore.** `price_vs_fundamentals` is back in stage 2 of
    `runs/m7_universe.yaml` (`lenses: [quality_value, price_vs_fundamentals]`); the quality gate is unchanged.
    Superseded after pilot 7 (below).
- **M7 pilot run 6 (live 2026-12-06).** Committed config (pilot values, ROIC pre-gate from TASK-112,
  `price_vs_fundamentals` in stage 2), AI memo entries deleted first so every verdict was a fresh call;
  `campaign-eb823bcd822e`, dev/Haiku. Stop reason `budget_cost`, 9 accepted of 50 evaluated, $0.11. The snapshot
  was still `49c7ede03769`: the stored profiles were at normaliser v1/v4/v5 against the code's v8, so TASK-109
  (fund classification, primary-listing lookup) and TASK-115 (secondary lines) had no effect, and Financials
  drew 19 of 50 (banks, insurers, investment trusts) chasing a quota of 2. The pre-gate rejected 3 (ATG.L,
  EVK.DE, TUN.L); review rejected MOON.L (loss year 2025). Uncached AI cost: about 0.002 USD per candidate.
- **Profile refresh (2026-12-06).** `lensgraph sources renormalise profile yfinance` (offline, v8): 760 raw
  responses read, 71 rows written (the funds now `Investment Funds`). The 42 sector-less operating-company
  lines (the `0XXX.L` International Order Book lines and `LIN.DE`) were expired with `lensgraph sources expire
  profile yfinance --entities-file ...` and re-fetched by the next run: all 42 now have a sector and a
  `primary_listing`. The 4 sector-less funds without a fund word (`AAS.L`, `JEMI.L`, `JMGI.L`, `UKW.L`) were left.
- **M7 pilot run 7 (live 2026-12-06).** After the profile refresh, AI memo deleted again, stage 2
  `quality_value` alone; `campaign-d78ff0933b03`, snapshot `3f04a66ecafa`, dev/Haiku. **Stop reason
  `quotas_met`, 10 accepted of 45 evaluated, $0.05**, no node failures. Rejections: 20 price gate, 3 pre-gate,
  8 quality gate (2 abstained, VLK.AS and NBS.L; 6 at stance -1 or -2), 4 evidence floor (three at evidence
  share 0.48), 0 review. Financials drew 13. Accepted: AUTO.L, HWDN.L, RKT.L, EMG.L, CMCX.L, SNW.DE, STEM.L,
  LUCE.L, SGE.L, BHP.L. Investment trusts that Yahoo gives a sector (FEML.L, GCP.L) are still scored by
  quality_value (stance -1) rather than abstained on. Per-sector availability is unchanged (607 members).
  - **Ruling (user, 2026-12-06): remove.** `price_vs_fundamentals` is out of `runs/m7_universe.yaml`; stage 2 is
    `lenses: [quality_value]` with the quality gate. The lens itself stays in the registry.

### yfinance fetching and throttling

Researched 2026-11-25 by reading the yfinance 1.8.0 source (not executed); items marked
*unverified* are to be confirmed by recorded fixtures or the canary script. All of this
lives inside `YFinanceProvider`; the core only sees the declared capabilities (core.md,
Source store).

- **Pin `yfinance==1.8.0`** with the `[repair]` extra. Fail at startup if `curl_cffi` is
  unavailable (`HAS_CURL_CFFI`); otherwise yfinance silently falls back to plain
  `requests`, which Yahoo may block. Don't pass a `requests_cache` session (rejected).
- **No batching: declare `max_batch=1`.** `yf.download`/`yf.Tickers` still make one chart
  request per ticker in a thread pool, force one date range for all tickers, and toggle
  global error-hiding state per ticker (racy). Only prices have a chart endpoint;
  profile, statements and news are per ticker anyway.
- **Calls**: a fresh `Ticker(sym).history(start=, end=, auto_adjust=False, actions=True,
  repair=True)` per work item, via `asyncio.to_thread` under the core limiter. Set
  `yf.config.debug.hide_exceptions = False` once. `auto_adjust=False` is required: the
  adjusted default rewrites past closes on every dividend, which breaks append-only facts.
- **Caches**: `yf.set_cache_location(<store dir>/yfinance)` before any fetch (tz, cookie
  and ISIN caches move together). Sharing it across processes is *unverified*.
- **Profile cost**: `.info` costs 2 requests and `fast_info` is not cheaper (it pulls 1y
  of prices). Take trading currency and exchange timezone from each chart response's
  `history_metadata`; fetch `.info` only for sector, shares, `financialCurrency`, ISIN,
  with the 90-day profile TTL.
- **Exceptions** (the store is append-only and never refetches a covered range, so a
  response that is probably a glitch is `error`, never `ok`):
  `YFRateLimitError`, HTTP 401/403 and any message containing "Invalid Crumb" or
  "Unauthorized" → `rate_limited` (an auth failure is provider-wide). `YFTzMissingError`
  → unknown ticker → `empty`. `YFPricesMissingError` is raised both for unknown tickers
  and for a valid ticker with no bars in the range: `empty` when no timezone is known;
  with a known timezone, `ok` with an empty payload only if the exchange calendar has no
  session in the interval (weekend, holiday), else `error` ("no bars for a range with N
  sessions"). Accepted cost: a delisted ticker topped up past its last bar raises
  `SourceUnavailable` every run (delisting is M12 work, TASK-39). HTTP 404 is `empty` only for a
  symbol with no known timezone (first sight), `error` for a known one. An unknown
  exchange suffix is `empty`, never raised. A 404 may cost 2–3 requests (crumb refresh;
  *unverified*).
- **Settled tail**: when the requested interval reaches into the last 3 settled sessions
  and the payload lacks bars for some of them at its end, `settled_through` is capped at
  the last bar date, so the missing tail stays a gap and is asked again next run. A last
  bar older than those 3 sessions (suspended, delisted) does not cap. Fx applies the same
  rule to weekdays (fx does not trade at weekends, and its settled date, the previous UTC
  day, can land on one); a weekend-only fx range with no bars is an `ok` empty interval.
- **Truncated history**: if the first bar is more than 5 sessions after the first session
  on or after `max(request start, metadata firstTradeDate)`, the outcome is `error`
  ("history truncated"), since Yahoo sometimes answers a long request with only its
  recent part. Prices only.
- **Settled cut-off**: Yahoo returns a live bar for today while the market is open.
  Settled = last trading day before today in the exchange's timezone, or today once
  the exchange's close + 30 min has passed.
- **Top-ups and repair**: a short top-up window gives `repair=True` little context. When a
  top-up shows a new split/dividend, refetch a wider window (3–6 months) for that ticker.
- **Starting rate-limit policy** (Yahoo publishes no limits; tune from the attempt log):
  concurrency 4, ~2 requests/s with burst 4, provider-wide pause on rate limit with
  backoff 30/60/120/240 s + jitter, `GlobalFailure` after 3 consecutive rate-limit
  episodes, 5 consecutive connection failures, 5 consecutive `error` outcomes
  (`max_consecutive_errors`) or 20 consecutive `empty` outcomes (`max_consecutive_empty`)
  across distinct entities; `yf.config.network.retries = 2`,
  15 s timeout. Unknown tickers are `empty` with a ~7-day TTL. Anecdotally Yahoo blocks
  are per IP and last ~1.5–24 h, so stopping beats hammering.

**Verified by recorded fixtures (2026-11-25, yfinance 1.8.0; see
`packages/alpha_nodes/tests/fixtures/yfinance/README.md`):**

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

### Data quality: yfinance quirks and how we handle them

Researched 2026-11-23: the old repo's fixtures and code, plus yfinance issues and changelog.
Five principles:

1. **Don't ingest Yahoo's derived ratios.** `.info` ratios (debt/equity, dividendYield,
   P/E, P/B, margins) are where most unit and currency bugs live. Ingest raw ingredients
   instead: statement line items, prices, dividends, share counts. Compute every ratio in
   our own calc nodes. This is the guard-rail principle applied to data.
2. **Units and currency are data, not convention.**
   - Each numeric canonical field declares its unit (core.md, Units): money and per-share money
     (prefixed from the row's currency column), shares, a fraction for ratios, count. Every
     numeric result field declares one too. The units live in `alpha_nodes.units`; they replace
     the earlier `metadata={"kind": ...}` tags (TASK-69).
   - Money units are `MONEY` / `MONEY_PER_SHARE` (prefix: the sibling `currency`) and
     `TRADING_MONEY_PER_SHARE` (prefix: `trading_currency`, used by `ValuationResult.close`).
     Price results carry their window's trading currency (`PriceWindow.currency`, from the price frame),
     while `TrendResult.tr_index` and `ma` are levels of the total-return index, a unitless `INDEX_LEVEL` with no currency prefix.
   - Monetary columns are stored in **major units** with an explicit `currency` column.
   - Every instrument carries **two currencies**: `trading_currency` (prices, market cap)
     and `reporting_currency` (statements; Yahoo's `financialCurrency`). Examples: BP.L
     trades in GBp and reports in USD; some European listings trade in local currency
     and report in EUR or USD.
   - Calc helpers that combine price-side and statement-side money **must convert through
     `fx` as of the date**. Mixing currencies raises rather than silently dividing.
3. **Repair what's certain, flag what isn't** (core source-store repairs/checks). Every
   repair is recorded per row.
4. **Keep raw responses**, so a newly found quirk is fixed by `renormalise`, not by
   re-downloading.
5. **Pin the yfinance version.** Contract tests run on recorded fixtures of awkward tickers.
   A separate live *canary* script (not part of the test suite) re-fetches the canaries and
   diffs invariants, to catch format changes like the `dividendYield` switch.
   - Canary set: BP.L (GBp vs USD reporting), HSBA.L, VOD.L, one `.L` line quoted in
     USD or EUR, ASML.AS, SAP.DE, NESN.SW (CHF), NOVO-B.CO (DKK), AAPL (US/EDGAR path),
     one small-cap UK and one small-cap European.

| Quirk | Evidence | Handling |
|---|---|---|
| Ratios silently in percent vs fraction: `debt_to_equity` 102.63 (= 1.03×) next to fractional margins; `dividendYield` now a percent while `trailingAnnualDividendYield` is a fraction | alpha-capture fixture `metrics_aapl.json`; its `fundamentals.py`/`growth.py` scored raw 102.63 as extreme leverage; yfinance reports (2025–26) | principle 1: compute ratios ourselves. If a Yahoo ratio is ever ingested, it needs a declared source unit + a cross-check against our own computation |
| GBp/GBX (pence) vs GBP: 100× errors in prices, market cap, dividends (dividends often in pounds while prices are in pence) | yfinance #280, #2866, #2924; `fast_info.market_cap` 100× bug (PR #3047, Nov 2026); alpha-capture fixture HSBA.L | repair: normalise GBp/GBX/ZAc/ILA → major unit using `history_metadata['currency']`. Check: day-over-day close ratio ≈100 or ≈0.01; dividend/price yield > 25% ⇒ suspect |
| Reporting currency ≠ trading currency; Yahoo's own P/B etc. mix them | yfinance #1976 (maintainer: use `financialCurrency`), PR #2632 (open) | principle 2: two currencies per instrument + fx conversion in calc helpers |
| Price history errors: missing split/dividend adjustment, bad ticks, missing days | yfinance price-repair docs; #2621, #2964 | fetch with `repair=True`; record the `Repaired?` column as a repair; check trading-day count against an exchange calendar; widen ranges when repairing |
| Statement columns misaligned / oldest period sparse | yfinance #2584 | check: period columns >70% NaN in any statement become `rejected` rows (`sparse_period`, recorded, hidden from default reads); check Assets ≈ Liabilities + Equity per period ⇒ suspect |
| Only ~4 annual / ~5 quarterly periods | yfinance #1747; *confirmed 2026-11-26*: every canary statement has 5 yearly columns (BP.L's balance sheet 4), the oldest 85-98% NaN, so exactly 4 annual periods survive the 70% rule | depth-aware coverage (see Known data limitations) |
| Empty statement frames (transient) | yfinance #2790/#2791 | classify as `error` (retry), not `empty` |
| Capex reported negative | *verified 2026-11-26*: `Capital Expenditure` is negative on all nine canaries | canonical schema fixes the sign (capex stored positive = cash spent); adapter maps it explicitly; contract test on a canary |
| Share counts: multi-class / dual-listed (`sharesOutstanding` vs `impliedSharesOutstanding`) | Yahoo AU feedback (weak) | check: price × shares vs reported market cap within tolerance ⇒ else suspect |
| Holiday filler bars: Yahoo fills some exchange holidays with a fake bar (before 2006 on XLON, XETR, XWBO; also 2011-04-29). Seen live 2026-12-08: 726 of 759 suspect GB bars | 30 FTSE large caps from 2003: zero volume on 720, flat bars equal to the previous close on 657 | adapter drops a bar on a non-session day (`markets.is_session`) with zero or missing volume, open = high = low = close = the previous kept bar's close, and no dividend or split (normaliser v3). It is not a bar, so it is not stored; the fetch attempt message records `dropped <n> holiday filler bars` (`filler_bar_days`). A non-session bar with volume, a price change, a dividend or a split stays and is `non_session_bar` suspect. **Stores that already hold filler bars keep them** until cleaned: plain `renormalise` and later fetches only append versions for keys still produced, and settled date-axis coverage is never re-fetched. On an older store run `lensgraph sources renormalise prices yfinance --retract --config runs/m9_lab.yaml` (core.md, Source store; any YAML with a `sources:` section works): it deletes the bars the v3 normaliser no longer produces, offline |
| Duplicate bars (two bars on one local date) | yfinance chart quirk | collapse to one row per date: the last with a non-NaN close, carrying non-zero dividends/splits from any row; reason `duplicate_bar` |
| Single missing sessions | fixtures have none, even for illiquid BMT.L (Yahoo carries the close forward) | reason `missing_sessions:<n>` for n ≥ 1 (was ≥ 3) |
| Split not applied to closes (closes are already split-adjusted, so a correct split shows no jump) | yfinance price-repair docs | a close/previous close within 3% of 2, 3, 4, 5, 8, 10 or 20, or their inverses: `unadjusted_split` if that day has a split row, else `split_like_jump` |
| Dividend in pounds against pence prices (divided by 100) | GBp quirk above | 0 < dividend/close < 0.0002 ⇒ `dividend_yield_lt_0.02pct` |
| Stale prices: the same close repeated | Yahoo serving a frozen quote | a run of ≥ 5 sessions with an identical close **and missing (NaN) volume** ⇒ `stale` on each bar. Zero volume is not stale: illiquid names (BMT.L: runs of 9 identical zero-volume closes) are genuinely not trading |
| Fx jumps and frozen rates | rates move little day to day | close/previous > 1.10 or < 1/1.10 ⇒ `fx_jump`; ≥ 5 identical consecutive closes ⇒ `stale` |
| `.info` staleness | yfinance #2042 (weak) | profile TTL; check `currentPrice` vs latest close |
| Screener omits sector | alpha-capture `universe/AGENTS.md` | sector from `profile` dataset (cached), joined before stratification |
| No scale flag for thousands/millions | none found, either in alpha-capture history or yfinance issues | check anyway: statements net income vs `.info` net income; ratio ≈1e3/1e6 ⇒ rejected |

alpha-capture bugs **not** to port (the logic behind them): a truthiness check turning
a real 0 into "missing"; `date.today()` as a fallback period date; a positional concat
when `period_ending` is missing; first-writer-wins alias collisions.

### Provider fallback (Claude's call)

- Fallback is **per entity per dataset**. The primary provider is tried. If it reports the
  entity unsupported or `empty` (e.g. EDGAR for a non-US ticker), the next one is tried.
- There is no per-field or per-period mixing within one entity's dataset slice, so
  `pit_reliable` is unambiguous per slice.
- Ticker→CIK uses SEC's published ticker map. The XBRL-tag→canonical-line-item mapping
  is left to the builder (start with a curated map for the line items the v1 calcs need).

### Prices and point-in-time (Claude's call)

- Exchange calendars start in 1990 (`markets.CALENDAR_START`, 1990-01-02), so the source
  store can serve price history from the early 1990s. No supported MIC has a later own
  bound. `sessions()` clamps to the calendar's range (empty if wholly outside) rather
  than raising.
- `known_at` for a price row = that trading date's close. A price is public when it prints,
  so historical backfills are point-in-time for as-of purposes.
- Store the provider's close, dividends and split ratio. **No adjusted close**: Yahoo's
  adjusted close rewrites the past on every dividend, which breaks append-only facts. The
  total-return adjustment is our own calc node (M5). Returns, trend ratios, volatility and
  drawdown over windows ending at `as_of` use split-adjusted closes and are unaffected by
  later splits. The v1 price lens is ratio-based, so as-of runs are clean.
- `profile` stores shares outstanding, not market cap; market cap = price × shares is
  computed (data quality principle 1).
- Calcs that use price *levels* (absolute price filters, market cap = price × shares) must
  declare `level_based = True`. In as-of runs they warn: yfinance's "close" is already
  split-adjusted.
- `prices` is therefore `pit_reliable = true` for ratio-based use.

### Currency (Claude's call)

- Providers normalise units (e.g. GBp → GBP).
- Absolute thresholds (market cap, traded value) are expressed in **USD**, using an `fx`
  dataset (daily FX rates from yfinance) converted point-in-time.
  USD is kept as the base currency (user, 2026-11-25) even with a UK + Europe focus.
- Cross-country campaigns (UK + several European currencies) need comparable thresholds;
  local-currency thresholds would make "balanced" meaningless.

### Known data limitations (documented, not solved in v1)

- **Yahoo's secondary UK venues are not mapped** (TASK-79, recorded `GB` screen of 5,795 quotes:
  `.L` 3,416 mapped; `.XC` Cboe 1,415; `.IL` LSE International 917; `.AQ` Aquis 47). They stay
  `rejected` (`unknown_exchange_suffix`). `.AQ`: 35 rows have a market cap, the largest about 650k GBP,
  so none could pass a realistic `min_mcap_usd`. `.XC`/`.IL`: foreign companies' secondary lines
  quoted in EUR/CHF/SEK, whose home listings are screened under their own country (DE, FR, CH...);
  mapping them would add hundreds of lines that de-duplication removes again. Revisit if a company
  is found whose only line is on one of these venues.

- **UK/European fundamentals have no free point-in-time source wired in** equivalent to
  EDGAR, and yfinance typically returns only ~4 annual periods (`pit_reliable=false`).
  - Lead for M6 (*unverified*): listed UK/EU companies file ESEF iXBRL annual reports;
    filings.xbrl.org may provide them with filing dates for free, i.e. a possible
    point-in-time provider for this country.
  - **Decision (user):** run on what's available. `quality_value` declares
    `desired_periods=8, min_periods=3` on fundamentals. Thin history lowers coverage, and
    so the lens's weight and the dossier's confidence (see core.md, aggregation). Coverage is
    unchanged (4 of 8 = 0.5). The yfinance adapter declares `max_history={"fundamentals": 4}`
    and the lens's depth note names it ("the data source supplies at most 4"), so the model
    reads the shortfall as a provider limit, not a weakness of the company. Data limits (thin
    history, a currency mismatch between inputs) lower conviction; they are never a claim and never
    move the stance (the shared `DATA_LIMIT_RULE`; the TASK-80 pilot showed models scoring them
    as evidence against the company). The model states them in `data_notes`, a claim that only
    states one is rejected and retried, and `thin_history` is a framework flag (fewer items than
    desired and than the provider's limit; see core.md, AI nodes), no longer a model flag.
  - A paid deep-history provider can be added later as one adapter.
  - Fundamentals-based *backtests* are US-only. Price-based backtests work for all countries.
- **EDGAR gaps by industry:** banks, insurers and REITs often lack `total_debt`, `capex` and `interest_expense` under
  the mapped tags, and banks, insurers and some pharma (JNJ, PFE) report no operating income line. These fields stay
  None; there is no derivation (revenue minus costs does not reconcile to pre-tax income), so operating margin and
  interest cover are None for them. Measured on 23 large filers (tests/fixtures/edgar/README.md): in the latest filing
  operating income is missing for 9, interest expense for 9, capex for 6, total debt for 1.
- **Survivorship bias**: `screen` lists only currently trading securities. As-of
  universes are biased in both directions (direction and size: research/signal-lab-survivorship.md).
  A delisted-securities source is typically paid and is parked with the no-paid-data decision (TASK-156).
- **Renamed or relisted tickers lose their history** (found by the M9 spike, 2026-12-08):
  Yahoo serves a renamed company's bars only under the current symbol from the rename or
  relisting (e.g. GM from 2010), so backtests over old periods miss those years. No symbol-history
  source is wired in; the signal lab counts such late starts in every report.
- yfinance news covers only recent items. News-dependent lenses can't be backtested (they're AI anyway).

## v1 lenses

All three share calc nodes where they overlap. No lens reads another lens's verdict.

### 1. `price_behaviour` (deterministic)

Components (each a calc node output, scored and weighted; weights and thresholds are params):

| Component | Calc | Direction |
|---|---|---|
| momentum | 12-1 month total return (12m excluding most recent month) | higher is better |
| trend | total-return index vs its 200-day moving average (% above/below), plus slope of that average; the same basis as momentum (research/signal-lab-trend-total-return.md) | above/rising is better |
| risk | realised volatility (e.g. 1y daily, annualised) and max drawdown (e.g. 3y) | penalty |

Claims are templated per component and cite calc fields. This is the lens used for
as-of backtests first. Its evidence review ([research/price-behaviour.md](../research/price-behaviour.md),
2026-12-08) found the definitions standard but the scoring uncalibrated; M10 plans to replace it with a
ranked momentum lens (see Evaluation).

Default thresholds and weights are left to the builder. They are absolute (no
cross-candidate ranking in v1) and exposed as params. The backtest is how they get calibrated.

**Pinned conventions (Claude's call, M5 plan 2026-11-25).** The kernels named here are in
`alpha_nodes.kernels` (see Calculation layers).

- **Windows count bars (sessions), not calendar days:** 1 month = 21, 12 months = 252,
  3 years = 756. Annualisation uses 252 for every venue.
- **Total-return index** (`total_return_index`, glossary [`total-return-index`](../../packages/alpha_nodes/src/alpha_nodes/glossary/total-return-index.md)): $TR_0 = 1$, $TR_t = TR_{t-1} \times (\text{close}_t + \text{dividend}_t) / \text{close}_{t-1}$, the dividend on its ex-date row. `split_ratio` is **not** applied, because yfinance closes are already split-adjusted. Dividends are assumed to
  be on the same split basis as the closes. M5.3 checked what the AAPL fixtures show: closes are split-adjusted
  through the 4:1 split of 2020-08-31 (the TR index moves 3.4% that day, no 4× artefact), and the two-year AAPL
  fixture's eight payouts (0.25–0.27) form a smooth series whose trailing-year yield is a plausible AAPL
  0.2–1.5% (a ×4 basis error would fall outside). The recorded split window contains no dividend, so a payout
  straddling a split is *not* directly observed; the assumption rests on yfinance adjusting both columns together.
- **Momentum:** [`momentum-12-1`](../../packages/alpha_nodes/src/alpha_nodes/glossary/momentum-12-1.md) (needs ≥ 253 bars, else None).
- **Trend:** the average is on split-adjusted closes (price, not TR, by convention): [`moving-average`](../../packages/alpha_nodes/src/alpha_nodes/glossary/moving-average.md),
  [`pct-above-ma`](../../packages/alpha_nodes/src/alpha_nodes/glossary/pct-above-ma.md), [`ma-slope`](../../packages/alpha_nodes/src/alpha_nodes/glossary/ma-slope.md) (needs ≥ 219 bars, else None).
- **Realised volatility:** [`volatility`](../../packages/alpha_nodes/src/alpha_nodes/glossary/volatility.md). TA-Lib `STDDEV` is the population std (`ddof=0`), so its oracle
  test rescales by √(n/(n−1)). Needs ≥ 63 returns, else None.
- **Max drawdown:** [`max-drawdown`](../../packages/alpha_nodes/src/alpha_nodes/glossary/max-drawdown.md) and [`drawdown-dates`](../../packages/alpha_nodes/src/alpha_nodes/glossary/drawdown-dates.md). Needs ≥ 252 bars, else None; the number of
  bars actually used is reported ([`price-window`](../../packages/alpha_nodes/src/alpha_nodes/glossary/price-window.md)).
- **Data quality:** rows labelled `suspect` are used, and each metric reports how many
  were in its window (`suspect_bars`). Rows labelled `rejected` never reach calcs (the fetch
  node's default). The lens raises a `data_quality` warn flag when any window had suspect
  bars.
- Too little history means the field is None and its component is skipped. The lens's
  coverage does not drop yet; that is TASK-25 (critical inputs and minimum coverage).

### Evaluation (user, 2026-12-08; milestones 9-13, planned)

Evaluation answers three questions, each with its own milestone. All three sit outside the
lens graph: forward returns use post-`as_of` data, which no run may see (D20).

| Layer | Question | Milestone |
|---|---|---|
| Signal lab | Does a signal, computed with our kernels, predict returns in a market: by horizon, period and peer group, after costs? | M9 |
| Lens backtest | Do as-of panel runs reproduce the lab, with no look-ahead, and do lens and panel stances rank candidates? | M12 |
| Portfolio backtest | From accepted universes to a long-only optimised portfolio: return, risk, turnover and costs against a benchmark? | M13 |

- **Shared foundations**, built once: a point-in-time price panel from the source store,
  forward returns, a peer-rank kernel, and metrics (rank IC with overlap-robust t-stats,
  quantile spreads, decay). The lens backtest evaluates stances with the lab's metrics,
  not a second evaluation module.
- **Libraries before code.** M9 and M13 each start with a library evaluation (maintenance,
  licence, versions, dependency weight, correctness, fit with our conventions) that the
  user approves before anything is built. Research-only dependencies stay out of the app.
- **Peer ranking** (M10) brings the lab's per-market percentiles into the lens path, so a
  signal is judged against comparable stocks, not absolute bands. The evidence for this is
  in [research/price-behaviour.md](../research/price-behaviour.md).
- **AI lenses** stay out of as-of backtests (D9). M11 proposes a narrow exception for a
  blinded, price-only AI lens; it needs a user ruling.
- **Optimiser inputs are deterministic** (ranked scores and measured IC), never AI output.
- **Volatility is a risk input, not a return signal** (user, 2026-12-08). The evidence for low
  volatility is a better Sharpe ratio at a similar raw return, and the low-minus-high return
  spread is about zero ([research/price-behaviour.md](../research/price-behaviour.md) 3.3, 3.4).
  The lab doesn't test it as a return predictor beyond the M9 baseline, nothing scores it as
  one, and it belongs in M13 (risk model, sizing). The `price_behaviour` volatility component
  is a stand-in from the first lens; its role is settled when M10 replaces that lens.
- **Known bias:** universes are survivorship-biased (yfinance lists only live tickers);
  every report says so, in both directions (the net sign is unknown; see the note).
  Delisting handling is parked (TASK-155 to 158), as free data only is used for now.

#### Signal lab: library decision and design (user approved 2026-12-08; plan TASK-127)

**Library decision.** The lab is our own code on numpy/scipy inside `alpha_nodes`, with no new
runtime dependency. statsmodels is in the workspace `dev` group as the Newey-West test oracle
and is never imported by the app; alphalens-reloaded (maintenance mode) and ml4t-diagnostic stay
spike-only cross-checks. Evidence, weights and the spike: documentation/research/library-evaluation-signal-lab.md.
Backtesters (ml4t-backtest, vectorbt) are evaluated in M12.

**Where the code lives.**
- `alpha_nodes.kernels.cross_section` (peer percentile, forward returns, rank IC, quantile
  means, bucket turnover, holding-band membership) and `alpha_nodes.kernels.inference` (the Newey-West t, the LLSW lag rule, naive
  t, the LLSW EWC t with its Student-t p-value, and the simulated Newey-West fixed-b p-value and critical value): kernels, reused by M10 (peer ranking in lenses) and M12.
- `alpha_nodes.evaluation`: lab models, the panel loader, signal definitions, metrics, the
  runner and the text report; CLI `alpha-nodes lab`. The lens path (`registry`, `nodes`,
  `lenses`, `web`) never imports it (D20); a test pins that.

**Cross-section kernels are 2-D (an exception to Calculation layers).** They take
`(dates, assets)` float64 arrays in which **NaN means "not in this cross-section"** (not
listed yet, no bar near the date, no forward return); `±inf` still raises. A per-date loop of
1-D kernels was the spike's bottleneck (report, section 5, Performance), and absence is the
normal state of a panel, not a data gap. Every other kernel keeps the 1-D finite rule.

**Conventions (pinned by the kernels' tests).**
- *Formation dates:* the last session of each calendar month on the market's calendar. A
  ticker's value at a formation date is the one at its last bar on or before it, if that bar is
  at most `bar_tolerance_days` (7) calendar days earlier; otherwise it is absent.
- *Signals* are computed on each ticker's own bars with the same kernels and windows as the
  price calc nodes, and need the **full** window (unlike the nodes' `min_*` thresholds), so a
  cross-section compares like with like. The `Trend` node and the dossier `price_chart` read the
  total-return index (by convention, for consistency with `Momentum`), so the `*_tr` trend signals
  (`pct_above_ma_200_tr`, `ma_slope_200_20_tr`) are the ones that match the node. The close-based
  `pct_above_ma_200` and `ma_slope_200_20` stay in the lab for the basis comparison, which found the
  choice immaterial (research/signal-lab-trend-total-return.md).
- *Forward return* over `h` months: total-return index at formation date `t+h` over `t`, minus 1.
  Periods split by formation date, so a pre-2009 `h`-month return may end in 2009.
- *Peer percentile:* within each date (and group, for sector ranking), average rank of ties,
  `pct = (rank - 1) / (n - 1)`, 0.5 for a lone member; groups with fewer than `min_group`
  present members are absent. Buckets: `min(floor(pct * q), q - 1)`; top `q - 1`, bottom 0.
- *Rank IC:* per date, the Pearson correlation of the peer percentiles of signal and forward
  return over the names that have both (Spearman for market ranking; pooled within-sector
  Spearman for sector ranking); absent when fewer than `min_names` (20) names.
- *Inference* (overview D29; evidence in research/signal-lab-inference.md): for every per-date series (IC, spread,
  top excess), after dropping dates with no value (`n` is what is left):
  - *Headline, EWC t* (Lazarus, Lewis, Stock and Watson 2018): `nu = floor(0.4 n^(2/3))` clamped to `[0, n - 1]`;
    with `e = x - mean(x)`, `Lambda_j = sqrt(2/n) sum_t cos(pi j (t - 1/2) / n) e_t` for `j = 1..nu`,
    `t = mean(x) / sqrt(mean_j Lambda_j^2 / n)`, referred to Student `t_nu` for a two-sided p (`p_ewc`). Exactly
    `t_nu` under iid normal data. With `nu = 0` (n < 3) the EWC fields are undefined.
  - *Secondary, Newey-West t* (Bartlett kernel): bandwidth `S = max(ceil(1.3 sqrt(n)), h)`, lags `S - 1`
    (clamped to `[1, n - 1]`), no small-sample factor. The `h` floor (`lags >= h - 1`, the overlap of `h`-month
    returns) is a safeguard we add; LLSW do not derive it. The p-value (`p_nw`) and the 5 % critical value
    (`nw_crit`) are fixed-b: simulated from `20,000` iid N(0,1) series of length `n` (seed `20181014`) through the
    same estimator, cached per `(n, lags)`, so they carry the finite-sample size distortion that 1.96 does not.
  - *Naive t* is printed as a foil. A non-overlapping (every `h`-th date) cross-check was considered and is not
    built (user ruling, D29).
  - An undefined t (zero variance, `n < 2`) has a None t and p. The null-rejection test
    (`test_null_rejection_near_nominal`, h 12, n 144, AR(1) signal with no skill) keeps the EWC rejection rate at
    5 % within 2-9 % and the fixed-b NW rate within 2-11 %.
- *Spread* = top minus bottom bucket mean forward return; *top excess* = top bucket minus the
  cross-section mean (the long-only view: the user's portfolio is long-only). *Turnover* of a
  bucket = share of its names at `t` not in it at `t - h`. *Net* = gross minus turnover x
  (`buy_bps` + `sell_bps`) per `h`-month holding period, both legs for the spread. Costs are
  assumptions stated in the run config (e.g. UK stamp duty on buys).
- *Band* (optional, `LabSpec.band = BandSpec(exit_pct=0.5)`; None means no banded metrics and unchanged
  output): the long-only view with fewer trades. A name enters at the top bucket (`pct >= (q - 1) / q`, the
  `bucket_of` rule) and stays while present with `pct >= exit_pct`; `exit_pct` must lie in `(0, (q - 1) / q)`.
  Membership at row `t` looks back only at `t - h` (the portfolio rebalances every `h` months, like
  turnover), so the `h` interleaved chains are separate portfolios; rows `t < h` use the entry rule.
  A name with no signal or no forward return at `t` is not a member. *Banded excess* = equal-weight mean
  forward return of the members minus the cross-section mean (absent below `min_names` or with no members;
  Newey-West t as for the other series). *Turnover*: buys = members at `t` not members at `t - h`, over the
  members at `t`; sells = members at `t - h` not members at `t` (a vanished name is sold), over the members
  at `t - h`. Only dates with a banded excess and both turnover legs defined count towards turnover, so mean buys and mean sells cover the same dates. The excess needs `min_names` names with both a signal and a forward return (`present_mean`'s rule; `member_mean` alone counts forward returns only, and the difference is absent if either is). *Banded net* = mean banded excess
  minus (mean buys x `buy_bps` + mean sells x `sell_bps`) / 1e4: buys and sells are costed separately because
  stamp duty is buy-only. Kernels: `banded_members`, `member_mean`, `member_turnover`. `MetricRow` carries
  `banded_excess`, `banded_buy_turnover`, `banded_excess_net` (all None without a band). The first use is
  the GB cost study (research/signal-lab-gb-costs.md, `runs/lab_gb_costs.yaml`).
- *Horizon profile* (`LabSpec.profile_months` = K, default 12, 0 disables; `evaluate_profile`, `LabReport.profiles`):
  horizons are compared on a common per-month basis. For each signal, ranking and period and for `k = 1..K`,
  the rank IC (same ranking, `min_names` and `min_group` as the IC rows) of the signal at formation date `t`
  against the **single-month** return of month `t + k`, `forward_returns(levels, 1, skip=k-1)` =
  `levels[t+k] / levels[t+k-1] - 1`. Each k-series therefore has no overlap, and every k is on the same
  per-month scale, so there is no `IC_h / sqrt(h)` scaling and no `n_eff`: signal persistence still
  autocorrelates the series, and `tstats(series, horizon=1)` (the EWC `nu`) handles that. `ProfilePoint.cum_ic`
  is the running sum of the mean ICs over `1..k` (the horizon view); it is None from the first k whose mean is
  undefined onward. The series are computed once over all formation dates per ranking, then sliced per period
  like the rows. At k = 1 the series is the h = 1 IC row's, so the `TStats` are equal (a test); the h-month
  rows are unchanged. Every profile point's IC counts in the multiple-testing family (*Multiple testing*). The cost is K more
  rank-IC passes per signal and ranking (`scripts/lab_bench.py`: 3,000 symbols about 28 s of the 30 s budget).
- *Multiple testing* (`evaluation.report`: `family_size`, `tier`, `P_T3`; user decision 2026-12-09, research note
  `documentation/research/signal-lab-inference.md`, section 3 Q3 and section 7 items 5 and 6): a full run prints
  hundreds of t-statistics, so t = 2 means little on its own and every report states the number of tests. The family
  size `N` is the number of defined EWC p-values (`p_ewc` not None) in the report: the IC, spread and top excess of
  every `MetricRow` (all rankings and periods) plus every profile point's IC, including the points of rankings whose profile table the text report does not print (only the market ranking's is). Every test the run made counts;
  Bonferroni over correlated tests is an upper bound, and the header says so. Each t cell is judged on its `p_ewc`:
  `strong` (`**`) when `p < min(0.05 / N, P_T3)`, clearing Bonferroni at 5 % family-wise and t 3; `t3` (`*`) when
  `p < P_T3 = 2 * norm.sf(3)`, about 0.0027, the Harvey-Liu-Zhu (2016) bar for a new factor as quoted by
  Hou-Xue-Zhang (2017); otherwise (including an undefined p) `exploratory`, unmarked. For a small family
  (`0.05 / N > P_T3`) `strong` needs `P_T3`, so the `t3` tier is then empty. The marker follows the t, e.g. `0.031 (4.12)**`. When N includes tests the text does not print, the header says so (`N tests (180 of them sector-ranking profile points, in the JSON only)`), so N reconciles with the page.
  Per-signal pre-registration was not chosen.
- *Universe:* a `listing_screen` population (current listings, so survivorship-biased; direction: see research/signal-lab-survivorship.md) or a
  pinned symbol list. Each symbol's history request starts no earlier than its profile
  `listing_date`; a symbol listed after the window, with no bars, or whose fetch fails, is a
  counted exclusion, never silently dropped. Renamed or relisted tickers lose their earlier
  history under the new symbol (Known data limitations); the report counts names whose first
  bar is after the formation start.
- *Panel loader* (`evaluation.panel.load_panel`): requests are chunks of up to 50 symbols sharing
  an interval start, from `max(history_start, listing_date)` to the store clock's today; a chunk
  that raises `SourceUnavailable` is retried per symbol and each failure is the exclusion
  `fetch error: ...`. `offline=True` never fetches; an unstored symbol is `not stored (offline)`.
  With no `formation_end`, formation stops at the last month-end that still has a later
  month-end on or before the last panel bar (every date has a 1-month forward return).
- *Every report* states the survivorship bias, the late-start count, the assumed costs, the
  inference note, and the EWC degrees of freedom and Newey-West lag per row.
- *Runner* (`evaluation.run`): `run_lab` (async) loads each market's panel and calls `evaluate_panel`
  (sync, no I/O); stages are timed as `panel:<market>`, `signals:<market>`, `metrics:<market>`;
  `created_at` is the store clock's now. `scripts/lab_bench.py` times `evaluate_panel` on
  `evaluation.synthetic` panels against the speed budget (3,000 symbols x 30 years, 5 signals x 4
  horizons x 2 rankings: under 30 s and 3 GB; 500 symbols under 15 s; `--band EXIT_PCT` adds a holding band). It is a script, not a suite test.
- *Running it* (`evaluation.report`, CLI `alpha-nodes lab`): `uv run alpha-nodes lab runs/m9_lab.yaml
  [--store PATH] [--out PATH] [--offline]`. The YAML has a `sources:` block (`SourcesConfig`) and a
  `lab:` block (`LabSpec`) and nothing else (`LabConfig`; unknown keys raise). The store is `--store`, else
  `LENSGRAPH_STORE_ROOT`, else `.lensgraph`, the same one the app uses, so prices fetched by campaigns are
  reused; `--offline` never calls a provider. The text report (`render_text`) goes to stdout: a header (including, after the formation line, `multiple testing: N tests[ (n of them <ranking>-ranking profile points, in the JSON only)]; ** = Bonferroni 5 % (p < X, about |z| Y; an upper bound, the tests are correlated) and t 3; * = t 3 (p < 0.0027); unmarked = exploratory`, with X = 0.05 / N and Y its two-sided normal equivalent; every `(EWC t)` cell carries `**` or `*` by *Multiple testing*), then
  per market its coverage, a summary block (`-- <market> summary (market ranking) --`: one line per signal and horizon with `IC (EWC t)`, `spread % (EWC t)` and `top excess % (EWC t)` (the long-only view, top bucket against the cross-section mean) side by side for `all` and each period, and a `flag` column that reads `disagree` when, in any period, exactly one of the IC and the spread has `p_ewc < 0.05` (`DISAGREE_P`, a display threshold, not a significance rule; the multiple-testing bar is the tier markers) or both do with opposite signs (top excess does not enter the flag); market ranking only), then one table per signal (ranking x horizon x period; names, then `IC (EWC t)` (mean and EWC t),
  `IC p`, `nu`, `IC NW t`, `IC NW p` (fixed-b), `lag`, `t naive`, `spread % (EWC t)`, `top excess % (EWC t)`, net, turnover (p-values print with 3 significant digits; the JSON also carries the NW and naive values of the spread and top excess),
  and with `lab.band` also `banded % (EWC t)`, `banded net %` and `banded buys`; percentages per horizon, `-`
  for undefined), and after each signal's table (with `profile_months > 0`) `-- <market> / <signal> one-month profile (market ranking) --`: one line per k with, per period, `<period> IC (EWC t)` and `<period> cum IC` (see *Horizon profile*), then timings and notes. Coverage reports suspect bars as a total and by reason (`PanelCoverage.suspect_reasons`, printed as `suspect reasons: <reason> x<n>; ...`). The `LabReport` JSON is written to `--out`, default
  `<store>/lab/<config stem>-<created_at as YYYYmmddTHHMMSSZ>.json`, and its path is printed last.
  The M9 demo is one config, `runs/m9_lab.yaml` (GB and DE screens and the 99 pinned US large caps), on the
  shared store: `uv run alpha-nodes lab runs/m9_lab.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph`.
  The shared store's pre-TASK-138 holiday filler bars (see Data quality) were removed with
  `lensgraph sources renormalise prices yfinance --retract --config runs/m9_lab.yaml` (TASK-139).
  `runs/lab_us_broad.yaml` runs the lab on the top 1000 US listings by market cap (`top_n_by_mcap`) beside the pinned 99 (TASK-140; results in `documentation/research/signal-lab-us-broad.md`).

### 2. `quality_value` (AI)

- **Calc inputs** (deterministic, citable fields):
  - ROE (level and consistency over ~5–10y)
  - operating margin level and stability
  - debt/equity and interest cover
  - owner earnings (net income + D&A − maintenance capex proxy)
  - FCF conversion
  - share-count trend
  - earnings consistency (no losses / volatility)
  - `capital_returns`: the measurable signatures of a durable advantage: pre-tax ROIC level and spread, incremental ROIC, the worst-year operating margin, and capex intensity. The lens still judges the advantage; there is no moat score. These are signs, not proof.
  - a valuation range: owner-earnings yield vs. a hurdle, plus a simple intrinsic-value band
- **Text inputs**: profile business summary. News is **parked** as a lens input (up to 10 items x 90 days was unselective and cost too many tokens for what it added; the redesign is TASK-71). The `news` dataset, `News` fetch node and `RecentNews` stay and stay tested; `quality_value` no longer takes `recent_news` and the M6 run fetches none. (A 10-K business section for US names waits for `filings_text`, deferred.)
- **Not applicable (abstain):** `quality_value` excludes the financial industries by default: it
  abstains before any model call when the profile's canonical industry is in its
  `not_applicable_industries` param (default `QUALITY_VALUE_EXCLUDED_INDUSTRIES`, built from
  `FINANCIAL_INDUSTRIES`: `Banks`, `Insurance`, `Investment Funds`). Their accounts have no meaningful
  ROIC, interest cover or owner earnings. The industry names come from the yfinance adapter
  (`classify_industry`; normaliser v7, stored
  profiles need `renormalise`: nothing does it automatically, since the store stamps `normaliser_version`
  on write but never compares it on read and profiles have a 90-day TTL, so without the step
  `quality_value` silently never abstains on stored profiles. The operator step is
  `lensgraph sources renormalise profile yfinance --config YAML`); other industries keep Yahoo's
  label. Without a profile, or with no industry, it does not abstain.
- **Default prompt**: a rubric of seven principles stated neutrally and operationally, with
  no investor, company, letter, year or book names, so the model isn't primed to recall
  Buffett's holdings or views (several demo names are famous Berkshire holdings) and the
  comparison with the persona variant stays clean.
  - The principles: consistent earning power; good returns on equity with little or no
    debt; management in place; a simple, understandable business; a durable competitive
    advantage; owner earnings (proxy); a clear discount to a conservative value estimate.
  - Each principle's primary source (acquisition criteria, shareholder letters by year,
    Graham) is listed in the `QualityValue` class docstring, so it can be checked.
  - It sits at the start of the prompt for prompt caching.
- **Variant `buffett_persona`**: "assess as Warren Buffett would", plus instructions not
  to caricature and not to use knowledge of his actual holdings or comments about this
  company. It's there to compare against the rubric (stance agreement, citation patterns).
  It is not the default.
- The LLM judges moat/management/understandability from text and interprets the calc
  numbers. It never computes them.
- **Stance rule (TASK-92)**: quality (returns, consistency, cash conversion, balance-sheet
  resilience) sets the stance. Valuation then moves it by at most one step, tied to
  `price_to_value`: below about 0.7 adds a step, above 2 removes one (matching `stretched_valuation`),
  otherwise no change; no adjustment when it is null. The value range is a no-growth floor
  (glossary: `value-range`), so a price above it is not by itself a reason to avoid a business.
  Leverage is judged against interest cover and the business's stability, not "little or no debt".
- **No computed numbers**: claims quote evidence values only. A narrow lens pattern list
  (`QualityValue.computed_number_patterns` = `COMPUTED_MULTIPLE_PATTERNS`: "about 3.4x", "roughly 4
  times") rejects the obvious approximated multiples through the generic `AINode.computed_number_patterns`
  hook, whose retry message is "Claim states a number you computed; quote evidence values exactly or
  drop the claim." A hedged quote ("nearly 9.2x") is rejected too, deliberately. Broader detection
  would risk false positives on quoted values, so the prompt carries the rule.
- **Flag triggers** (in both templates): `high_leverage` `debt_to_equity` above 2 or `interest_cover`
  below 3; `dilution` `share_count_cagr` above 3%/yr (about 10% over three years); `inconsistent_earnings`
  `loss_years` of 1 or more or `net_income_cv` above 0.5; `stretched_valuation` `price_to_value`
  above 2; `accounting_concern` `fcf_conversion` below 0.5 with positive earnings, or figures that
  contradict each other. `thin_history` is the framework's, not in the list.
- **Cites**: per-field headings (`### [valuation.price_to_value]`) are citable ids and the validator
  accepts them; `CITE_RULE` says so and still rejects a suffix on a heading that shows none.
  Limits such as stale or short data go in `data_notes`, never in claims.

### 3. `price_vs_fundamentals` (AI, hybrid)

- Framed as a **divergence check**, so momentum isn't double-counted: does the price action
  agree with the fundamental trend?
- **Calc inputs**:
  - the momentum and trend calcs (shared with lens 1)
  - fundamental trend calcs: revenue growth, margin change, EPS growth, FCF trend
    over recent periods (shared with lens 2 where they overlap)
  - valuation change (e.g. P/E or EV/EBIT now vs. 1y ago)
  `valuation_change` reports the fiscal period behind each P/E (`period_end_then`, `period_end_now`); when
  they are equal no filing came between the dates, so `pe_change` is None ("same fiscal period: price move
  only") and is not a re-rating.
- **Output**: stance on whether fundamentals support the price. Flags such as
  `price_up_fundamentals_down` (warn) and `derating_despite_improvement` (info).
- **Stance rule (TASK-108)**: the fundamental trend (revenue, operating margin, free cash flow, net income)
  sets the stance; price action and valuation change move it by at most one step, and only when they clearly
  agree or disagree with it. A price run never lowers the stance by itself, nor a weak price raise it.
- **Data limits and nulls**: data limits (short history, a single valuation period, stale fields) go in
  `data_notes`, never in claims. A null growth field (for example EPS growth from a loss) is not evidence.
  Momentum is a percentage, so the lens makes no currency claims about it; valuation results are already
  fx-converted.
- **Flag triggers** (severity is set by the framework): `price_up_fundamentals_down`: `momentum.total_return`
  above 20% with net income and operating margin both down; `price_down_fundamentals_up`: momentum below
  -20% with both up; `rerating_despite_deterioration`: `pe_change` above 25% (not null, so different
  periods) with net income down; `derating_despite_improvement`: `pe_change` below -25% with net income up.

### Post-panel reviewer (`finance_reviewer`)

- A `DossierReviewer` subclass (`alpha_nodes.review.FinanceReviewer`, prompt `prompts/reviewer.md.j2`)
  for candidates the campaign has already accepted. In M7 its flags can only reject; there is no refer.
- The prompt asks for a summary, `fit` points per brief priority and `gaps` for priorities the
  dossier cannot speak to, judged from the cited claims, flags and evidence values only. It never restates or
  re-scores the stances, and it names no investors or sources. `brief_conflict` is raised only when a
  cited claim or flag clearly contradicts a stated priority; `evidence_gap` marks a priority the
  dossier can't speak to. No finance-specific flag codes are added.
- **Evidence (TASK-120).** The reviewer also reads configured evidence nodes directly, cited as
  `<node>.<field>` (core.md, Assessment brief and post-panel review). `runs/m8_demo.yaml`
  (`campaign.review.evidence`) and `runs/debug_review.yaml` (`panel.reviewer_evidence`) list
  `cash_generation` (its `share_count_cagr` answers "avoid heavy dilution") and `balance_sheet`
  (leverage and cover for "balance-sheet resilience"). The prompt tells it to judge from cited claims,
  flags and evidence values, quoting values as shown, and carries the finance glossary's data
  dictionary for those fields. Replaces the dropped TASK-119 (forcing `quality_value` to restate the share count).
- The M7 campaign brief (`runs/debug_review.yaml` uses it): purpose "Screen listed equities for a
  long-only private portfolio", horizon 3-5 years, priorities capital preservation, balance-sheet
  resilience and avoid heavy dilution; out of scope short-term trading signals and tax
  considerations. `nodes.review.show_stances: false` keeps lens stances out of the review.

### Fundamentals: datasets, providers and pinned conventions (Claude's call, M6 plan 2026-11-25)

**Dataset shapes.**
- `fundamentals` is **annual only** in M6 (`period_type == "annual"`). Quarterly periods need
  YTD de-accumulation on EDGAR (10-Qs report year-to-date; Q4 exists only as FY − 9M) and give
  yfinance ~5 periods; they wait for a later milestone.
- One **wide** row per (period, filing): canonical line items are typed columns with field
  kinds, in the reporting currency's major unit, with a `currency` column. Key columns
  `(period_type, period_end, filed_at)`; axis `none` (a snapshot refetched after the TTL, 7 days).
- One fetch of EDGAR company facts holds every filing, including the comparatives a later
  10-K re-reports. Each (period, filing) is its own key and `known_at = filed_at`, so as-of
  queries see exactly what was filed by then. The adapter `annual_periods` then merges, per
  `period_end`, the filings known on the date asked about field by field: per column the latest
  filing with a non-null value wins (restatements win once filed; a later 10-K that no longer
  shows an old year's balance sheet does not erase it). `filed_at` is the latest filing merged
  into the period and `suspect` is true if any filing merged into the period was suspect; a mix of
  currencies among them raises `CurrencyMismatch`.
- **Share counts are on one split basis**: the latest split known on the as-of day. Filings
  report counts as of their own date, so a split leaves older periods unadjusted until some
  later filing restates them (AAPL 4:1, 2020: FY2019 is 4.65bn filed 2019, 18.6bn filed 2020).
  `annual_periods` infers a split from two filings of one period whose `shares_diluted` differ by
  a split-sized ratio (the `split_factor` kernel, shared with the yfinance price checks; inverses are reverse
  splits; provider-neutral, no splits dataset), dates it at the later filing, and scales
  `shares_diluted` and `shares_outstanding` of every filing made before it (a null filing date is
  oldest), per filing and before the per-period field merge. There is no stored per-share base other
  than shares (EPS is computed), so nothing else is rescaled.
  A split filed after the as-of day is not applied. Backstop: `share_count_cagr` is None when
  neighbouring periods still step by a split-sized ratio (`SPLIT_STEP_TOLERANCE`, wider to allow
  buybacks; a split no filing restated).
- yfinance has no filing dates: `filed_at` is null, `known_at` = first seen, `pit_reliable=false`.
  Periods Yahoo drops later stay in the store (facts are append-only), so a UK name's history
  slowly grows from the ~4 years Yahoo serves.
- `news` is a snapshot keyed by `id` with a 1-day TTL and `known_at = published_at`; items
  accumulate across fetches. Items are untrusted text: prompts present them as evidence to
  weigh, never as instructions.

**Canonical line items** (all nullable floats, kind `money` unless noted): `revenue`,
`operating_income`, `net_income` (attributable to common shareholders), `interest_expense`
(positive = cost), `depreciation_amortization`, `operating_cash_flow`, `capex` (positive =
cash spent), `total_assets`, `total_liabilities`, `total_equity` (incl. minority interest),
`common_equity` (attributable to the parent), `total_debt`, `cash`, `shares_diluted`
(weighted average, kind `shares`), `shares_outstanding` (period end, kind `shares`).
EPS is computed (`net_income / shares_diluted`), never ingested (data quality principle 1).

**Providers.**
- `EdgarProvider` (`edgar`): SEC company facts (`data.sec.gov/api/xbrl/companyfacts`), US
  `us-gaap` 10-K filers only. Entities are Yahoo symbols; a symbol with an exchange suffix
  is `empty` without a request, and so is a ticker missing from SEC's ticker map (cached in the
  provider cache dir, 7 days). Annual facts: form 10-K or 10-K/A, `fp == "FY"`, and for flow
  items a duration of 350–380 days. A curated map gives each canonical item ordered *synonym* `us-gaap` tags (the same quantity under
  other names or eras) and *fallback* tags (a different scope); per (period, filing) the first synonym with a value is
  used, and when a later synonym also has a value that differs by more than 1%, the row is `suspect`
  (`tag_conflict:<item>`). Never first-writer-wins silently. User-Agent from
  `ALPHA_NODES_SEC_USER_AGENT` (never committed); the factory fails clearly when it is unset.
  Rate limit: SEC allows 10 requests/s; declare concurrency 2, 5/s. **The empty breaker is off**
  (`max_consecutive_empty=None`): a UK/European universe is all `empty` for EDGAR by design.
  `pit_reliable=true`.
  *Verified 2026-11-26 on recorded AAPL, KO and LAKE facts (tests/fixtures/edgar/README.md):* the design holds
  (each 10-K re-reports two to three prior years, so most periods have several filings). Corrections: a 10-K also
  carries ~90-day `fp == "FY"` quarter facts and off-period instants, so a period exists only where some flow item
  has a full-year fact; revenue tags change over time (`SalesRevenueNet`/`SalesRevenueGoodsNet` before 2016-18,
  then `Revenues` or the ASC 606 tag), and some filers never tag `Liabilities` or `CommonStockSharesOutstanding` (KO): `total_liabilities` is then
  `LiabilitiesAndStockholdersEquity - total_equity` when `total_equity` is the NCI-inclusive tag (`derived:total_liabilities`),
  else null, and `shares_outstanding` is `CommonStockSharesIssued` minus treasury shares, else the same filing's single
  `dei` cover-page count (`fallback:shares_outstanding=dei_cover`); several cover counts (share classes) leave it null
  with reason `multi_class:shares_outstanding` on an otherwise `ok` row. Different tags in one filing are usually different
  measures, so each item's tags are split into *synonyms* (conflict-checked as above) and *fallbacks* (a different scope,
  used only when no synonym has a value, never compared, recorded in `repairs` as `fallback:<item>=<tag>`). `total_debt` is composed, not
  first-tag-wins: `LongTermDebt` (incl. current maturities; else `LongTermDebtNoncurrent` + `LongTermDebtCurrent`; Noncurrent
  alone marks the row `suspect`, `partial:total_debt`; else the non-current `LongTermDebtAndCapitalLeaseObligations` + its
  current tag, or alone as `partial:total_debt`, or its `...IncludingCurrentMaturities` twin) plus short-term borrowings
  (`ShortTermBorrowings`, else `CommercialPaper`, else 0); as a last resort the all-in `DebtAndCapitalLeaseObligations`
  alone. When a non-current long-term figure is used and `DebtCurrent` (all current debt) is tagged, `DebtCurrent` is its current
  part and nothing else is added; a complete composition always beats a partial one. Each non-plain path is recorded in `repairs`. This matches Yahoo's "Total Debt"; finance leases are included on the
  capital-lease paths, operating lease liabilities are excluded. Revenue: `Revenues` (total, incl. leasing and finance income)
  and `SalesRevenueNet` are synonyms; the narrower ASC 606 contract-revenue tags are fallbacks. A company-facts 404 is `empty`.
  The ticker map is cached with its fetch time inside `company_tickers.json` in the provider cache dir.
  10-K text (`filings_text`) is deferred.
- `YFinanceProvider` adds `fundamentals` (annual income statement, balance sheet and cash
  flow merged on `period_end`, plus `financialCurrency` and `.info` net income for the scale
  check) and `news`. An empty statement set is a transient `error`; an unknown symbol `empty`.
  Period columns more than 70% NaN become `rejected` `sparse_period` rows (finance quirk table);
  capex is mapped to positive (`capex_sign` repair). `pit_reliable=false` for both.
  *Verified 2026-11-26 on nine recorded canaries (tests/fixtures/yfinance/README.md):* the statements carry no
  currency, so the reporting currency is `.info` `financialCurrency` (present on all nine; none a minor unit);
  a period that is sparse in any one statement is rejected (`sparse_period`) for all three, kept as a mostly-NaN row, not dropped; HSBA.L (a bank) has
  no operating income row (null, not 0); `.info` `netIncomeToCommon` is trailing-twelve-month, so the scale check
  only trips near 1e3/1e6, never on the tens-of-percent TTM gap. Rows rejected for a missing currency (`no_currency`) or an unrecognised
  code (`unknown_currency:<code>`) carry a null `currency` (nullable in the schema for exactly these rows; no guess). The fetch reads
  `.info` first: no `currency` there is an unknown symbol (`empty`), and only then are all three empty statements
  a transient `error`. News: `get_news(count=20)` returns nested `content` items (title, `pubDate`, provider,
  click-through URL, summary); `[]` is `ok` with no items.
- Run configs use `providers: {fundamentals: [edgar, yfinance]}`: US names come from EDGAR,
  the rest fall back to yfinance (per entity, core.md Source store).

**Checks on `fundamentals` rows.** `suspect` when `total_assets` and `total_liabilities +
total_equity` differ by more than 2% (`balance_mismatch`); `rejected` when statements net
income and `.info` net income differ by a factor near 1e3 or 1e6 (`scale_mismatch`); `rejected`
with no reporting currency (`no_currency`). `tag_conflict` as above.

**Pinned conventions.** Kernels in `alpha_nodes.kernels.fundamentals`; adapters in
`alpha_nodes.statements`.
- **Known on a date:** a period counts as known on day `d` if `filed_at <= d`, or, when
  `filed_at` is null, if `period_end + FILING_LAG_DAYS (90) <= d`. Calcs use `as_of`, else the
  run's today. Windows take the last ≤ `MAX_ANNUAL_PERIODS` (10) known periods.
- **ROE and operating margin:** [`return-on-equity`](../../packages/alpha_nodes/src/alpha_nodes/glossary/return-on-equity.md) (None when equity ≤ 0 or below 1% of revenue; spread needs ≥ 3 periods) and
  [`operating-margin`](../../packages/alpha_nodes/src/alpha_nodes/glossary/operating-margin.md) (None when revenue ≤ 0).
- **Latest-point fields and older-period fallback.** "Latest" for leverage, coverage, net
  debt, owner earnings and FCF means the newest of the last `MAX_STALE_PERIODS + 1` (3) periods
  that hold *all* of that field's inputs (`statements.latest_complete`), one row per field, so a
  ratio never mixes periods. Past the cap the field is None. A field taken from an older period
  is recorded in the result's `field_periods` (field name → its `period_end`), listing only
  fields older than the reported `last_period_end` ([`period-window`](../../packages/alpha_nodes/src/alpha_nodes/glossary/period-window.md)). The window of `balance_sheet` spans
  from the oldest row used to the latest period; so does the `cash_generation` window (the oldest row any
  of its fields used, including FCF conversion and share count).
- **Fields with less history than the window.** `profitability` and `capital_returns` compute each
  field over the periods where its own inputs exist and report the widest of those windows. A
  field computed over fewer periods is recorded in `field_depth` (field name → periods used);
  fields on the full window are not listed, and neither is incremental ROIC (two end points by
  design). The lenses see it next to `field_periods` and weigh such fields as thin history.
- **Leverage** (latest point): [`debt-to-equity`](../../packages/alpha_nodes/src/alpha_nodes/glossary/debt-to-equity.md), [`interest-cover`](../../packages/alpha_nodes/src/alpha_nodes/glossary/interest-cover.md), [`net-debt`](../../packages/alpha_nodes/src/alpha_nodes/glossary/net-debt.md). Total debt
  includes finance leases and excludes operating lease liabilities (see Providers).
- **Ratio guards** (`guarded_ratio`, `guarded_sum_ratio`, `MIN_DENOMINATOR_SHARE` = 1%): a ratio whose denominator is non-positive, or below 1% of revenue
  (the stated scale; the guard is off for a period with no revenue), is None, never an extreme value (ROE of 891%, FCF conversion of 80x, P/E of 2000x). Applies to ROE, pre-tax ROIC, capex/D&A,
  debt-to-equity, FCF conversion (the summed denominator against summed revenue) and P/E. Negative denominators (negative equity) are real information and are reported apart from tiny ones in the note. The result's `field_notes` (field name → reason) says why a field is None or left periods out.
- **Owner earnings** (latest point, TASK-90 ruling): [`owner-earnings`](../../packages/alpha_nodes/src/alpha_nodes/glossary/owner-earnings.md) per year is `net income + D&A - max(capex, D&A)`: maintenance capex is proxied by D&A,
  floored at actual capex, so capex below D&A adds nothing (the old `- min(capex, D&A)` added the gap back: ENQ.L showed 94.7m on 1.6m of net income) and capex above D&A is deducted. The reported value is
  the **median of the last three years** (`statements.normalised_owner_earnings`, kernel `median_tail`) that hold all inputs, ending at the latest complete period, used only when their `period_end`s span at most about 2.5 years (a gap such as 2019, 2021, 2022 does not count); with fewer than three, or across a gap, it is the latest year's
  alone. `field_notes` always records the span used (first and last `period_end`) and, for the fallback, why. Option C (excluding unusual items, which needs a provider-neutral field) was not chosen; a one-off impairment is damped by the median but not removed.
- **FCF** (latest point): [`fcf`](../../packages/alpha_nodes/src/alpha_nodes/glossary/fcf.md); capex sign pinned positive (see Providers). [`fcf-conversion`](../../packages/alpha_nodes/src/alpha_nodes/glossary/fcf-conversion.md) sums over
  the window.
- **Share-count trend:** [`share-count-cagr`](../../packages/alpha_nodes/src/alpha_nodes/glossary/share-count-cagr.md), in years between the `period_end`s (needs ≥ 2 periods).
- **Capital returns** (`capital_returns`, window = the widest field's periods, as `profitability`): pre-tax, because tax expense is not ingested.
  [`roic-pretax`](../../packages/alpha_nodes/src/alpha_nodes/glossary/roic-pretax.md) is operating income over invested capital (`total_debt + total_equity - cash`; periods with capital ≤ 0 skipped; spread needs ≥ 3 periods);
  [`incremental-roic`](../../packages/alpha_nodes/src/alpha_nodes/glossary/incremental-roic.md) compares the latest period with the one closest to five years back (within 6 months; else the one closest to three years back; None when there is none, the base's invested capital is zero or negative, or invested capital grew by less than `MIN_INCREMENTAL_CAPITAL_SHARE` (10%) of its starting level, since a near-flat denominator makes the ratio meaningless);
  [`op-margin-floor`](../../packages/alpha_nodes/src/alpha_nodes/glossary/op-margin-floor.md) is the worst operating margin in the window;
  [`capex-intensity`](../../packages/alpha_nodes/src/alpha_nodes/glossary/capex-intensity.md) is mean capex over revenue and over D&A. All are None where they do not apply (banks and insurers have no operating income).
- **Earnings consistency:** [`loss-years`](../../packages/alpha_nodes/src/alpha_nodes/glossary/loss-years.md) and [`net-income-cv`](../../packages/alpha_nodes/src/alpha_nodes/glossary/net-income-cv.md) (None when fewer than 3 periods).
- **Growth:** [`revenue-growth-1y`](../../packages/alpha_nodes/src/alpha_nodes/glossary/revenue-growth-1y.md), [`revenue-cagr-3y`](../../packages/alpha_nodes/src/alpha_nodes/glossary/revenue-cagr-3y.md), [`eps-growth-1y`](../../packages/alpha_nodes/src/alpha_nodes/glossary/eps-growth-1y.md), [`fcf-growth-1y`](../../packages/alpha_nodes/src/alpha_nodes/glossary/fcf-growth-1y.md) and
  [`op-margin-change-1y`](../../packages/alpha_nodes/src/alpha_nodes/glossary/op-margin-change-1y.md). Spans are measured on `period_end` dates (`years_between` = days / 365.25, also used
  by the share-count CAGR). The "1y" fields compare the latest two periods and are None when their
  `period_end`s are more than 18 months apart. The `revenue_cagr_3y` base is the period whose
  `period_end` is closest to three years before the latest, within 6 months (else None), and
  it compounds over the actual span.
- **Market cap:** [`market-cap`](../../packages/alpha_nodes/src/alpha_nodes/glossary/market-cap.md) is level-based (see Prices and point-in-time); mixing currencies without fx
  raises `CurrencyMismatch` (`alpha_nodes.money`); see [`fx-rate`](../../packages/alpha_nodes/src/alpha_nodes/glossary/fx-rate.md).
- **Valuation** (latest known period): [`earnings-yield`](../../packages/alpha_nodes/src/alpha_nodes/glossary/earnings-yield.md), [`pe`](../../packages/alpha_nodes/src/alpha_nodes/glossary/pe.md), [`owner-earnings-yield`](../../packages/alpha_nodes/src/alpha_nodes/glossary/owner-earnings-yield.md),
  [`value-range`](../../packages/alpha_nodes/src/alpha_nodes/glossary/value-range.md) (hurdle rates are params, default 10% low and 6% high: fair value at a 7.5% owner-earnings yield, TASK-90 ruling; the band is the three-year median owner earnings over each) and [`price-to-value`](../../packages/alpha_nodes/src/alpha_nodes/glossary/price-to-value.md).
  Shares, net income and owner earnings each come from their newest complete period (as above); every valuation field built on an older one is listed in `field_periods`. A missing fx rate gives `fx_rate` and `market_cap` None and every field derived from market cap None (never 1.0); the band needs no fx.
  **Stale and rejected periods.** Rows labelled `rejected` are never periods (`annual_periods` drops them) and a period whose filings are all rejected is listed in the result's `skipped_periods` (`period_end`, `reason: "rejected: <quality reasons>"`),
  so a lens sees a gap instead of a silent fall back to the year before. The `Valuation` param `max_period_age_months` (default 15) limits how old the period behind an earnings-based field may be: when
  the net-income or owner-earnings period ends more than that before the price date, `earnings_yield` and `pe` (net income) or `owner_earnings_yield`, `value_low`, `value_high` and `price_to_value`
  (owner earnings) are None with the reason in `field_notes`; `market_cap` is unaffected. The `fundamentals` fetch node is built with `include_rejected=True` so these rows arrive; `annual_periods` drops them before any period window, so every other calc and the depth requirements ignore them.
- **Valuation change:** the same at `as_of` and 252 bars earlier, each with the periods known on its own
  day: [`pe-change`](../../packages/alpha_nodes/src/alpha_nodes/glossary/pe-change.md), [`valuation-dates`](../../packages/alpha_nodes/src/alpha_nodes/glossary/valuation-dates.md).
  The result reports the fiscal period behind each P/E (`period_end_then`, `period_end_now`). When they are
  equal no filing came between the dates, so the move would be price alone: `pe_change` is None with the note
  "same fiscal period: price move only" (`pe_then` and `pe_now` stay). `ValuationChange` is node version 3.
- Every fundamentals result reports its window (`periods`, first and last `period_end`,
  `suspect_periods`, `currency`); a field that can't be computed is None, never 0.

**Lens inputs and abstention.** Both AI lenses take the `annual_fundamentals` frame as a
critical input with a depth requirement (`quality_value`: desired 8, minimum 3;
`price_vs_fundamentals`: desired 4, minimum 2), so a name with too few periods abstains before
any LLM call (TASK-25). The lenses also see each result's `field_depth` (fields with less history than `periods`; weigh as thin) and `field_periods` as caveats: a field
listed there comes from an older period than `last_period_end`, and the prompts tell the lens to
weigh it accordingly and lower its conviction when key fields are stale (the lens judges; nothing
is down-weighted deterministically). Neither lens sees analyst ratings or price targets (LLM herding risk).

### Optional later lens: `investability` (deterministic)

Liquidity, market cap, listing age, data coverage. It is likely to be more useful as a
campaign stage-0 gate than as a lens.

## Glossary

The finance glossary lives in `packages/alpha_nodes/src/alpha_nodes/glossary/` (package data;
mechanism and format in core.md, Glossary). Every field that reaches an AI lens, and every citable field
of the price and fundamentals result models, resolves to exactly one entry: tested
(`tests/test_glossary_finance.py`) and checked at plan build. The AI lenses get their data dictionary from
their inputs (`glossary = FINANCE_GLOSSARY_DIR`); they declare no term lists. Window fields share the
[`price-window`](../../packages/alpha_nodes/src/alpha_nodes/glossary/price-window.md) and [`period-window`](../../packages/alpha_nodes/src/alpha_nodes/glossary/period-window.md) entries, the `annual_fundamentals` columns have one entry per
line item plus [`statement-row`](../../packages/alpha_nodes/src/alpha_nodes/glossary/statement-row.md), and the `profile` frame is the single [`listing-profile`](../../packages/alpha_nodes/src/alpha_nodes/glossary/listing-profile.md) entry.
Per-term formulas live in the entries; this document keeps the policy and links them. Entries start as
`draft` (written from model knowledge) and are upgraded to `verified` by research later.

## Calculation layers (user, 2026-11-25)

Financial maths is written as **small, atomic numpy functions with their own tests**, and
then applied to pandas frames. There are three layers, each depending only on the one below:

1. **Kernels** (`alpha_nodes.kernels`, modules by topic: `returns`, `rolling`, `risk`, …):
   - Pure functions on 1-D `float64` numpy arrays. Params are plain ints and floats.
   - No pandas, dates, I/O, quality labels or pydantic.
   - **NaN policy:** non-finite input raises `ValueError`; gaps are handled above, never
     silently inside a kernel. Rolling kernels return an array of the input's length with
     a leading-NaN warm-up (TA-Lib's lookback convention). Scalar kernels return `nan` when
     the input is shorter than they need.
   - Each kernel has its own unit tests: hand-computed values on tiny arrays, edge cases
     (too short, constant, a single bar, non-finite input), and a TA-Lib oracle test where
     an equivalent exists.
   - **Exception:** the cross-section kernels (`kernels.cross_section`) take 2-D
     `(dates, assets)` arrays in which NaN means absent from the cross-section
     (see Evaluation, Signal lab).
   - A kernel's docstring states its formula and conventions (ddof, window, annualisation).
2. **Frame adapters** (`alpha_nodes.series`): thin pandas glue. They take canonical frames
   (e.g. `PriceSchema`), check date order and uniqueness, choose trailing windows in bars,
   call kernels on `.to_numpy()`, and return date-indexed Series, or scalars plus window
   facts (bars used, dates, suspect bars). They hold no maths of their own.
3. **Calc nodes** (`alpha_nodes.nodes`): `CalcNode`/`TransformNode` subclasses. They expose
   windows as params, call adapters, and return pydantic result models whose fields are
   what lenses cite. They declare the kernels and adapters they use in `code_deps`
   (core.md, Memoization); the price calc nodes are not memoized (below), so this only
   matters if caching is turned back on.

The bar-count conventions (`BARS_PER_MONTH`, `BARS_PER_YEAR`) live in
`alpha_nodes.conventions`. Calc nodes are **not memoized**: they cost milliseconds and their
outputs are stored for lineage anyway, so caching saves almost nothing, and it risks stale
results from things outside the memo key (module constants, library upgrades) that would
persist indefinitely in fixed as-of runs. Lenses, AI nodes and the reviewer stay memoized.

Lenses never call kernels or adapters directly. They read calc node outputs only.

A new calc field, or a new column of a frame an AI lens reads, needs a glossary entry in the same change (a
missing one fails the plan; see Glossary).

## Technical analysis and TA-Lib (user, 2026-11-25)

The v1 price calcs are an MVP. Much more technical analysis is expected later.
[TA-Lib](https://github.com/TA-Lib/ta-lib) (C library, BSD-3) and its Python wrapper
[ta-lib-python](https://github.com/TA-Lib/ta-lib-python) are the reference implementations
for named technical indicators. They're used in two ways:

1. **Test oracle.** Our calcs are our own code (numpy kernels, see Calculation layers), with
   conventions pinned in this doc. Where a kernel has a TA-Lib equivalent, its tests also
   compare it against TA-Lib
   on the same series (e.g. `SMA`, `LINEARREG_SLOPE`, `STDDEV` with the ddof difference
   made explicit). TA-Lib is a **dev dependency** only, until a production calc needs it.
   - Calcs TA-Lib doesn't cover (12-1 total-return momentum, max drawdown, total-return
     adjustment, all fundamentals) are tested against hand-computed values only.
2. **Research reference.** A local snapshot of TA-Lib's per-function docs (formula,
   inputs, params, defaults, notes) lives in `documentation/reference/ta-lib/`, with an
   index. Agents read it when choosing or specifying indicators. It records which
   functions the pinned ta-lib-python version actually exposes, because the docs on
   TA-Lib's `main` can run ahead of the released wrapper.

When a production calc is a convention-heavy indicator (Wilder smoothing in RSI/ATR/ADX,
MACD, stochastics, candlestick patterns), calling TA-Lib directly is an option. It goes
behind a kernel in `alpha_nodes.kernels` (same signature and tests as any kernel), never in lenses, the same way providers sit behind
adapters. Watch for TA-Lib's NaN behaviour: a gap can turn the rest of a smoothed output
into NaN, so inputs need explicit gap handling.

## Universe campaign (finance instantiation of core campaigns)

Example (user's motivating case): equities listed in the UK and Europe, balanced
across sectors, at least 50 accepted, with a cap on candidates evaluated.

```yaml
campaign:
  population:
    name: listing_screen
    params: {regions: [eu_uk], min_mcap_usd: 300e6, min_adv_usd: 1e6, exclude_sectors: [], broker: ig_uk_share_dealing}
  strata: sector
  quotas: {total_min: 50, mode: proportional}    # per-sector min by sector size, leftovers to the largest remainders
  stages:                                       # cumulative lens sets (plus node stages); no stage 0
    - lenses: [price_behaviour]                 # stage 0: prices only
      gate: {name: lens_gate, params: {lens: price_behaviour, reject_at_or_below: -1}}
    - nodes: [capital_returns]                  # deterministic pre-gate (see Deterministic quality pre-gate)
      gate: {name: metric_gate, params: {node: capital_returns, field: roic_pretax_mean, reject_below: 0.05}}
    - lenses: [quality_value]                   # price_vs_fundamentals out (user ruling after pilot 7)
  acceptance: {name: evidence_floor, params: {min_direction: 0.5, min_evidence_share: 0.5, reject_on_veto: true}}
  budget: {max_evaluated: 400, max_llm_cost_usd: 20}
  batch_size: 20
  seed: 7
```

The shipped config is `runs/m7_universe.yaml` (UK + Germany, Netherlands and Austria, the IG UK
share-dealing broker list, a brief, `finance_reviewer` rejecting on `brief_conflict` only, yfinance
for every dataset); `alpha_nodes.campaigns.build_campaign_registry` registers `listing_screen` next
to the generic policies. The yaml above is the shape of the full demo gate; the shipped file holds pilot values (10 accepted,
$0.10 LLM cost cap, 60 evaluated, batches of 5), with the full-run values in its header comment. Run it with
`uv run alpha-nodes campaign runs/m7_universe.yaml --store .lensgraph` and watch it live in
`uv run alpha-nodes serve --store .lensgraph` (`lensgraph campaign` runs it too, without live progress).

The shipped quotas are `mode: proportional` (user ruling after pilot 4): equal quotas asked Real Estate (30
members), Utilities (14) and Energy (19) for as many accepted as Industrials (118), and they fell short. For
`total_min` 50 over the 607-member snapshot the targets are Communication Services 3, Consumer Discretionary 7,
Consumer Staples 3, Energy 2, Financials 9, Health Care 3, Industrials 10, Information Technology 6, Materials 4,
Real Estate 2, Utilities 1 (`lensgraph.campaign.allocate.stratum_targets`); the pilot's 10 gives 0 to Energy, Real
Estate and Utilities. The earlier pilot entries below ran with equal quotas.

The population is `listing_screen` (`alpha_nodes.universe.ListingScreen`), provider-neutral: it
reads the `listings`, `profile` and `fx` datasets through the source store, whichever provider the
config wires to them. Filters live in the snapshot, not in stages; a gate only reads a partial
dossier (core.md, Campaigns), and an outcome is `pass` or `reject`, never `refer`.

Snapshot steps:
1. **Select and screen.** `regions` (names from `regions()`; unknown names raise) and `countries`
   (upper-case ISO codes; unknown raise) are unioned, resolved to countries, minus
   `exclude_countries`, sorted (`ListingScreen.selected_countries()`); at least one of
   `regions`/`countries` is required. The full listings of each selected country are read
   (paginated by the provider), not the top-N by volume; with a `broker`, the entities read are
   the venues it offers (step 1b). A country or venue the provider cannot screen is
   not an error: the snapshot carries the note `listings not covered: <entity>` (`CC` or `CC:MIC`; `PopulationSnapshot.notes`,
   part of the hash). A screen whose count drifted while it was fetched (within tolerance, see yfinance screen)
   adds `listings fetch note: <entity>: count drift <n>`; the population reads it from the
   provider's message on the latest `ok` fetch attempt. The drift is not in the normalised frame,
   so this note depends on the attempt log (a non-empty `ok` message is a provider note any
   consumer may surface). A real fetch error still propagates. **Membership is by listing country:**
   a listing whose exchange country (`mic_country`) is not selected is excluded
   (`listing country <CC> not selected`), which removes foreign lines from a country's screen.
1b. **Broker (optional).** With `broker` set, the population requests one `listings` entity per MIC
   the broker lists in each selected country (`CC:MIC`, `ListingScreen.listing_entities`; the list
   must name every venue segment it wants fetched, see Brokers). The whole country (`CC`) is
   requested only when there is no broker. A selected country where the broker lists no MIC is not
   fetched and adds the note `broker <name> offers no venue in <CC>` (one per country, sorted, part
   of the hash); this reverses TASK-88's whole-country fallback. So only venues a
   campaign can draw from are fetched (whole-country `DE` is about 77k quotes and 10 minutes;
   `DE:XETR` is 2.4k and 7 s), and the exclusions for broker-excluded venues no longer appear in the
   snapshot (those venues are not fetched). The exact check stays as a backstop: a fetched listing
   on an exchange the broker does not offer is
   excluded (`exchange not offered by <broker>: <MIC>`); see Brokers. The population still
   holds every listing that passes the filters, so it is as complete and reproducible as before.
2. **USD filters.** Market cap and liquidity are converted with the latest stored `fx` rate on or
   before the snapshot date (one fx fetch per currency; pence quotes via `units.py`).
   `min_mcap_usd` filters market cap; `min_adv_usd` filters the 3-month average daily traded value,
   `avg_volume_3m x price` in USD, a value and not a share count.
3. **Profiles.** `profile` is fetched (batched, throttled, cached 90 days) only for listings that
   passed step 2, so profiles are fetched only for listings that can be drawn. The first snapshot of
   about 2,000 listings at yfinance's 2 requests/s takes about 15-20 minutes; later ones hit the cache.
   Sector is the canonical `SECTORS` name from the profile, known before any draw (alpha-capture's
   sector filter was a no-op because enrichment happened later). `exclude_sectors` is validated
   against `SECTORS`.
4. **Secondary lines.** A profile whose `primary_listing` names a different symbol is a secondary line
   of a company whose main listing is elsewhere (`0QYP.L`, main listing `MSFT`; `LIN.DE`, main
   listing `LIN`). It is excluded as `secondary_of <SYMBOL>`, checked before the sector checks, whether
   or not the main listing is in the screen: if it is, it represents the company; if not, the company
   is out of scope. There is no switch. The yfinance adapter fills `primary_listing` from the
   primary-listing lookup (Sector-less profiles, normaliser v8). A later task may keep a secondary line
   when its main listing cannot be bought (parked follow-up).
   **Upgrading a store:** reopening a store file created before normaliser v8 adds the missing
   `primary_listing` column to `facts_profile` (NULL on old rows, see core.md, Source store); then
   `renormalise("profile", "yfinance")` fills it from the stored payloads (payloads fetched before
   v7 carry no primary and need a re-fetch).
5. **De-duplication (home-listing rule).** Runs on the survivors, for dual listings with no resolved
   primary (Shell, Unilever). Listings group by a valid ISIN from `profile` where
   present, else by normalised name (casefold, punctuation removed, trailing legal suffixes plc, ag,
   sa, se, nv, ab, asa, spa, oyj, as removed). In a group of 2+, the listing whose exchange country
   (`mic_country`, MIC -> ISO alpha-2) equals the company country (`profile.country`) is kept; with none or several
   such, the highest `adv_usd` among them (all, when none) wins, ties going to the lowest symbol.
   The ISIN only groups listings; it is never a join key for data.

Members are `CandidateRef(id=symbol, attrs={sector, listing_country, company_country, un_region, un_subregion, exchange, mcap_usd, adv_usd, name})`,
sorted by id. Every listing left out is an `Exclusion` with one counted reason: `no market cap`,
`below min_mcap_usd`, `below min_adv_usd`, `no fx rate for <ccy>`, `no profile`, `secondary_of <symbol>`, `no sector`,
`duplicate_of <symbol>`, `excluded sector`, `listing country <CC> not selected`. `company_country` (from the profile) may be null. A provider `GlobalFailure` propagates; delisted-symbol
detection is out of scope (parked for M12, TASK-39).

Requirements carried over from alpha-capture's failures:
- The population is the **full screened set** (paginated), not the top-N by volume.
  Liquidity is a filter, not an accidental bias.
- Strata attributes come from `profile` through the source store (cached, TTL'd), and sector
  filtering happens *after* sector is known.
- Exhausting a stratum is reported, never papered over.

Gate expressions above are illustrative. Policies are registered Python callables with
params. A string expression language is not required.

### Deterministic quality pre-gate (user ruling, 2026-12-06, TASK-112)

The quality floor (a `lens_gate` on `quality_value`, stance 0 or better) only rejects after
`quality_value`'s LLM call has been paid, and `price_vs_fundamentals` runs in the same stage. A stage
of `capital_returns` alone, gated by the generic `metric_gate` (core.md, Campaigns), rejects on a
calc output first. The policy stays on calc outputs; no AI number is used.

**Offline measurement** (computed offline from the stored pilot runs' node results and decisions; no live run was made for it; stage-2 candidates only; "caught" = candidates the
quality gate also rejects or abstains on; "false" = candidates that the gate or acceptance would have kept):

- Pilot 3, `campaign-45dc4bad6ec1`: n = 38 reached stage 2; quality gate equivalent rejects 20 plus 2 abstained;
  10 accepted. Pilot 4, `campaign-03f825ecb88c`: n = 37; gate rejected 18 plus 2 abstained; 9 accepted.
  The same snapshot (`49c7ede03769`) and seed, so the candidates largely overlap.

| Rule | Pilot 3: drops / caught / false stance >= 0 / false accepted | Pilot 4: same columns |
|---|---|---|
| A: `loss_years >= 2` | 9 / 8 / 1 / 1 | 7 / 7 / 0 / 0 |
| **B: `roic_pretax_mean < 0.05`** | 13 / 13 / 0 / 0 | 9 / 9 / 0 / 0 |
| C: `roic_pretax_min < 0.03` | 13 / 13 / 0 / 0 | 10 / 10 / 0 / 0 |
| D: A or B | 15 / 14 / 1 / 1 | 11 / 11 / 0 / 0 |

Also measured: `loss_years >= 1` is too blunt (19 / 16 / 3 / 2 and 18 / 15 / 3 / 1), and
`roic_pretax_mean < 0.08` drops 2 (pilot 3) and 3 (pilot 4) names with a quality stance >= 0.
Four (pilot 3) and three (pilot 4) candidates have no `roic_pretax_mean`.

**Decision: rule B**, `capital_returns.roic_pretax_mean < 0.05`. It had no false drop in either pilot and
caught 13 of 22 and 9 of 20 of the quality rejects (abstentions included). D was not chosen: A's `loss_years >= 2`
wrongly dropped one finally-accepted name in pilot 3 for a gain of one catch. C (`roic_pretax_min < 0.03`) ties B in
pilot 3 and catches one more in pilot 4 (10 against 9), also with no false drop, so the data does not separate them:
the user took B on Claude's recommendation, because the mean over the window is a steadier statistic than a single worst
year (one bad period moves the minimum, not the mean) and reads closer to the brief's "returns on capital well above the
cost of capital". C is the first alternative to try if B proves too lax in a full run.
**A missing value passes**: a
`None` ROIC (e.g. a non-positive invested capital in every period) is not evidence of low quality, so the AI lenses and
the existing quality gate decide it. Of the 4 such candidates in pilot 3 and 3 in pilot 4, the quality gate rejected 2
in each (both abstained, banks: VLK.AS and NBS.L, "not applicable to industry 'Banks'"); the others (BPM.L, SUPR.L in pilot 3)
were left to the AI lenses. A candidate whose `capital_returns` fails is rejected `run_failed`.

**Effect.** A pre-gated name skips both stage-three AI lenses, `quality_value` and `price_vs_fundamentals`, about
0.003 USD per name (about 0.0016 each), and the 34 percent (pilot 3) and 24 percent (pilot 4) of stage-2 candidates it removes are
the ones the quality gate would have rejected anyway. Money is small; it matters for larger or pricier runs.
`capital_returns` is not memoized (`memoize = False`, like the finance calc nodes), so a candidate that passes the
pre-gate recomputes it in the AI stage; that is cheap and its inputs are cached. **Trade-off:** a pre-gated name gets a recorded `stage[1]` decision (rule `metric_gate`, reason
`capital_returns.roic_pretax_mean <value> < 0.05`) but no AI commentary in its dossier, and the reviewer never runs on
it, as for any rejected name. Stage labels shift: the quality gate is now `stage[2]`.
