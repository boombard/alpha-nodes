# Value within quality: lab run of conditional and rank-sum arms (TASK-289)

## 1. Header

- **Date:** 2026-12-23. **Task:** TASK-289 (milestone m-18), the run that `value-quality-preregistration.md` (committed before it, commit `df80326e`; its sections win on any detail) asked for. Signals, arms, differences, the confirmatory family, the verdict rule, the expected ranges and the power were fixed there and not changed. `formation_start` was chosen from fundamentals coverage alone (registration, section 4). **Departures from the registration:** (1) the degrees of freedom (section 2); (2) the registration said to run once online and then again with `--offline`, but **both runs were offline** (no provider called; prices were not topped up online).
- **Command:** `uv run alpha-nodes lab runs/lab_value_quality.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph --offline`, run twice, both times with a placeholder `ALPHA_NODES_SEC_USER_AGENT` (the edgar provider needs one to build; nothing was fetched) (the whole panel was already in the store after the operator step below, so both runs are offline; no provider was called). **Reproducible:** the two reports are identical in `rows`, `profiles`, `differences`, `overlaps`, `notes`, `spec` and `coverage`; only `created_at` and the timings differ. Report JSON: `/Users/guy/projects/alpha-nodes/.lensgraph/lab/lab_value_quality-20261223T054851Z.json` and `lab_value_quality-20261223T055038Z.json`.
- **Operator step (2026-12-23):** run from the task-289 worktree against the shared store (the schema code lives there): `lensgraph sources upgrade` added `fundamentals.gross_profit`; `renormalise fundamentals edgar` (v2; 796 raw responses, 19,636 rows) and `... yfinance` (v4; 1,980 responses, 4,225 rows), offline.
- **Config:** `runs/lab_value_quality.yaml`: five signals, 18 arms, 18 differences, horizons 1, 3, 6, 12, market and sector ranking, quartiles, `formation_start` 2012-02-01, no `periods`.
- **Panel:** US_broad (the 791 EDGAR names; 791 priced, 209 late starts), formation dates 2012-02 to 2026-09: **176 at h = 1 and 165 at h = 12**. Median names per date in the sector-ranked US panel: `earnings_yield` 568, `gross_profitability` 400, `roic_pretax_mean` 409; `ey_gpa_restricted` 353, `ey_gpa_conditional` 176, `ey_gpa_rank_sum` 349. GB (336 priced) and DE (204) on yfinance fundamentals: 43 dates at h = 1 and 32 at h = 12.
- **Lab's own family:** 3,312 tests (828 sector-ranking profile points among them), 3,174 distinct. Holm 5 % over all: **1 of 3,312**; BHY: 1 of 3,174. The smallest p of the report is the DE `earnings_yield` sector-ranked h = 1 *spread* (t -11.5, p 0.0003, nu 4), the same restatement-biased cell as in TASK-286: not in the confirmatory family and not a finding. Every lab `*` and `**` is exploratory here (registration, section 5). The paired differences are outside that family by design.

## 2. Data limits

- **Profitability coverage (registration, section 4).** `gross_profit` is stored for 576 of the 791 names (300 tagged only, 276 with at least one period derived as revenue less cost of revenue) and absent for 215 (93 Financials, 23 Real Estate, 22 Utilities, 77 elsewhere). `gross_profitability` is defined for 556 names at some date and 466 at the last; `roic_pretax_mean` for 571 and 484; `earnings_yield` for 712 and 681. So the `_gpa_` arms cover about 350 names per date (`restricted`) against 568 for plain `earnings_yield`, and Financials are mostly absent from them.
- **Formation start 2012-02.** Two years later than TASK-286 (2010-02), so 24 dates fewer, for the sector rule: before 2012-02 fewer than 8 sectors held 5 names with both signals.
- **Degrees of freedom.** The EWC nu is floor(0.4 n^(2/3)) = **12** for the confirmatory cells (n = 176 and 165), not the 13 of TASK-286's 200 dates; the registration used 13 as a planning figure. The two-sided critical value at p = 0.0125 is 2.93 (not 2.90).
- **Power, realised against the registration.** EWC standard errors of the confirmatory IC differences: `conditional - restricted` **0.0050 (h = 1) and 0.0114 (h = 12)**, `rank_sum - restricted` **0.0056 and 0.0188**. Registered planning bounds: at most 0.007 to 0.010 and 0.023 to 0.030, so the realised ones are below them. Minimum detectable IC difference at 80 % power at the Holm first-step bar (p = 0.0125, nu = 12, 2.93 + 0.84 = 3.78 standard errors): **0.019 (`conditional`) and 0.021 (`rank_sum`) at h = 1; 0.043 and 0.071 at h = 12**. The registered effect range (+0.002 to +0.006 at h = 1) is at most a third of the h = 1 minimum. **A null here is "not shown at this power", not absence.**
- **Measure and region (registration, section 8).** The confirmatory arms use gross profits-to-assets, the papers' measure; the ROIC arms use the live blend's `roic_pretax_mean` and are exploratory. The papers are US, from 1963 (Novy-Marx to 2010), and the only Europe evidence is a pooled ex-North America sample (1990-2009). This panel is 791 US 10-K filers (large and mid caps), 2012-2026, current listings: survivorship sign unknown (`value-lab-run.md`, section 2; `signal-lab-survivorship.md`). GB and DE are 3 to 4 years of restatement-biased yfinance statements.

## 3. How to read the labels

