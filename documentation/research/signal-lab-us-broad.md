# Signal lab on a broad US screen: the top 1000 by market cap (TASK-140)

Follow-up 3 of `signal-lab-momentum.md` section 7. The US leg there was the spike's 99 pinned large caps; here the same lab runs on the 1000 largest US listings. Facts only; no scoring decisions.

## 1. Header

- **Date:** 2026-12-09.
- **Commands:** `uv run alpha-nodes lab runs/lab_us_broad.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph`, then the same with `--offline`.
- **Config:** `runs/lab_us_broad.yaml`. Market `US_broad`, calendar XNYS, screen countries `[US]`, broker `ig_uk_share_dealing`, market cap >= 300m USD, ADV >= 1m USD, `top_n_by_mcap: 1000`, cost 10 bps buy and 10 bps sell. Lab settings as `runs/m9_lab.yaml` (horizons 1, 3, 6, 12 months; market and sector ranking; history from 1993-06, formation from 1995-01; periods pre_2009 and post_2009; quartiles; `min_names` 20) except the signals: `vol_252` is left out (volatility is a risk input, not a return signal; design/finance/evaluation.md, Evaluation).
- **Reports (JSON, in the store, not the repo):** online `/Users/guy/projects/alpha-nodes/.lensgraph/lab/lab_us_broad-20261209T023320Z.json`; offline rerun `.../lab_us_broad-20261209T023406Z.json`. All 144 report rows are identical between the two runs (`rows` compare equal); the notes are the same.
- **Run times:** online 49 min 50 s wall (panel build and price fetch 2,983 s; signals 2.3 s; metrics 2.6 s), under the 90-minute limit. Offline 40 s.
- **Pinned-99 comparison source:** the US rows of `/Users/guy/projects/alpha-nodes/.lensgraph/lab/m9_lab-20261208T141133Z.json` (the TASK-136/139 report; US numbers equal the ones in `signal-lab-momentum.md`).

## 2. Universe and coverage

| market | screen | members | with prices | exclusions | late starts | suspect bars | median names per date (market, 1m) |
|---|---|---|---|---|---|---|---|
| US_broad | IG UK share dealing venues, US, market cap >= 300m USD, ADV >= 1m USD, top 1000 by market cap | 1000 | 1000 | none | 588 | 220 | 570 pre_2009, 833 post_2009 |
| US pinned (TASK-136) | the spike's 99 large caps | 99 | 97 | 2 without a profile | 25 | 31 | 81 pre_2009, 97 post_2009 |

Suspect bars (kept, flagged), US_broad: 147 `dividend_yield_lt_0.02pct`, 36 `dividend_yield_gt_25pct`, 36 `split_like_jump`, 1 `missing_sessions:1`, 1 `unadjusted_split`.

**Limits.**
- *Survivorship:* current listings only, so delisted names (the dead losers) are missing, and the cut is today's top 1000 by market cap, which selects names on later success. The net sign of the bias on the spread is unknown: dropped delisted losers understate it, selection on later success overstates it and flatters the long-only top bucket. See `signal-lab-survivorship.md` (TASK-145). The broad screen is still survivor-selected.
- *Renamed or reused tickers:* a symbol is one series; renames are not stitched, and a listing seen only from its current ticker starts when that ticker starts.
- *Late starts:* 588 of 1000 members have a first bar after the formation start (1995-01), and the late-start list is dominated by today's winners (GOOGL, NVDA, AMZN, META, TSLA, V, MA, ...). So the early universe is a much smaller subset of the 1000, and it is survivor-selected more strongly the further back you go. The median names per date (570 pre-2009, 833 post-2009) hides the range. The lab output has no name count per formation date, so the count at 1995-01 is not available; at most 412 members (1000 minus 588) had a bar by then, before the signal's own history requirement.
- *Screen:* the broker filter restricts the screen to venues, and "top 1000 by market cap" uses current market caps (a size look-ahead on past dates). The list also holds foreign issuers that trade on US venues (for example TSM, ASML, NVS, SAP appear among the members), priced in USD.
- *Currency:* USD returns.

## 3. 12-1 momentum

Spread and top excess are percent per month (per formation date, averaged); NW t uses the lab's lag rule and small-sample factor. Net spread is after 10 bps buy and 10 bps sell at the measured turnover. Names is the median per date.

### US_broad (1000 members)

