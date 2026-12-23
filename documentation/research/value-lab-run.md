# Value lab run: rank IC of the value signals (TASK-286)

## 1. Header

- **Date:** 2026-12-22. **Task:** TASK-286, the run that `value-lab-preregistration.md` (committed before it; its sections win on any detail) asked for. Signals, markets, horizons, the confirmatory family, the verdict rule and the expected ranges were fixed there and not changed. `formation_start` was chosen from fundamentals coverage alone, before any return metric was computed (section 4 of the registration).
- **Command:** `uv run alpha-nodes lab runs/lab_value.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph` (network on for the fetch), then again with `--offline`. **Reproducible:** the two reports are identical in `rows`, `profiles`, `overlaps`, `notes` and `spec`; only the wording of the coverage exclusion reasons differs ("no bars" against "not stored (offline)"). Report JSON: `/Users/guy/projects/alpha-nodes/.lensgraph/lab/lab_value-20261222T052209Z.json` (online) and `lab_value-20261222T052430Z.json` (offline).
- **Config:** `runs/lab_value.yaml`: six signals, horizons 1, 3, 6, 12, market and sector ranking, quartiles, `formation_start` 2010-02-01, no `periods`.
- **Panel:** US_broad (the 791 names of the screened top 1,000 US listings that hold EDGAR point-in-time statements; 791 priced, 231 late starts; median 556 names per date for `earnings_yield`, 427 for `owner_earnings_yield`, 359 for `ebit_ev_yield`, 518, 572 and 528 for `book_to_market`, `cf_yield` and `earnings_yield_5y`), 200 formation dates at h = 1 and 189 at h = 12 (2010-02 to 2026-09). GB (338 members, 336 priced, 5 without fundamentals) and DE (204 / 204, 1 without) on yfinance fundamentals: 46 and 43 dates at h = 1, 35 and 32 at h = 12.
- **Lab's own family:** N = 768 p-values (192 sector-ranking profile points), D = 736 distinct. Holm 5 % over N: **1 of 768**; BHY: 1 of 736. That one cell is a **DE** `earnings_yield` sector-ranked h = 1 *spread* (t -11.5, the wrong sign, 43 dates, restatement-biased): not in the confirmatory family and not a finding. Every lab `*` and `**` is an exploratory marker here (registration, section 5).

## 2. Data fetch (operator step) and data limits

- **EDGAR fetch (2026-12-22):** 1,000 company-facts requests for the top-1,000 US screen; **998 priced, 0 without fundamentals, 0 failed**. By source: **791 names with EDGAR statements (`filed_at` present) and 207 that fell back to yfinance** (no `filed_at`, FY2021+ only, restatement-biased, not point-in-time); 2 unpriced. The 207 are out of every cell (the config pins the 791), so **no tiered cell mixes in a non-point-in-time name**. GB and DE fetch: 331 and 203 names with yfinance statements.
- **EDGAR start.** Coverage grows with XBRL phase-in: 20 names (2 usable sectors) at 2010-01-29, **170 names in all 11 sectors at 2010-02-26 (the first formation date)**, about 200 through 2010, 348 in February 2011, about 500 from 2014, 681 in 2026. The early panel is the largest filers, so early dates are a large-cap cross-section; the per-date IC is not weighted by the count. The registered pre/post-2009 split was impossible (XBRL facts start about FY2008/09); the whole window is one period.
- **Pinning tilt.** The 791 are the names of today's top 1,000 that file US-GAAP 10-Ks; foreign filers and ADRs fall out. Stated, not corrected.
- **yfinance depth and restatement (GB, DE).** History starts at FY2021, `filed_at` null (known from `period_end + 90 days`), restated figures replace originals: look-ahead outside the US. First date with 20 names holding `earnings_yield`: 2022-12-30 (GB) and 2023-03-31 (DE). About 3.75 years of dates. **Too short and too biased to test; no verdict is drawn from GB or DE** (user ruling 2026-12-22).
- **Survivorship (sign unknown, corrected from the registration).** The registration (section 3) said survivorship most likely flatters value, because cheap names that later failed are missing. That is one effect. The other is the universe rule itself: **the top 1,000 by today's market cap keeps the names that did well afterwards and drops cheap names that shrank**, which removes value's losers *and* keeps expensive winners (many of them loss-makers in 2010, ranked at the bottom of `earnings_yield`). The second works against a value signal. See `signal-lab-survivorship.md`: the net sign is unknown, so neither a positive nor a null IC is read as flattered or handicapped here.
- **Power, realised against the registration.** EWC standard errors of the confirmatory IC: `earnings_yield` 0.0071 (h = 1) and 0.0226 (h = 12), `owner_earnings_yield` 0.0098 and 0.0241 (registered: 0.008 to 0.012 and 0.02 to 0.03), with 13 degrees of freedom. Minimum detectable IC at 80 % power at the Holm first-step bar (p = 0.0125): the registered normal approximation (2.5 + 0.84 = about 3.34 standard errors) gives 0.024 and 0.033 at h = 1 and 0.075 and 0.080 at h = 12, but the cells are tested with nu = 13, where the two-sided t critical value at p = 0.0125 is 2.90, so the bar is 3.74 standard errors and the minimum detectable IC is **about 0.027 (`earnings_yield`) and 0.037 (`owner_earnings_yield`) at h = 1, and 0.084 and 0.090 at h = 12**. These nu = 13 figures are the ones to use. The observed ICs (0.007 to 0.017) are far below those. **A null here is "not shown at this power", not absence.**

