# Signal lab: Trend components on a total-return basis (TASK-141; re-read TASK-151)

- **Date:** 2026-12-09
- **Re-read (2026-12-09, TASK-151): re-read under EWC / fixed-b / multiple-testing tiers.** The first version quoted the Newey-West t. Section 1 and the verdict now quote the **EWC t** with its tier (`\*` = p < 0.0027, an EWC t of about 3.4 to 4.1 at this run's `nu`, not t 3; `\*\*` = Holm 5 % over the run's family and p < 0.0027; unmarked = exploratory). **Family size N = 2,160** (the 360 rows' IC, spread and top excess, plus every profile point's IC), **D = 690** distinct hypotheses; **0 Holm discoveries of 2,160**, and **40 BHY discoveries (FDR 5 %) of 690**, so the run has no family-wise finding and a shortlist of 40 at the false-discovery view. The run was repeated offline from `runs/lab_trend_tr.yaml`; every IC, spread, turnover and top-excess mean is identical to the first run (same data, no code change in what is computed), only the t, p and tiers are new. Section 2 (rank correlation and overlap, a throwaway computation outside the lab) is unchanged.
- **Command:** `uv run alpha-nodes lab runs/lab_trend_tr.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph --offline`
- **Config:** `runs/lab_trend_tr.yaml` (GB and DE screens, US pinned 99; settings and costs as `runs/m9_lab.yaml`)
- **Report:** `/Users/guy/projects/alpha-nodes/.lensgraph/lab/lab_trend_tr-20261209T084944Z.json` (rerun under the Holm tiers, TASK-161, identical in every value to the TASK-151 report `...T044452Z.json`, no cell changed tier; the first run's was `...T013730Z.json`)
- **Coverage:** GB 343 of 345 members with prices, US 97 of 99, DE 203 of 203. The 2 GB and 2 US
  exclusions are `not stored (offline)`; no online run was made. Universes are current listings only
  (survivorship-biased), as in every lab report.

Question: `pct_above_ma_200` and `ma_slope_200_20` read the split-adjusted close (as the `Trend` node does),
while every other price signal reads the total-return (TR) index, so a dividend payer's trend reads lower
than its momentum (price-behaviour.md, section 4). Do the two components' results change on a TR basis?
Twin signals `*_tr` use the same kernels and windows on `tr_index` (lab only).

## 1. Price vs TR: IC and top-minus-bottom spread (market ranking)

IC is the mean per-date rank IC; spread is the top-minus-bottom quartile forward return in %; both with the
EWC t in brackets and the tier marker (none is `\*\*`; unmarked = exploratory). Each cell reads "price / TR". `mom_12_1` is the reference (N = 2,160, D = 690).

### GB

| signal | h | all IC | all spread | pre_2009 IC | pre_2009 spread | post_2009 IC | post_2009 spread |
|---|---|---|---|---|---|---|---|
| pct_above_ma_200 | 3m | 0.039 (4.11)\* / 0.038 (3.91)\* | -0.23 (-0.32) / -0.33 (-0.44) | 0.057 (3.56) / 0.055 (3.35) | -0.28 (-0.21) / -0.41 (-0.30) | 0.026 (1.29) / 0.025 (1.25) | -0.19 (-0.12) / -0.27 (-0.17) |
| pct_above_ma_200 | 12m | 0.072 (3.15) / 0.075 (3.22) | 0.75 (0.26) / 0.42 (0.14) | 0.087 (2.23) / 0.091 (2.29) | -2.76 (-0.52) / -3.13 (-0.55) | 0.060 (2.71) / 0.062 (2.76) | 3.67 (1.39) / 3.36 (1.27) |
| ma_slope_200_20 | 3m | 0.054 (3.92)\* / 0.056 (4.01)\* | 0.64 (0.75) / 0.51 (0.58) | 0.081 (3.70) / 0.083 (3.67) | 1.44 (0.86) / 1.33 (0.81) | 0.032 (1.26) / 0.034 (1.34) | 0.00 (0.00) / -0.15 (-0.08) |
| ma_slope_200_20 | 12m | 0.069 (2.57) / 0.073 (2.67) | 1.09 (0.31) / 0.69 (0.20) | 0.083 (1.85) / 0.088 (1.94) | -1.79 (-0.25) / -2.18 (-0.31) | 0.058 (2.06) / 0.060 (2.13) | 3.48 (1.15) / 3.08 (0.96) |
| mom_12_1 (ref) | 3m | 0.058 (3.85)\* | 0.62 (0.66) | 0.087 (3.45) | 1.27 (0.71) | 0.035 (1.34) | 0.11 (0.06) |
| mom_12_1 (ref) | 12m | 0.065 (2.34) | -0.39 (-0.11) | 0.074 (1.63) | -4.08 (-0.59) | 0.058 (1.85) | 2.68 (0.79) |

### US (pinned 99)

| signal | h | all IC | all spread | pre_2009 IC | pre_2009 spread | post_2009 IC | post_2009 spread |
|---|---|---|---|---|---|---|---|
| pct_above_ma_200 | 3m | -0.003 (-0.23) / -0.004 (-0.36) | 0.06 (0.09) / 0.07 (0.11) | -0.002 (-0.12) / -0.003 (-0.17) | 0.48 (0.45) / 0.51 (0.48) | -0.003 (-0.15) / -0.005 (-0.24) | -0.28 (-0.23) / -0.29 (-0.24) |
| pct_above_ma_200 | 12m | 0.021 (0.70) / 0.019 (0.65) | 1.00 (0.36) / 1.07 (0.37) | 0.033 (0.66) / 0.033 (0.67) | 2.61 (0.55) / 3.16 (0.63) | 0.011 (0.36) / 0.007 (0.23) | -0.34 (-0.12) / -0.66 (-0.23) |
| ma_slope_200_20 | 3m | 0.025 (1.80) / 0.023 (1.75) | 0.85 (1.22) / 0.78 (1.13) | 0.040 (1.48) / 0.040 (1.48) | 2.04 (1.44) / 1.92 (1.38) | 0.012 (0.53) / 0.010 (0.44) | -0.09 (-0.07) / -0.13 (-0.10) |
| ma_slope_200_20 | 12m | 0.022 (0.67) / 0.020 (0.60) | 0.65 (0.21) / 0.10 (0.03) | 0.039 (0.71) / 0.038 (0.69) | 3.25 (0.61) / 2.59 (0.48) | 0.008 (0.22) / 0.004 (0.12) | -1.52 (-0.44) / -1.97 (-0.55) |
| mom_12_1 (ref) | 3m | 0.019 (1.23) | 0.58 (0.83) | 0.042 (1.51) | 1.97 (1.47) | 0.000 (0.00) | -0.53 (-0.43) |
| mom_12_1 (ref) | 12m | 0.016 (0.50) | -0.81 (-0.29) | 0.033 (0.60) | 1.66 (0.37) | 0.003 (0.07) | -2.86 (-0.77) |

### DE

| signal | h | all IC | all spread | pre_2009 IC | pre_2009 spread | post_2009 IC | post_2009 spread |
|---|---|---|---|---|---|---|---|
| pct_above_ma_200 | 3m | 0.063 (4.33)\* / 0.063 (4.17)\* | 1.03 (0.55) / 0.98 (0.52) | 0.098 (4.47)\* / 0.101 (4.48)\* | 4.11 (4.27)\* / 4.19 (4.32)\* | 0.044 (2.22) / 0.042 (2.08) | -0.67 (-0.25) / -0.80 (-0.29) |
| pct_above_ma_200 | 12m | 0.092 (3.86)\* / 0.093 (3.81)\* | 3.35 (0.86) / 3.04 (0.77) | 0.126 (2.09) / 0.131 (2.16) | 6.68 (1.12) / 6.89 (1.15) | 0.072 (3.34) / 0.071 (3.21) | 1.42 (0.26) / 0.80 (0.14) |
| ma_slope_200_20 | 3m | 0.075 (5.09)\* / 0.076 (4.95)\* | 1.15 (0.57) / 1.10 (0.54) | 0.116 (3.73) / 0.118 (3.82) | 4.33 (3.27) / 4.20 (3.07) | 0.053 (2.15) / 0.052 (2.11) | -0.60 (-0.20) / -0.60 (-0.20) |
| ma_slope_200_20 | 12m | 0.090 (3.46) / 0.092 (3.50)\* | 5.26 (2.30) / 5.35 (2.34) | 0.122 (1.77) / 0.128 (1.84) | 4.62 (0.66) / 4.80 (0.68) | 0.071 (2.56) / 0.072 (2.54) | 5.62 (1.73) / 5.67 (1.73) |
| mom_12_1 (ref) | 3m | 0.069 (4.44)\* | 0.58 (0.30) | 0.117 (3.18) | 3.46 (1.88) | 0.043 (1.70) | -0.98 (-0.34) |
| mom_12_1 (ref) | 12m | 0.079 (2.83) | 3.89 (1.45) | 0.107 (1.54) | 2.27 (0.33) | 0.062 (2.08) | 4.82 (1.25) |

The report also holds 1m and 6m and sector ranking; they show the same pattern.

## 2. Rank correlation and top-quartile shift

Throwaway computation (not committed): load each market's `PricePanel` offline, compute each signal pair with
`compute_signal`, keep names present in both, and on every formation date with at least `min_names` (20) such
names take the Spearman correlation of the two bases (rank, then Pearson). Median over dates. Top-quartile overlap is
the share of the price-basis top quartile (`pct > 0.75` by average rank, market ranking) that is also in the TR top
quartile on that date, median over dates. For the dividend yield of the names that switch, the trailing 12-month
yield is `(tr/close)` over its value 252 bars earlier, minus 1, sampled at the formation date; medians pooled
over all dates for `pct_above_ma_200`.

`min_names` is applied per date, to the names present in both signals; a date below it is dropped from every
median. The date counts below are formation dates that pass it. They need no forward return, so they include the
last month-end(s) that the lab's IC rows drop (an IC row at horizon `h` months has `h` fewer dates, so the
reported IC n is smaller than these counts, 381 for 1m where the count is 382), and they apply the 20-name
threshold to names with both signals rather than to names with signal and forward return. DE has fewer dates (331, 330) than GB and US (presumably because it reaches 20 names with a full window later;
the slope's one-date gap matches its longer warm-up, 200 + 20 - 1 = 219 bars against 200).

| market | signal | dates | median rank corr | median top-quartile overlap |
|---|---|---|---|---|
| GB | pct_above_ma_200 | 382 | 0.994 | 95.2% |
| GB | ma_slope_200_20 | 382 | 0.994 | 95.5% |
| US | pct_above_ma_200 | 382 | 0.996 | 95.8% |
| US | ma_slope_200_20 | 382 | 0.995 | 95.9% |
| DE | pct_above_ma_200 | 331 | 0.996 | 97.1% |
| DE | ma_slope_200_20 | 330 | 0.995 | 95.7% |

By period the correlations are 0.993 to 0.996 and the overlaps 95% to 97% in every cell (pre-2009 and post-2009
alike, no trend).

Who switches: names entering the top quartile on the TR basis have a median trailing-12m dividend yield of 5.8%
(GB), 3.7% (US) and 4.8% (DE), against a market median of 2.7%, 1.9% and 1.8%. The names that leave it yield
1.2%, 0.6% and 0.7%. So the 3 to 5% of top-quartile slots that change hands go to high payers, as the
dividend-bias argument predicts, but the shift is small.

## 3. Verdict

The basis does not matter for these two components in any of the three markets. Ranks agree at 0.99 or higher,
95% or more of the top quartile is unchanged, and the IC and spread differences are small against their standard
errors. For the "all" period the IC moves by at most 0.004 in GB (the TR twin is marginally better at 12m: 0.075
vs 0.072 and 0.073 vs 0.069), 0.003 in DE and 0.003 in US (marginally worse). In subperiods the shifts are
larger, up to about 0.006: the largest TR gains are the pre-2009 12m rows in GB (`ma_slope_200_20` 0.083 to
0.088) and DE (`pct_above_ma_200` 0.126 to 0.131, `ma_slope_200_20` 0.122 to 0.128; also 6m
`ma_slope_200_20` 0.137 to 0.142), and the US post-2009 12m rows lose 0.004 (0.011 to 0.007 and 0.008 to
0.004). **The EWC t values barely move.** Across the 432 price-versus-TR pairs of (IC, spread, top excess)
the largest difference in EWC t is 0.43 (GB `pct_above_ma_200` sector 3m top excess, whole sample, 1.13 to 0.69);
for the table rows the changes are 0.01 to 0.2 (for example DE pre-2009 12m `pct_above_ma_200` IC: price 2.09 to TR 2.16, where the first version had NW t 2.65 to 2.74). **Tiers:** 6 of the 432 pairs differ in tier, all
within a few tenths of the t 3 line (p about 0.002 to 0.004): the TR twin reaches `\*` and the price signal does not
in five (GB `ma_slope_200_20` market 6m whole-sample IC 3.36 to 3.46, sector 6m pre-2009 IC 3.73 to 3.79; DE `pct_above_ma_200` market 3m
pre-2009 top excess 3.96 to 4.36; DE `ma_slope_200_20` market 12m whole-sample IC 3.46 to 3.50 and top excess 3.37 to 3.68);
the reverse holds in one (DE `pct_above_ma_200` market 1m whole-sample IC 3.53 `\*` to 3.37 exploratory). A tier flip across a line at
p = 0.0027 on a t that moves by 0.05 to 0.4 is not evidence of a better signal. The direction is
mixed (TR slightly better in GB and DE IC, slightly worse in US; TR spreads mostly a little lower in GB), and
none of the price-versus-TR differences is significant. Where the components were strong (GB, DE) they stay equally strong
at the tier level (GB `pct_above_ma_200` 3m whole-sample IC 0.039, EWC t 4.11 `\*` / 0.038, 3.91 `\*`; DE pre-2009 3m `pct_above_ma_200` spread 4.11 %, t 4.27 `\*` on the price basis); where they were
absent (US) they stay absent (no US `pct_above_ma_200` or `ma_slope_200_20` IC reaches an EWC t of 2 at 3m). The
dividend bias is visible in who switches (high-yield names move up) but is too thin to change the evidence.

Caveats: current-listing universes; a dividend-yield proxy that includes the data-quality flags
(`dividend_yield_gt_25pct` and `_lt_0.02pct` suspect bars in the coverage); the 12m rows have heavy overlap, so
their EWC t values and tiers are the ones to read (the overlap widens the lag, and EWC reads it with `nu` degrees of freedom).

## 4. Decision for the `Trend` node (the user's, replacing the earlier proposal)

By convention, the `Trend` node and the dossier price chart use the total-return index instead of the close,
for consistency with `Momentum`. This study shows the choice is immaterial for the evidence: rank correlation
0.99 or higher between the bases, 95% or more of the top quartile unchanged, and IC and spread differences small
against their standard errors. The decision therefore rests on design grounds, not on the numbers. The lab keeps
both the close-based signals and the `_tr` twins; the `_tr` ones now match the node (TASK-141).