| ranking | h | period | names | IC (NW t) | spread %/mo (NW t) | top excess % | net spread % | turnover |
|---|---|---|---|---|---|---|---|---|
| market | 1m | pre_2009 | 570 | 0.032 (2.51) | 0.60 (1.32) | 0.55 | 0.51 | 0.22 |
| market | 1m | post_2009 | 833 | 0.007 (0.57) | -0.11 (-0.29) | 0.13 | -0.19 | 0.22 |
| market | 3m | pre_2009 | 570 | 0.036 (1.86) | 1.20 (0.98) | 1.30 | 1.05 | 0.37 |
| market | 3m | post_2009 | 832 | 0.002 (0.08) | -0.47 (-0.44) | 0.34 | -0.62 | 0.38 |
| market | 6m | pre_2009 | 570 | 0.032 (1.18) | 1.19 (0.47) | 1.83 | 0.98 | 0.52 |
| market | 6m | post_2009 | 828 | 0.005 (0.23) | -0.86 (-0.42) | 0.72 | -1.07 | 0.54 |
| market | 12m | pre_2009 | 570 | 0.016 (0.45) | -2.81 (-0.59) | 1.43 | -3.09 | 0.72 |
| market | 12m | post_2009 | 822 | 0.005 (0.18) | -2.29 (-0.67) | 1.52 | -2.58 | 0.74 |
| sector | 1m | pre_2009 | 570 | 0.025 (2.53) | 0.41 (1.29) | 0.33 | 0.32 | 0.23 |
| sector | 1m | post_2009 | 833 | 0.006 (0.55) | -0.14 (-0.42) | 0.09 | -0.22 | 0.22 |
| sector | 3m | pre_2009 | 570 | 0.032 (2.06) | 0.88 (1.03) | 0.84 | 0.73 | 0.38 |
| sector | 3m | post_2009 | 832 | 0.002 (0.09) | -0.56 (-0.60) | 0.24 | -0.71 | 0.38 |
| sector | 6m | pre_2009 | 570 | 0.034 (1.60) | 0.77 (0.42) | 1.20 | 0.56 | 0.53 |
| sector | 6m | post_2009 | 828 | 0.005 (0.25) | -0.98 (-0.54) | 0.51 | -1.19 | 0.54 |
| sector | 12m | pre_2009 | 570 | 0.027 (0.91) | -2.12 (-0.54) | 0.92 | -2.40 | 0.72 |
| sector | 12m | post_2009 | 822 | 0.005 (0.19) | -2.21 (-0.71) | 1.19 | -2.50 | 0.73 |

## 4. Every signal against the pinned 99

Each cell is `US_broad / pinned 99`: rank IC (NW t) and top-minus-bottom quartile spread % (NW t). 3-month and 12-month horizons. `max_dd_756` is evaluated as a raw value, as in `signal-lab-momentum.md` section 4.

### Market ranking

