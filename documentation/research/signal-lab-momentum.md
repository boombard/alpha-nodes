# Signal lab demo: 12-1 momentum in GB, DE and US, before and after 2009 (M9.11, TASK-136; re-read TASK-151)

## 1. Header

- **Re-read (2026-12-09, TASK-151): re-read under EWC / fixed-b / multiple-testing tiers.** The numbers in sections 2 to 5 and 7 were first read against t 2 with a Newey-West t (2026-12-08, TASK-136). TASK-148 made the **EWC t** (Student `t_nu`, `nu = floor(0.4 n^(2/3))`) the headline and gave the Newey-West t a fixed-b p-value; TASK-149 added the one-month profile (k = 1..12); TASK-150 added the multiple-testing tiers and the top-excess t. This note is rewritten in place: every reading quotes the EWC t, with its tier (`*` = p < 0.0027, an EWC t of about 3.4 to 4.5 at this run's `nu`, not t 3; `**` = Holm 5 % over the run's family and p < 0.0027; unmarked = exploratory). The old NW t is kept only where it explains a change. **Family size N = 3,024** (every IC, spread and top-excess p-value of the 504 rows, plus 756 sector-ranking profile points that are in the JSON only), of which **D = 966** are distinct hypotheses (all period, k = 1 profile points not repeated). The report finds **2 Holm discoveries of 3,024** (the one IC below, counted twice: as the 1m row and as its k = 1 profile point) and **0 BHY discoveries (FDR 5 %) of 966**. **Outcome:** only one row reaches `**` (GB sector-ranked `rev_1m`, 1m, whole sample: IC -0.032, EWC t -5.59), no post-2009 row reaches even `*`, and the `*` rows are pre-2009 or whole-sample rows (section 5 lists them). The IC point estimates stand; most of the pre-2009 "t 3 to 4" readings drop to exploratory.
- **Rerun:** `uv run alpha-nodes lab runs/m9_lab.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph --offline`, one run for GB, US and DE (the shared store, after TASK-139). Report (JSON, in the store, not the repo): `/Users/guy/projects/alpha-nodes/.lensgraph/lab/m9_lab-20261209T084832Z.json`, rerun on 2026-12-09 under the Holm tiers (TASK-161); it matches the earlier TASK-151 report `...T044339Z.json` in every IC, spread, top excess and turnover value, and no cell changed tier. GB and US numbers (IC, spread, top excess, net spread, turnover) are unchanged from the 2026-12-08 run; DE moved slightly because it now runs on the shared store with 203 members (section 1, last bullet).

