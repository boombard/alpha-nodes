# Value lab run: pre-registration (TASK-286)

## 1. Header

- **Date:** 2026-12-22. **Task:** TASK-286 (milestone m-18), from `value-signals.md` (TASK-272), section 8 tasks 2 and 8. The signals are TASK-292's (lab fundamental signals; definitions in design/finance/evaluation.md, Signal lab, *Fundamental signals*).
- **Written and committed before the run.** What was read before this note: the fundamentals (their coverage) and the panel's prices only to size the universe. **No forward return, IC, spread or any metric of the report was computed or seen.** The one data-dependent choice, `formation_start`, comes from fundamentals coverage alone (section 4). This note then fixes everything else; the results note (`value-lab-run.md`) must follow it, and a departure is stated there as a departure.
- **Run:** `uv run alpha-nodes lab runs/lab_value.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph`, then the same with `--offline` to confirm the report is reproducible. Tests, definitions and the family below are not changed after the first run.
- **Use case:** the research README default (long-only personal account, retail costs). The lab measures rank IC (a cross-sectional property of the signal), so costs do not enter the verdicts.

## 2. Signals (frozen in TASK-292)

Each is a numerator over market cap on the formation date, known-on-date statements (`filed_at <= d`, else `period_end + 90 days <= d`), a numerator older than 15 months absent.

| Signal | Status | Numerator |
|---|---|---|
| `earnings_yield` | production field | latest complete `net_income` |
| `owner_earnings_yield` | production field | three-year median owner earnings |
| `ebit_ev_yield` | lab-only candidate | `operating_income` over market cap + debt - cash (not Financials) |
| `book_to_market` | lab-only candidate | `common_equity` |
| `cf_yield` | lab-only candidate | `operating_cash_flow` |
| `earnings_yield_5y` | lab-only candidate | mean `net_income` of the last five consecutive known years |

Expected sign of every signal: **positive** (cheaper now, higher later). A negative IC is the wrong sign, whatever its p-value.

## 3. Markets and panel rules

- **US_broad (confirmatory).** The top 1,000 US listings by market cap as of the store snapshot of 2026-12-22 (screen of `runs/lab_us_broad.yaml`: broker `ig_uk_share_dealing`, `min_mcap_usd` 3.0e8, `min_adv_usd` 1.0e6), on **EDGAR point-in-time** statements (company facts fetched 2026-12-22 for all 1,000, `fundamentals: [edgar, yfinance]`). Fetch result: 998 priced; of those **791 hold EDGAR statements** (`filed_at` present) and **207 fell back to yfinance** (no `filed_at`, FY2021+ only, restatement-biased) and 2 are unpriced. **Only the 791 EDGAR names are in the run:** the config pins them as `symbols` (a list; fallback names would otherwise mix non-point-in-time values into the tiered cells from 2022 on). The pin cuts the screened top 1,000 to the names EDGAR covers, so it tilts toward names with US-GAAP XBRL filings of the 10-K form (foreign filers, ADRs and some REIT-like names fall out), and the early dates are mostly the largest filers (XBRL phased in by size, 2009 to 2011). Both are stated in the results note.
- **GB and DE (exploratory appendix).** The screens of `runs/lab_candidates.yaml`; yfinance fundamentals only. Stored history starts at FY2021: the first date with at least 20 names holding `earnings_yield` is 2022-12-30 (GB; first value 2022-03-31) and 2023-03-31 (DE), so about 3 to 4 years of formation dates (47 and 44 dates with at least 20 names), `filed_at` null (known from `period_end + 90 days`), restatement look-ahead. **Labelled restatement-biased and too short to test. No verdict, no tier, no Holm for them.** Their only registered use is the UK comparison (section 8).
- **Survivorship.** Current listings only (`signal-lab-survivorship.md`). For value this most likely **flatters** the IC: cheap names that later failed or were delisted are missing, which removes the worst cheap outcomes. Any positive IC is read with that in mind; a null is read as stronger against the signal than at face value.
- **Costs, quantiles, periods.** Costs as the existing lab configs (US 10/10 bps, GB 60/10, DE 15/15; they do not enter IC). Quartiles. **No `periods`:** the whole window only.
- **Fixed lab rules** (design/finance/evaluation.md): month-end formation, `min_names` 20, `min_group` 5, rank IC with EWC t, forward return over `h` months on the total-return index.

## 4. Formation start (chosen from fundamentals coverage, no return read)

`formation_start` = the first month-end at which, over the 791 EDGAR names, at least `min_names` (20) names hold `earnings_yield` **and** at least 8 of the 11 sectors have `min_group` (5) or more of them. Measured month by month from 2009: 2010-01-29 has 20 names in 2 usable sectors (fails the sector rule); **2010-02-26 has 170 names in all 11 sectors**. So `formation_start` is **2010-02-01** (first formation date 2010-02-26). Coverage then grows: about 200 names through 2010, 348 in February 2011 (smaller filers phase in), 404 at the end of 2011, about 500 from 2014, about 650 in 2023 and 681 in 2026. The panel therefore has more names later; the IC per date is a per-date cross-section and is not weighted by the count.

`history_start` stays 1993-06-01 (the stored price history; it only feeds the total-return index).

## 5. Horizons, rankings, the confirmatory family