## 3. How to read the labels

- **TIERED:** the confirmatory family (registration, section 5): `earnings_yield` and `owner_earnings_yield`, sector ranking, rank IC, US_broad, `all`, h = 1 and 12; Holm step-down at 5 % over these 4, from the report's `p_ewc`.
- **EXPLORATORY:** everything else: the candidates, h = 3 and 6, market ranking, spread and top excess, the horizon profile, GB and DE, and every marker the lab prints over its N of 768.

## 4. TIERED: the confirmatory family

| Signal | h | IC | EWC s.e. | t (nu = 13) | n dates | p (two-sided) | Holm-adjusted p | Registered sign | Holm at 5 % |
|---|---|---|---|---|---|---|---|---|---|
| `earnings_yield` | 1 | 0.0074 | 0.0071 | 1.04 | 200 | 0.317 | 1.000 | yes (+) | no |
| `earnings_yield` | 12 | 0.0166 | 0.0226 | 0.74 | 189 | 0.474 | 1.000 | yes (+) | no |
| `owner_earnings_yield` | 1 | 0.0073 | 0.0098 | 0.75 | 200 | 0.467 | 1.000 | yes (+) | no |
| `owner_earnings_yield` | 12 | 0.0130 | 0.0241 | 0.54 | 189 | 0.599 | 1.000 | yes (+) | no |

- **Result under the registered rule:** **none of the four passes Holm.** All four signs are as registered (positive) and all four ICs sit inside the registered expectation (h = 1: -0.005 to +0.015, central +0.004; h = 12: -0.03 to +0.05, central +0.01). The registered point expectation, a null on the confirmatory family, is what was found. At the power above, this says nothing against a true IC below about 0.027 to 0.037 (h = 1) or 0.084 to 0.090 (h = 12) (the nu = 13 minimum detectable ICs, section 2).

## 5. EXPLORATORY: US_broad, IC by signal, ranking and horizon

IC (EWC t). Everything here is exploratory; no cell passes a bar adjusted for the 4 (or for the 768). Spread and top excess are in % per horizon, with the EWC t.