| signal | h | pre_2009 IC | pre_2009 spread % | post_2009 IC | post_2009 spread % |
|---|---|---|---|---|---|
| mom_12_1 | 3m | 0.036 (1.86) / 0.042 (1.77) | 1.20 (0.98) / 1.97 (1.70) | 0.002 (0.08) / 0.000 (0.00) | -0.47 (-0.44) / -0.53 (-0.50) |
| mom_12_1 | 12m | 0.016 (0.45) / 0.033 (0.75) | -2.81 (-0.59) / 1.66 (0.43) | 0.005 (0.18) / 0.003 (0.08) | -2.29 (-0.67) / -2.86 (-0.96) |
| mom_6_1 | 3m | 0.024 (1.85) / 0.010 (0.61) | 1.46 (1.66) / 1.31 (1.39) | -0.007 (-0.49) / -0.007 (-0.39) | -0.44 (-0.50) / -0.39 (-0.44) |
| mom_6_1 | 12m | 0.022 (0.83) / 0.033 (1.01) | 1.25 (0.32) / 3.39 (0.82) | 0.008 (0.42) / 0.004 (0.17) | -1.11 (-0.44) / -0.99 (-0.43) |
| rev_1m | 3m | -0.021 (-2.05) / -0.024 (-1.84) | -0.14 (-0.19) / -0.26 (-0.41) | -0.010 (-1.10) / -0.005 (-0.39) | -0.35 (-0.79) / -0.05 (-0.11) |
| rev_1m | 12m | 0.005 (0.44) / 0.014 (0.87) | 2.34 (1.48) / 2.21 (1.27) | 0.009 (1.16) / 0.011 (1.17) | 0.98 (0.88) / 1.21 (1.30) |
| pct_above_ma_200 | 3m | 0.015 (0.97) / -0.002 (-0.12) | 1.24 (1.23) / 0.48 (0.46) | -0.006 (-0.37) / -0.003 (-0.18) | -0.57 (-0.57) / -0.28 (-0.32) |
| pct_above_ma_200 | 12m | 0.025 (0.81) / 0.033 (0.83) | 1.93 (0.45) / 2.61 (0.68) | 0.010 (0.47) / 0.011 (0.40) | -0.99 (-0.36) / -0.34 (-0.14) |
| ma_slope_200_20 | 3m | 0.043 (2.35) / 0.040 (1.72) | 1.90 (1.75) / 2.04 (1.74) | 0.008 (0.44) / 0.012 (0.57) | -0.19 (-0.17) / -0.09 (-0.09) |
| ma_slope_200_20 | 12m | 0.025 (0.71) / 0.039 (0.88) | 0.17 (0.04) / 3.25 (0.72) | 0.011 (0.42) / 0.008 (0.26) | -0.85 (-0.26) / -1.52 (-0.54) |
| max_dd_756 | 3m | 0.001 (0.04) / -0.025 (-0.99) | -2.46 (-1.77) / -2.75 (-1.97) | -0.029 (-1.21) / -0.061 (-2.09) | -3.67 (-3.04) / -3.12 (-2.77) |
| max_dd_756 | 12m | -0.007 (-0.20) / -0.070 (-1.49) | -14.42 (-2.41) / -17.03 (-2.64) | -0.035 (-0.86) / -0.083 (-1.69) | -14.87 (-3.07) / -12.98 (-3.33) |

### Sector ranking

| signal | h | pre_2009 IC | pre_2009 spread % | post_2009 IC | post_2009 spread % |
|---|---|---|---|---|---|
| mom_12_1 | 3m | 0.032 (2.06) / 0.022 (1.00) | 0.88 (1.03) / 0.48 (0.53) | 0.002 (0.09) / 0.011 (0.57) | -0.56 (-0.60) / -0.09 (-0.11) |
| mom_12_1 | 12m | 0.027 (0.91) / 0.017 (0.45) | -2.12 (-0.54) / -2.08 (-0.60) | 0.005 (0.19) / 0.028 (0.99) | -2.21 (-0.71) / -1.56 (-0.61) |
| mom_6_1 | 3m | 0.020 (2.02) / 0.005 (0.31) | 0.72 (1.37) / -0.14 (-0.19) | -0.005 (-0.40) / -0.008 (-0.48) | -0.36 (-0.45) / -0.07 (-0.10) |
| mom_6_1 | 12m | 0.027 (1.24) / 0.018 (0.59) | 0.65 (0.22) / -0.49 (-0.13) | 0.006 (0.37) / 0.016 (0.83) | -1.24 (-0.56) / 0.12 (0.06) |
| rev_1m | 3m | -0.034 (-3.92) / -0.031 (-2.32) | -0.79 (-1.75) / -0.25 (-0.53) | -0.011 (-1.49) / -0.013 (-1.08) | -0.31 (-0.83) / -0.10 (-0.23) |
| rev_1m | 12m | -0.003 (-0.28) / -0.005 (-0.34) | 0.62 (0.51) / -1.49 (-0.92) | 0.006 (0.96) / 0.010 (0.93) | 0.55 (0.57) / 0.92 (0.96) |
| pct_above_ma_200 | 3m | 0.001 (0.08) / -0.015 (-0.74) | 0.15 (0.23) / -0.52 (-0.58) | -0.009 (-0.59) / -0.005 (-0.28) | -0.60 (-0.67) / 0.22 (0.31) |
| pct_above_ma_200 | 12m | 0.025 (0.97) / 0.004 (0.11) | 0.11 (0.03) / -1.47 (-0.45) | 0.005 (0.25) / 0.026 (1.09) | -1.51 (-0.59) / 0.74 (0.35) |
| ma_slope_200_20 | 3m | 0.033 (2.25) / 0.022 (1.09) | 1.20 (1.51) / 0.88 (1.03) | 0.006 (0.35) / 0.017 (0.93) | -0.32 (-0.33) / 0.22 (0.29) |
| ma_slope_200_20 | 12m | 0.033 (1.12) / 0.020 (0.51) | -0.40 (-0.10) / -1.16 (-0.29) | 0.009 (0.36) / 0.029 (1.09) | -1.11 (-0.38) / -0.34 (-0.14) |
| max_dd_756 | 3m | -0.009 (-0.57) / -0.026 (-1.10) | -2.22 (-2.41) / -2.59 (-2.43) | -0.023 (-1.09) / -0.036 (-1.63) | -3.29 (-3.17) / -2.19 (-2.71) |
| max_dd_756 | 12m | -0.030 (-1.06) / -0.079 (-2.08) | -12.23 (-3.08) / -11.41 (-2.95) | -0.030 (-0.87) / -0.049 (-1.40) | -13.88 (-3.26) / -9.13 (-2.84) |

