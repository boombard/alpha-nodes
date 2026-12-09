# Signal lab demo: 12-1 momentum in GB, DE and US, before and after 2009 (M9.11, TASK-136)

## 1. Header

- **Date:** 2026-12-08.
- **Commands:** `uv run alpha-nodes lab runs/m9_lab.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph` (GB and US) and `uv run alpha-nodes lab runs/m9_lab_de.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph-m9-de` (DE). Each was re-run with `--offline`; all report rows (336 for GB and US, 168 for DE) are identical to the online run, and only the wording of the exclusion lines differs (offline says "not stored" for the two GB and the two US symbols that failed online).
- **Config:** `runs/m9_lab.yaml`, `runs/m9_lab_de.yaml` (same settings, one file per store). Signals `mom_12_1`, `mom_6_1`, `rev_1m`, `vol_252`, `pct_above_ma_200`, `ma_slope_200_20`, `max_dd_756`; horizons 1, 3, 6, 12 months; market and sector ranking; formation from 1995-01; periods pre_2009 (to 2008-12) and post_2009; quartiles; `min_names` 20.
- **Stores and reports (JSON, kept in the stores, not the repo):**
  - GB and US: store `/Users/guy/projects/alpha-nodes/.lensgraph`, report `/Users/guy/projects/alpha-nodes/.lensgraph/lab/m9_lab-20261208T110237Z.json` (offline rerun `...T110821Z.json`).
  - DE: store `/Users/guy/projects/alpha-nodes/.lensgraph-m9-de`, report `/Users/guy/projects/alpha-nodes/.lensgraph-m9-de/lab/m9_lab_de-20261208T110811Z.json` (offline rerun `...T112916Z.json`).
- **Why DE had its own store:** the shared store held holiday filler bars from before TASK-138 (design/finance/providers.md, Data quality), and a store that only appends versions could not drop them. TASK-139 added `sources renormalise --retract` and cleaned the shared store (below), so DE now runs from `runs/m9_lab.yaml` on the shared store (`runs/m9_lab_de.yaml` is gone; `.lensgraph-m9-de` is left for the user to delete). Reports after the cleanup: `/Users/guy/projects/alpha-nodes/.lensgraph/lab/m9_lab-20261208T141133Z.json` (online) and `...T141152Z.json` (offline rerun).
- **Filler-bar check (AC 7).** A raw payload always contains the fillers; what matters is whether the stored price rows do. For each filler day `filler_bar_days` finds in the stored raw payloads, I looked for a `facts_prices` row on that entity and date:

| store | venue | filler days in raw payloads | present as stored rows |
|---|---|---|---|
| shared | XLON (GB) | 13,285 | 0 |
| shared | XNYS (US) | 0 | 0 |
| shared | XETR (DE) | 182 (47 symbols) | 182 |
| shared | XWBO | 72 (6 symbols) | 72 |
| shared | XPAR | 1 (1 symbol) | 1 |
| DE store | XETR | 4,803 | **0** |

  So GB and US are clean in the shared store and the DE store holds none. The shared store's stale DE rows are why DE was run elsewhere. (My first count, run before the GB fetch and over raw payloads only, gave the same XETR, XWBO and XPAR numbers; the table above is the proper check.) Nothing was deleted from the shared store at that point.

- **Cleanup (TASK-139, 2026-12-08).** Backup `.lensgraph/sources.duckdb.bak-task139` (local), then `lensgraph sources renormalise prices yfinance --retract --config runs/m9_lab.yaml` (normaliser v3, 794 raw responses read, 0 rows written, **255 rows retracted**: DE 182, VI 72, PA 1). GB (`.L`) and US fact counts are unchanged. The same filler check afterwards:

| store | venue | filler days in raw payloads | present as stored rows |
|---|---|---|---|
| shared | XLON (GB) | 13,285 | 0 |
| shared | XNYS (US) | 0 | 0 |
| shared | XETR (DE) | 182 (47 symbols) | **0** |
| shared | XWBO | 72 (6 symbols) | **0** |
| shared | XPAR | 1 (1 symbol) | **0** |
| shared | XAMS, XASX, XCSE, XSWX | 0 | 0 |