- **Original run date:** 2026-12-08 (the commands, reports and checks below are that run's).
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
| DE | XETR | same screen | 203 | 203 | none | 203 | 498 | about 1999-06 (115 pre-2009 dates) |
| US | XNYS | the spike's 99 large caps, pinned | 99 | 97 | 2 without a profile | 25 | 31 | 1995-01 |

Median names per date (market ranking, 1m horizon): GB 157 pre and 282 post; DE 87 pre and 158 post (203 members, 2026-12-09 rerun; 89 and 161 with 205 members before); US 81 pre and 97 post. Late starts are names whose first bar is after 1995-01, so the early years are thinner than the membership suggests; DE has no name with history from 1995, which is why its first usable month is later.

Suspect bars (kept, flagged): GB 1,874 of 2,240 are `non_session_bar` (bars on non-session days that carry volume or a price move, so not fillers), 252 `missing_sessions:1`, 53 `split_like_jump`, 45 `jump_x100`. DE 443 of 498 are `missing_sessions:1`. US has 31 dividend-yield flags only.

**Limits.**
- *Survivorship:* universes are today's listings, so two opposing effects apply: dropping delisted losers understates a momentum spread (US evidence), while names that are in the universe because they did well afterwards overstate it. The net sign of the spread is unknown; the long-only top bucket is likely overstated, size not measured (survivorship note: signal-lab-survivorship.md). The US set is the spike's hand-picked 99 survivors of 2008, which flatters pre-2009 results most.
- *Renames and ticker reuse:* a symbol is one series; a renamed or reused ticker is not stitched, and a listing that moved venue is only seen from its current one.
- *Currency:* the lab works in each market's local currency returns (no FX effect).
- *GB and DE* are limited to the venue screen and IG UK's list, not the whole country.

## 3. 12-1 momentum

Net spread is the top-minus-bottom quartile spread less the assumed cost (GB 60 bps buy and 10 bps sell, DE 15 and 15, US 10 and 10, per trade, from `runs/`), at the measured turnover. Top excess is the long-only view: the top quartile's return less the average name's. Spread and top excess are percent per month (the lab's per-formation-date value, averaged). Each `(t)` is the **EWC t** against Student `t_nu` (p in its own column for IC); `\*` = tier t 3 (p < 0.0027) and `\*\*` = tier strong (Holm 5 % over N = 3,024 and p < 0.0027); no marker = exploratory. No row of these tables is `**`. Where the old NW t read differently it is quoted in section 3's reading.

### GB (345 members)

| ranking | h | period | names | IC (EWC t) | IC p | spread %/mo (EWC t) | top excess %/mo (EWC t) | net spread % | turnover |
|---|---|---|---|---|---|---|---|---|---|
| market | 1m | pre_2009 | 157 | 0.058 (4.06)\* | 0.00159 | 0.42 (0.66) | 0.39 (1.78) | 0.12 | 0.22 |
| market | 1m | post_2009 | 282 | 0.025 (1.61) | 0.129 | 0.05 (0.09) | 0.28 (1.11) | -0.24 | 0.21 |
| market | 3m | pre_2009 | 157 | 0.087 (3.45) | 0.00482 | 1.27 (0.71) | 1.13 (1.99) | 0.77 | 0.36 |
| market | 3m | post_2009 | 282 | 0.035 (1.34) | 0.2 | 0.11 (0.06) | 0.80 (1.01) | -0.39 | 0.36 |
| market | 6m | pre_2009 | 157 | 0.099 (2.56) | 0.025 | 0.42 (0.11) | 1.30 (1.08) | -0.27 | 0.50 |
| market | 6m | post_2009 | 280 | 0.044 (1.48) | 0.161 | 0.49 (0.16) | 1.52 (1.06) | -0.23 | 0.53 |
| market | 12m | pre_2009 | 157 | 0.074 (1.63) | 0.13 | -4.08 (-0.59) | 0.44 (0.18) | -5.06 | 0.71 |
| market | 12m | post_2009 | 278 | 0.058 (1.85) | 0.0866 | 2.68 (0.79) | 3.23 (1.99) | 1.68 | 0.72 |
| sector | 1m | pre_2009 | 157 | 0.052 (4.13)\* | 0.00138 | 0.69 (1.04) | 0.45 (1.78) | 0.37 | 0.23 |
| sector | 1m | post_2009 | 282 | 0.025 (1.92) | 0.075 | 0.02 (0.03) | 0.25 (1.04) | -0.29 | 0.22 |
| sector | 3m | pre_2009 | 157 | 0.083 (4.54)\* | 0.000677 | 2.04 (1.08) | 1.51 (2.10) | 1.54 | 0.37 |
| sector | 3m | post_2009 | 282 | 0.037 (1.58) | 0.135 | 0.01 (0.01) | 0.64 (0.92) | -0.49 | 0.37 |
| sector | 6m | pre_2009 | 157 | 0.102 (3.49) | 0.00445 | 2.66 (0.75) | 2.11 (1.76) | 1.96 | 0.50 |
| sector | 6m | post_2009 | 280 | 0.043 (1.70) | 0.111 | -0.08 (-0.03) | 1.18 (0.94) | -0.81 | 0.52 |
| sector | 12m | pre_2009 | 157 | 0.090 (2.38) | 0.0345 | -0.36 (-0.06) | 1.84 (0.79) | -1.32 | 0.68 |
| sector | 12m | post_2009 | 278 | 0.058 (2.30) | 0.0386 | 1.58 (0.54) | 2.59 (1.83) | 0.59 | 0.71 |

### DE (203 members)

| ranking | h | period | names | IC (EWC t) | IC p | spread %/mo (EWC t) | top excess %/mo (EWC t) | net spread % | turnover |
|---|---|---|---|---|---|---|---|---|---|
| market | 1m | pre_2009 | 87 | 0.084 (4.09) | 0.00272 | 1.16 (1.87) | 0.62 (1.86) | 1.02 | 0.23 |
| market | 1m | post_2009 | 158 | 0.027 (1.95) | 0.0716 | -0.25 (-0.27) | 0.24 (0.69) | -0.37 | 0.20 |
| market | 3m | pre_2009 | 87 | 0.117 (3.18) | 0.0111 | 3.46 (1.88) | 1.91 (1.77) | 3.23 | 0.39 |
| market | 3m | post_2009 | 158 | 0.043 (1.70) | 0.111 | -0.98 (-0.34) | 0.66 (0.64) | -1.20 | 0.36 |
| market | 6m | pre_2009 | 87 | 0.133 (2.48) | 0.0347 | 4.82 (1.21) | 3.34 (1.44) | 4.49 | 0.55 |
| market | 6m | post_2009 | 158 | 0.063 (2.15) | 0.0495 | -0.00 (-0.00) | 2.05 (1.39) | -0.31 | 0.52 |
| market | 12m | pre_2009 | 87 | 0.107 (1.54) | 0.157 | 2.27 (0.33) | 3.01 (0.71) | 1.82 | 0.75 |
| market | 12m | post_2009 | 158 | 0.062 (2.08) | 0.0581 | 4.82 (1.25) | 4.95 (2.54) | 4.39 | 0.72 |
| sector | 1m | pre_2009 | 87 | 0.068 (3.53) | 0.00637 | 0.98 (1.92) | 0.47 (1.80) | 0.83 | 0.24 |
| sector | 1m | post_2009 | 158 | 0.022 (1.85) | 0.0855 | 0.14 (0.31) | 0.02 (0.06) | 0.01 | 0.22 |
| sector | 3m | pre_2009 | 87 | 0.094 (2.97) | 0.0157 | 3.13 (1.90) | 1.42 (1.83) | 2.88 | 0.40 |
| sector | 3m | post_2009 | 158 | 0.037 (1.72) | 0.107 | -0.91 (-0.39) | 0.22 (0.21) | -1.13 | 0.37 |
| sector | 6m | pre_2009 | 87 | 0.114 (2.78) | 0.0214 | 4.71 (1.43) | 2.25 (1.42) | 4.37 | 0.55 |
| sector | 6m | post_2009 | 158 | 0.054 (2.12) | 0.0523 | -0.30 (-0.09) | 0.57 (0.27) | -0.61 | 0.51 |
| sector | 12m | pre_2009 | 87 | 0.093 (1.91) | 0.0884 | 4.96 (1.07) | 1.89 (0.75) | 4.51 | 0.73 |
| sector | 12m | post_2009 | 158 | 0.051 (1.85) | 0.0869 | 3.26 (0.96) | 3.44 (1.95) | 2.84 | 0.70 |

### US (99 pinned large caps)

| ranking | h | period | names | IC (EWC t) | IC p | spread %/mo (EWC t) | top excess %/mo (EWC t) | net spread % | turnover |
|---|---|---|---|---|---|---|---|---|---|
| market | 1m | pre_2009 | 81 | 0.031 (2.02) | 0.0664 | 0.88 (1.92) | 0.59 (2.06) | 0.79 | 0.23 |
| market | 1m | post_2009 | 97 | 0.005 (0.37) | 0.717 | -0.10 (-0.26) | 0.10 (0.57) | -0.19 | 0.22 |
| market | 3m | pre_2009 | 81 | 0.042 (1.51) | 0.156 | 1.97 (1.47) | 1.65 (2.05) | 1.82 | 0.37 |
| market | 3m | post_2009 | 97 | 0.000 (0.00) | 0.998 | -0.53 (-0.43) | 0.23 (0.42) | -0.68 | 0.38 |
| market | 6m | pre_2009 | 81 | 0.047 (1.11) | 0.288 | 2.85 (0.99) | 2.53 (1.53) | 2.65 | 0.50 |
| market | 6m | post_2009 | 97 | 0.010 (0.32) | 0.753 | -0.86 (-0.40) | 0.86 (0.88) | -1.07 | 0.53 |
| market | 12m | pre_2009 | 81 | 0.033 (0.60) | 0.556 | 1.66 (0.37) | 2.86 (1.14) | 1.37 | 0.69 |
| market | 12m | post_2009 | 97 | 0.003 (0.07) | 0.947 | -2.86 (-0.77) | 1.09 (0.68) | -3.16 | 0.73 |
| sector | 1m | pre_2009 | 81 | 0.017 (1.25) | 0.237 | 0.24 (0.87) | 0.30 (1.92) | 0.14 | 0.24 |
| sector | 1m | post_2009 | 97 | 0.010 (0.92) | 0.373 | 0.11 (0.33) | 0.14 (0.93) | 0.02 | 0.22 |
| sector | 3m | pre_2009 | 81 | 0.022 (0.93) | 0.372 | 0.48 (0.56) | 0.86 (1.92) | 0.32 | 0.39 |
| sector | 3m | post_2009 | 97 | 0.011 (0.59) | 0.562 | -0.09 (-0.10) | 0.28 (0.64) | -0.24 | 0.36 |
| sector | 6m | pre_2009 | 81 | 0.033 (0.92) | 0.376 | 0.19 (0.10) | 1.41 (1.45) | -0.02 | 0.52 |
| sector | 6m | post_2009 | 97 | 0.025 (1.03) | 0.319 | -0.16 (-0.09) | 0.76 (0.87) | -0.37 | 0.51 |
| sector | 12m | pre_2009 | 81 | 0.017 (0.37) | 0.72 | -2.08 (-0.55) | 0.91 (0.52) | -2.37 | 0.69 |
| sector | 12m | post_2009 | 97 | 0.028 (0.77) | 0.454 | -1.56 (-0.48) | 0.71 (0.48) | -1.84 | 0.70 |

**Whole sample (pre and post 2009 pooled), market ranking.** This is the row set the tiers and the long-only reading rest on, since the pooled series has the most dates. `IC NW t (p)` is the Newey-West t with the LLSW lag and its fixed-b p-value; the EWC and NW readings give the same tier on every row here.

### GB
| h | n | IC (EWC t) | IC p | IC NW t (fixed-b p) | spread %/mo (EWC t) | top excess %/mo (EWC t) | net spread % |
|---|---|---|---|---|---|---|---|
| 1m | 381 | 0.040 (4.71)\* | 0.000119 | 4.68 (0.0001) | 0.21 (0.70) | 0.33 (3.07) | -0.08 |
| 3m | 379 | 0.058 (3.85)\* | 0.00101 | 4.10 (0.0007) | 0.62 (0.66) | 0.94 (2.88) | 0.13 |
| 6m | 376 | 0.069 (2.93) | 0.00833 | 3.25 (0.00475) | 0.46 (0.23) | 1.42 (1.86) | -0.25 |
| 12m | 370 | 0.065 (2.34) | 0.0299 | 2.54 (0.0212) | -0.39 (-0.11) | 1.96 (1.36) | -1.38 |

### DE
| h | n | IC (EWC t) | IC p | IC NW t (fixed-b p) | spread %/mo (EWC t) | top excess %/mo (EWC t) | net spread % |
|---|---|---|---|---|---|---|---|
| 1m | 328 | 0.047 (4.33)\* | 0.000362 | 4.41 (0.00035) | 0.24 (0.35) | 0.37 (1.49) | 0.12 |
| 3m | 326 | 0.069 (4.44)\* | 0.000315 | 4.23 (0.00055) | 0.58 (0.30) | 1.10 (1.63) | 0.36 |
| 6m | 323 | 0.088 (3.92)\* | 0.000993 | 3.91 (0.0012) | 1.71 (0.63) | 2.51 (2.41) | 1.40 |
| 12m | 317 | 0.079 (2.83) | 0.011 | 3.00 (0.00975) | 3.89 (1.45) | 4.25 (2.52) | 3.46 |

### US
| h | n | IC (EWC t) | IC p | IC NW t (fixed-b p) | spread %/mo (EWC t) | top excess %/mo (EWC t) | net spread % |
|---|---|---|---|---|---|---|---|
| 1m | 381 | 0.016 (2.03) | 0.055 | 2.31 (0.0358) | 0.33 (1.49) | 0.32 (2.47) | 0.24 |
| 3m | 379 | 0.019 (1.23) | 0.231 | 1.44 (0.177) | 0.58 (0.83) | 0.86 (2.15) | 0.43 |
| 6m | 376 | 0.026 (1.07) | 0.296 | 1.41 (0.184) | 0.80 (0.50) | 1.60 (1.92) | 0.59 |
| 12m | 370 | 0.016 (0.50) | 0.623 | 0.68 (0.521) | -0.81 (-0.29) | 1.90 (1.35) | -1.10 |

**One-month profile (market ranking).** IC of `mom_12_1` at `t` against the return of month `t + k`, `k = 1..12`, per-month IC (EWC t) with the cumulative IC in brackets. This replaces the 1m-versus-12m comparison on raw IC, which mixed horizons that do not share a scale.

FAMILY 3024
| k | GB pre | GB post | DE pre | DE post | US pre | US post |
|---|---|---|---|---|---|---|
| 1 | 0.058 (4.06)\* [0.058] | 0.025 (1.61) [0.025] | 0.084 (4.09) [0.084] | 0.027 (1.95) [0.027] | 0.031 (2.02) [0.031] | 0.005 (0.37) [0.005] |
| 2 | 0.057 (3.53) [0.116] | 0.025 (1.85) [0.050] | 0.084 (4.02) [0.167] | 0.023 (1.54) [0.049] | 0.027 (1.57) [0.058] | -0.001 (-0.11) [0.003] |
| 3 | 0.050 (3.23) [0.165] | 0.019 (1.57) [0.069] | 0.069 (3.16) [0.236] | 0.020 (1.63) [0.069] | 0.016 (0.97) [0.074] | -0.003 (-0.27) [0.000] |
| 4 | 0.044 (2.52) [0.209] | 0.017 (1.68) [0.086] | 0.072 (2.71) [0.308] | 0.020 (1.61) [0.089] | 0.023 (1.20) [0.097] | 0.004 (0.44) [0.005] |
| 5 | 0.037 (1.82) [0.246] | 0.016 (1.91) [0.102] | 0.061 (2.43) [0.369] | 0.020 (1.67) [0.109] | 0.025 (1.20) [0.121] | 0.008 (0.76) [0.012] |
| 6 | 0.026 (1.41) [0.272] | 0.018 (2.24) [0.120] | 0.053 (2.25) [0.422] | 0.024 (2.27) [0.133] | 0.019 (0.96) [0.140] | 0.009 (0.67) [0.021] |
| 7 | 0.028 (1.58) [0.300] | 0.020 (1.86) [0.140] | 0.049 (1.82) [0.471] | 0.015 (1.21) [0.148] | 0.022 (1.23) [0.162] | 0.004 (0.37) [0.025] |
| 8 | 0.018 (0.99) [0.318] | 0.022 (1.84) [0.161] | 0.033 (1.11) [0.504] | 0.015 (1.30) [0.163] | 0.005 (0.26) [0.167] | 0.005 (0.44) [0.031] |
| 9 | 0.015 (0.97) [0.333] | 0.020 (1.82) [0.182] | 0.021 (0.71) [0.525] | 0.011 (1.01) [0.174] | -0.001 (-0.04) [0.166] | 0.003 (0.22) [0.034] |
| 10 | 0.011 (0.93) [0.343] | 0.018 (1.72) [0.200] | 0.025 (1.00) [0.550] | 0.004 (0.37) [0.178] | 0.015 (0.91) [0.181] | 0.002 (0.12) [0.035] |
| 11 | 0.010 (0.85) [0.353] | 0.014 (1.16) [0.214] | 0.019 (0.88) [0.569] | -0.002 (-0.19) [0.175] | 0.005 (0.30) [0.186] | 0.002 (0.10) [0.037] |
| 12 | 0.001 (0.13) [0.355] | 0.012 (1.21) [0.226] | 0.003 (0.12) [0.572] | 0.003 (0.25) [0.178] | -0.002 (-0.08) [0.185] | 0.004 (0.31) [0.041] |

**Reading.**
- **IC is positive almost everywhere and clearly pre-2009, but only GB pre-2009 1m clears a tier.** Pre-2009 market-ranked IC at 1m is 0.058 (GB, EWC t 4.06, p 0.0016, `*`), 0.084 (DE, 4.09, p 0.0027, just misses `*`: exploratory) and 0.031 (US, 2.02, exploratory). At 3m 0.087 (GB, 3.45, exploratory; was NW t 3.81), 0.117 (DE, 3.18, exploratory) and 0.042 (US, 1.51). The old reading "t 3.9 and 4.0 is clearly significant" becomes "one `*`, one borderline, the rest exploratory". Sector ranking is stronger in GB: 1m 0.052 (4.13, `*`) and 3m 0.083 (4.54, `*`).
- **Post-2009 IC is exploratory in every row.** 1m: GB 0.025 (1.61; was NW t 1.94), DE 0.027 (1.95; was 2.48), US 0.005 (0.37; was 0.34). The best post-2009 market-ranked rows are DE 6m 0.063 (2.15, p 0.0495) and 12m 0.062 (2.08), GB 12m 0.058 (1.85): p of about 0.05 against a family of 3,024, so suggestive at most.
- **The US has no post-2009 signal in this set.** IC is 0.00 to 0.01 at every horizon (t at most 1.03, sector 6m), spreads are negative at every market horizon; the old "12m sector row is positive" (0.028, NW t 0.99) is now EWC t 0.77.
- **Quartile spreads carry nothing in `mom_12_1`.** No spread EWC t in the three tables exceeds 1.92: DE pre-2009 market 1m 1.16 % (1.87), DE 3m 3.46 % (1.88), sector 3m 3.13 % (1.90) and US pre-2009 1m 0.88 % (1.92) are all exploratory. The old "exceptions" (DE pre-2009 3m sector 2.96 %, NW t 2.14; US pre-2009 1m 0.88 %, 1.95) did not move in tier: exploratory then, exploratory now. IC and spread disagree in the summary (`flag`) in all GB and DE `mom_12_1` rows.
- **Costs decide GB.** Unchanged (they do not depend on t): pre-2009 3m market spread 1.27 % falls to 0.77 % net, and every post-2009 GB spread at 1m, 3m and 6m is negative net. DE and US costs are small against their spreads, which are themselves exploratory.
- **Horizon, from the profile (replaces "IC peaks at 6m").** The monthly IC is front-loaded and decays: GB pre-2009 0.058 at k = 1, 0.050 at k = 3, 0.026 at k = 6 and 0.001 at k = 12, with only k = 1 at `*` and the t below 2 from k = 5; DE pre-2009 0.084 at k = 1 and 2, then 0.053 at k = 6 (2.25), 0.003 at k = 12; the whole-sample DE profile (JSON and text report, not tabled) has `*` at k = 1 to 3 (0.047, 0.044, 0.037) and is exploratory from k = 4. The cumulative IC reaches 0.355 (GB pre) and 0.572 (DE pre) by k = 12 but almost all of it is earned by k = 6 (0.272 and 0.422). So the raw-IC rise to 6m in the old tables (GB 0.099, DE 0.129) is accumulation of the first months, not a stronger signal at 6m, and the 12m raw IC falling is the effect running out. Post-2009 the profile is flat and low (GB 0.012 to 0.025 throughout, k = 6 the only t above 2 at 2.24; DE 0.027 falling to 0.003, k = 6 at 2.27; US -0.003 to 0.009): no month is distinguishable from the others at this sample size, so no post-2009 horizon preference can be read.
- **Top excess (long-only), quoting the top-excess t.** Whole sample, market ranking: GB 0.33 % (EWC t 3.07), 0.94 % (2.88), 1.42 % (1.86), 1.96 % (1.36) at 1m, 3m, 6m and 12m; DE 0.37 % (1.49), 1.10 % (1.63), 2.51 % (2.41), 4.25 % (2.52); US 0.32 % (2.47), 0.86 % (2.15), 1.60 % (1.92), 1.90 % (1.35). **None reaches `*`**; the closest is GB 1m (p 0.006 against the 0.0027 bar). Post-2009 12m top excess, which the old note called larger, is GB 3.23 % (1.99), DE 4.95 % (2.54; 4.79 % on the 205-member universe) and US 1.09 % (0.68): exploratory, with a turnover of 0.72. The long-only case for `mom_12_1` is positive in sign everywhere and unproven in every market.
- **Sector vs market ranking.** In GB the sector-ranked IC is the better one pre-2009 (3m 0.083, t 4.54, `*`, against market 0.087, t 3.45, exploratory: the point estimates are the same, the sector series is steadier), and at 6m (0.102, 3.49) and 12m (0.090, 2.38) it beats market-ranked 0.099 (2.56) and 0.074 (1.63) on t. Post-2009 the two are alike (GB 3m 0.037 vs 0.035; DE 6m 0.054 vs 0.063), and for the US the 12m sector IC (0.028, t 0.77) is above the market one (0.003) but not significant.

## 4. The other components alone

Market ranking, 3-month horizon, rank IC and quartile spread (%), each with the EWC t and its tier marker (`\*` = t 3; none is `\*\*`; unmarked = exploratory, N = 3,024). Spread sign: top quartile of the signal minus bottom, so `vol_252` and `max_dd_756` are evaluated as raw values (a negative spread means low volatility or a shallow drawdown wins, if the signal is read as a risk measure).

### GB
| signal | pre_2009 IC (EWC t) | pre_2009 spread % (EWC t) | post_2009 IC (EWC t) | post_2009 spread % (EWC t) |
|---|---|---|---|---|
| mom_6_1 | 0.066 (4.25)\* | 0.59 (0.38) | 0.024 (1.46) | 0.17 (0.14) |
| rev_1m | -0.006 (-0.65) | -0.39 (-0.75) | -0.004 (-0.41) | -0.28 (-0.57) |
| vol_252 | -0.038 (-1.57) | -1.46 (-0.67) | 0.025 (1.20) | 3.19 (2.15) |
| pct_above_ma_200 | 0.057 (3.56) | -0.28 (-0.21) | 0.026 (1.29) | -0.19 (-0.12) |
| ma_slope_200_20 | 0.081 (3.70) | 1.44 (0.86) | 0.032 (1.26) | 0.00 (0.00) |
| max_dd_756 | 0.034 (1.12) | -1.38 (-0.55) | 0.002 (0.09) | -2.40 (-1.25) |

### DE
| signal | pre_2009 IC (EWC t) | pre_2009 spread % (EWC t) | post_2009 IC (EWC t) | post_2009 spread % (EWC t) |
|---|---|---|---|---|
| mom_6_1 | 0.092 (4.08) | 4.38 (4.42)\* | 0.030 (1.60) | -1.04 (-0.42) |
| rev_1m | 0.000 (0.03) | 0.53 (0.46) | 0.014 (1.08) | -0.04 (-0.04) |
| vol_252 | -0.084 (-2.13) | -1.71 (-0.80) | 0.050 (1.83) | 2.62 (1.61) |
| pct_above_ma_200 | 0.098 (4.47)\* | 4.11 (4.27)\* | 0.044 (2.22) | -0.67 (-0.25) |
| ma_slope_200_20 | 0.116 (3.73) | 4.33 (3.27) | 0.053 (2.15) | -0.60 (-0.20) |
| max_dd_756 | 0.086 (2.27) | 1.96 (0.70) | -0.011 (-0.38) | -2.88 (-1.83) |

### US
| signal | pre_2009 IC (EWC t) | pre_2009 spread % (EWC t) | post_2009 IC (EWC t) | post_2009 spread % (EWC t) |
|---|---|---|---|---|
| mom_6_1 | 0.010 (0.61) | 1.31 (1.31) | -0.007 (-0.35) | -0.39 (-0.34) |
| rev_1m | -0.024 (-1.90) | -0.26 (-0.38) | -0.005 (-0.39) | -0.05 (-0.09) |
| vol_252 | 0.035 (0.99) | 3.66 (1.54) | 0.085 (2.52) | 3.99 (2.70) |
| pct_above_ma_200 | -0.002 (-0.12) | 0.48 (0.45) | -0.003 (-0.15) | -0.28 (-0.23) |
| ma_slope_200_20 | 0.040 (1.48) | 2.04 (1.44) | 0.012 (0.53) | -0.09 (-0.07) |
| max_dd_756 | -0.025 (-0.85) | -2.75 (-1.54) | -0.061 (-1.76) | -3.12 (-2.05) |

Sector ranking, 3-month IC (EWC t):

GB
| signal | pre_2009 IC (EWC t) | post_2009 IC (EWC t) |
|---|---|---|
| mom_6_1 | 0.053 (4.44)\* | 0.020 (1.31) |
| rev_1m | -0.028 (-2.76) | -0.012 (-1.56) |
| vol_252 | -0.023 (-0.96) | 0.019 (1.02) |
| pct_above_ma_200 | 0.030 (2.05) | 0.016 (0.87) |
| ma_slope_200_20 | 0.069 (3.93)\* | 0.028 (1.23) |
| max_dd_756 | 0.027 (0.99) | 0.001 (0.07) |

DE
| signal | pre_2009 IC (EWC t) | post_2009 IC (EWC t) |
|---|---|---|
| mom_6_1 | 0.079 (3.95) | 0.017 (1.07) |
| rev_1m | -0.027 (-2.27) | 0.008 (0.78) |
| vol_252 | -0.050 (-2.30) | 0.031 (1.46) |
| pct_above_ma_200 | 0.071 (3.25) | 0.031 (1.63) |
| ma_slope_200_20 | 0.088 (3.12) | 0.041 (1.88) |
| max_dd_756 | 0.088 (3.29) | -0.002 (-0.08) |

US
| signal | pre_2009 IC (EWC t) | post_2009 IC (EWC t) |
|---|---|---|
| mom_6_1 | 0.005 (0.28) | -0.008 (-0.42) |
| rev_1m | -0.031 (-1.91) | -0.013 (-0.96) |
| vol_252 | 0.027 (0.94) | 0.067 (2.67) |
| pct_above_ma_200 | -0.015 (-0.64) | -0.005 (-0.23) |
| ma_slope_200_20 | 0.022 (0.97) | 0.017 (0.90) |
| max_dd_756 | -0.026 (-1.12) | -0.036 (-1.41) |

All other horizons and rankings are in the JSON report.

## 5. Answers to price-behaviour.md section 7, task 1

The question: which components carry signal in which market and period, ranked versus market-wide, how post-2009 decays, and what costs do. Re-read under EWC t and tiers (TASK-151); the old NW t is quoted where it explains a change.

1. **Which components carry signal.**
   - **GB and DE pre-2009:** trend and momentum components have 3m IC 0.057 to 0.117 as before, but at the tier level only some clear `*`: GB `mom_6_1` 0.066 (EWC t 4.25, `*`; was NW 3.93), DE `pct_above_ma_200` 0.098 (4.47, `*`; was 4.41), and in the sector-ranked 3m IC GB `mom_6_1` 0.053 (4.44, `*`) and `ma_slope_200_20` 0.069 (3.93, `*`). `mom_12_1` 3m (GB 0.087, 3.45; DE 0.117, 3.18), `ma_slope_200_20` (GB 0.081, 3.70; DE 0.116, 3.73), GB `pct_above_ma_200` (0.057, 3.56) and DE `mom_6_1` (0.092, 4.08) are exploratory (p about 0.003 to 0.011). The IC is positive in all of them; the claim "all carry signal pre-2009 with NW t 2.9 to 4.4" becomes "all have the same positive IC, EWC t 3.2 to 4.5, but of the eight market-ranked 3m rows (four signals, two markets) only GB `mom_6_1` and DE `pct_above_ma_200` clear the `*` bar (p < 0.0027), and none clears Holm". At 1m DE `ma_slope_200_20` (0.076, 4.41) and `mom_6_1` (0.072, 5.31) and GB `ma_slope_200_20` (0.053, 3.98) are `*`.
   - **A return-measure result worth noting:** DE pre-2009 `mom_6_1` is the only momentum signal whose **spread and top excess** clear `*` (3m market: spread 4.38 %, EWC t 4.42; top excess 2.04 %, t 5.37; 1m top excess 0.94 %, t 4.36), and DE `pct_above_ma_200` 3m spread 4.11 % (4.27). This is the one pre-2009 place where a long-only reading is significant at the tier level; sector-ranked DE `mom_6_1` top excess is `*` at 1m (0.68 %, t 7.28) and 3m (1.83 %, t 6.50).
   - **GB and DE post-2009:** nothing reaches `*`. DE `pct_above_ma_200` 3m was IC 0.045 NW t 2.84; it is now EWC t 2.22, exploratory; `ma_slope_200_20` 0.053 (NW 2.87) is now 2.15; `mom_12_1` 3m 0.044 (2.25) is now 1.70. In GB the sector-ranked `mom_12_1` NW t 2.0 to 2.5 is now EWC 1.58 to 2.30, and the `vol_252` spread 3.19 % (NW t 2.71) is now EWC t 2.15. These are suggestive, not findings.
   - **US:** momentum and trend components show nothing in either period in this set (IC within +-0.01 for most), except `ma_slope_200_20` pre-2009 (0.040, EWC t 1.48; was 1.72, weak).
   - **`rev_1m`** is where the tiers add information. At 3m it is near zero in GB and DE and negative in the US and in sector ranking pre-2009 (US sector 3m -0.031, EWC t -1.91; GB sector -0.028, -2.76; both exploratory, were NW -2.32 and -2.74). At **1m, the horizon the reversal effect lives in**, GB sector-ranked IC is -0.032 (EWC t -5.59, p 1.5e-05, Holm-adjusted below 0.05: **the only `**` row in the run**), with the long-short spread -0.83 % (-4.47) and top excess -0.35 % (-3.56) at `*`; DE sector-ranked pre-2009 -0.059 (-6.15, `*`), spread -2.00 % (-4.01, exploratory) and top excess -0.89 % (-5.51, `*`). Market ranking is weaker (GB all -0.018, -3.43, `*`; DE and US exploratory). Short-term reversal is real in GB and DE pre-2009 against sector peers and gone post-2009 (GB sector post -0.022, -3.42, exploratory; DE -0.004; US -0.009).
   - **`vol_252`** flips sign: negative IC pre-2009 in GB (-0.038, EWC t -1.57) and DE (-0.084, -2.13), positive after in every market and strongest in the US (0.085, EWC t 2.52, was NW 2.94; spread 3.99 %, EWC t 2.70, was 3.50). All exploratory at 3m market. The only `*` rows are US sector-ranked, whole sample (spread 3.0 %, t 3.78 at 3m; top excess 1.78 %, t 4.16), a pooled result on a survivor-only set. The sign flip means this is not yet evidence for scoring on volatility. *(The 2026-12-08 note here, "superseded as a return signal: volatility is a risk input", was withdrawn by the user on 2026-12-12; `vol_252` is an ordinary lab signal judged on evidence.)*
   - **`max_dd_756`** is positive pre-2009 in DE (0.086, EWC t 2.27) and negative in the US post-2009 (-0.061, EWC t -1.76; spread -3.12 %, -2.05): both exploratory. Old reading "evidence is mixed" stands; it is weaker than it looked (US post-2009 spread NW t was -2.77).
2. **Ranked (sector) versus market-wide.** Differences are small in IC. Sector ranking gives a higher t in several GB rows (3m pre-2009 4.54 `*` against 3.45) and makes `rev_1m` clearly negative at 1m (above). It does not rescue the US. Absolute versus ranked scoring inside the lens is not tested here (M10).
3. **Post-2009 decay.** Real and large for momentum in all three markets: IC drops by about 50 to 90 % in the 1m to 6m rows. The EWC t for what is left is below the t 3 bar everywhere and below 2 in most rows (GB 1m 1.61, DE 1.95, US 0.37; was NW 1.94, 2.48, 0.34), so "GB and DE keep a smaller but statistically visible IC (NW t 1.7 to 2.5)" is withdrawn: a smaller IC is visible in the point estimates only. The one-month profile shows the same: flat and low, no month distinguishable. The US result (zero) is the stronger decay; part of it is the small, survivor-only US set.
4. **What costs do.** Unchanged: GB's post-2009 momentum spreads are negative net at 1m, 3m and 6m; its 12m spread (2.68 % gross, 1.68 % net, EWC t 0.79) is the only GB post-2009 spread that survives costs and it is exploratory. DE and US are cost-insensitive but have no post-2009 spread to protect (DE 12m is the exception: 4.82 % gross, 4.39 % net, EWC t 1.25; was NW 1.49). Turnover is 0.2 at 1m and 0.7 at 12m.

**What the lab cannot answer yet.**
- The combined lens score (weights, redundancy between momentum, trend and slope, double counting): M12.
- Absolute versus ranked scoring inside the lens, thresholds and bands: M10.
- Anything about delisted names, point-in-time constituents, or total-return trend inputs (price-behaviour.md section 7, task 2; since run in signal-lab-trend-total-return.md).
- Japan and other markets: out of scope for this demo.

## 6. Spike cross-check and speed

**Cross-check (AC 4).** *(Historical: the t values here are the 2026-12-08 NW t with the old lag rule and 1.96 reading; the cross-check compared the lab with the spike on that basis and is not re-stated under EWC. The conclusion, that the two differ only in the quartile bucket rule, does not depend on the t.)* US pinned rows, `mom_12_1`, market ranking, pre_2009:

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

## 7. Follow-ups (not created; status after TASK-147 to 150)

1. **Clean the shared store of stale filler bars.** XETR 182 bars in 47 of 61 raw payloads (47 symbols), XWBO 72 in 6 of 6, XPAR 1 in 1, all present as stored price rows in `/Users/guy/projects/alpha-nodes/.lensgraph`. Campaigns share that store; the options are deleting those rows or rebuilding it. GB and US are clean. After a cleanup DE can move back onto the shared store and `runs/m9_lab_de.yaml` can be merged into `runs/m9_lab.yaml`. **Done in TASK-139:** `sources renormalise prices yfinance --retract` removed them (255 rows), DE is on the shared store and `runs/m9_lab_de.yaml` is merged into `runs/m9_lab.yaml` (section 1).
2. **Point-in-time or delisting-aware universe** so the survivorship bias can be measured, starting with the US set (a broader US screen than 99 hand-picked survivors). See signal-lab-survivorship.md; no paid data for now, so this stays parked (TASK-155 to 158).
3. **A larger US universe**, since the zero post-2009 result may partly be the small set. *Done in TASK-140 (signal-lab-us-broad.md).*
4. **Total-return basis for `pct_above_ma_200` and `ma_slope_200_20`** (price-behaviour.md, task 2), now that these two are the strongest technical components in GB and DE (at tier level: `ma_slope_200_20` 1m `*` in GB and DE pre-2009, `pct_above_ma_200` DE 3m `*`). *Done in TASK-141 (signal-lab-trend-total-return.md).*
5. **Check `vol_252` sign flip** with a delisting-aware universe before any scoring decision; do not score for low volatility on this evidence. *Correction (user, 2026-12-12): the 2026-12-08 note that skipped this check ("volatility is a risk input") is withdrawn. The check is open again, and is needed before any scoring use: the sign flips, so a delisting-aware universe comes first (design/finance/evaluation.md, Evaluation).*
6. **A GB-specific cost study:** stamp duty decides whether any GB spread survives; test a long-only variant with a holding band at 6 to 12 months. *Done in TASK-142 (signal-lab-gb-costs.md).*
7. ~~**Explain why the lab's NW t isn't lower than the spike's**~~ Done in TASK-143: the lab and spike differ only in the quartile bucket rule (section 6); the NW lag, `n` and kernel agree.
8. ~~**Report the quartile-spread NW t next to IC t in the lens-facing summary**, since they disagree often.~~ Done in TASK-143: the text report has a per-market summary block with a `disagree` flag (design/finance/evaluation.md, Signal lab, Running it).
9. ~~**Inference (EWC t and fixed-b NW, one-month profile, tiers, top-excess t).**~~ Done in TASK-147 to 150 (signal-lab-inference.md section 7); this note is re-read under them (TASK-151). What is still open: whether any of the `*` rows survive a survivorship-free universe (item 2), and a non-overlapping cross-check t, which the user ruled not to build.
