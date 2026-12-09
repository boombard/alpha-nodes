# GB cost study: does any momentum spread survive stamp duty?

Date: 2026-12-09. Task: TASK-142 (follow-up 6 of signal-lab-momentum.md, section 7). Method: the signal lab's
holding band (design/finance/evaluation.md, Evaluation, Signal lab, *Band*).

## Setup

- Config: `runs/lab_gb_costs.yaml`: GB as in `runs/m9_lab.yaml` (XLON screen, IG UK broker filter, mcap >= $300m, ADV >= $1m;
  345 members, 343 with prices, 2 not stored), costs 60 bps on buys (50 stamp duty + spread) and 10 bps on sells.
  Signals `mom_12_1`, `mom_6_1`, `pct_above_ma_200`, `ma_slope_200_20`; horizons 3, 6, 12 months; quartiles; formation 1995-01 onward;
  periods `pre_2009` and `post_2009`; `band: {exit_pct: 0.5}`.
- Commands (shared store, offline, ~11 s each):
  - `uv run alpha-nodes lab runs/lab_gb_costs.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph --offline`
  - the same with an uncommitted scratch copy of the config with `exit_pct: 0.25`.
- Reports (JSON): `.lensgraph/lab/lab_gb_costs-20261209T023452Z.json` (exit 0.5), `.lensgraph/lab/lab_gb_costs_025-20261209T023511Z.json` (exit 0.25). These are reruns after the review fixes (turnover counted only on dates with a banded excess and both legs defined); every table cell is identical to the first runs (`...T014059Z`, `...T014109Z`).
- Tables below are the market ranking (sector ranking is in the JSON). All excess figures are percent per horizon, over the
  cross-section mean (equal weight). `(t)` is the Newey-West t of the gross mean. Turnover is the share of the portfolio bought per
  rebalance (top = top quartile; the same share is sold only if the portfolio size is steady, which holds approximately here; banded buys as reported, banded sells enter the net). Net = gross minus the costs of that turnover.
- Break-even (BE): the cost at which net excess is zero, in bps. *Top*: the round-trip cost (buy + sell, one level) that zeroes
  top net, `gross / turnover`. *Banded*: the buy cost (stamp duty plus spread) that zeroes banded net, keeping the sell cost at
  10 bps and the realised sells share. The assumed costs are 70 bps round trip and 60 bps on buys.

## Results, band exit 0.5