- **DE on the shared store, compared with the first DE report.** GB and US: all 168 rows each identical to the first report (max difference 0). DE: 168 rows, 50 differ in IC by more than 0.003 and 81 in spread by more than 0.1 % (largest 0.032 IC, 1.9 % spread; median 0.0014 and 0.09 %). The signs and the story are unchanged (for example mom_12_1, market ranking, 3m, all: IC 0.0693 against 0.0683; mom_6_1 0.0528 against 0.0520), but the small-IC signals move most (vol_252 3m all 0.0025 against -0.0007). The likely cause is the universe: the screen now gives 203 members (205 before). I1V.DE and NA9.DE are in, 1INN.DE, CCC3.DE, SNG.DE and BNP.DE are out, because the shared store's listing and profile snapshots were fetched on a different run than the DE store's, and DE suspect bars fell from 507 to 498 (`missing_sessions:1` 452 to 443). I did not isolate it further (for example by pinning the DE members).

## 2. Universe and coverage

| market | venue | screen | members | with prices | exclusions | late starts | suspect bars | first date with >= 20 names |
|---|---|---|---|---|---|---|---|---|
| GB | XLON | IG UK share dealing, market cap >= 300m USD, ADV >= 1m USD | 345 | 343 | 2 fetch errors (EVPL.L, SER.L: "no bars for a range with N sessions") | 225 | 2,240 | 1995-01 |
| DE | XETR | same screen | 205 | 205 | none | 205 | 507 | about 1999-06 (115 pre-2009 dates) |
| US | XNYS | the spike's 99 large caps, pinned | 99 | 97 | 2 without a profile | 25 | 31 | 1995-01 |

Median names per date (market ranking, 1m horizon): GB 157 pre and 282 post; DE 89 pre and 161 post; US 81 pre and 97 post. Late starts are names whose first bar is after 1995-01, so the early years are thinner than the membership suggests; DE has no name with history from 1995, which is why its first usable month is later.

Suspect bars (kept, flagged): GB 1,874 of 2,240 are `non_session_bar` (bars on non-session days that carry volume or a price move, so not fillers), 252 `missing_sessions:1`, 53 `split_like_jump`, 45 `jump_x100`. DE 452 of 507 are `missing_sessions:1`. US has 31 dividend-yield flags only.

**Limits.**
- *Survivorship:* universes are today's listings, so two opposing effects apply: dropping delisted losers understates a momentum spread (US evidence), while names that are in the universe because they did well afterwards overstate it. The net sign of the spread is unknown; the long-only top bucket is likely overstated, size not measured (survivorship note: signal-lab-survivorship.md). The US set is the spike's hand-picked 99 survivors of 2008, which flatters pre-2009 results most.
- *Renames and ticker reuse:* a symbol is one series; a renamed or reused ticker is not stitched, and a listing that moved venue is only seen from its current one.
- *Currency:* the lab works in each market's local currency returns (no FX effect).
- *GB and DE* are limited to the venue screen and IG UK's list, not the whole country.

## 3. 12-1 momentum