All other horizons, the `all` period and the 1m and 6m rows are in the JSON reports.

## 5. What changed against the pinned 99

- **The post-2009 mom_12_1 IC stays at about zero.** IC at 1m, 3m, 6m and 12m is 0.007, 0.002, 0.005 and 0.005 (NW t 0.08 to 0.57), against 0.005, 0.000, 0.010 and 0.003 for the 99. The post-2009 spreads are negative at every horizon (-0.11 % to -2.29 %), as for the 99. Enlarging to 1000 names did not lift the post-2009 IC or spread (0.002 to 0.007 against 0.000 to 0.010). With IC standard errors of about 0.01 to 0.02, and both sets survivor-selected, this rules out set size as the main cause, but not a small positive IC.
- **Pre-2009 mom_12_1 IC (market ranking) is equal to the 99 at 1m and lower at 3m, 6m and 12m:** 1m 0.032 (NW t 2.51) against 0.031 (1.95); 3m 0.036 (1.86) against 0.042 (1.77); 6m 0.032 (1.18) against 0.047 (1.47); 12m 0.016 (0.45) against 0.033 (0.75). Pre-2009 3m spread is 1.20 % (t 0.98) against 1.97 % (1.70). The pre-2009 and post-2009 rows are different cross-sections (about 570 against 833 names, with the early names a smaller, more strongly survivor-selected subset), so the pre/post comparison is not a like-for-like change in the signal.
- **mom_6_1 and the trend signals are a little stronger pre-2009 in IC** (mom_6_1 3m 0.024, t 1.85, against 0.010; ma_slope_200_20 3m 0.043, t 2.35, against 0.040; pct_above_ma_200 3m 0.015 against -0.002) and still near zero post-2009 (mom_6_1 3m -0.007, ma_slope_200_20 3m 0.008).
- **rev_1m** keeps its negative 3m IC pre-2009 (-0.021, t -2.05 market; -0.034, t -3.92 sector) and is near zero post-2009.
- **max_dd_756 stays negative on the spread** (top-minus-bottom quartile on the raw value; 12m market spread -14.42 % pre and -14.87 % post, NW t -2.41 and -3.07). Its IC is closer to zero than for the 99 (12m pre_2009 -0.007 against -0.070; post_2009 -0.035 against -0.083).
- **Sector ranking** gives similar IC to market ranking for momentum pre-2009 (mom_12_1 3m 0.032 against 0.036) and near zero post-2009.
- **Spreads are noisy at both sizes.** Of the 144 rows, the spread has |NW t| >= 2 only for `rev_1m` and `max_dd_756` (none for the momentum or trend signals). `rev_1m`, 1m: market pre_2009 -0.73 % (t -2.06), sector pre_2009 -0.92 % (t -3.68), sector all -0.49 % (t -3.17). `max_dd_756`: every row at 1m, 3m, 6m and 12m for sector ranking and all periods, and for market ranking all periods and post_2009 at every horizon plus pre_2009 at 6m (-5.90 %, t -2.14) and 12m (-14.42 %, t -2.41); only market 1m pre_2009 (-0.81 %, t -1.66) and 3m pre_2009 (-2.46 %, t -1.77) fall short.

Report-level summary, market ranking, `all` period, mom_12_1 IC (NW t): 1m 0.018 (2.06), 3m 0.017 (1.22), 6m 0.017 (0.94), 12m 0.010 (0.43).