| signal | h | period | top excess gross (t) | top net | top turnover | banded gross (t) | banded net | banded buys | BE top RT bps | BE banded buy bps |
|---|---|---|---|---|---|---|---|---|---|---|
| mom_12_1 | 3m | all | 0.94 (2.29) | 0.69 | 0.36 | 0.49 (1.30) | 0.36 | 0.20 | 261 | 242 |
| mom_12_1 | 3m | pre_2009 | 1.13 (1.75) | 0.88 | 0.36 | 0.64 (1.09) | 0.50 | 0.19 | 312 | 321 |
| mom_12_1 | 3m | post_2009 | 0.80 (1.51) | 0.54 | 0.36 | 0.38 (0.78) | 0.24 | 0.20 | 219 | 181 |
| mom_12_1 | 6m | all | 1.42 (1.81) | 1.06 | 0.52 | 0.72 (1.02) | 0.50 | 0.32 | 275 | 214 |
| mom_12_1 | 6m | pre_2009 | 1.30 (1.12) | 0.94 | 0.50 | 0.57 (0.56) | 0.35 | 0.32 | 257 | 170 |
| mom_12_1 | 6m | post_2009 | 1.52 (1.53) | 1.15 | 0.53 | 0.85 (0.93) | 0.62 | 0.33 | 289 | 248 |
| mom_12_1 | 12m | all | 1.96 (1.41) | 1.46 | 0.72 | 1.02 (0.79) | 0.68 | 0.49 | 274 | 198 |
| mom_12_1 | 12m | pre_2009 | 0.44 (0.20) | -0.06 | 0.71 | -0.17 (-0.08) | -0.51 | 0.49 | 61 | -43 |
| mom_12_1 | 12m | post_2009 | 3.23 (2.09) | 2.73 | 0.72 | 2.00 (1.41) | 1.66 | 0.49 | 448 | 399 |
| mom_6_1 | 3m | all | 0.63 (1.88) | 0.24 | 0.56 | 0.43 (1.40) | 0.19 | 0.34 | 113 | 115 |
| mom_6_1 | 3m | pre_2009 | 0.60 (1.01) | 0.21 | 0.57 | 0.54 (1.02) | 0.30 | 0.34 | 106 | 147 |
| mom_6_1 | 3m | post_2009 | 0.66 (1.67) | 0.27 | 0.55 | 0.34 (0.92) | 0.10 | 0.34 | 119 | 90 |
| mom_6_1 | 6m | all | 1.08 (1.71) | 0.57 | 0.72 | 0.78 (1.30) | 0.45 | 0.48 | 150 | 153 |
| mom_6_1 | 6m | pre_2009 | 0.81 (0.83) | 0.31 | 0.72 | 0.75 (0.84) | 0.43 | 0.47 | 113 | 150 |
| mom_6_1 | 6m | post_2009 | 1.30 (1.69) | 0.79 | 0.72 | 0.81 (1.08) | 0.47 | 0.49 | 179 | 156 |
| mom_6_1 | 12m | all | 2.21 (2.05) | 1.70 | 0.73 | 1.69 (1.62) | 1.34 | 0.50 | 304 | 329 |
| mom_6_1 | 12m | pre_2009 | 1.01 (0.61) | 0.51 | 0.72 | 1.09 (0.63) | 0.74 | 0.50 | 140 | 208 |
| mom_6_1 | 12m | post_2009 | 3.20 (2.81) | 2.69 | 0.73 | 2.19 (2.13) | 1.84 | 0.50 | 441 | 430 |
| pct_above_ma_200 | 3m | all | 0.63 (1.66) | 0.29 | 0.48 | 0.42 (1.21) | 0.23 | 0.27 | 132 | 145 |
| pct_above_ma_200 | 3m | pre_2009 | 0.68 (1.05) | 0.34 | 0.48 | 0.59 (1.01) | 0.41 | 0.27 | 141 | 212 |
| pct_above_ma_200 | 3m | post_2009 | 0.59 (1.32) | 0.26 | 0.47 | 0.28 (0.68) | 0.09 | 0.28 | 124 | 93 |
| pct_above_ma_200 | 6m | all | 1.36 (2.01) | 0.91 | 0.64 | 0.92 (1.44) | 0.64 | 0.41 | 212 | 217 |
| pct_above_ma_200 | 6m | pre_2009 | 1.22 (1.18) | 0.78 | 0.64 | 0.90 (0.93) | 0.62 | 0.40 | 192 | 216 |
| pct_above_ma_200 | 6m | post_2009 | 1.47 (1.82) | 1.02 | 0.64 | 0.94 (1.20) | 0.65 | 0.41 | 228 | 218 |
| pct_above_ma_200 | 12m | all | 2.81 (2.40) | 2.31 | 0.72 | 1.74 (1.63) | 1.40 | 0.49 | 391 | 345 |
| pct_above_ma_200 | 12m | pre_2009 | 1.58 (0.85) | 1.08 | 0.72 | 0.61 (0.35) | 0.27 | 0.49 | 221 | 115 |
| pct_above_ma_200 | 12m | post_2009 | 3.83 (3.16) | 3.33 | 0.72 | 2.67 (2.48) | 2.33 | 0.49 | 532 | 538 |
| ma_slope_200_20 | 3m | all | 0.82 (1.96) | 0.56 | 0.38 | 0.57 (1.55) | 0.43 | 0.21 | 218 | 266 |
| ma_slope_200_20 | 3m | pre_2009 | 1.14 (1.61) | 0.87 | 0.38 | 0.92 (1.58) | 0.77 | 0.21 | 299 | 436 |
| ma_slope_200_20 | 3m | post_2009 | 0.57 (1.13) | 0.31 | 0.38 | 0.30 (0.63) | 0.16 | 0.21 | 152 | 134 |
| ma_slope_200_20 | 6m | all | 1.71 (2.22) | 1.32 | 0.55 | 1.02 (1.44) | 0.78 | 0.34 | 312 | 291 |
| ma_slope_200_20 | 6m | pre_2009 | 2.01 (1.72) | 1.63 | 0.54 | 1.26 (1.23) | 1.03 | 0.33 | 372 | 368 |
| ma_slope_200_20 | 6m | post_2009 | 1.47 (1.53) | 1.08 | 0.55 | 0.82 (0.90) | 0.58 | 0.34 | 264 | 230 |
| ma_slope_200_20 | 12m | all | 2.79 (1.96) | 2.29 | 0.71 | 1.65 (1.27) | 1.32 | 0.49 | 392 | 331 |
| ma_slope_200_20 | 12m | pre_2009 | 1.78 (0.75) | 1.28 | 0.71 | 0.67 (0.31) | 0.33 | 0.49 | 251 | 128 |
| ma_slope_200_20 | 12m | post_2009 | 3.63 (2.52) | 3.13 | 0.72 | 2.47 (1.84) | 2.14 | 0.48 | 507 | 502 |