Net spread is the top-minus-bottom quartile spread less the assumed cost (GB 60 bps buy and 10 bps sell, DE 15 and 15, US 10 and 10, per trade, from `runs/`), at the measured turnover. Top excess is the long-only view: the top quartile's return less the average name's. Spread and top excess are percent per month (the lab's per-formation-date value, averaged). NW t uses the lab's lag rule and small-sample factor.

### GB (345 members)

| ranking | h | period | names | IC (NW t) | spread %/mo (NW t) | top excess % | net spread % | turnover |
|---|---|---|---|---|---|---|---|---|
| market | 1m | pre_2009 | 157 | 0.058 (3.90) | 0.42 (0.60) | 0.39 | 0.12 | 0.22 |
| market | 1m | post_2009 | 282 | 0.025 (1.94) | 0.05 (0.12) | 0.28 | -0.24 | 0.21 |
| market | 3m | pre_2009 | 157 | 0.087 (3.81) | 1.27 (0.72) | 1.13 | 0.77 | 0.36 |
| market | 3m | post_2009 | 282 | 0.035 (1.70) | 0.11 (0.09) | 0.80 | -0.39 | 0.36 |
| market | 6m | pre_2009 | 157 | 0.099 (3.20) | 0.42 (0.14) | 1.30 | -0.27 | 0.50 |
| market | 6m | post_2009 | 280 | 0.044 (1.85) | 0.49 (0.22) | 1.52 | -0.23 | 0.53 |
| market | 12m | pre_2009 | 157 | 0.074 (1.80) | -4.08 (-0.67) | 0.44 | -5.06 | 0.71 |
| market | 12m | post_2009 | 278 | 0.058 (1.97) | 2.68 (0.87) | 3.23 | 1.68 | 0.72 |
| sector | 1m | pre_2009 | 157 | 0.052 (4.05) | 0.69 (1.09) | 0.45 | 0.37 | 0.23 |
| sector | 1m | post_2009 | 282 | 0.025 (2.26) | 0.02 (0.04) | 0.25 | -0.29 | 0.22 |
| sector | 3m | pre_2009 | 157 | 0.083 (4.50) | 2.04 (1.24) | 1.51 | 1.54 | 0.37 |
| sector | 3m | post_2009 | 282 | 0.037 (1.98) | 0.01 (0.01) | 0.64 | -0.49 | 0.37 |
| sector | 6m | pre_2009 | 157 | 0.102 (4.34) | 2.66 (0.96) | 2.11 | 1.96 | 0.50 |
| sector | 6m | post_2009 | 280 | 0.043 (2.07) | -0.08 (-0.04) | 1.18 | -0.81 | 0.52 |
| sector | 12m | pre_2009 | 157 | 0.090 (2.72) | -0.36 (-0.07) | 1.84 | -1.32 | 0.68 |
| sector | 12m | post_2009 | 278 | 0.058 (2.49) | 1.58 (0.62) | 2.59 | 0.59 | 0.71 |

### DE (205 members)

| ranking | h | period | names | IC (NW t) | spread %/mo (NW t) | top excess % | net spread % | turnover |
|---|---|---|---|---|---|---|---|---|
| market | 1m | pre_2009 | 89 | 0.082 (3.99) | 1.12 (1.65) | 0.63 | 0.98 | 0.23 |
| market | 1m | post_2009 | 161 | 0.028 (2.48) | -0.24 (-0.30) | 0.24 | -0.36 | 0.20 |
| market | 3m | pre_2009 | 89 | 0.113 (3.62) | 3.31 (1.89) | 1.90 | 3.09 | 0.39 |
| market | 3m | post_2009 | 161 | 0.044 (2.25) | -0.91 (-0.42) | 0.65 | -1.13 | 0.36 |
| market | 6m | pre_2009 | 89 | 0.129 (3.17) | 4.56 (1.41) | 3.23 | 4.24 | 0.55 |
| market | 6m | post_2009 | 161 | 0.064 (2.62) | 0.09 (0.03) | 2.02 | -0.21 | 0.52 |
| market | 12m | pre_2009 | 89 | 0.106 (1.88) | 2.04 (0.37) | 2.91 | 1.59 | 0.75 |
| market | 12m | post_2009 | 161 | 0.061 (2.26) | 4.77 (1.49) | 4.79 | 4.35 | 0.72 |
| sector | 1m | pre_2009 | 89 | 0.067 (3.87) | 0.97 (1.89) | 0.47 | 0.82 | 0.23 |
| sector | 1m | post_2009 | 161 | 0.022 (2.17) | 0.13 (0.39) | 0.04 | -0.00 | 0.22 |
| sector | 3m | pre_2009 | 89 | 0.091 (3.46) | 2.96 (2.14) | 1.40 | 2.72 | 0.39 |
| sector | 3m | post_2009 | 161 | 0.037 (2.12) | -0.88 (-0.51) | 0.21 | -1.10 | 0.36 |
| sector | 6m | pre_2009 | 89 | 0.111 (3.34) | 4.50 (1.69) | 2.15 | 4.17 | 0.55 |
| sector | 6m | post_2009 | 161 | 0.053 (2.49) | -0.34 (-0.14) | 0.50 | -0.65 | 0.51 |
| sector | 12m | pre_2009 | 89 | 0.090 (2.15) | 4.93 (1.28) | 1.77 | 4.48 | 0.74 |
| sector | 12m | post_2009 | 161 | 0.050 (2.02) | 3.19 (1.13) | 3.35 | 2.77 | 0.70 |

### US (99 pinned large caps)

| ranking | h | period | names | IC (NW t) | spread %/mo (NW t) | top excess % | net spread % | turnover |
|---|---|---|---|---|---|---|---|---|
| market | 1m | pre_2009 | 81 | 0.031 (1.95) | 0.88 (1.95) | 0.59 | 0.79 | 0.23 |
| market | 1m | post_2009 | 97 | 0.005 (0.34) | -0.10 (-0.29) | 0.10 | -0.19 | 0.22 |
| market | 3m | pre_2009 | 81 | 0.042 (1.77) | 1.97 (1.70) | 1.65 | 1.82 | 0.37 |
| market | 3m | post_2009 | 97 | 0.000 (0.00) | -0.53 (-0.50) | 0.23 | -0.68 | 0.38 |
| market | 6m | pre_2009 | 81 | 0.047 (1.47) | 2.85 (1.19) | 2.53 | 2.65 | 0.50 |
| market | 6m | post_2009 | 97 | 0.010 (0.34) | -0.86 (-0.44) | 0.86 | -1.07 | 0.53 |
| market | 12m | pre_2009 | 81 | 0.033 (0.75) | 1.66 (0.43) | 2.86 | 1.37 | 0.69 |
| market | 12m | post_2009 | 97 | 0.003 (0.08) | -2.86 (-0.96) | 1.09 | -3.16 | 0.73 |
| sector | 1m | pre_2009 | 81 | 0.017 (1.23) | 0.24 (0.73) | 0.30 | 0.14 | 0.24 |
| sector | 1m | post_2009 | 97 | 0.010 (0.79) | 0.11 (0.38) | 0.14 | 0.02 | 0.22 |
| sector | 3m | pre_2009 | 81 | 0.022 (1.00) | 0.48 (0.53) | 0.86 | 0.32 | 0.39 |
| sector | 3m | post_2009 | 97 | 0.011 (0.57) | -0.09 (-0.11) | 0.28 | -0.24 | 0.36 |
| sector | 6m | pre_2009 | 81 | 0.033 (1.13) | 0.19 (0.11) | 1.41 | -0.02 | 0.52 |
| sector | 6m | post_2009 | 97 | 0.025 (1.11) | -0.16 (-0.11) | 0.76 | -0.37 | 0.51 |
| sector | 12m | pre_2009 | 81 | 0.017 (0.45) | -2.08 (-0.60) | 0.91 | -2.37 | 0.69 |
| sector | 12m | post_2009 | 97 | 0.028 (0.99) | -1.56 (-0.61) | 0.71 | -1.84 | 0.70 |

**Reading.**
- **IC is positive almost everywhere and clearly pre-2009.** Pre-2009 market-ranked IC at 1m is 0.058 (GB, NW t 3.90), 0.082 (DE, 3.99) and 0.031 (US, 1.95); at 3m 0.087, 0.113 and 0.042 (1.77). Post-2009 it falls by half or more: GB 0.025 (1.94), DE 0.028 (2.48), US 0.005 (0.34).
- **The US has no post-2009 signal in this set.** IC is 0.00 to 0.01 at every horizon, spreads are negative, and only the 12m sector row is positive (0.028, t 0.99, not significant).
- **Quartile spreads are much weaker than IC.** The IC is a cross-sectional rank statistic over every name; the spread uses the two extreme quartiles and is noisy: most spread NW t values are below 2 even where IC t exceeds 3. The exceptions are DE pre-2009 3m sector (2.96 %, t 2.14) and the US pre-2009 1m market (0.88 %, t 1.95).
- **Costs decide GB.** Pre-2009 3m market spread 1.27 % falls to 0.77 % net, and every post-2009 GB spread at 1m, 3m and 6m is negative net. DE and US costs are small against their spreads.
- **Decay with horizon.** IC peaks at 6m pre-2009 (GB 0.099, DE 0.129) and the NW t falls at 12m because the lag grows with overlap; post-2009 IC is flatter across horizons (GB 0.025 to 0.058, DE 0.028 to 0.064).
- **Top excess (long-only).** Positive in every row but small post-2009 at short horizons (GB 0.28 % at 1m, DE 0.24 %, US 0.10 %); post-2009 12m top excess is larger (GB 3.23 %, DE 4.79 %, US 1.09 %) with a turnover of 0.72.
- **Sector vs market ranking.** Pre-2009 the IC is similar, sector slightly lower except GB 6m (0.102 vs 0.099) and GB 12m (0.090 vs 0.074), where sector is higher. Post-2009 the sector-ranked IC is about the same as market-ranked (GB 3m 0.037 vs 0.035; DE 6m 0.053 vs 0.064), and for the US the 12m sector IC (0.028) is slightly above the market one (0.003) but not significant.

## 4. The other components alone

Market ranking, 3-month horizon, rank IC with NW t, and quartile spread (%) with NW t. Spread sign: top quartile of the signal minus bottom, so `vol_252` and `max_dd_756` are evaluated as raw values (a negative spread means low volatility or a shallow drawdown wins, if the signal is read as a risk measure).

### GB
| signal | pre_2009 IC (NW t) | pre_2009 spread % (NW t) | post_2009 IC (NW t) | post_2009 spread % (NW t) |
|---|---|---|---|---|
| mom_6_1 | 0.066 (3.93) | 0.59 (0.37) | 0.024 (1.63) | 0.17 (0.19) |
| rev_1m | -0.006 (-0.51) | -0.39 (-0.50) | -0.004 (-0.42) | -0.28 (-0.68) |
| vol_252 | -0.038 (-2.05) | -1.46 (-0.79) | 0.025 (1.16) | 3.19 (2.71) |
| pct_above_ma_200 | 0.057 (2.90) | -0.28 (-0.16) | 0.026 (1.55) | -0.19 (-0.18) |
| ma_slope_200_20 | 0.081 (3.64) | 1.44 (0.82) | 0.032 (1.61) | 0.00 (0.00) |
| max_dd_756 | 0.034 (1.49) | -1.38 (-0.63) | 0.002 (0.09) | -2.40 (-1.70) |

### DE
| signal | pre_2009 IC (NW t) | pre_2009 spread % (NW t) | post_2009 IC (NW t) | post_2009 spread % (NW t) |
|---|---|---|---|---|
| mom_6_1 | 0.089 (4.15) | 4.20 (3.24) | 0.031 (2.03) | -0.29 (-0.20) |
| rev_1m | 0.001 (0.06) | 0.62 (0.54) | 0.014 (1.29) | 0.03 (0.04) |
| vol_252 | -0.086 (-2.31) | -1.83 (-0.85) | 0.046 (2.07) | 2.57 (1.15) |
| pct_above_ma_200 | 0.097 (4.41) | 3.91 (2.99) | 0.045 (2.84) | -0.55 (-0.26) |
| ma_slope_200_20 | 0.112 (4.02) | 4.12 (2.82) | 0.053 (2.87) | -0.51 (-0.23) |
| max_dd_756 | 0.088 (2.56) | 2.03 (0.97) | -0.007 (-0.29) | -2.71 (-2.18) |

### US
| signal | pre_2009 IC (NW t) | pre_2009 spread % (NW t) | post_2009 IC (NW t) | post_2009 spread % (NW t) |
|---|---|---|---|---|
| mom_6_1 | 0.010 (0.61) | 1.31 (1.39) | -0.007 (-0.39) | -0.39 (-0.44) |
| rev_1m | -0.024 (-1.84) | -0.26 (-0.41) | -0.005 (-0.39) | -0.05 (-0.11) |
| vol_252 | 0.035 (1.12) | 3.66 (1.90) | 0.085 (2.94) | 3.99 (3.50) |
| pct_above_ma_200 | -0.002 (-0.12) | 0.48 (0.46) | -0.003 (-0.18) | -0.28 (-0.32) |
| ma_slope_200_20 | 0.040 (1.72) | 2.04 (1.74) | 0.012 (0.57) | -0.09 (-0.09) |
| max_dd_756 | -0.025 (-0.99) | -2.75 (-1.97) | -0.061 (-2.09) | -3.12 (-2.77) |

Sector ranking, 3-month IC (NW t):

GB
| signal | pre_2009 IC (NW t) | post_2009 IC (NW t) |
|---|---|---|
| mom_6_1 | 0.053 (3.57) | 0.020 (1.45) |
| rev_1m | -0.028 (-2.74) | -0.012 (-1.50) |
| vol_252 | -0.023 (-1.28) | 0.019 (1.05) |
| pct_above_ma_200 | 0.030 (1.73) | 0.016 (1.05) |
| ma_slope_200_20 | 0.069 (3.63) | 0.028 (1.54) |
| max_dd_756 | 0.027 (1.38) | 0.001 (0.07) |

DE
| signal | pre_2009 IC (NW t) | post_2009 IC (NW t) |
|---|---|---|
| mom_6_1 | 0.078 (4.01) | 0.017 (1.22) |
| rev_1m | -0.026 (-1.85) | 0.009 (1.02) |
| vol_252 | -0.058 (-2.00) | 0.027 (1.40) |
| pct_above_ma_200 | 0.074 (3.63) | 0.031 (2.03) |
| ma_slope_200_20 | 0.087 (3.67) | 0.040 (2.40) |
| max_dd_756 | 0.101 (3.14) | 0.002 (0.08) |

US
| signal | pre_2009 IC (NW t) | post_2009 IC (NW t) |
|---|---|---|
| mom_6_1 | 0.005 (0.31) | -0.008 (-0.48) |
| rev_1m | -0.031 (-2.32) | -0.013 (-1.08) |
| vol_252 | 0.027 (0.97) | 0.067 (3.27) |
| pct_above_ma_200 | -0.015 (-0.74) | -0.005 (-0.28) |
| ma_slope_200_20 | 0.022 (1.09) | 0.017 (0.93) |
| max_dd_756 | -0.026 (-1.10) | -0.036 (-1.63) |

All other horizons and rankings are in the JSON reports.

## 5. Answers to price-behaviour.md section 7, task 1

The question: which components carry signal in which market and period, ranked versus market-wide, how post-2009 decays, and what costs do.

1. **Which components carry signal.**
   - **GB and DE pre-2009:** trend and momentum components all do: `mom_12_1`, `mom_6_1`, `pct_above_ma_200` and `ma_slope_200_20` have 3m IC 0.057 to 0.113 with NW t 2.9 to 4.4. `ma_slope_200_20` is the strongest of the technical ones in both (GB 0.081, DE 0.112).
   - **GB and DE post-2009:** these fall to 0.02 to 0.05; in DE `pct_above_ma_200` (0.045, t 2.84) and `ma_slope_200_20` (0.053, t 2.87) keep their significance while `mom_12_1` 3m is 0.044 (2.25); in GB only the momentum ICs (sector-ranked `mom_12_1` NW t 2.0 to 2.5) pass t 2, and the `vol_252` spread (3.19 %, t 2.71).
   - **US:** momentum and trend components show nothing in either period in this set (IC within +-0.01 for most), except `ma_slope_200_20` pre-2009 (0.040, t 1.72, weak).
   - **`rev_1m`** is near zero in GB and DE and negative in the US and in sector ranking pre-2009 (US sector 3m -0.031, t -2.32; GB sector -0.028, -2.74). A negative IC means last month's winners lag, the short-term reversal effect, but it is small.
   - **`vol_252`** flips sign: negative IC pre-2009 in GB (-0.038) and DE (-0.086), positive after in every market and strongest in the US (0.085, t 2.94; spread 3.99 %, t 3.50). High-volatility names did better after 2009 in this universe, the opposite of the low-volatility anomaly; with survivorship bias this is the least trustworthy result and is not evidence for scoring against low volatility.
   - **`max_dd_756`** is positive pre-2009 in DE (0.088) and negative in the US post-2009 (-0.061, t -2.09; spread -3.12 %, t -2.77): deeper past drawdowns are followed by lower returns in the US post-2009, shallower ones by higher. Evidence is mixed across markets.
2. **Ranked (sector) versus market-wide.** Differences are small. Sector ranking raises IC t in several GB and DE rows (GB 3m pre-2009 4.50 vs 3.81) and makes `rev_1m` clearly negative. It does not rescue the US. Absolute versus ranked scoring inside the lens is not tested here (M10).
3. **Post-2009 decay.** Real and large for momentum in all three markets: IC drops by about 50 to 90 % in the 1m to 6m rows and the quartile spreads vanish. The US result (zero) is the stronger decay; part of it is the small, survivor-only US set. GB and DE keep a smaller but statistically visible IC (NW t 1.7 to 2.5).
4. **What costs do.** At the assumed costs GB's post-2009 momentum spreads are negative net at 1m, 3m and 6m; its 12m spread (2.68 % gross, 1.68 % net) is the only GB post-2009 spread that survives. DE and US are cost-insensitive but have no post-2009 spread to protect (DE 12m is the exception: 4.77 % gross, 4.35 % net, NW t 1.49). Turnover is 0.2 at 1m and 0.7 at 12m.

**What the lab cannot answer yet.**
- The combined lens score (weights, redundancy between momentum, trend and slope, double counting): M12.
- Absolute versus ranked scoring inside the lens, thresholds and bands: M10.
- Anything about delisted names, point-in-time constituents, or total-return trend inputs (price-behaviour.md section 7, task 2).
- Japan and other markets: out of scope for this demo.

## 6. Spike cross-check and speed

**Cross-check (AC 4).** US pinned rows, `mom_12_1`, market ranking, pre_2009:

| row | spike | lab | difference |
|---|---|---|---|
| 1m IC | 0.0309 | 0.03096 | 0.0001 (limit 0.003) |
| 1m spread % | 0.842 | 0.884 | 0.042 (limit 0.1) |
| 1m IC NW t | 1.95 | 1.95 | 0.00 |
| 1m spread NW t | 1.85 | 1.95 | +0.10 |
| 3m IC | 0.0418 | 0.0420 | 0.0002 (limit 0.003) |
| 3m IC NW t | 1.78 | 1.77 | -0.01 |

IC and spread agree within the limits. The 1m spread t is 0.10 higher in the lab, not 0.3 % lower. **Cause (TASK-143): the two quartile definitions put names in different buckets on 28 of the 168 dates; nothing else differs.** Compared step by step on the same US pinned panel (`--offline`, shared store, `mom_12_1`, market ranking, 1m, pre_2009):

| step | spike | lab | effect on the t |
|---|---|---|---|
| formation dates (`n`) | 168 (1995-01..2008-12) | 168, same dates | none |
| dates absent (NaN spread) | 0 | 0 | none |
| NW lag | `nw_lag(168, 1)` = 4 | 4 | none |
| kernel | Bartlett, no small-sample factor | Bartlett, `n/(n-1)` factor | -0.006 (1.960 to 1.954 on the lab series, -0.3 %, as TASK-136 expected) |
| quartile buckets | `qcut` of the rank (near-equal sizes) | `floor(pct * 4)`, `pct = (r-1)/(n-1)` | mean 0.842 % to 0.884 %; t 1.855 to 1.960 (+0.105) |

Per-date spreads are identical on 140 dates and differ on 28 (largest gap 1.98 percentage points); the names per date are 71 to 81, so most months are not a multiple of 4 and the two rules move the boundary names differently. Applying the spike's kernel to the lab's series gives 1.960, and the lab's kernel to the spike's series gives 1.849, so the whole gap is the bucket rule and the kernel is right. The lab's rule is the one design/finance/evaluation.md documents (Rank IC and buckets, `min(floor(pct * q), q - 1)`), so this is a legitimate difference, not a defect; no code changed. The IC rows match because the rank IC does not use buckets. The means test in the criteria is looser than this (0.1 percentage points), which is why it passed.

**Speed (AC 5).** Budget: 3,000 symbols x 30 years under 30 s and 3 GB, 500 symbols under 15 s (library evaluation, section 5).

| | wall time |
|---|---|
| `scripts/lab_bench.py`, 500 symbols | 1.87 s, 0.36 GB RSS |
| `scripts/lab_bench.py`, 3,000 symbols | 12.87 s, 0.97 GB RSS (signals 5.70 s, metrics 7.17 s) |
| GB (343 names) real: panel / signals / metrics | 516.8 s / 1.17 s / 0.96 s |
| DE (205 names) real: panel / signals / metrics | 330.8 s / 0.64 s / 0.59 s |
| US (97 names) real: panel / signals / metrics | 149.8 s / 0.41 s / 0.32 s |

The synthetic and real results differ at one stage: the **panel stage** (loading the store, fetching, building the panel) took minutes on real data because it includes the first-run fetch from Yahoo at 2 requests/s and the store reads, while the benchmark builds its panel in memory (0.14 s for 500 symbols, 0.66 s for 3,000, from the `lab_bench.py` output above) and does not budget it. The budgeted stages (signals and metrics) are far faster on real data than the benchmark, simply because the real universes are 100 to 350 names, not 3,000. The budget has not been tested at the real scale of a 3,000-name market; at 343 names it holds with a wide margin. (The GB and US panel times are first-run times; the offline reruns read from the store.)

## 7. Proposed follow-ups (not created)

1. **Clean the shared store of stale filler bars.** XETR 182 bars in 47 of 61 raw payloads (47 symbols), XWBO 72 in 6 of 6, XPAR 1 in 1, all present as stored price rows in `/Users/guy/projects/alpha-nodes/.lensgraph`. Campaigns share that store; the options are deleting those rows or rebuilding it. GB and US are clean. After a cleanup DE can move back onto the shared store and `runs/m9_lab_de.yaml` can be merged into `runs/m9_lab.yaml`. **Done in TASK-139:** `sources renormalise prices yfinance --retract` removed them (255 rows), DE is on the shared store and `runs/m9_lab_de.yaml` is merged into `runs/m9_lab.yaml` (section 1).
2. **Point-in-time or delisting-aware universe** so the survivorship bias can be measured, starting with the US set (a broader US screen than 99 hand-picked survivors). See signal-lab-survivorship.md; no paid data for now, so this stays parked (TASK-155 to 158).
3. **A larger US universe**, since the zero post-2009 result may partly be the small set.
4. **Total-return basis for `pct_above_ma_200` and `ma_slope_200_20`** (price-behaviour.md, task 2), now that these two are the strongest technical components in GB and DE.
5. **Check `vol_252` sign flip** with a delisting-aware universe before any scoring decision; do not score for low volatility on this evidence. *Superseded (user, 2026-12-08): volatility is a risk input, not a return signal, so it is not rechecked as one (design/finance/evaluation.md, Evaluation).*
6. **A GB-specific cost study:** stamp duty decides whether any GB spread survives; test a long-only variant with a holding band at 6 to 12 months.
7. ~~**Explain why the lab's NW t isn't lower than the spike's**~~ Done in TASK-143: the lab and spike differ only in the quartile bucket rule (section 6); the NW lag, `n` and kernel agree.
8. ~~**Report the quartile-spread NW t next to IC t in the lens-facing summary**, since they disagree often.~~ Done in TASK-143: the text report has a per-market summary block with a `disagree` flag (design/finance/evaluation.md, Signal lab, Running it).
