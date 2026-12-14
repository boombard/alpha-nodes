# `alpha_nodes`: the finance domain

The finance domain built on `lensgraph`: what it is for, its market focus, the canonical datasets and the taxonomy rules (industry, sector, country, geography). The other topics are in the files indexed below.

Its first use is **equity universe construction**: deciding which tickers belong in a universe and why, with filtering and optimisation downstream. Stance labels: −2 strong bearish … +2 strong bullish.

**Market focus (user, 2026-11-25): UK and European equities.** Campaigns, demos and canaries target LSE plus the main European venues (Euronext Paris/Amsterdam/Brussels/Lisbon/Dublin, Xetra, Milan, Madrid, SIX Swiss, Nasdaq Nordic and Oslo). US tickers stay supported, mainly so EDGAR can give point-in-time fundamentals backtests. Australia is dropped.

- Many venues means many trading calendars and timezones: the trading-day check and the "settled" cut-off are per exchange (e.g. via `exchange_calendars`: XLON, XPAR, XAMS, XETR, XMIL, XMAD, XSWX, XSTO, XCSE, XOSL, XHEL…).
- Many currencies: GBP/GBp, EUR, CHF, SEK, NOK, DKK, PLN. GBp remains the only minor-unit repair in scope.
- Dual listings (e.g. Shell, Unilever on `.L` and `.AS`): `profile` records the country and ISIN (a grouping hint) so universe construction can de-duplicate one company by the home-listing rule (universe.md, Universe campaign).

## Index

| File | Covers |
|---|---|
| `providers.md` | Providers, the yfinance screen (listings), MICs, primary-listing lookup, fund classification, fetching and throttling, data quality and the quirk table, provider fallback, prices and point-in-time, currency, known data limitations |
| `fundamentals.md` | Fundamentals datasets, canonical line items, EDGAR and yfinance adapters, checks, pinned conventions, lens inputs and abstention |
| `lenses.md` | v1 lenses (`price_behaviour`, `quality_value`, `price_vs_fundamentals`, `finance_reviewer`, `investability`), peer ranking (M10 prices, M15 fundamentals), glossary policy, calculation layers, TA-Lib |
| `evaluation.md` | Evaluation layers (signal lab, lens backtest, portfolio backtest) and the signal lab design and conventions |
| `portfolio.md` | The MVP portfolio step: signal scores, expected returns, covariance, policies, target weights, trade list; contracts, formulas, defaults and what M13 defers; orders, holdings import, and (M14) accounts and their storage tables |
| `universe.md` | Brokers, the universe campaign, the deterministic quality pre-gate |

Evidence and runbooks live outside the design: `documentation/research/m7-pilots.md`, `documentation/research/yfinance-live-findings.md`, `documentation/operations.md`.

## Datasets (canonical schemas)

Each dataset has one canonical schema (pandera or pydantic) in `alpha_nodes.datasets`. Every downstream node relies on that schema and never on provider-specific columns.