- **TIERED:** the confirmatory family (registration, section 5): IC differences `ey_gpa_conditional - ey_gpa_restricted` and `ey_gpa_rank_sum - ey_gpa_restricted`, sector ranking, US_broad, period `all`, h = 1 and 12; Holm step-down at 5 % over these 4 from the report's `p_ewc`.
- **EXPLORATORY:** everything else.
- Tables give IC with the EWC t in brackets. Spread and top excess are in % over the horizon (h months), with the EWC t; "net" is after the lab's costs (US 10 bps each way). All arm rows and differences are US_broad unless stated.

## 4. TIERED: the confirmatory family

| Difference (a - b) | h | IC difference | EWC s.e. | t (nu = 12) | n dates | p (two-sided) | Holm-adjusted p | Sign as registered (+) | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| `ey_gpa_conditional` - `ey_gpa_restricted` | 1 | +0.0062 | 0.0050 | 1.26 | 176 | 0.232 | 0.929 | yes | not shown at this power |
| `ey_gpa_conditional` - `ey_gpa_restricted` | 12 | +0.0064 | 0.0114 | 0.56 | 165 | 0.584 | 1.000 | yes | not shown at this power |
| `ey_gpa_rank_sum` - `ey_gpa_restricted` | 1 | +0.0037 | 0.0056 | 0.66 | 176 | 0.525 | 1.000 | yes | not shown at this power |
| `ey_gpa_rank_sum` - `ey_gpa_restricted` | 12 | +0.0098 | 0.0188 | 0.52 | 165 | 0.610 | 1.000 | yes | not shown at this power |

- **Result under the registered rule: none of the four passes Holm.** All four signs are as registered (positive) and all four IC differences sit inside the registered range (-0.005 to +0.012 at h = 1; -0.02 to +0.04 at h = 12): `conditional` +0.0062 (h = 1) and +0.0064 (h = 12), `rank_sum` +0.0037 and +0.0098. The smallest unadjusted p is 0.23. The registered point expectation, a null, is what was found. With t between 0.5 and 1.3 the four differences are inside the registered range and **not distinguishable from zero**; the test could not see anything below about 0.019 to 0.021 (h = 1) or 0.043 to 0.071 (h = 12).
- **Verdict per cell (registration, section 7): "not shown at this power" for all four.** No cell enters "conditioning improves value (measured)"; no evidence row is named for a follow-up task.

## 5. EXPLORATORY: every arm against its signals alone

IC (EWC t), US_broad, sector ranking, `all`. "Value alone" and "profit. alone" are the plain signals (a different, larger universe, section 2); `restricted` is the same-names baseline. Nothing in this section is adjusted for the 4 or the 3,312.