| Signal | Ranking | h = 1 | h = 3 | h = 6 | h = 12 |
|---|---|---|---|---|---|
| `earnings_yield` | sector | 0.0074 (1.04) tiered | 0.0113 (0.89) | 0.0122 (0.71) | 0.0166 (0.74) tiered |
| | market | 0.0092 (1.17) | 0.0092 (0.68) | 0.0136 (0.75) | 0.0189 (0.83) |
| `owner_earnings_yield` | sector | 0.0073 (0.75) tiered | 0.0100 (0.62) | 0.0150 (0.71) | 0.0130 (0.54) tiered |
| | market | 0.0145 (1.87) | 0.0223 (1.70) | 0.0330 (1.98) | 0.0352 (1.80) |
| `ebit_ev_yield` (candidate) | sector | 0.0138 (1.74) | 0.0227 (1.47) | 0.0255 (1.31) | 0.0293 (1.22) |
| | market | **0.0188 (2.29)** | 0.0287 (1.99) | 0.0369 (2.00) | 0.0458 (2.14) |
| `book_to_market` (candidate) | sector | 0.0102 (1.51) | 0.0188 (1.50) | 0.0236 (1.28) | 0.0340 (1.32) |
| | market | 0.0059 (0.63) | 0.0063 (0.35) | 0.0102 (0.40) | 0.0131 (0.36) |
| `cf_yield` (candidate) | sector | 0.0175 (1.92) | 0.0269 (1.61) | 0.0335 (1.51) | 0.0434 (1.57) |
| | market | 0.0156 (1.48) | 0.0197 (1.02) | 0.0285 (1.09) | 0.0349 (1.02) |
| `earnings_yield_5y` (candidate; 176 / 165 dates) | sector | 0.0101 (1.25) | 0.0152 (1.06) | 0.0208 (1.12) | 0.0282 (1.21) |
| | market | 0.0139 (1.77) | 0.0189 (1.36) | 0.0297 (1.60) | 0.0358 (1.43) |

- **Every one of the 48 US IC cells is positive** (the registered sign), but none is large: the largest are 0.046 (`ebit_ev_yield`, market, h = 12, t 2.14) and 0.043 (`cf_yield`, sector, h = 12, t 1.57). **One cell has unadjusted p < 0.05**: `ebit_ev_yield`, market ranking, h = 1 (IC 0.0188, t 2.29, p 0.040); h = 12 of the same signal is p 0.051. Over 48 US IC cells (and 768 lab tests) about two to three such cells are expected by chance.
- **Horizons.** IC rises with the horizon for every signal (the per-date IC at 12 months is larger than at one month, as expected for a slow signal), while the t stays about the same, so the signal does not look better at the long horizon at this power. The one-month profile (k = 1..12, market ranking) is flat and positive for all six: `earnings_yield` 0.006 to 0.014 (t 1.0 to 1.5), `owner_earnings_yield` 0.009 to 0.017 (t 1.5 to 2.5; k = 3: t 2.5), `ebit_ev_yield` 0.013 to 0.020 (t 2.2 to 3.1), `book_to_market` 0.003 to 0.007 (t below 0.7). A persistent small positive IC is what a slow value signal looks like; it is exploratory and is not significant after any adjustment.
- **Spread and top excess disagree with the IC for the earnings-based yields.** Sector-ranked `earnings_yield`: top-minus-bottom quartile spread **-0.37 % (t -1.7) at h = 1 and -7.89 % (t -2.3) at h = 12**, because the bottom quartile (the most expensive, including loss-makers with negative earnings) returned 28.4 % over 12 months against 20.5 % for the top quartile and 20.6 % for the cross-section. `owner_earnings_yield` is the same (-7.10 %, t -2.5). The top-quartile excess is about zero (0.05 %, t 0.6 at h = 1). So the positive IC comes from the middle of the ranking while the most expensive names did best. This is a loss-maker tail effect in a universe of today's winners (see survivorship above): exploratory, flagged `disagree` by the lab, and it argues against reading a positive IC as a tradable long-only edge. `book_to_market` is the only US signal with a positive spread (sector: +0.30 %, t 1.6 at h = 1; +4.40 %, t 1.5 at h = 12) and a positive top excess (+0.27 %, t 2.6 at h = 1; +3.74 %, t 2.2 at h = 12), while its IC is the smallest in the market ranking.
- **Turnover.** Top-quartile turnover (share new since `t - h`) is 0.05 to 0.08 at h = 1 and 0.24 to 0.42 at h = 12: value is slow, as expected; no cost question arises at monthly rebalancing.

