# Signal lab on a broad US screen: the top 1000 by market cap (TASK-140; re-read TASK-151)

Follow-up 3 of `signal-lab-momentum.md` section 7. The US leg there was the spike's 99 pinned large caps; here the same lab runs on the 1000 largest US listings. Facts only; no scoring decisions.

## 1. Header

- **Re-read (2026-12-09, TASK-151): re-read under EWC / fixed-b / multiple-testing tiers.** The first version of this note read NW t against 2. Every reading below now quotes the EWC t (`\*` = p < 0.0027, an EWC t of about 3.4 to 3.85 at this run's `nu`, not t 3; `\*\*` = Holm 5 % over the run's family and p < 0.0027; unmarked = exploratory). **Family size N = 864** for this run (IC, spread and top excess of the 144 rows, plus the IC of every profile point), **D = 276** distinct hypotheses; **0 Holm discoveries of 864 and 0 BHY discoveries (FDR 5 %) of 276**. The old NW t appears only where it explains a change. Rerun offline from `runs/lab_us_broad.yaml` on 2026-12-09, report `/Users/guy/projects/alpha-nodes/.lensgraph/lab/lab_us_broad-20261209T084918Z.json` (rerun under the Holm tiers, TASK-161; every value equals the earlier TASK-151 report `...T044426Z.json` and no cell changed tier); IC, spread, top excess, net spread and turnover are unchanged from the first run (same data). The pinned-99 columns now come from the same-day rerun of `runs/m9_lab.yaml` (N = 3,024), `.../m9_lab-20261209T084832Z.json` (N = 3,024, D = 966, 2 Holm and 0 BHY discoveries). **Outcome:** no `mom_12_1` row on the broad set reaches a tier; `rev_1m` at 1m and `max_dd_756` sector-ranked spreads do.
- **Date of the original run:** 2026-12-09.
- **Commands:** `uv run alpha-nodes lab runs/lab_us_broad.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph`, then the same with `--offline`.
- **Config:** `runs/lab_us_broad.yaml`. Market `US_broad`, calendar XNYS, screen countries `[US]`, broker `ig_uk_share_dealing`, market cap >= 300m USD, ADV >= 1m USD, `top_n_by_mcap: 1000`, cost 10 bps buy and 10 bps sell. Lab settings as `runs/m9_lab.yaml` (horizons 1, 3, 6, 12 months; market and sector ranking; history from 1993-06, formation from 1995-01; periods pre_2009 and post_2009; quartiles; `min_names` 20) except the signals: `vol_252` is left out (it was left out under the 2026-12-08 "volatility is a risk input" rule; the user withdrew that rule on 2026-12-12, so `vol_252` is eligible for a later run; design/finance/evaluation.md, Evaluation).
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

Spread and top excess are percent per month (per formation date, averaged); `(t)` is the EWC t against Student `t_nu`, with `\*` = p < 0.0027 and `\*\*` = Holm tier (none appears in these tables); unmarked = exploratory (N = 864). Net spread is after 10 bps buy and 10 bps sell at the measured turnover. Names is the median per date.

### US_broad (1000 members)

| ranking | h | period | names | IC (EWC t) | IC p | spread %/mo (EWC t) | top excess %/mo (EWC t) | net spread % | turnover |
|---|---|---|---|---|---|---|---|---|---|
| market | 1m | pre_2009 | 570 | 0.032 (2.62) | 0.0224 | 0.60 (1.37) | 0.55 (2.11) | 0.51 | 0.22 |
| market | 1m | post_2009 | 833 | 0.007 (0.55) | 0.591 | -0.11 (-0.23) | 0.13 (0.66) | -0.19 | 0.22 |
| market | 3m | pre_2009 | 570 | 0.036 (1.66) | 0.122 | 1.20 (0.86) | 1.30 (1.66) | 1.05 | 0.37 |
| market | 3m | post_2009 | 832 | 0.002 (0.07) | 0.945 | -0.47 (-0.31) | 0.34 (0.55) | -0.62 | 0.38 |
| market | 6m | pre_2009 | 570 | 0.032 (0.90) | 0.384 | 1.19 (0.38) | 1.83 (1.08) | 0.98 | 0.52 |
| market | 6m | post_2009 | 828 | 0.005 (0.20) | 0.844 | -0.86 (-0.31) | 0.72 (0.63) | -1.07 | 0.54 |
| market | 12m | pre_2009 | 570 | 0.016 (0.37) | 0.718 | -2.81 (-0.50) | 1.43 (0.52) | -3.09 | 0.72 |
| market | 12m | post_2009 | 822 | 0.005 (0.16) | 0.879 | -2.29 (-0.54) | 1.52 (0.87) | -2.58 | 0.74 |
| sector | 1m | pre_2009 | 570 | 0.025 (2.74) | 0.0178 | 0.41 (1.45) | 0.33 (2.31) | 0.32 | 0.23 |
| sector | 1m | post_2009 | 833 | 0.006 (0.51) | 0.617 | -0.14 (-0.32) | 0.09 (0.46) | -0.22 | 0.22 |
| sector | 3m | pre_2009 | 570 | 0.032 (1.93) | 0.0781 | 0.88 (0.92) | 0.84 (1.97) | 0.73 | 0.38 |
| sector | 3m | post_2009 | 832 | 0.002 (0.08) | 0.939 | -0.56 (-0.40) | 0.24 (0.40) | -0.71 | 0.38 |
| sector | 6m | pre_2009 | 570 | 0.034 (1.21) | 0.25 | 0.77 (0.32) | 1.20 (1.14) | 0.56 | 0.53 |
| sector | 6m | post_2009 | 828 | 0.005 (0.20) | 0.845 | -0.98 (-0.38) | 0.51 (0.46) | -1.19 | 0.54 |
| sector | 12m | pre_2009 | 570 | 0.027 (0.74) | 0.474 | -2.12 (-0.45) | 0.92 (0.47) | -2.40 | 0.72 |
| sector | 12m | post_2009 | 822 | 0.005 (0.16) | 0.878 | -2.21 (-0.55) | 1.19 (0.68) | -2.50 | 0.73 |