**Gross profitability arms** (the papers' measure):

| Value | Profit. | h | n dates | value alone | profit. alone | restricted | conditional | rank_sum |
|---|---|---|---|---|---|---|---|---|
| `earnings_yield` | gpa | 1 | 176 | 0.0053 (0.73) | 0.0065 (0.78) | 0.0014 (0.17) | 0.0076 (1.02) | 0.0051 (0.68) |
| `earnings_yield` | gpa | 12 | 165 | 0.0114 (0.48) | 0.0109 (0.38) | 0.0047 (0.20) | 0.0111 (0.49) | 0.0145 (0.69) |
| `book_to_market` | gpa | 1 | 176 | 0.0082 (1.12) | 0.0065 (0.78) | 0.0000 (0.00) | 0.0110 (1.46) | 0.0067 (1.06) |
| `book_to_market` | gpa | 12 | 165 | 0.0365 (1.31) | 0.0109 (0.38) | 0.0161 (0.62) | 0.0613 (2.28) | 0.0317 (1.42) |
| `ebit_ev_yield` | gpa | 1 | 176 | 0.0102 (1.26) | 0.0065 (0.78) | 0.0058 (0.70) | 0.0090 (1.09) | 0.0044 (0.64) |
| `ebit_ev_yield` | gpa | 12 | 165 | 0.0295 (1.13) | 0.0109 (0.38) | 0.0289 (1.08) | 0.0550 (2.03) | 0.0171 (0.73) |

**ROIC arms** (`roic_pretax_mean`, exploratory):

| Value | Profit. | h | n dates | value alone | profit. alone | restricted | conditional | rank_sum |
|---|---|---|---|---|---|---|---|---|
| `earnings_yield` | roic | 1 | 176 | 0.0053 (0.73) | -0.0043 (-0.59) | 0.0096 (1.31) | 0.0161 (1.78) | 0.0042 (0.57) |
| `earnings_yield` | roic | 12 | 165 | 0.0114 (0.48) | -0.0313 (-1.60) | 0.0164 (0.69) | 0.0473 (1.70) | -0.0040 (-0.20) |
| `book_to_market` | roic | 1 | 176 | 0.0082 (1.12) | -0.0043 (-0.59) | 0.0032 (0.43) | 0.0048 (0.64) | 0.0001 (0.01) |
| `book_to_market` | roic | 12 | 165 | 0.0365 (1.31) | -0.0313 (-1.60) | 0.0241 (1.02) | 0.0279 (1.06) | -0.0020 (-0.08) |
| `ebit_ev_yield` | roic | 1 | 176 | 0.0102 (1.26) | -0.0043 (-0.59) | 0.0110 (1.39) | 0.0207 (2.06) | 0.0042 (0.51) |
| `ebit_ev_yield` | roic | 12 | 165 | 0.0295 (1.13) | -0.0313 (-1.60) | 0.0304 (1.16) | 0.0786 (2.50) | 0.0018 (0.08) |

**Market ranking** (same layout; exploratory):

| Value | Profit. | h | n dates | value alone | profit. alone | restricted | conditional | rank_sum |
|---|---|---|---|---|---|---|---|---|
| `earnings_yield` | gpa | 1 | 176 | 0.0072 (0.91) | 0.0095 (0.88) | 0.0012 (0.14) | 0.0018 (0.17) | 0.0067 (0.90) |
| `earnings_yield` | gpa | 12 | 165 | 0.0104 (0.44) | 0.0138 (0.36) | 0.0000 (0.00) | 0.0085 (0.28) | 0.0120 (0.53) |
| `earnings_yield` | roic | 1 | 176 | 0.0072 (0.91) | 0.0003 (0.04) | 0.0120 (1.75) | 0.0180 (1.86) | 0.0092 (1.41) |
| `earnings_yield` | roic | 12 | 165 | 0.0104 (0.44) | -0.0049 (-0.23) | 0.0236 (1.24) | 0.0511 (1.71) | 0.0177 (1.02) |
| `book_to_market` | gpa | 1 | 176 | 0.0053 (0.52) | 0.0095 (0.88) | 0.0027 (0.28) | 0.0107 (1.22) | 0.0112 (1.67) |
| `book_to_market` | gpa | 12 | 165 | 0.0166 (0.42) | 0.0138 (0.36) | 0.0287 (0.83) | 0.0574 (2.00) | 0.0418 (1.75) |
| `book_to_market` | roic | 1 | 176 | 0.0053 (0.52) | 0.0003 (0.04) | 0.0043 (0.52) | 0.0125 (1.28) | 0.0066 (0.82) |
| `book_to_market` | roic | 12 | 165 | 0.0166 (0.42) | -0.0049 (-0.23) | 0.0176 (0.62) | 0.0456 (1.35) | 0.0203 (0.82) |
| `ebit_ev_yield` | gpa | 1 | 176 | 0.0135 (1.68) | 0.0095 (0.88) | 0.0058 (0.63) | 0.0114 (1.18) | 0.0061 (0.77) |
| `ebit_ev_yield` | gpa | 12 | 165 | 0.0429 (1.86) | 0.0138 (0.36) | 0.0263 (1.00) | 0.0611 (1.97) | 0.0179 (0.71) |
| `ebit_ev_yield` | roic | 1 | 176 | 0.0135 (1.68) | 0.0003 (0.04) | 0.0127 (1.64) | 0.0175 (1.76) | 0.0080 (1.12) |
| `ebit_ev_yield` | roic | 12 | 165 | 0.0429 (1.86) | -0.0049 (-0.23) | 0.0397 (1.74) | 0.0628 (2.19) | 0.0237 (1.18) |

- **GPA arms.** Conditioning moves the IC up from the same-names baseline in most cells, as the papers would suggest, but no confirmatory cell is significant (section 4). The clearest are `btm_gpa_conditional` (IC 0.0110 at h = 1 and 0.0613 (t 2.28) at h = 12 against 0.0000 and 0.0161 for `btm_gpa_restricted`; the difference at h = 12 is +0.0453, t 3.06, unadjusted p 0.010) and `ebitev_gpa_conditional` at h = 12 (+0.0260, p 0.11). `rank_sum` does not beat `restricted` anywhere with a t above 1.1, and is about equal to or below the plain value signal in IC.
- **A caution on `restricted`.** Restricting `earnings_yield` and `book_to_market` to the names with a gross-profit value **lowers** their IC (0.0053 to 0.0014 and 0.0082 to 0.0000 at h = 1), so some of the "improvement" of `conditional` over `restricted` is a recovery of what the restriction removed, and `conditional` is about level with plain value alone (`earnings_yield` 0.0076 against 0.0053; `book_to_market` 0.0110 against 0.0082 at h = 1). Against the plain signal, the arm's improvement is small.
- **ROIC arms.** `conditional` is the strongest: `ebitev_roic_conditional` IC 0.0207 (t 2.06) at h = 1 and 0.0786 (t 2.50) at h = 12, `ey_roic_conditional` 0.0161 (t 1.78) and 0.0473 (t 1.70). `rank_sum` with ROIC is no better than `restricted` (negative differences, down to -0.0286 at h = 12, t -2.31 for `ebitev_roic_rank_sum`, unadjusted p 0.039). ROIC alone has a negative IC in this panel (-0.0043 at h = 1, -0.0313 at h = 12), the opposite of the papers' profitability premium; `gross_profitability` alone is positive but small (+0.0065, +0.0109). These are two different measures and say different things (registration, section 8).

### 5.1 Spread and top excess, gross and net

Quartile top-minus-bottom spread and top-quartile excess over the universe mean, in % over the horizon (EWC t), then net of costs. US_broad, sector ranking. Spread is the lab's top quartile of the signal's own score minus its bottom quartile.

**h = 1, GPA arms:**

| Series | n names (median) | IC | spread % | spread net % | top excess % | top excess net % |
|---|---|---|---|---|---|---|
| `earnings_yield` | 568 | 0.0053 (0.73) | -0.48 (-2.0) | -0.51 | 0.02 (0.2) | 0.00 |
| `gross_profitability` | 400 | 0.0065 (0.78) | 0.00 (0.0) | -0.01 | 0.07 (0.6) | 0.06 |
| `ey_gpa_restricted` | 353 | 0.0014 (0.17) | -0.49 (-1.8) | -0.52 | 0.03 (0.3) | 0.01 |
| `ey_gpa_conditional` | 176 | 0.0076 (1.02) | -0.44 (-1.6) | -0.48 | 0.03 (0.3) | 0.02 |
| `ey_gpa_rank_sum` | 349 | 0.0051 (0.68) | -0.26 (-1.1) | -0.28 | -0.06 (-0.6) | -0.07 |
| | | | | | | |
| `book_to_market` | 528 | 0.0082 (1.12) | 0.27 (1.3) | 0.25 | 0.25 (2.2) | 0.24 |
| `gross_profitability` | 400 | 0.0065 (0.78) | 0.00 (0.0) | -0.01 | 0.07 (0.6) | 0.06 |
| `btm_gpa_restricted` | 329 | 0.0000 (0.00) | 0.10 (0.5) | 0.08 | 0.15 (1.3) | 0.14 |
| `btm_gpa_conditional` | 164 | 0.0110 (1.46) | 0.16 (0.9) | 0.14 | 0.22 (2.2) | 0.20 |
| `btm_gpa_rank_sum` | 325 | 0.0067 (1.06) | 0.09 (0.4) | 0.07 | 0.16 (1.7) | 0.15 |
| | | | | | | |
| `ebit_ev_yield` | 366 | 0.0102 (1.26) | -0.26 (-1.2) | -0.29 | 0.09 (1.0) | 0.08 |
| `gross_profitability` | 400 | 0.0065 (0.78) | 0.00 (0.0) | -0.01 | 0.07 (0.6) | 0.06 |
| `ebitev_gpa_restricted` | 273 | 0.0058 (0.70) | -0.41 (-1.5) | -0.44 | 0.05 (0.5) | 0.03 |
| `ebitev_gpa_conditional` | 137 | 0.0090 (1.09) | -0.31 (-1.0) | -0.35 | 0.04 (0.5) | 0.03 |
| `ebitev_gpa_rank_sum` | 269 | 0.0044 (0.64) | -0.29 (-1.4) | -0.32 | -0.07 (-0.8) | -0.09 |
| | | | | | | |

**h = 12, GPA arms:**

| Series | n names (median) | IC | spread % | spread net % | top excess % | top excess net % |
|---|---|---|---|---|---|---|
| `earnings_yield` | 559 | 0.0114 (0.48) | -9.31 (-2.6) | -9.47 | -0.38 (-0.3) | -0.46 |
| `gross_profitability` | 378 | 0.0109 (0.38) | -2.41 (-0.5) | -2.50 | -0.10 (-0.0) | -0.15 |
| `ey_gpa_restricted` | 333 | 0.0047 (0.20) | -9.51 (-2.2) | -9.67 | -0.14 (-0.1) | -0.22 |
| `ey_gpa_conditional` | 169 | 0.0111 (0.49) | -9.80 (-1.8) | -9.97 | -0.16 (-0.1) | -0.25 |
| `ey_gpa_rank_sum` | 331 | 0.0145 (0.69) | -6.19 (-1.6) | -6.34 | -1.50 (-1.3) | -1.57 |
| | | | | | | |
| `book_to_market` | 525 | 0.0365 (1.31) | 4.77 (1.5) | 4.68 | 3.97 (2.1) | 3.92 |
| `gross_profitability` | 378 | 0.0109 (0.38) | -2.41 (-0.5) | -2.50 | -0.10 (-0.0) | -0.15 |
| `btm_gpa_restricted` | 313 | 0.0161 (0.62) | 4.42 (1.5) | 4.33 | 3.60 (2.0) | 3.55 |
| `btm_gpa_conditional` | 157 | 0.0613 (2.28) | 5.94 (2.3) | 5.81 | 4.63 (3.0) | 4.56 |
| `btm_gpa_rank_sum` | 310 | 0.0317 (1.42) | 1.83 (0.6) | 1.71 | 2.47 (1.7) | 2.41 |
| | | | | | | |
| `ebit_ev_yield` | 361 | 0.0295 (1.13) | -3.72 (-1.4) | -3.88 | 1.22 (1.1) | 1.15 |
| `gross_profitability` | 378 | 0.0109 (0.38) | -2.41 (-0.5) | -2.50 | -0.10 (-0.0) | -0.15 |
| `ebitev_gpa_restricted` | 264 | 0.0289 (1.08) | -4.83 (-1.4) | -4.99 | 1.15 (0.9) | 1.08 |
| `ebitev_gpa_conditional` | 132 | 0.0550 (2.03) | 0.29 (0.1) | 0.11 | 2.44 (2.3) | 2.36 |
| `ebitev_gpa_rank_sum` | 260 | 0.0171 (0.73) | -4.07 (-1.2) | -4.22 | -0.46 (-0.4) | -0.53 |
| | | | | | | |

**h = 1, ROIC arms:**

| Series | n names (median) | IC | spread % | spread net % | top excess % | top excess net % |
|---|---|---|---|---|---|---|
| `earnings_yield` | 568 | 0.0053 (0.73) | -0.48 (-2.0) | -0.51 | 0.02 (0.2) | 0.00 |
| `roic_pretax_mean` | 409 | -0.0043 (-0.59) | -0.65 (-2.7) | -0.66 | -0.20 (-2.5) | -0.20 |
| `ey_roic_restricted` | 362 | 0.0096 (1.31) | -0.28 (-1.2) | -0.31 | 0.06 (0.6) | 0.04 |
| `ey_roic_conditional` | 185 | 0.0161 (1.78) | 0.38 (1.6) | 0.35 | 0.29 (2.3) | 0.27 |
| `ey_roic_rank_sum` | 362 | 0.0042 (0.57) | -0.37 (-1.6) | -0.40 | -0.02 (-0.2) | -0.03 |
| | | | | | | |
| `book_to_market` | 528 | 0.0082 (1.12) | 0.27 (1.3) | 0.25 | 0.25 (2.2) | 0.24 |
| `roic_pretax_mean` | 409 | -0.0043 (-0.59) | -0.65 (-2.7) | -0.66 | -0.20 (-2.5) | -0.20 |
| `btm_roic_restricted` | 340 | 0.0032 (0.43) | 0.18 (1.0) | 0.16 | 0.19 (1.5) | 0.18 |
| `btm_roic_conditional` | 172 | 0.0048 (0.64) | 0.13 (0.7) | 0.11 | 0.18 (1.5) | 0.17 |
| `btm_roic_rank_sum` | 340 | 0.0001 (0.01) | -0.19 (-0.8) | -0.21 | 0.03 (0.3) | 0.01 |
| | | | | | | |
| `ebit_ev_yield` | 366 | 0.0102 (1.26) | -0.26 (-1.2) | -0.29 | 0.09 (1.0) | 0.08 |
| `roic_pretax_mean` | 409 | -0.0043 (-0.59) | -0.65 (-2.7) | -0.66 | -0.20 (-2.5) | -0.20 |
| `ebitev_roic_restricted` | 362 | 0.0110 (1.39) | -0.23 (-1.0) | -0.26 | 0.11 (1.1) | 0.09 |
| `ebitev_roic_conditional` | 184 | 0.0207 (2.06) | 0.39 (1.9) | 0.35 | 0.29 (2.6) | 0.27 |
| `ebitev_roic_rank_sum` | 362 | 0.0042 (0.51) | -0.42 (-1.7) | -0.44 | -0.04 (-0.4) | -0.06 |
| | | | | | | |

**h = 12, ROIC arms:**

| Series | n names (median) | IC | spread % | spread net % | top excess % | top excess net % |
|---|---|---|---|---|---|---|
| `earnings_yield` | 559 | 0.0114 (0.48) | -9.31 (-2.6) | -9.47 | -0.38 (-0.3) | -0.46 |
| `roic_pretax_mean` | 406 | -0.0313 (-1.60) | -11.03 (-2.8) | -11.09 | -3.35 (-2.6) | -3.38 |
| `ey_roic_restricted` | 362 | 0.0164 (0.69) | -6.09 (-1.9) | -6.27 | 0.26 (0.2) | 0.18 |
| `ey_roic_conditional` | 184 | 0.0473 (1.70) | 3.91 (1.6) | 3.73 | 3.29 (2.7) | 3.20 |
| `ey_roic_rank_sum` | 362 | -0.0040 (-0.20) | -7.57 (-2.2) | -7.71 | -0.78 (-0.7) | -0.84 |
| | | | | | | |
| `book_to_market` | 525 | 0.0365 (1.31) | 4.77 (1.5) | 4.68 | 3.97 (2.1) | 3.92 |
| `roic_pretax_mean` | 406 | -0.0313 (-1.60) | -11.03 (-2.8) | -11.09 | -3.35 (-2.6) | -3.38 |
| `btm_roic_restricted` | 339 | 0.0241 (1.02) | 3.79 (1.5) | 3.70 | 3.60 (2.0) | 3.55 |
| `btm_roic_conditional` | 172 | 0.0279 (1.06) | 3.67 (1.4) | 3.55 | 3.34 (2.0) | 3.28 |
| `btm_roic_rank_sum` | 339 | -0.0020 (-0.08) | -2.57 (-1.0) | -2.68 | 0.50 (0.5) | 0.44 |
| | | | | | | |
| `ebit_ev_yield` | 361 | 0.0295 (1.13) | -3.72 (-1.4) | -3.88 | 1.22 (1.1) | 1.15 |
| `roic_pretax_mean` | 406 | -0.0313 (-1.60) | -11.03 (-2.8) | -11.09 | -3.35 (-2.6) | -3.38 |
| `ebitev_roic_restricted` | 358 | 0.0304 (1.16) | -3.59 (-1.3) | -3.75 | 1.23 (1.1) | 1.16 |
| `ebitev_roic_conditional` | 181 | 0.0786 (2.50) | 5.56 (2.5) | 5.39 | 3.78 (3.5) | 3.70 |
| `ebitev_roic_rank_sum` | 358 | 0.0018 (0.08) | -6.04 (-2.1) | -6.16 | -0.65 (-0.6) | -0.71 |
| | | | | | | |

- **Costs do not change any reading.** At the lab's 10 bps each way the net figures are within about 0.03 percentage points of the gross at h = 1 and 0.2 at h = 12 in every row shown (the signals turn over slowly), so the net columns tell the same story as the gross ones.
- **GPA arms: no tradable edge.** The top-quartile excess of the GPA arms is about zero (-0.07 to +0.22 % at h = 1; the `book_to_market` arms are the positive ones, +0.15 to +0.22 %, t 1.3 to 2.2, as the plain signal's +0.25 %, t 2.2) and the spreads of the earnings-based arms are negative (-0.26 to -0.49 % at h = 1) as for the plain signals: the bottom quartile, the most expensive names, still did best. `ey_gpa_rank_sum` has the least negative spread (-0.26 %, t -1.1; against -0.49 for `restricted`), the paired difference is +0.24 % (t 1.5).
- **ROIC arms: `conditional` fixes the sign of the spread.** `ey_roic_conditional` spread +0.38 % (t 1.6) at h = 1 and +3.91 % (t 1.6) at h = 12, against -0.28 % and -6.09 % for `ey_roic_restricted`; the paired differences are +0.66 % (t 3.2) and +10.01 % (t 2.6), top excess +0.24 % (t 3.4) and +3.03 % (t 2.7). `ebitev_roic_conditional` is the same (+5.56 %, t 2.5 at h = 12; top excess +3.78 %, t 3.5, net +3.70 %). These are the largest paired spread differences of the run, **exploratory**: unadjusted p below 0.025, among the report's 432 difference rows (18 differences x 4 horizons x 2 rankings x 3 markets); not a result.

## 6. EXPLORATORY: paired differences (all 9 value x profitability pairs)

Differences are paired per date (a minus b), US_broad, sector ranking, with the EWC t of the difference series and its unadjusted p. They are outside the lab's multiple-testing family.

**GPA arms** (the first four rows, `ey_gpa_conditional` and `ey_gpa_rank_sum` against `ey_gpa_restricted`, are the confirmatory family):

| a | b | h | n | IC diff (t) | p | spread diff % (t) | top excess diff % (t) | net spread diff % | net top excess diff % |
|---|---|---|---|---|---|---|---|---|---|
| `ey_gpa_conditional` | `ey_gpa_restricted` | 1 | 176 | 0.0062 (1.26) | 0.232 | 0.06 (0.3) | 0.01 (0.1) | 0.05 | 0.00 |
| `ey_gpa_conditional` | `ey_gpa_restricted` | 12 | 165 | 0.0064 (0.56) | 0.584 | -0.29 (-0.1) | -0.03 (-0.0) | -0.30 | -0.03 |
| `ey_gpa_rank_sum` | `ey_gpa_restricted` | 1 | 176 | 0.0037 (0.66) | 0.525 | 0.24 (1.5) | -0.08 (-1.2) | 0.24 | -0.08 |
| `ey_gpa_rank_sum` | `ey_gpa_restricted` | 12 | 165 | 0.0098 (0.52) | 0.610 | 3.32 (1.5) | -1.37 (-1.2) | 3.33 | -1.35 |
| `ey_gpa_rank_sum` | `gross_profitability` | 1 | 176 | -0.0014 (-0.22) | 0.833 | -0.26 (-1.3) | -0.13 (-1.1) | -0.27 | -0.13 |
| `ey_gpa_rank_sum` | `gross_profitability` | 12 | 165 | 0.0036 (0.18) | 0.859 | -3.78 (-1.0) | -1.40 (-0.7) | -3.84 | -1.42 |
| `btm_gpa_conditional` | `btm_gpa_restricted` | 1 | 176 | 0.0110 (2.34) | 0.038 | 0.06 (0.6) | 0.07 (1.1) | 0.06 | 0.06 |
| `btm_gpa_conditional` | `btm_gpa_restricted` | 12 | 165 | 0.0453 (3.06) | 0.010 | 1.52 (0.9) | 1.04 (0.9) | 1.48 | 1.01 |
| `btm_gpa_rank_sum` | `btm_gpa_restricted` | 1 | 176 | 0.0067 (1.04) | 0.321 | -0.01 (-0.0) | 0.02 (0.2) | -0.01 | 0.01 |
| `btm_gpa_rank_sum` | `btm_gpa_restricted` | 12 | 165 | 0.0157 (0.66) | 0.519 | -2.59 (-0.6) | -1.13 (-0.5) | -2.62 | -1.14 |
| `btm_gpa_rank_sum` | `gross_profitability` | 1 | 176 | 0.0002 (0.02) | 0.981 | 0.09 (0.5) | 0.10 (1.0) | 0.08 | 0.09 |
| `btm_gpa_rank_sum` | `gross_profitability` | 12 | 165 | 0.0209 (0.72) | 0.485 | 4.24 (1.4) | 2.57 (1.8) | 4.21 | 2.55 |
| `ebitev_gpa_conditional` | `ebitev_gpa_restricted` | 1 | 176 | 0.0031 (0.58) | 0.576 | 0.10 (0.5) | -0.00 (-0.1) | 0.09 | -0.01 |
| `ebitev_gpa_conditional` | `ebitev_gpa_restricted` | 12 | 165 | 0.0260 (1.74) | 0.108 | 5.12 (1.3) | 1.29 (0.9) | 5.10 | 1.28 |
| `ebitev_gpa_rank_sum` | `ebitev_gpa_restricted` | 1 | 176 | -0.0015 (-0.28) | 0.784 | 0.11 (0.7) | -0.12 (-1.6) | 0.11 | -0.12 |
| `ebitev_gpa_rank_sum` | `ebitev_gpa_restricted` | 12 | 165 | -0.0118 (-0.73) | 0.477 | 0.76 (0.5) | -1.61 (-1.7) | 0.77 | -1.61 |
| `ebitev_gpa_rank_sum` | `gross_profitability` | 1 | 176 | -0.0021 (-0.32) | 0.758 | -0.30 (-1.4) | -0.14 (-1.1) | -0.31 | -0.15 |
| `ebitev_gpa_rank_sum` | `gross_profitability` | 12 | 165 | 0.0062 (0.30) | 0.773 | -1.66 (-0.6) | -0.36 (-0.2) | -1.71 | -0.38 |

**ROIC arms:**

| a | b | h | n | IC diff (t) | p | spread diff % (t) | top excess diff % (t) | net spread diff % | net top excess diff % |
|---|---|---|---|---|---|---|---|---|---|
| `ey_roic_conditional` | `ey_roic_restricted` | 1 | 176 | 0.0065 (1.23) | 0.241 | 0.66 (3.2) | 0.24 (3.4) | 0.66 | 0.23 |
| `ey_roic_conditional` | `ey_roic_restricted` | 12 | 165 | 0.0308 (1.95) | 0.075 | 10.01 (2.6) | 3.03 (2.7) | 10.00 | 3.02 |
| `ey_roic_rank_sum` | `ey_roic_restricted` | 1 | 176 | -0.0054 (-1.43) | 0.177 | -0.09 (-1.1) | -0.07 (-1.2) | -0.08 | -0.07 |
| `ey_roic_rank_sum` | `ey_roic_restricted` | 12 | 165 | -0.0205 (-1.81) | 0.095 | -1.48 (-1.5) | -1.04 (-1.4) | -1.44 | -1.02 |
| `ey_roic_rank_sum` | `roic_pretax_mean` | 1 | 176 | 0.0085 (1.81) | 0.095 | 0.28 (2.4) | 0.18 (2.5) | 0.26 | 0.17 |
| `ey_roic_rank_sum` | `roic_pretax_mean` | 12 | 165 | 0.0273 (1.66) | 0.124 | 3.46 (2.0) | 2.58 (2.6) | 3.38 | 2.54 |
| `btm_roic_conditional` | `btm_roic_restricted` | 1 | 176 | 0.0017 (0.36) | 0.729 | -0.05 (-0.6) | -0.01 (-0.1) | -0.05 | -0.01 |
| `btm_roic_conditional` | `btm_roic_restricted` | 12 | 165 | 0.0038 (0.25) | 0.806 | -0.12 (-0.1) | -0.26 (-0.3) | -0.14 | -0.27 |
| `btm_roic_rank_sum` | `btm_roic_restricted` | 1 | 176 | -0.0031 (-0.53) | 0.604 | -0.37 (-2.2) | -0.16 (-1.6) | -0.38 | -0.17 |
| `btm_roic_rank_sum` | `btm_roic_restricted` | 12 | 165 | -0.0261 (-1.93) | 0.078 | -6.36 (-2.7) | -3.11 (-2.1) | -6.37 | -3.11 |
| `btm_roic_rank_sum` | `roic_pretax_mean` | 1 | 176 | 0.0043 (0.58) | 0.574 | 0.46 (2.0) | 0.23 (2.4) | 0.44 | 0.22 |
| `btm_roic_rank_sum` | `roic_pretax_mean` | 12 | 165 | 0.0293 (1.25) | 0.236 | 8.46 (2.2) | 3.85 (2.6) | 8.42 | 3.83 |
| `ebitev_roic_conditional` | `ebitev_roic_restricted` | 1 | 176 | 0.0097 (1.61) | 0.132 | 0.61 (3.2) | 0.18 (3.3) | 0.60 | 0.18 |
| `ebitev_roic_conditional` | `ebitev_roic_restricted` | 12 | 165 | 0.0482 (3.17) | 0.008 | 9.15 (3.2) | 2.55 (3.1) | 9.14 | 2.54 |
| `ebitev_roic_rank_sum` | `ebitev_roic_restricted` | 1 | 176 | -0.0069 (-1.90) | 0.081 | -0.19 (-2.7) | -0.15 (-3.6) | -0.18 | -0.15 |
| `ebitev_roic_rank_sum` | `ebitev_roic_restricted` | 12 | 165 | -0.0286 (-2.31) | 0.039 | -2.45 (-2.1) | -1.88 (-3.0) | -2.41 | -1.87 |
| `ebitev_roic_rank_sum` | `roic_pretax_mean` | 1 | 176 | 0.0084 (1.83) | 0.093 | 0.23 (1.9) | 0.15 (1.9) | 0.21 | 0.14 |
| `ebitev_roic_rank_sum` | `roic_pretax_mean` | 12 | 165 | 0.0331 (2.26) | 0.043 | 4.99 (1.9) | 2.70 (2.3) | 4.93 | 2.67 |

- `conditional - restricted` is positive in every GPA cell and every ROIC cell (IC): 12 of 12 for the two measures at both horizons. The largest: `ebitev_roic_conditional` +0.0482 (t 3.17, p 0.008) and `btm_gpa_conditional` +0.0453 (t 3.06, p 0.010) at h = 12. **Of the 24 differences against `restricted` (three value signals x two measures x `conditional` / `rank_sum` x two horizons), four have p < 0.05 unadjusted (`btm_gpa_conditional` at h = 1 and 12, `ebitev_roic_conditional` at h = 12, and the negative `ebitev_roic_rank_sum` at h = 12); about one would be expected by chance.** None is adjusted for anything: they cannot be the family. They motivate a follow-up if one is wanted, not a conclusion.
- **`rank_sum` against `restricted`.** `rank_sum - restricted` is negative or insignificant for the ROIC arms and the GPA arms alike: averaging the two percentiles mixes in the profitability signal's own (here weak or negative) ordering, which is why `rank_sum - profitability alone` is positive for ROIC (+0.0043 to +0.0331) and about zero for GPA (-0.0021 to +0.0209): rank_sum is not better than **value** alone but is better than a negative-IC profitability signal alone.
- **Market ranking** (exploratory): the same pattern; `btm_gpa_conditional - restricted` +0.0080 (t 2.20, p 0.048) at h = 1, `ebitev_gpa_conditional - restricted` +0.0348 (t 2.44, p 0.031) at h = 12; the confirmatory-shaped `ey_gpa_*` differences are +0.0006 to +0.0120 (t 0.16 to 0.71).
- **GB and DE** (exploratory appendix, nu = 4, 43 and 32 dates, restatement-biased; no verdict). `ey_gpa_conditional - ey_gpa_restricted` (sector): GB +0.0101 (h = 1, t 0.47) and +0.0294 (h = 12, t 0.45); DE -0.0039 (t -0.19) and +0.0115 (t 0.22). `ey_gpa_rank_sum - ey_gpa_restricted`: GB **-0.0318 (t -6.27, p 0.003; h = 12 -0.0834, t -5.02)**, DE +0.0114 and +0.0113. The GB rank-sum IC falls because `gross_profitability` alone has a strongly **negative** IC there (-0.0348, t -2.05 at h = 1; -0.1239, t -3.26 at h = 12) while `earnings_yield` is positive; the opposite sign to the US and the opposite of the literature, over 3 to 4 independent years. Nothing is concluded; the t values are high and the p-values are not (nu 4), as in TASK-286.

## 7. Verdict

Rule (registration, section 7), US_broad only (GB and DE give no verdict, user ruling 2026-12-22):

| Cell | Verdict |
|---|---|
| `ey_gpa_conditional - ey_gpa_restricted`, h = 1 | **Not shown at this power** (+0.0062, Holm-adjusted p 0.929) |
| `ey_gpa_conditional - ey_gpa_restricted`, h = 12 | **Not shown at this power** (+0.0064, adjusted p 1.000) |
| `ey_gpa_rank_sum - ey_gpa_restricted`, h = 1 | **Not shown at this power** (+0.0037, adjusted p 1.000) |
| `ey_gpa_rank_sum - ey_gpa_restricted`, h = 12 | **Not shown at this power** (+0.0098, adjusted p 1.000) |

**Conditioning improves value: not shown at this power.** The sign is positive in all four cells and the estimates (+0.004 to +0.010) lie inside the registered range, but they are not distinguishable from zero (t 0.5 to 1.3), and the test could only see differences of about 0.02 (h = 1) or 0.04 to 0.07 (h = 12), and none was near. The answer to the task's question (should profitability shape how value enters the blend?) is: **no change is supported by this run**, and none is ruled out. This task changes no config.

What the exploratory cells add, labelled as such: `conditional` beats `restricted` in 12 of 12 US sector IC cells (not every comparison between the arms: `ey_gpa_rank_sum` has the higher IC than `ey_gpa_conditional` at h = 12, sector 0.0145 against 0.0111, and in the market ranking at h = 1 and 12); the strongest cells use the live blend's `roic_pretax_mean` rather than gross profitability (with a negative profitability IC of its own in this panel), and for gross profitability the improvement over plain value is small once `restricted`'s loss is accounted for (section 5). A follow-up that wants to test this properly would need a longer or larger panel (for example the 207 yfinance-only names are excluded here; a longer point-in-time history is the thing that would change the power), a registered hypothesis for `conditional` with `roic_pretax_mean` (the single most promising exploratory cell: `ebitev_roic_conditional`, h = 12, +0.0482, t 3.17, unadjusted p 0.008), and it would have to survive Holm over its own family. Not proposed as a task by this note; the coordinator decides.

## 8. Pointer for TASK-293: loss-makers (exploratory)

The TASK-286 finding was that the most expensive names (earnings-yield bottom quartile, loss-makers among them) did best, giving a negative spread with a positive IC (`value-lab-run.md`, section 5). What the arms say, exploratory only:

- Restricting to names that hold gross profit does not remove it: `ey_gpa_restricted` bottom quartile returned 2.21 % (h = 1) and 32.15 % (h = 12) against 1.72 % and 22.65 % for the top; `ey_gpa_conditional` is the same (bottom 2.17 % and 32.65 %), so conditioning on **gross** profitability does not remove the expensive-winner tail; that is consistent with loss-makers that earn a positive gross profit (large gross margin, negative earnings), which this run did not check name by name.
- Conditioning on **ROIC** does: `ey_roic_conditional` bottom quartile 1.32 % (h = 1) and 17.19 % (h = 12) against top 1.70 % and 21.10 %; `ey_roic_restricted` has 1.91 % and 27.08 % (bottom above top). The loss-maker tail sits in the lower half of ROIC, and removing it gives the positive spread and top excess of section 5.1. A screen that wants value without the expensive-winner tail should look at an ROIC (or earnings-quality) condition, not at gross profitability alone. This is a pointer, not a test: one panel, 2012-2026, current listings (survivorship sign unknown), no multiple-testing adjustment.

## 9. For the follow-up tasks

1. No cell passes Holm. Do not change `runs/mvp*.yaml`, a blend weight or an evidence row from this run.
2. The only data that could change the answer is more power: a longer point-in-time history, or all markets with a gross-profit field that goes back further.
3. If a follow-up is wanted, `ebitev_roic_conditional` and `ey_roic_conditional` (value among the upper half of ROIC) are the exploratory cells with the largest, most consistent paired improvement; register them before any run.