- Horizons: 1, 3, 6, 12 months. Rankings: market and sector (sector within the market, the lab's `sector` ranking; canonical sectors from the profile).
- **Confirmatory family (Holm over 4).** Signals `earnings_yield` and `owner_earnings_yield`; **sector ranking**; **rank IC**; **US_broad**; period `all`; horizons **h = 1** (the blend's horizon) and **h = 12** (value's horizon in the literature). Test: the EWC two-sided p (`p_ewc`) of the IC row, Holm step-down over these 4 p-values at 5 %, computed from the report JSON. The lab's own marker is over the whole family N (hundreds of tests) and is not the confirmatory test.
- **Everything else is exploratory, and reported as such:** the four candidates, h = 3 and 6, market ranking, spread and top excess, the horizon profile (k = 1..12), and GB and DE. A `*` or `**` from the lab header over N is not a confirmatory result.
- The results note also reports the lab's own N and Holm count, for completeness.

## 6. Expected ranges and power

**Expectation (from `value-signals.md`, sections 2 and 3):** the value premium is real in the long run but **statistically indistinguishable from zero since 2007 in every free series tested**; E/P is one of the weaker price ratios (Hou et al., t 2.34), and single-year E/P was negative after 2007 (Arnott et al., five-year averaged E/P -2.2 %/yr, t -0.93). The window here is 2010-02 to 2026, wholly post-2007. Registered expected rank IC (sector ranking, US_broad):

| Signal | h = 1 | h = 12 |
|---|---|---|
| `earnings_yield`, `owner_earnings_yield` | -0.005 to +0.015, central +0.004 | -0.03 to +0.05, central +0.01 |
| candidates | about the same range; `book_to_market` the lowest centre (the intangibles critique: worst after 2007), `ebit_ev_yield`, `cf_yield` and `earnings_yield_5y` the same or slightly higher | |

(The h = 12 IC compares a signal with the 12-month return, so its per-date magnitude is larger than at h = 1.) The registered point expectation is **a null on the confirmatory family**: no cell passes Holm. A pass would be a surprise to be checked (survivorship flatters value; check it first), not a discovery.

**Power (approximate, to be compared with the realised standard errors in the results note).** Formation dates: about 202 (h = 1) and about 190 (h = 12) from 2010-02 to the end of the price data (2026-11-30 and 2025-11-28 are the last dates with a 1 and a 12-month forward return). Value is slow-moving, so the per-date ICs are strongly autocorrelated and the effective number of independent observations is far below the date count; at h = 12 the forward returns overlap, giving about 190 / 12 = 16 independent years of data.

| Test | Expected EWC s.e. of the mean IC | Minimum detectable IC at 80 % power, Holm first-step bar (p = 0.0125, t about 2.5) |
|---|---|---|
| h = 1 | about 0.008 to 0.012 | about 0.03 (2.5 + 0.84 standard errors) |
| h = 12 | about 0.02 to 0.03 | about 0.07 to 0.10 |

An IC below those values would be missed most of the time. **A null is "not shown at this power", never absence.** In particular an h = 12 null is nearly uninformative about a true IC of 0.03, the order of what the literature would suggest. These s.e. are planning figures; the realised ones are reported and decide nothing in this registration.

## 7. Verdict rule (per signal)

- **Enter `mu` (measured):** the signal is in the confirmatory family, **passes Holm at 5 % over the 4**, and has the **expected (positive) sign** at the horizon the blend would use. The blend uses h = 1 today; a signal that passes only at h = 12 is **lab-only**, with the note that it would enter only once the blend's value horizon changes (`value-signals.md`, section 8 task 7). A verdict that enters `mu` names the evidence row (market, horizon, IC) for a follow-up task to write; this task edits no run config.
- **Lab-only:** the sign is as expected with unadjusted p < 0.05 somewhere (any market, horizon, ranking in the exploratory set), or the signal is one of the four candidates (a candidate never enters `mu` from this run; it is lab-only or dropped).
- **Drop:** otherwise, with the reason stated (wrong sign, null at this power, not defined for enough names).
- The `earnings_yield` evidence row is "measured" only if the first rule holds; otherwise it stays **unmeasured** (TASK-285's setting) and the note says so.

## 8. UK comparison plan (value-signals.md, section 8 task 8)

Report the GB value IC (exploratory; window about 2022-12 to 2026) next to the AQR `HML FF` GBR and Northumbria UK HML series over the **same months**: their mean monthly return and t over the GB window, and the sign agreement with the lab's GB `earnings_yield` and `book_to_market` IC and top-minus-bottom quartile spread. The series are fetched to a temp directory as in `value-signals.md`, section 3.5 (licences unclear; not committed). **Expected:** the overlap is about 3 to 4 years, so the comparison cannot settle which series our screen resembles, and no sign agreement is a finding.

## 9. After the run

Results go in `value-lab-run.md` (tiered and exploratory labels as in `signal-lab-candidates-run.md`, section 2); `value-signals.md`, section 2 gets a pointer. The note also reruns the TASK-287 correlation and ridge comparison (`blend-gate-diagnostics.md`, section 8) with the measured ICs and records whether `weighting: ic` still fits. The run gates note tasks 3, 7, 9 and 10 and TASK-289.