### 5.1 GB and DE: exploratory appendix, no verdict

Restatement-biased, FY2021+ only, 3.75 years: a table for the record, not evidence.

| Market | Signal (sector ranking) | h = 1 IC (t) | h = 12 IC (t) | n dates (h = 1 / 12) |
|---|---|---|---|---|
| GB | `earnings_yield` | 0.0237 (1.47) | 0.0754 (4.06) | 46 / 35 |
| GB | `owner_earnings_yield` | 0.0185 (1.19) | 0.0512 (1.55) | 46 / 35 |
| GB | `book_to_market` | 0.0327 (4.53) | 0.0695 (2.11) | 46 / 35 |
| GB | `ebit_ev_yield` | 0.0309 (4.14) | 0.0693 (2.60) | 43 / 32 |
| DE | `earnings_yield` | -0.0283 (-1.59) | -0.0800 (-1.57) | 43 / 32 |
| DE | `owner_earnings_yield` | -0.0296 (-2.56) | -0.1008 (-4.16) | 43 / 32 |
| DE | `book_to_market` | -0.0144 (-0.61) | 0.0308 (0.41) | 43 / 32 |

GB's ICs are positive and larger than the US (0.02 to 0.10), DE's are negative for the earnings-based yields; both come from a window with only about 3 to 4 independent annual cross-sections of statements (`nu` is 4 to 6 for their EWC t, which is why the t values are high and the p-values are not: GB `earnings_yield` sector h = 6 t 6.25 has p 0.003). Nothing is concluded. The two markets disagreeing in sign over the same window is the point: with this much dependence a short window can show anything.

## 6. UK comparison (value-signals.md, section 8 task 8; exploratory)

The AQR `HML FF` and `HML Devil` GBR columns and the Northumbria UK HML, from the files of `value-signals.md`, section 3.5 (licences unclear; not committed; the temp directory `/tmp/aqr` will not survive, so the sources are named here). AQR: `Betting-Against-Beta-Equity-Factors-Monthly.xlsx` (tabs `HML FF` and `HML Devil`, column `GBR`; the UMD and market tabs are not used), from <https://www.aqr.com/Insights/Datasets> ("Betting Against Beta: Equity Factors, Monthly"), downloaded 2026-12-19, last observation 2026-10. Northumbria "Risk factors for the UK": `monthlyfactors_062025.zip` (`monthlyfactors.csv`, column `hml`, file dated 2025-11-20), from <https://www.northumbria.ac.uk/about-us/academic-departments/newcastle-business-school/nbs-research/responsible-business/risk-factors-for-the-uk/data-set/>, downloaded 2026-12-19, last observation 2025-06. To reproduce: fetch both files to an empty temp directory and run the `uk_value.py` of `value-signals.md`, section 3.5 (it writes `uk_series.csv`), then take the mean and a Newey-West (3 lags) t of each column over the months shown. A later AQR release rebuilds the whole history, so the figures can drift slightly. Mean monthly return over the GB window of the lab (returns for 2023-01 onward):

| Series | 2023-01 to 2025-06 (30 months) | 2023-01 to 2026-10 (46 months) | 2007-07 to 2025-06 (for context) |
|---|---|---|---|
| AQR GBR `HML FF` | +0.65 %/month (t 2.9) | +1.13 % (t 3.5) | +0.26 % (t 1.2) |
| AQR GBR `HML Devil` | +0.41 % (t 0.9) | +0.91 % (t 2.2) | +0.15 % (t 0.5) |
| Northumbria UK HML | +0.51 % (t 1.3) | (ends 2025-06) | -0.17 % (t -0.7) |