Whole sample, market ranking (IC, spread and top excess; the top-excess t is the long-only reading):

| h | IC (EWC t) | IC p | spread %/mo (EWC t) | top excess %/mo (EWC t) | net spread % |
|---|---|---|---|---|---|
| 1m | 0.018 (2.68) | 0.014 | 0.20 (0.92) | 0.32 (2.58) | 0.12 |
| 3m | 0.017 (1.47) | 0.158 | 0.27 (0.37) | 0.76 (2.04) | 0.12 |
| 6m | 0.017 (0.93) | 0.366 | 0.06 (0.03) | 1.22 (1.55) | -0.15 |
| 12m | 0.010 (0.41) | 0.686 | -2.52 (-0.82) | 1.48 (1.11) | -2.81 |

## 4. Every signal against the pinned 99

Each cell is `US_broad / pinned 99`: rank IC (EWC t) and top-minus-bottom quartile spread % (EWC t), each with its tier marker (broad run N = 864; pinned-99 run N = 3,024). 3-month and 12-month horizons. `max_dd_756` is evaluated as a raw value, as in `signal-lab-momentum.md` section 4.

### Market ranking

| signal | h | pre_2009 IC | pre_2009 spread % | post_2009 IC | post_2009 spread % |
|---|---|---|---|---|---|
| mom_12_1 | 3m | 0.036 (1.66) / 0.042 (1.51) | 1.20 (0.86) / 1.97 (1.47) | 0.002 (0.07) / 0.000 (0.00) | -0.47 (-0.31) / -0.53 (-0.43) |
| mom_12_1 | 12m | 0.016 (0.37) / 0.033 (0.60) | -2.81 (-0.50) / 1.66 (0.37) | 0.005 (0.16) / 0.003 (0.07) | -2.29 (-0.54) / -2.86 (-0.77) |
| mom_6_1 | 3m | 0.024 (2.11) / 0.010 (0.61) | 1.46 (1.50) / 1.31 (1.31) | -0.007 (-0.50) / -0.007 (-0.35) | -0.44 (-0.39) / -0.39 (-0.34) |
| mom_6_1 | 12m | 0.022 (0.71) / 0.033 (0.83) | 1.25 (0.29) / 3.39 (0.69) | 0.008 (0.43) / 0.004 (0.15) | -1.11 (-0.36) / -0.99 (-0.35) |
| rev_1m | 3m | -0.021 (-2.67) / -0.024 (-1.90) | -0.14 (-0.20) / -0.26 (-0.38) | -0.010 (-1.09) / -0.005 (-0.39) | -0.35 (-0.63) / -0.05 (-0.09) |
| rev_1m | 12m | 0.005 (0.35) / 0.014 (0.73) | 2.34 (1.26) / 2.21 (1.21) | 0.009 (1.31) / 0.011 (1.34) | 0.98 (0.74) / 1.21 (1.35) |
| pct_above_ma_200 | 3m | 0.015 (1.21) / -0.002 (-0.12) | 1.24 (1.31) / 0.48 (0.45) | -0.006 (-0.32) / -0.003 (-0.15) | -0.57 (-0.41) / -0.28 (-0.23) |
| pct_above_ma_200 | 12m | 0.025 (0.66) / 0.033 (0.66) | 1.93 (0.38) / 2.61 (0.55) | 0.010 (0.46) / 0.011 (0.36) | -0.99 (-0.30) / -0.34 (-0.12) |
| ma_slope_200_20 | 3m | 0.043 (2.22) / 0.040 (1.48) | 1.90 (1.59) / 2.04 (1.44) | 0.008 (0.37) / 0.012 (0.53) | -0.19 (-0.12) / -0.09 (-0.07) |
| ma_slope_200_20 | 12m | 0.025 (0.59) / 0.039 (0.71) | 0.17 (0.03) / 3.25 (0.61) | 0.011 (0.38) / 0.008 (0.22) | -0.85 (-0.21) / -1.52 (-0.44) |
| max_dd_756 | 3m | 0.001 (0.04) / -0.025 (-0.85) | -2.46 (-1.50) / -2.75 (-1.54) | -0.029 (-1.02) / -0.061 (-1.76) | -3.67 (-2.27) / -3.12 (-2.05) |
| max_dd_756 | 12m | -0.007 (-0.20) / -0.070 (-1.42) | -14.42 (-2.19) / -17.03 (-2.42) | -0.035 (-0.69) / -0.083 (-1.33) | -14.87 (-2.45) / -12.98 (-2.55) |