## Results, band exit 0.25 (sensitivity)

| signal | h | period | top gross (t) | top net | top turn | banded gross (t) | banded net | banded buys | BE top RT bps | BE banded buy bps |
|---|---|---|---|---|---|---|---|---|---|---|
| mom_12_1 | 3m | all | 0.94 (2.29) | 0.69 | 0.36 | 0.14 (0.44) | 0.06 | 0.11 | 261 | 121 |
| mom_12_1 | 3m | pre_2009 | 1.13 (1.75) | 0.88 | 0.36 | 0.31 (0.63) | 0.23 | 0.11 | 312 | 275 |
| mom_12_1 | 3m | post_2009 | 0.80 (1.51) | 0.54 | 0.36 | 0.00 (0.00) | -0.07 | 0.10 | 219 | -8 |
| mom_12_1 | 6m | all | 1.42 (1.81) | 1.06 | 0.52 | 0.09 (0.17) | -0.03 | 0.17 | 275 | 46 |
| mom_12_1 | 6m | pre_2009 | 1.30 (1.12) | 0.94 | 0.50 | 0.17 (0.19) | 0.04 | 0.18 | 257 | 84 |
| mom_12_1 | 6m | post_2009 | 1.52 (1.53) | 1.15 | 0.53 | 0.04 (0.05) | -0.08 | 0.17 | 289 | 12 |
| mom_12_1 | 12m | all | 1.96 (1.41) | 1.46 | 0.72 | -0.11 (-0.10) | -0.30 | 0.27 | 274 | -50 |
| mom_12_1 | 12m | pre_2009 | 0.44 (0.20) | -0.06 | 0.71 | -0.51 (-0.26) | -0.70 | 0.29 | 61 | -185 |
| mom_12_1 | 12m | post_2009 | 3.23 (2.09) | 2.73 | 0.72 | 0.22 (0.20) | 0.04 | 0.25 | 448 | 77 |
| mom_6_1 | 3m | all | 0.63 (1.88) | 0.24 | 0.56 | 0.20 (0.73) | 0.08 | 0.18 | 113 | 105 |
| mom_6_1 | 3m | pre_2009 | 0.60 (1.01) | 0.21 | 0.57 | 0.50 (1.06) | 0.37 | 0.18 | 106 | 270 |
| mom_6_1 | 3m | post_2009 | 0.66 (1.67) | 0.27 | 0.55 | -0.03 (-0.09) | -0.15 | 0.18 | 119 | -27 |
| mom_6_1 | 6m | all | 1.08 (1.71) | 0.57 | 0.72 | 0.29 (0.56) | 0.12 | 0.25 | 150 | 106 |
| mom_6_1 | 6m | pre_2009 | 0.81 (0.83) | 0.31 | 0.72 | 0.63 (0.79) | 0.46 | 0.25 | 113 | 241 |
| mom_6_1 | 6m | post_2009 | 1.30 (1.69) | 0.79 | 0.72 | 0.01 (0.02) | -0.16 | 0.25 | 179 | -5 |
| mom_6_1 | 12m | all | 2.21 (2.05) | 1.70 | 0.73 | 0.40 (0.45) | 0.21 | 0.28 | 304 | 136 |
| mom_6_1 | 12m | pre_2009 | 1.01 (0.61) | 0.51 | 0.72 | 0.14 (0.09) | -0.06 | 0.30 | 140 | 40 |
| mom_6_1 | 12m | post_2009 | 3.20 (2.81) | 2.69 | 0.73 | 0.61 (0.82) | 0.43 | 0.26 | 441 | 226 |
| pct_above_ma_200 | 3m | all | 0.63 (1.66) | 0.29 | 0.48 | 0.18 (0.61) | 0.08 | 0.14 | 132 | 118 |
| pct_above_ma_200 | 3m | pre_2009 | 0.68 (1.05) | 0.34 | 0.48 | 0.47 (0.95) | 0.37 | 0.14 | 141 | 319 |
| pct_above_ma_200 | 3m | post_2009 | 0.59 (1.32) | 0.26 | 0.47 | -0.05 (-0.13) | -0.15 | 0.14 | 124 | -43 |
| pct_above_ma_200 | 6m | all | 1.36 (2.01) | 0.91 | 0.64 | 0.19 (0.35) | 0.04 | 0.21 | 212 | 78 |
| pct_above_ma_200 | 6m | pre_2009 | 1.22 (1.18) | 0.78 | 0.64 | 0.29 (0.35) | 0.14 | 0.22 | 192 | 125 |
| pct_above_ma_200 | 6m | post_2009 | 1.47 (1.82) | 1.02 | 0.64 | 0.10 (0.16) | -0.05 | 0.21 | 228 | 38 |
| pct_above_ma_200 | 12m | all | 2.81 (2.40) | 2.31 | 0.72 | 0.24 (0.26) | 0.05 | 0.27 | 391 | 79 |
| pct_above_ma_200 | 12m | pre_2009 | 1.58 (0.85) | 1.08 | 0.72 | -0.56 (-0.36) | -0.76 | 0.29 | 221 | -198 |
| pct_above_ma_200 | 12m | post_2009 | 3.83 (3.16) | 3.33 | 0.72 | 0.90 (1.05) | 0.72 | 0.26 | 532 | 342 |
| ma_slope_200_20 | 3m | all | 0.82 (1.96) | 0.56 | 0.38 | 0.27 (0.85) | 0.20 | 0.11 | 218 | 233 |
| ma_slope_200_20 | 3m | pre_2009 | 1.14 (1.61) | 0.87 | 0.38 | 0.55 (1.09) | 0.47 | 0.12 | 299 | 470 |
| ma_slope_200_20 | 3m | post_2009 | 0.57 (1.13) | 0.31 | 0.38 | 0.05 (0.13) | -0.03 | 0.11 | 152 | 36 |
| ma_slope_200_20 | 6m | all | 1.71 (2.22) | 1.32 | 0.55 | 0.31 (0.57) | 0.19 | 0.18 | 312 | 164 |
| ma_slope_200_20 | 6m | pre_2009 | 2.01 (1.72) | 1.63 | 0.54 | 0.47 (0.55) | 0.34 | 0.19 | 372 | 243 |
| ma_slope_200_20 | 6m | post_2009 | 1.47 (1.53) | 1.08 | 0.55 | 0.19 (0.27) | 0.06 | 0.18 | 264 | 96 |
| ma_slope_200_20 | 12m | all | 2.79 (1.96) | 2.29 | 0.71 | 0.22 (0.20) | 0.03 | 0.27 | 392 | 73 |
| ma_slope_200_20 | 12m | pre_2009 | 1.78 (0.75) | 1.28 | 0.71 | -0.27 (-0.14) | -0.47 | 0.29 | 251 | -100 |
| ma_slope_200_20 | 12m | post_2009 | 3.63 (2.52) | 3.13 | 0.72 | 0.62 (0.63) | 0.45 | 0.25 | 507 | 238 |

