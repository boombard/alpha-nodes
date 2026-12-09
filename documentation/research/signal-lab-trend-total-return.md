# Signal lab: Trend components on a total-return basis (TASK-141)

- **Date:** 2026-12-09
- **Command:** `uv run alpha-nodes lab runs/lab_trend_tr.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph --offline`
- **Config:** `runs/lab_trend_tr.yaml` (GB and DE screens, US pinned 99; settings and costs as `runs/m9_lab.yaml`)
- **Report:** `/Users/guy/projects/alpha-nodes/.lensgraph/lab/lab_trend_tr-20261209T013730Z.json`
- **Coverage:** GB 343 of 345 members with prices, US 97 of 99, DE 203 of 203. The 2 GB and 2 US
  exclusions are `not stored (offline)`; no online run was made. Universes are current listings only
  (survivorship-biased), as in every lab report.

Question: `pct_above_ma_200` and `ma_slope_200_20` read the split-adjusted close (as the `Trend` node does),
while every other price signal reads the total-return (TR) index, so a dividend payer's trend reads lower
than its momentum (price-behaviour.md, section 4). Do the two components' results change on a TR basis?
Twin signals `*_tr` use the same kernels and windows on `tr_index` (lab only).

## 1. Price vs TR: IC and top-minus-bottom spread (market ranking)

IC is the mean per-date rank IC; spread is the top-minus-bottom quartile forward return in %; both with
Newey-West t in brackets. Each cell reads "price / TR". `mom_12_1` is the reference.

### GB

| signal | h | all IC | all spread | pre_2009 IC | pre_2009 spread | post_2009 IC | post_2009 spread |
|---|---|---|---|---|---|---|---|
| pct_above_ma_200 | 3m | 0.039 (3.12) / 0.038 (3.03) | -0.23 (-0.24) / -0.33 (-0.34) | 0.057 (2.90) / 0.055 (2.83) | -0.28 (-0.16) / -0.41 (-0.23) | 0.026 (1.55) / 0.025 (1.50) | -0.19 (-0.18) / -0.27 (-0.25) |
| pct_above_ma_200 | 12m | 0.072 (3.38) / 0.075 (3.47) | 0.75 (0.27) / 0.42 (0.14) | 0.087 (2.44) / 0.091 (2.51) | -2.76 (-0.58) / -3.13 (-0.62) | 0.060 (2.66) / 0.062 (2.73) | 3.67 (1.50) / 3.36 (1.37) |
| ma_slope_200_20 | 3m | 0.054 (3.54) / 0.056 (3.67) | 0.64 (0.61) / 0.51 (0.47) | 0.081 (3.64) / 0.083 (3.73) | 1.44 (0.82) / 1.33 (0.75) | 0.032 (1.61) / 0.034 (1.71) | 0.00 (0.00) / -0.15 (-0.12) |
| ma_slope_200_20 | 12m | 0.069 (2.81) / 0.073 (2.92) | 1.09 (0.33) / 0.69 (0.21) | 0.083 (2.04) / 0.088 (2.14) | -1.79 (-0.30) / -2.18 (-0.36) | 0.058 (2.10) / 0.060 (2.19) | 3.48 (1.22) / 3.08 (1.05) |
| mom_12_1 (ref) | 3m | 0.058 (3.69) | 0.62 (0.58) | 0.087 (3.81) | 1.27 (0.72) | 0.035 (1.70) | 0.11 (0.09) |
| mom_12_1 (ref) | 12m | 0.065 (2.57) | -0.39 (-0.11) | 0.074 (1.80) | -4.08 (-0.67) | 0.058 (1.97) | 2.68 (0.87) |

### US (pinned 99)