### Sector ranking

| signal | h | pre_2009 IC | pre_2009 spread % | post_2009 IC | post_2009 spread % |
|---|---|---|---|---|---|
| mom_12_1 | 3m | 0.032 (1.93) / 0.022 (0.93) | 0.88 (0.92) / 0.48 (0.56) | 0.002 (0.08) / 0.011 (0.59) | -0.56 (-0.40) / -0.09 (-0.10) |
| mom_12_1 | 12m | 0.027 (0.74) / 0.017 (0.37) | -2.12 (-0.45) / -2.08 (-0.55) | 0.005 (0.16) / 0.028 (0.77) | -2.21 (-0.55) / -1.56 (-0.48) |
| mom_6_1 | 3m | 0.020 (2.39) / 0.005 (0.28) | 0.72 (1.61) / -0.14 (-0.17) | -0.005 (-0.39) / -0.008 (-0.42) | -0.36 (-0.36) / -0.07 (-0.08) |
| mom_6_1 | 12m | 0.027 (1.03) / 0.018 (0.46) | 0.65 (0.18) / -0.49 (-0.11) | 0.006 (0.33) / 0.016 (0.72) | -1.24 (-0.43) / 0.12 (0.06) |
| rev_1m | 3m | -0.034 (-4.19)\* / -0.031 (-1.91) | -0.79 (-1.95) / -0.25 (-0.45) | -0.011 (-1.41) / -0.013 (-0.96) | -0.31 (-0.64) / -0.10 (-0.17) |
| rev_1m | 12m | -0.003 (-0.22) / -0.005 (-0.29) | 0.62 (0.41) / -1.49 (-0.85) | 0.006 (1.01) / 0.010 (0.92) | 0.55 (0.48) / 0.92 (0.93) |
| pct_above_ma_200 | 3m | 0.001 (0.10) / -0.015 (-0.64) | 0.15 (0.28) / -0.52 (-0.53) | -0.009 (-0.51) / -0.005 (-0.23) | -0.60 (-0.47) / 0.22 (0.23) |
| pct_above_ma_200 | 12m | 0.025 (0.78) / 0.004 (0.09) | 0.11 (0.03) / -1.47 (-0.38) | 0.005 (0.22) / 0.026 (0.89) | -1.51 (-0.45) / 0.74 (0.28) |
| ma_slope_200_20 | 3m | 0.033 (2.31) / 0.022 (0.97) | 1.20 (1.47) / 0.88 (1.01) | 0.006 (0.28) / 0.017 (0.90) | -0.32 (-0.23) / 0.22 (0.25) |
| ma_slope_200_20 | 12m | 0.033 (0.91) / 0.020 (0.41) | -0.40 (-0.09) / -1.16 (-0.26) | 0.009 (0.30) / 0.029 (0.87) | -1.11 (-0.29) / -0.34 (-0.12) |
| max_dd_756 | 3m | -0.009 (-0.55) / -0.026 (-1.12) | -2.22 (-2.03) / -2.59 (-2.13) | -0.023 (-0.91) / -0.036 (-1.41) | -3.29 (-2.34) / -2.19 (-1.97) |
| max_dd_756 | 12m | -0.030 (-1.03) / -0.079 (-2.03) | -12.23 (-2.86) / -11.41 (-2.79) | -0.030 (-0.70) / -0.049 (-1.10) | -13.88 (-2.61) / -9.13 (-2.16) |

All other horizons, the `all` period and the 1m and 6m rows are in the JSON reports.