## Verdict

- **A long-only top-quartile GB portfolio survives stamp duty at 12 months, post-2009, in every signal.** Net excess over the
  universe mean is 2.7% (`mom_12_1`), 2.7% (`mom_6_1`), 3.3% (`pct_above_ma_200`) and 3.1% (`ma_slope_200_20`) per year; gross NW t
  is 2.1, 2.8, 3.2 and 2.5. Break-even round-trip costs are 440 to 530 bps, six to eight times the assumed 70 bps. Stamp duty alone
  (50 bps) is not what decides it at this horizon.
- **The band does not help.** Banded buys fall from about 0.72 to 0.49 at 12 months (0.36 to 0.20 at 3 months), but the band also
  holds names that have slipped to the middle, and gross excess falls by more than the saved costs: post-2009 12m banded net is 1.7
  to 2.3% against 2.7 to 3.3% for the plain top quartile, and exit 0.25 is worse still (0.0 to 0.7%). A narrower band at the stamp-duty
  price of 50 bps per buy is not worth its drift. Banded t-stats are also lower (only `mom_6_1` and `pct_above_ma_200` stay above 2).
- **Shorter horizons are weaker.** 3m top net is 0.2 to 0.7% (gross t 1.1 to 2.3; only `mom_12_1` over the whole window is above 2); 6m top net is 0.3 to 1.6% (gross t 1.5 to 2.2 outside the pre-2009 split).
  The 3m `mom_6_1` and `pct_above_ma_200` break-evens (about 110 to 130 bps round trip) are near the assumed cost, so a spread wider
  than assumed would remove them.