| signal | h | all IC | all spread | pre_2009 IC | pre_2009 spread | post_2009 IC | post_2009 spread |
|---|---|---|---|---|---|---|---|
| pct_above_ma_200 | 3m | -0.003 (-0.21) / -0.004 (-0.32) | 0.06 (0.08) / 0.07 (0.10) | -0.002 (-0.12) / -0.003 (-0.17) | 0.48 (0.46) / 0.51 (0.49) | -0.003 (-0.18) / -0.005 (-0.27) | -0.28 (-0.32) / -0.29 (-0.32) |
| pct_above_ma_200 | 12m | 0.021 (0.86) / 0.019 (0.78) | 1.00 (0.42) / 1.07 (0.44) | 0.033 (0.83) / 0.033 (0.84) | 2.61 (0.68) / 3.16 (0.77) | 0.011 (0.40) / 0.007 (0.26) | -0.34 (-0.14) / -0.66 (-0.27) |
| ma_slope_200_20 | 3m | 0.025 (1.55) / 0.023 (1.48) | 0.85 (1.11) / 0.78 (1.01) | 0.040 (1.72) / 0.040 (1.73) | 2.04 (1.74) / 1.92 (1.63) | 0.012 (0.57) / 0.010 (0.47) | -0.09 (-0.09) / -0.13 (-0.13) |
| ma_slope_200_20 | 12m | 0.022 (0.81) / 0.020 (0.71) | 0.65 (0.24) / 0.10 (0.04) | 0.039 (0.88) / 0.038 (0.86) | 3.25 (0.72) / 2.59 (0.57) | 0.008 (0.26) / 0.004 (0.14) | -1.52 (-0.54) / -1.97 (-0.68) |
| mom_12_1 (ref) | 3m | 0.019 (1.10) | 0.58 (0.72) | 0.042 (1.77) | 1.97 (1.70) | 0.000 (0.00) | -0.53 (-0.50) |
| mom_12_1 (ref) | 12m | 0.016 (0.59) | -0.81 (-0.32) | 0.033 (0.75) | 1.66 (0.43) | 0.003 (0.08) | -2.86 (-0.96) |

### DE

| signal | h | all IC | all spread | pre_2009 IC | pre_2009 spread | post_2009 IC | post_2009 spread |
|---|---|---|---|---|---|---|---|
| pct_above_ma_200 | 3m | 0.063 (4.75) / 0.063 (4.65) | 1.03 (0.70) / 0.98 (0.66) | 0.098 (4.46) / 0.101 (4.49) | 4.11 (3.18) / 4.19 (3.18) | 0.044 (2.75) / 0.042 (2.62) | -0.67 (-0.32) / -0.80 (-0.38) |
| pct_above_ma_200 | 12m | 0.092 (3.77) / 0.093 (3.78) | 3.35 (0.93) / 3.04 (0.83) | 0.126 (2.65) / 0.131 (2.74) | 6.68 (1.46) / 6.89 (1.50) | 0.072 (3.33) / 0.071 (3.29) | 1.42 (0.33) / 0.80 (0.18) |
| ma_slope_200_20 | 3m | 0.075 (4.64) / 0.076 (4.67) | 1.15 (0.73) / 1.10 (0.70) | 0.116 (4.18) / 0.118 (4.26) | 4.33 (2.95) / 4.20 (2.86) | 0.053 (2.82) / 0.052 (2.81) | -0.60 (-0.27) / -0.60 (-0.27) |
| ma_slope_200_20 | 12m | 0.090 (3.23) / 0.092 (3.30) | 5.26 (2.01) / 5.35 (2.04) | 0.122 (2.21) / 0.128 (2.31) | 4.62 (0.86) / 4.80 (0.89) | 0.071 (2.72) / 0.072 (2.74) | 5.62 (2.02) / 5.67 (2.02) |
| mom_12_1 (ref) | 3m | 0.069 (3.94) | 0.58 (0.36) | 0.117 (3.79) | 3.46 (2.02) | 0.043 (2.21) | -0.98 (-0.44) |
| mom_12_1 (ref) | 12m | 0.079 (2.77) | 3.89 (1.33) | 0.107 (1.91) | 2.27 (0.42) | 0.062 (2.28) | 4.82 (1.47) |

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
0.004). The NW t values barely move in any of them (for example DE pre-2009 12m: 2.65 to 2.74). The direction is
mixed (TR slightly better in GB and DE IC, slightly worse in US; TR spreads mostly a little lower in GB), and
none of it is significant. Where the components were strong (GB, DE) they stay equally strong; where they were
absent (US) they stay absent. The dividend bias is visible in who switches (high-yield names move up) but is too
thin to change the evidence.

Caveats: current-listing universes; a dividend-yield proxy that includes the data-quality flags
(`dividend_yield_gt_25pct` and `_lt_0.02pct` suspect bars in the coverage); the 12m rows have heavy overlap, so
their NW t values are the ones to read.

## 4. Decision for the `Trend` node (the user's, replacing the earlier proposal)

By convention, the `Trend` node and the dossier price chart use the total-return index instead of the close,
for consistency with `Momentum`. This study shows the choice is immaterial for the evidence: rank correlation
0.99 or higher between the bases, 95% or more of the top quartile unchanged, and IC and spread differences small
against their standard errors. The decision therefore rests on design grounds, not on the numbers. The lab keeps
both the close-based signals and the `_tr` twins; the `_tr` ones now match the node (TASK-141).