For the lab's GB panel over the same 46 months (formation 2022-12 to 2026-09, returns 2023-01 to 2026-10): the `book_to_market` top-minus-bottom quartile spread at h = 1 is **+0.96 %/month (t 2.5, sector ranking)** and +0.66 % (t 3.1, market ranking), the `earnings_yield` spread is -0.10 % (t -0.2, market) and the GB ICs are positive (section 5.1). The book-to-market spread has the same sign as all three series and a size within their range (0.4 to 1.1 %/month), and the earnings-yield spread is about zero, as its quartile spread was in the US. In this window UK value was positive in every series (the three correlate 0.65 to 0.74 monthly), so the overlap **cannot say which series our screen resembles**: the series disagree on sign only over the full post-2007 period (Northumbria -0.17 %/month against AQR +0.26 %), and the lab window does not reach back there. The overlap is about 3.75 years; no sign agreement here is a finding.

## 7. Verdict per signal

Rule (registration, section 7), applied to **US_broad only** (the registration's wording of the "somewhere" test, section 7, says "any market", which conflicts with its own section 3 and with the 2026-12-22 ruling that no verdict is drawn from GB or DE; the ruling is followed, and the literal reading is given in the last row).

| Signal | Verdict | Basis |
|---|---|---|
| `earnings_yield` | **Drop** (as a candidate for weight in `mu`; the field stays as context) | In the confirmatory family and fails Holm over 4 (adjusted p 1.0 at both horizons). Sign as expected everywhere in the US, but no US cell has unadjusted p < 0.05 (smallest 0.26). Not shown at this power; the h = 1 IC of 0.007 is a point estimate with s.e. 0.007. **The `earnings_yield` evidence row stays unmeasured** (TASK-285's setting); this run provides no measured IC to set. |
| `owner_earnings_yield` | **Drop** (same) | Fails Holm (adjusted p 1.0). Market-ranked h = 6 is the closest exploratory cell (IC 0.033, t 1.98, p 0.069); no cell has p < 0.05. Evidence for this exact form was already "none" (`value-signals.md`, section 2); the run adds no support. |
| `ebit_ev_yield` | **Lab-only** | Candidate. The one US cell with unadjusted p < 0.05 (market, h = 1, IC 0.0188, p 0.040), IC 0.014 to 0.046 across cells; one of 48 cells, so not a result. The field in note task 3 (EV field) is **not** supported by an enterprise-yield advantage over earnings yield here: the ICs are of the same order and the EV signal has fewer names (359 per date, Financials excluded). |
| `book_to_market` | **Lab-only** | Candidate. IC 0.006 to 0.034, none significant; its spread and top excess are the only positive ones among the signals (top excess t 2.6 at h = 1, 2.2 at h = 12), exploratory. |
| `cf_yield` | **Lab-only** | Candidate. IC 0.016 to 0.043, largest sector-ranked t 1.92 (p 0.077) at h = 1. |
| `earnings_yield_5y` | **Lab-only** | Candidate. IC 0.010 to 0.036 with 176 / 165 dates. The five-year average is no better than the single year at this power, so note task 10's averaging arm has no support to build on here. |
| (literal reading of the registration, section 7) | `earnings_yield` and `owner_earnings_yield` would be **lab-only** | GB sector-ranked `earnings_yield` h = 6 (p 0.003) and h = 12 (p 0.015) and GB market-ranked `owner_earnings_yield` h = 1 (p 0.016) have unadjusted p < 0.05 with the expected sign, but from a restatement-biased 3.75-year window. The practical difference is none: neither verdict sets an evidence row or changes `mu`. |

**No signal enters `mu`.** No evidence row is named for a follow-up task to write.

**What "Drop" means for the two production fields:** the run could not detect an IC below about 0.027 to 0.037 at h = 1 or 0.084 to 0.090 at h = 12 (section 2), and every US IC is positive, so "Drop" is "not shown at this power, not admitted to `mu`"; it is not evidence against value. TASK-289 and the blend discussion should read it that way.

What this means for the rest of the plan: the `earnings_yield` prior (`runs/mvp_live.yaml`) has no measured support (a measured 0.007 with s.e. 0.007 does not contradict it either); note tasks 3, 7, 9 and 10 (EV field, a value horizon in the blend, `Ep` conventions, composite arms) are **not triggered by a positive result**: there is none to build on, and any of them would need its own reason. TASK-289 reuses this config and panel.

## 8. TASK-287 correlation and ridge comparison, rerun

The script of `blend-gate-diagnostics.md`, section 8, on the same campaign (`campaign-63cadca9b6cd`, read-only from the local Postgres index), with the measured `earnings_yield` IC (US_broad, sector ranking, h = 1: **0.0074**) in place of the copied prior (0.0125 to 0.0135; US 0.0035) in every market. The correlations are unchanged (they are cross-sectional ranks of the campaign). The baseline reproduced that note's ridge shares (GB 0.35 / 0.27 / 0.18 / 0.21).

| market | ridge shares at prior IC (mom / season / ROIC / EY) | ridge shares at measured EY IC | top-20 overlap of the measured-IC ridge with the live composite |
|---|---|---|---|
| GB | 0.35 / 0.27 / 0.18 / 0.21 | 0.37 / 0.29 / 0.20 / 0.14 | 17 of 20 |
| DE | 0.50 / n/a / 0.22 / 0.28 | 0.55 / n/a / 0.26 / 0.19 | 19 of 20 |
| US | 0.53 / n/a / 0.20 / 0.27 | 0.43 / n/a / 0.13 / 0.44 | 14 of 20 |
| NL | 0.51 / n/a / 0.25 / 0.24 | 0.57 / n/a / 0.29 / 0.14 | 18 of 20 |
| AT (19 names) | 0.53 / n/a / 0.14 / 0.33 | 0.59 / n/a / 0.17 / 0.24 | 19 of 19 |

- The one **measured** IC is for earnings yield and it is a point estimate that is not distinguishable from zero (s.e. 0.007 at h = 1), so it is a weak input. The ROIC IC is **still a prior** (this run measures only value signals), so the comparison is a sketch with one measured leg. Using 0.0074 for every market also puts a US-only number into GB, DE, NL and AT.
- With it, ridge moves weight away from earnings yield in the markets where the prior was 0.0125 to 0.0135 (GB, DE, NL, AT: its share falls by 6 to 10 points) and toward it in the US (prior 0.0035: share 0.27 to 0.44, and 6 of the top 20 change). Those are changes in the **raw IC input**, not in the correlation structure; the correlations (-0.28 to +0.38) are the same as in TASK-287.
- **Does `weighting: ic` still fit?** Yes. The case for ridge over IC weighting rests on the correlations making the IC blend over-count a correlated pair; they are small, and the measured IC is too noisy to change which blend is better: the s.e. of the input (0.007) is as large as the input. Ridge stays parked (live `signal_scores` also rejects it for lack of a score history). The decision that does follow from this run is about the input, not the weighting: with `earnings_yield` evidence staying unmeasured (weight 0 at the live blend), the leg's share in the live composite drops out, and the TASK-287 follow-up D has nothing to act on until a signal with a measured positive IC exists.

## 9. For the follow-up tasks

1. No value signal has a confirmed IC. Do not write an evidence row for `earnings_yield` or `owner_earnings_yield` from this run; keep `unmeasured` (weight 0).
2. A positive but small and noisy IC is the typical value result of the post-2007 evidence in `value-signals.md`; this run is consistent with it and cannot add more at this power (about 16 years of dates at h = 12, minimum detectable IC about 0.084 to 0.090 on the nu = 13 bar).
3. A longer, point-in-time panel is the only thing that would change the answer; TASK-289 reusing this panel inherits its limits (large-cap, 2010 onward, current listings).
4. The bottom-quartile loss-maker effect (negative top-minus-bottom spread with a positive IC) deserves a look before any value-based top-quartile screen: a long-only top quartile of earnings yield had no excess return here (top excess +0.05 %, t 0.6 at h = 1).
5. TASK-289's value-within-quality run (`value-quality-run.md`) reused this panel from 2012-02: conditioning value on gross profitability, or a rank sum, was not shown to improve it at that power.