- **Pre-2009 nothing is robust.** 12m top net is -0.1 to 1.3% with gross t below 1, and `mom_12_1` 12m is negative after costs.
  This repeats signal-lab-momentum.md: the 12m post-2009 result is the only one that holds.
- So: long-only, 12-month horizon, plain top quartile (no band), post-2009 sample. The band is not recommended.

## Limits

- Survivorship bias (current listings only) overstates every momentum figure; costs do not fix it.
- The excess is against the equal-weight universe, which is treated as free to hold. Buying the whole universe is not free for a
  retail account, so the real hurdle is the top quartile against a tradable alternative (an index fund), not against this mean.
- Net t-statistics are not reported separately. The cost term is one constant per rebalance (mean turnover times the cost), so the net series is the gross series minus a constant and its t is approximately the gross t.
- Overlapping 12m returns: the NW lag is widened (see signal-lab-inference.md), but with ~200 post-2009 dates the t-stats are fragile.
  The 12m post-2009 window covers one regime (low rates, QE, 2020 and 2022 rotations).
- Spread is one number (10 bps one way) for all names. Small, low-ADV names in the screen can cost more.
- **AIM caveat (open question).** AIM shares are exempt from UK stamp duty, but the lab cannot tell an AIM name from a Main Market
  name (the screen is the XLON venue). If any top-quartile buys are AIM names, the lab overstates their cost by up to the 50 bps duty.
  How large that effect is depends on the share of AIM names in the screened universe and in the top quartile; neither is measured here.
  Tagging listings by segment and rerunning with a duty-free buy cost for AIM names would settle it.