| Dataset | Coverage axis | Notes |
|---|---|---|
| `prices` | trading date | daily OHLCV + dividends + split ratio, major units, **no adjusted close** (providers.md, Prices and point-in-time). ≥10y history needed for 12-1 momentum + 200-day trend + risk |
| `profile` | none (snapshot) | name, country, exchange, currency, sector, industry, primary listing (the main listing's symbol when this row is a secondary line, else null), shares outstanding (**no market cap**: computed as price × shares), listing date, business summary |
| `fundamentals` | none (snapshot, keyed by period and filing) | annual income/balance/cash-flow line items with `period_end`, `filed_at` where available (annual only; fundamentals.md) |
| `news` | none (snapshot, keyed by item id) | id, published_at, headline, source, url, summary. Providers may only serve recent items; stored items accumulate across fetches |
| `filings_text` | filing date | e.g. 10-K "Business" + "Risk factors" sections (US). **Deferred**: US-only and fragile HTML section extraction; the profile business summary covers every country |
| `listings` | none (snapshot, keyed by symbol; entity = ISO 3166 alpha-2 country, upper case, e.g. `GB`, or `CC:MIC` for one venue of it, e.g. `DE:XETR`) | the full equity screen of one country or venue, the population a campaign draws from: symbol, name, exchange (MIC), currency **as quoted** (may be a minor unit such as `GBp`), price, market cap, 3-month average volume. No sector or country column: sector comes from `profile` (providers.md, yfinance screen). TTL 7 days |
| `fx` | date | daily FX rates to USD, for comparable absolute thresholds |

LLM for AI lenses: the `dev` model profile by default (Claude Haiku 5.5, low effort), with `local` (Ollama) and `quality` (Sonnet 5.5) profiles available. See design/core/ai-nodes.md, Model profiles.

### Industry

Only the financial industries are canonical (`alpha_nodes.sectors.FINANCIAL_INDUSTRIES`: Banks, Insurance, Investment Funds). The provider adapter maps its labels onto them (yfinance: `Banks - *`, `Insurance - *`, `Closed-End Fund - *`, via `canonical_industry`; funds Yahoo does not label, via `classify_industry`, see providers.md, Fund classification). `ProfileSchema.industry` otherwise holds the provider's label. A fund's sector stays null: no canonical sector fits it.

### Sector taxonomy (user, 2026-11-30)

Finance owns one canonical, provider-neutral list, `alpha_nodes.sectors.SECTORS`: the 11 GICS-style names (Communication Services, Consumer Discretionary, Consumer Staples, Energy, Financials, Health Care, Industrials, Information Technology, Materials, Real Estate, Utilities). `ProfileSchema.sector` is checked against it (nullable).

- Each provider adapter maps its own taxonomy onto the list with an explicit dict (yfinance: `YAHOO_SECTORS` in `providers/yfinance/profile.py`, e.g. "Technology" -> "Information Technology", "Financial Services" -> "Financials", "Healthcare" -> "Health Care", "Basic Materials" -> "Materials", "Consumer Cyclical" -> "Consumer Discretionary", "Consumer Defensive" -> "Consumer Staples").
- A name the dict lacks becomes null and the row `suspect` with reason `unmapped_sector:<raw>`; it is never guessed.
- The sector is a stratum key, so quotas, strata and `exclude_sectors` never change when a paid feed replaces yfinance.
- **Countries follow the same rule.** The `listings` entity is an ISO 3166 alpha-2 country code (upper case), optionally with an ISO 10383 MIC (`CC:MIC`, e.g. `DE:XETR`: one venue of that country), and the adapter translates it to whatever the provider's screen needs. `ProfileSchema.country` is an upper-case ISO 3166 alpha-2 code, mapped by the adapter (yfinance: `YAHOO_COUNTRIES`; a name the dict lacks becomes null and the row `suspect` with reason `unmapped_country:<raw>`).

### Geography (user, 2026-12-02)

`alpha_nodes.geography` is a provider-neutral reference built from public data (UN M49, ISO 10383 MICs, the EU member list), generated once by `scripts/build_geography.py` and committed under `alpha_nodes/reference/` with sources and dates in its README. Terms, used consistently:

- **country**: an ISO 3166-1 alpha-2 code, always upper case (`GB`, `JP`). Nothing else is called a country.
- **UN region / UN sub-region**: the UN M49 geographic levels (`Europe` / `Northern Europe`), always prefixed `un_` in names and attrs, never called just "region".
- **region**: a *named set of countries* defined in `regions.yaml` (`eu_uk`, `japan`, `north_america`, `emea`...). That is the only meaning of "region". Entries are country codes or other region names, with optional `exclude`. Built-in base regions are generated: `eu` and one `un_<level>` per UN region and sub-region. `resolve_region(name)` returns a frozenset of country codes; an unknown name or code raises `UnknownRegion`, a cycle raises `RegionCycle`.
- **listing country**: the country of a listing's exchange (`mic_country`: MIC to country). `operating_mic` and `is_mic` read the same validated MIC table. It decides region membership.
- **company country**: the issuer's country as the profile reports it (`ProfileSchema.country`). Used only by the home-listing de-dup rule and as information.

Taiwan is absent from M49 and is added through `country_overrides.csv` (Asia / Eastern Asia). `ListingScreen` consumes it (universe.md, Universe campaign).
