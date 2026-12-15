# ESEF / filings.xbrl.org as a UK and European fundamentals provider

Research for TASK-59 (measured 2026-12-15 against the live index, 27,839 filings). Question: can
filings.xbrl.org serve as a free point-in-time provider (`pit_reliable=true`) for UK and European
annual fundamentals, slotting in as `fundamentals: [edgar, esef, yfinance]`? Rules stay in
`design/finance/providers.md` (Known data limitations).

**Verdict: not viable as a point-in-time provider for the UK, the largest market we care about. Viable
only as a partial source for some countries, with a derived filing date.** It does give 5 years of
full-statement history that yfinance's ~4 does not, and it is free.

## What the service is

- Free, no stated reuse restrictions, public JSON:API at `https://filings.xbrl.org/api` with filters,
  sorting and `page[size]` up to 1000. The docs prefer the static yearly index files
  (`/indexes/filings-{YEAR}.json`, one per period-end year, ~3-8 MB each) for bulk listings.
- Each filing links to an xBRL-JSON file (`json_url`), a package zip and an iXBRL viewer. No auth, no
  published rate limit. Per-entity API queries were slow (some timed out at 30 s); use the index files.
- Entities are keyed by LEI, not ticker. A ticker to LEI map is not provided and would have to come from
  elsewhere (see Open questions).

## Findings

### 1. Coverage and history

- 31 countries indexed. **Germany, Ireland and Switzerland have no filings at all** (0 rows in 2020-2025):
  SAP.DE and NESN.SW are absent. Nestlé turns up only as an unrelated subsidiary (`NESTLE HOLDINGS, INC.`).
- Filings per period-end year, GB: 30 (2020), 341 (2021), 659 (2022), 643, 591, 552 (2025). FR 184-241, NL
  ~130, SE ~360, DK 450-490, IT 125-200, ES ~130, NO ~240, FI ~200.
- **History starts at FY2020/FY2021.** ESEF only became mandatory for financial years from 2020 (UK from
  2021), so there is nothing earlier. That is ~5 annual periods, not the 8 `quality_value` desires.
- Canary set (annual filings found): BP 2021-2025, HSBC 2021-2025, VOD FY Mar-2022..Mar-2026, ASML 2021-2025,
  NOVO 2020-2025 (plus every quarter: 24 filings), BOOT 2021-2025. SAP and NESN: none.

### 2. Filing date: the blocking problem

The API's `published` attribute is "the date the filing source published it, where available, otherwise
null". `date_added` is when the index ingested it.

- `published` is populated for **0 of 2,786 GB filings and 0 of 2,024 DK filings** (2021-2025), and 0 for
  PL and UA. It is populated for 17% (IT) to 79% (GR) of filings elsewhere: SE 41%, NO 40%, FR 34%, FI 32%,
  BE 27%, ES 43%. Of the canary set only ASML (FY2024, FY2025) has it.
- Where `published` exists, `date_added` lags it by a median of 19 days, p10 4 days, p90 906 days; 45% of
  them lag by more than 30 days and 10 are earlier than `published`. Novo's FY2020, 2021-Q3 and 2023-Q3
  filings were all added on 2023-11-15, a backfill. `date_added` is therefore **not** a safe `known_at`:
  it is late, and arbitrarily so when a filing was backfilled.
- Consequence: for UK and Danish filers there is no real filing date. The options are the existing
  rule (`period_end + FILING_LAG_DAYS`, `pit_reliable=false`, as for yfinance) or `max(date_added, lag)`,
  which is conservative (never earlier than true) but late and noisy. Neither is the EDGAR-grade
  `known_at = filed_at` the task hoped for.
- The true date is available elsewhere (the UK's FCA National Storage Mechanism, the company's RNS
  announcement), but none of that is exposed by this service. Out of scope for this note.

### 3. Content and mapping

One ASML FY2024 xBRL-JSON (4.5 MB, 660 facts, 574 `ifrs-full`, 86 company-extension) carries the current
year and two comparatives for flows and two balance-sheet dates. Checked against our canonical items
(`ifrs-full:` prefix omitted):

| Canonical item | IFRS concept found | Note |
|---|---|---|
| revenue | `Revenue` | present |
| operating income | `ProfitLossFromOperatingActivities` | not a mandatory IFRS line; some filers lack it |
| net income | `ProfitLoss` (12 facts, incl. group and parent splits) | needs dimension filtering for the parent share |
| total assets, equity, cash | `Assets`, `Equity`, `CashAndCashEquivalents` | present |
| capex | `PurchaseOfPropertyPlantAndEquipment...InvestingActivities` | present; intangibles are a separate concept |
| operating cash flow | `CashFlowsFromUsedInOperatingActivities` | present |
| shares, diluted EPS | `WeightedAverageShares`, `AdjustedWeightedAverageShares`, `DilutedEarningsLossPerShare` | no `NumberOfSharesOutstanding` fact |
| D&A | none (`DepreciationAndAmortisationExpense`, `DepreciationDepletionAndAmortisation` absent) | a company extension or a cash-flow adjustment line |
| total debt | none (`BorrowingsNoncurrent`, `CurrentBorrowings` absent; no `Liabilities`) | likely extensions or lease-inclusive variants |

So the mapping is feasible for the headline lines, but D&A and total debt (needed for owner earnings,
ROIC and leverage) would need per-issuer extension handling or stay None. The same gap pattern EDGAR has
for banks and insurers (providers.md, EDGAR gaps by industry) would be wider here. Each filing re-reports
comparatives, so restatement handling by `(period, filing)` could follow the EDGAR design.

### 4. Quality and operational points

- Filings carry validation counts (`error_count`, `warning_count`); Novo's FY2023 filing has 80 errors, so
  quality filtering on them is needed.
- Some period ends have several filings (BP FY2024 has three: versions 0, 1 and 2), which fits the
  `(period, filing)` key.
- Files are large (4.5 MB for one filing), so ~1,500 UK/EU names x 5 years is ~30 GB if fetched whole. A
  fetch node would need to cache only the extracted facts.

## Recommendation

- Do **not** build `EsefProvider` as `pit_reliable=true`. UK and DK have no filing date and the proxy is
  unreliable, so a backtest on it would carry unquantified look-ahead.
- If built anyway, mark it `pit_reliable=false` with the 90-day lag rule, as yfinance, and its value is
  depth (5 periods, full statements, free) rather than point-in-time safety. It would help the UK
  lens depth (4 to 5 periods) only marginally, and SAP and Swiss names get nothing.
- Cross-country fundamentals backtests stay US-only; this does not change that. The paid comparison in
  the vendor review of 2026-12-15 (EODHD, unconfirmed point-in-time) is the other route; a trial month would
  settle that one.
- Cheap further step if wanted: take 3 SE or FR names where `published` is set and compare it with the
  company's reported date, to see if the field can be trusted.

## Open questions

- Ticker to LEI mapping for the universe (the screen has no LEI). yfinance does not return one. GLEIF
  publishes an ISIN-to-LEI file that could bridge it; not checked.
- Does the NSM (FCA) offer a machine-readable submission date for UK annual reports? Not checked.

## Sources

- <https://filings.xbrl.org/docs/api>, <https://filings.xbrl.org/api/filings>, `/indexes/filings-2020..2025.json`
  (all fetched 2026-12-15); xBRL-JSON of ASML FY2024.