## 5. What changed against the pinned 99

- **The post-2009 mom_12_1 IC stays at about zero.** IC at 1m, 3m, 6m and 12m is 0.007, 0.002, 0.005 and 0.005 (EWC t 0.55, 0.07, 0.20, 0.16; was NW 0.08 to 0.57), against 0.005, 0.000, 0.010 and 0.003 for the 99. The post-2009 spreads are negative at every horizon (-0.11 % to -2.29 %, EWC t -0.23 to -0.54), as for the 99. Enlarging to 1000 names did not lift the post-2009 IC or spread (0.002 to 0.007 against 0.000 to 0.010). With IC standard errors of about 0.01 to 0.02, and both sets survivor-selected, this rules out set size as the main cause, but not a small positive IC. No row is anywhere near a tier.
- **Pre-2009 mom_12_1 IC (market ranking) is equal to the 99 at 1m and lower at 3m, 6m and 12m, and exploratory throughout:** 1m 0.032 (EWC t 2.62, p 0.022; was NW 2.51) against 0.031 (2.02); 3m 0.036 (1.66) against 0.042 (1.51); 6m 0.032 (0.90) against 0.047 (1.11); 12m 0.016 (0.37) against 0.033 (0.60). Pre-2009 3m spread is 1.20 % (EWC t 0.86) against 1.97 % (1.47). The pre-2009 and post-2009 rows are different cross-sections (about 570 against 833 names, with the early names a smaller, more strongly survivor-selected subset), so the pre/post comparison is not a like-for-like change in the signal. The old "t 2.51 against 1.95" read as a stronger broad-set result; under EWC the two are 2.62 and 2.02, both exploratory against N = 864 and N = 3,024.
- **Long-only (top excess).** Whole sample, market ranking, `mom_12_1`: 0.32 % (EWC t 2.58) at 1m, 0.76 % (2.04) at 3m, 1.22 % (1.55) at 6m, 1.48 % (1.11) at 12m; pinned 99 at 1m is 0.32 % (2.47). Positive and similar, none at tier; pre-2009 1m 0.55 % (2.11), post-2009 1m 0.13 % (0.66). The broad set does not make the long-only case any firmer than the 99 did.
- **mom_6_1 and the trend signals are a little stronger pre-2009 in IC, all exploratory** (mom_6_1 3m 0.024, EWC t 2.11 (was NW 1.85), against 0.010; ma_slope_200_20 3m 0.043, EWC t 2.22 (was 2.35), against 0.040 (1.48); pct_above_ma_200 3m 0.015 (1.21) against -0.002) and still near zero post-2009 (mom_6_1 3m -0.007, ma_slope_200_20 3m 0.008).
- **rev_1m is the one component with a tier.** At 3m its pre-2009 market-ranked IC is -0.021 (EWC t -2.67, exploratory; was NW -2.05) and sector-ranked -0.034 (-4.19, `\*`; was -3.92); near zero post-2009. At 1m, where the reversal lives, market-ranked pre-2009 is -0.035 (-3.84, `\*`) and sector-ranked -0.047 (-5.49, `\*`), and sector-ranked whole sample -0.027 (-3.80, `\*`). This matches GB and DE (signal-lab-momentum.md section 5).
- **max_dd_756 stays negative on the spread** (top-minus-bottom quartile on the raw value; 12m market spread -14.42 % pre and -14.87 % post, EWC t -2.19 and -2.45; was NW -2.41 and -3.07). Only two rows reach `\*`, both sector-ranked whole-sample spreads: 1m -0.95 % (-3.56) and 12m -13.17 % (-3.68). Its IC is closer to zero than for the 99 (12m pre_2009 -0.007 against -0.070; post_2009 -0.035 against -0.083), and no max_dd_756 IC is at a tier.
- **Sector ranking** gives similar IC to market ranking for momentum pre-2009 (mom_12_1 3m 0.032 against 0.036) and near zero post-2009.
- **Spreads are noisy at both sizes.** Of the 144 rows, the spread has |EWC t| >= 2 only for `max_dd_756` (21 rows) and `rev_1m` (3 rows: 1m market pre_2009 -0.73 %, t -2.03; sector pre_2009 -0.92 %, t -3.56; sector all -0.49 %, t -2.72); none for the momentum or trend signals. Of those 24, only the two `max_dd_756` sector rows above are at a tier. `max_dd_756` market 12m spread -14.68 % (whole sample, t -3.17) is the largest unmarked.

Report-level summary, market ranking, `all` period, mom_12_1 IC (EWC t): 1m 0.018 (2.68), 3m 0.017 (1.47), 6m 0.017 (0.93), 12m 0.010 (0.41); was NW 2.06, 1.22, 0.94, 0.43.
