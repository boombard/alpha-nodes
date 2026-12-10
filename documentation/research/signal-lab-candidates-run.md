# Signal lab run of the pre-registered candidate signals (TASK-164)

## 1. Header

- **Date:** 2026-12-10. **Task:** TASK-164, the run the pre-registration in `signal-lab-candidates.md` (TASK-162; sections 4 and 6, which win on any detail) asked for. Definitions, signs, windows and the primary family were frozen before any forward return was seen and were not changed.
- **Command:** `uv run alpha-nodes lab runs/lab_candidates.yaml --offline --store /Users/guy/projects/alpha-nodes/.lensgraph`
- **Config:** `runs/lab_candidates.yaml`: GB, DE, US_broad (top 1000 US listings; the pinned US 99 stays out), signals `season_1y` (primary), `season_2_5` and `ltrev_60_13` (registered secondaries), horizons 1, 6, 12, market and sector ranking, quartiles, `formation_start` 1995-01, `history_start` 1993-06, periods pre_2009 / post_2009, profile 12 months, no band, no delisting grid. The existing seven signals were not rerun.
- **Report JSON:** `/Users/guy/projects/alpha-nodes/.lensgraph/lab/lab_candidates-20261210T042101Z.json`.
- **Coverage (offline, shared store):** GB 345 members, 343 with prices; DE 203 / 203; US_broad 1,000 / 1,000 (588 late starts, as in `signal-lab-us-broad.md`). Median names per date at h = 1, market ranking, `season_1y`: GB 234, DE 141, US_broad 712. Universes are current listings: survivorship bias of unknown net sign (`signal-lab-survivorship.md`).
- **Family:** **N = 1,134** p-values (324 of them sector-ranking profile points, in the JSON only), **D = 360** distinct hypotheses, as registered. **Holm 5 %: 0 of 1,134. BHY (FDR 5 %): 0 of 360.** No cell has the lab's `**` tier.
- **Two code changes the run needed** (both in this task): the three signals and their kernels (`long_term_reversal`, `seasonal_return`; month-end-grid path in `evaluation/signals.py`), and a fix to the listing screen's FX lookup (`_fx_rates` in `universe.py`): offline, with stored FX ending before the store clock's today, every GBP and EUR listing was excluded as `no fx rate` (a first run gave GB 6 and DE 0 members and was discarded). The screen now uses the latest stored rate within its 10-day lookback. The lab itself is otherwise unchanged.

## 2. How to read the labels (for the M11 lens)

Every figure below is labelled:

- **TIERED (P):** the registered primary family, `season_1y`, market-ranked rank IC, period `all`, h = 1, in GB, DE and US_broad, two-sided EWC p, **Holm at 5 % over these 3**. Computed here from the JSON's `p_ewc`. Only this family is a confirmatory test.
- **EXPLORATORY:** everything else, including every `*` the lab's own report prints (its tier marker is a p-value bar over the whole 1,134-test family, and none passes Holm over N), every secondary signal, every other horizon, ranking, period, spread, top excess and profile point. **An exploratory t must not be weighed like a tiered one**: with 1,134 tests the tail of t values of 3 to 4.6 is partly expected, and the lab's own Holm count is 0.

## 3. Registered expectations next to the results

Registered (`signal-lab-candidates.md`, section 4): expected IC at h = 1 of `season_1y` about **0.010 to 0.026, central 0.015** (GB about 0.010 to 0.015, Germany about 0.015 or more, US_broad about 0.017); IC standard error about 0.01; Holm first-step bar for 3 tests t about 2.6 to 2.65; power about 7 to 50 %, about 16 % at the centre, 80 % power only at IC 0.035. `season_2_5` expected about 0.005 to 0.02 (exploratory). Registered expectation for costs: no standalone net spread (Novy-Marx and Velikov). A null on a primary test is "not shown at this power", not evidence of absence.

## 4. TIERED: the primary family P (`season_1y`, market ranking, `all`, h = 1)

| Market | IC | EWC t (nu) | n dates | p (two-sided) | Holm-adjusted p | Registered sign | Holm at 5 % |
|---|---|---|---|---|---|---|---|
| GB | 0.0293 | 3.99 (21) | 381 | 0.00067 | **0.0020** | yes (+) | **passes** (bar t 2.60) |
| DE | 0.0102 | 1.50 (19) | 328 | 0.149 | 0.299 | yes (+) | no (bar t 2.63) |
| US_broad | 0.0085 | 1.41 (21) | 381 | 0.173 | 0.299 | yes (+) | no (bar t 2.60) |

- **Result under the registered rule:** one finding of three: **GB** (Holm passes and the sign is as registered). DE and US_broad are nulls at this power: signs as registered, not distinguishable from zero.
- **"Supportive" outcome (registered sign and unadjusted p < 0.05 in at least two of three markets): not met.** Only GB has p < 0.05.
- **Against the registered expectation:** GB's IC of 0.029 is **about twice the top of the registered GB range (0.010 to 0.015)** and above the central 0.015; DE (0.010) and US_broad (0.0085) are at or below the low end of the registered ranges (DE: about 0.015 or more; US_broad: about 0.017). The standard errors were 0.0073 (GB), 0.0068 (DE), 0.0060 (US_broad), near the registered 0.01 or below. So the markets disagree: the effect appears where it is documented least strongly in the large-cap, UK-specific literature (UK lag-12 spread 62 bp, t = 2.63) and not in Germany, where the 14-country paper has its largest spread (117 bp). With one finding of three, which a power of 7 to 50 % per test could produce either way, the result is **a GB finding, not a cross-market confirmation**; the registration gives it no lens weight on its own beyond GB.
- Not in P and so exploratory: GB `season_1y` pre_2009 IC 0.039 (t 4.54), post_2009 0.021 (t 1.89); sector-ranked GB IC 0.032 (t 4.62, p 0.00015, the smallest p of the run, still not Holm-significant over N = 1,134).

## 5. EXPLORATORY: per-signal tables

Market ranking. IC is the mean rank IC; spread and top excess are in % per horizon; t is the EWC t. **All cells in this section are exploratory** except the three tiered cells of section 4 (repeated in the `season_1y`, h = 1, `all` rows). Net columns are the lab's assumed-cost nets (no t); turnover is the top-quartile share new since `t - h`.

### 5.1 `season_1y`

| Market | h | Period | IC (t) | Spread % (t) | Top excess % (t) | Net spread % | Net top excess % | Top turnover |
|---|---|---|---|---|---|---|---|---|
| GB | 1 | all | 0.029 (3.99) tiered | 0.434 (2.31) | 0.255 (2.22) | -0.603 | -0.269 | 0.75 |
| GB | 1 | pre_2009 | 0.039 (4.54) | 0.562 (1.96) | 0.135 (0.67) | -0.482 | -0.393 | 0.75 |
| GB | 1 | post_2009 | 0.021 (1.89) | 0.334 (1.00) | 0.349 (1.99) | -0.699 | -0.171 | 0.74 |
| GB | 6 | all | 0.011 (1.42) | -0.407 (-0.71) | 0.122 (0.33) | -1.427 | -0.392 | 0.73 |
| GB | 12 | all | 0.009 (1.26) | -1.797 (-1.74) | -0.080 (-0.14) | -2.819 | -0.591 | 0.73 |
| DE | 1 | all | 0.010 (1.50) tiered | -0.057 (-0.29) | -0.108 (-0.75) | -0.505 | -0.333 | 0.75 |
| DE | 1 | pre_2009 | 0.033 (2.77) | 0.045 (0.08) | 0.038 (0.12) | -0.410 | -0.194 | 0.77 |
| DE | 1 | post_2009 | -0.002 (-0.33) | -0.112 (-0.55) | -0.186 (-1.27) | -0.556 | -0.407 | 0.74 |
| DE | 6 | all | 0.014 (1.28) | -0.548 (-0.55) | 0.408 (0.59) | -0.995 | 0.184 | 0.74 |
| DE | 12 | all | 0.007 (0.64) | -0.682 (-0.55) | 0.526 (0.57) | -1.139 | 0.297 | 0.76 |
| US_broad | 1 | all | 0.009 (1.41) tiered | 0.151 (0.96) | 0.267 (2.61) | -0.146 | +0.117 | 0.75 |
| US_broad | 1 | pre_2009 | 0.015 (1.37) | 0.285 (0.83) | 0.318 (1.31) | -0.014 | 0.167 | 0.75 |
| US_broad | 1 | post_2009 | 0.004 (0.46) | 0.045 (0.24) | 0.227 (2.77) | -0.250 | 0.078 | 0.74 |
| US_broad | 6 | all | -0.006 (-0.96) | -0.609 (-1.31) | 0.712 (1.97) | -0.899 | 0.567 | 0.73 |
| US_broad | 12 | all | -0.002 (-0.26) | -1.926 (-2.15) | 1.170 (1.82) | -2.220 | 1.023 | 0.73 |

Sector-ranked h = 1, `all`: GB 0.032 (t 4.62), DE 0.008 (1.21), US_broad 0.011 (2.17). The h = 6 and 12 rows are null (GB h = 6 IC 0.011, t 1.42), as expected for a signal registered as a one-month predictor.

### 5.2 `season_2_5` (secondary)

| Market | h | Period | IC (t) | Spread % (t) | Top excess % (t) | Net spread % | Net top excess % | Top turnover |
|---|---|---|---|---|---|---|---|---|
| GB | 1 | all | 0.023 (3.37) | 0.385 (2.32) | 0.286 (2.54) | -0.645 | -0.234 | 0.74 |
| GB | 1 | pre_2009 | 0.039 (3.71) | 0.820 (2.52) | 0.462 (2.16) | -0.223 | -0.061 | 0.75 |
| GB | 1 | post_2009 | 0.013 (1.52) | 0.126 (0.57) | 0.181 (1.21) | -0.897 | -0.337 | 0.74 |
| GB | 6 / 12 | all | -0.002 (-0.22) / -0.009 (-0.95) | -0.629 / -1.350 | 0.120 / 0.229 | -1.654 / -1.893 | -0.392 / -0.038 | 0.73 / 0.38 |
| DE | 1 | all | 0.011 (0.88) | 0.152 (0.51) | 0.136 (0.80) | -0.290 | -0.083 | 0.73 |
| DE | 1 | pre_2009 | 0.049 (1.97) | 1.212 (1.44) | 0.547 (1.13) | 0.758 | 0.321 | 0.75 |
| DE | 1 | post_2009 | -0.001 (-0.11) | -0.181 (-0.80) | 0.007 (0.04) | -0.618 | -0.210 | 0.72 |
| US_broad | 1 | all | 0.007 (1.21) | 0.132 (0.84) | 0.249 (2.50) | -0.166 | 0.101 | 0.74 |
| US_broad | 1 | pre_2009 | 0.025 (3.85) | 0.622 (3.06) | 0.563 (3.85) | 0.321 | 0.414 | 0.75 |
| US_broad | 1 | post_2009 | -0.004 (-0.69) | -0.161 (-0.92) | 0.063 (0.62) | -0.456 | -0.085 | 0.72 |

Other horizons are within noise in all markets (every IC has |t| below 1; the only cells above |t| 2 are US_broad h = 12 top excess, 2.007 % (t 2.38; post_2009 t 2.50), with a zero IC: exploratory and not explained here). Sector-ranked h = 1, `all`: GB 0.020 (3.16), DE 0.008 (0.89), US_broad 0.009 (1.99). US_broad sector-ranked pre_2009 has IC 0.0285 (t 5.34), a `*` cell: exploratory, in a split chosen by the lab's convention, and not in P.

### 5.3 `ltrev_60_13` (secondary)

| Market | h | Period | IC (t) | Spread % (t) | Top excess % (t) | Net spread % | Net top excess % | Top turnover |
|---|---|---|---|---|---|---|---|---|
| GB | 1 | all | -0.010 (-1.08) | 0.274 (0.96) | 0.272 (1.52) | 0.127 | 0.201 | 0.10 |
| GB | 12 | all | 0.010 (0.33) | 3.988 (1.33) | 3.725 (2.06) | 3.439 | 3.454 | 0.39 |
| DE | 1 | all | -0.023 (-2.16) | -0.054 (-0.25) | -0.003 (-0.02) | -0.121 | -0.033 | 0.10 |
| DE | 12 | all | -0.031 (-1.01) | -1.358 (-0.44) | -0.656 (-0.35) | -1.612 | -0.778 | 0.41 |
| US_broad | 1 | all | -0.011 (-1.10) | 0.171 (0.70) | 0.228 (1.66) | 0.126 | 0.206 | 0.11 |
| US_broad | 12 | all | 0.002 (0.05) | 3.635 (1.06) | 3.936 (2.02) | 3.474 | 3.856 | 0.40 |

The registered sign is positive IC. **All three markets have a negative h = 1 IC** (DE's -0.023, t -2.16, p 0.045, is the wrong sign and exploratory). The spread and top excess at h = 6 and 12 are positive in GB and US_broad (up to 3.9 % over 12 months, t about 1.1 to 2.1) while the rank IC is about zero: a pattern of a few extreme names (the bottom quartile of long-term returns), not a rank effect, and exploratory. Pre_2009 / post_2009 rows are in the JSON.

## 6. EXPLORATORY: one-month profile (k = 1..12, market ranking, `all`)

Shown for `season_1y` in GB (the only tiered cell, whose k = 1 point is the h = 1 IC), then the other markets and signals in brief. The k >= 2 points are the registered placebo: the papers predict zero or negative IC there.

| k | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| GB `season_1y` IC | 0.0293 | 0.0034 | -0.0010 | 0.0001 | -0.0011 | 0.0084 | 0.0060 | -0.0017 | -0.0033 | 0.0017 | -0.0009 | 0.0133 |
| t | 4.0 | 0.6 | -0.2 | 0.0 | -0.1 | 1.5 | 1.0 | -0.3 | -0.6 | 0.3 | -0.2 | 2.8 |

- GB `season_1y` is a one-month effect: after k = 1 the IC is about zero at every point (placebo passes), except **k = 12 (IC 0.0133, t 2.8)**, a positive point where the papers predict none. It is one of 11 placebo points in one signal-market cell, exploratory, and does not change the verdict, but a lens should not read the placebo as clean.
- DE `season_1y`: k = 1 0.0102 (1.5); k >= 2 all |t| < 1.7. US_broad: k = 1 0.0085 (1.4); k = 2 **-0.0143 (-2.4)** (negative, as the papers predict).
- GB `season_2_5`: k = 1 0.0228 (3.4), k = 2..12 within |t| 1.7 except k = 5 -0.0126 (-2.5); DE and US_broad k = 1 0.0107 (0.9) and 0.0067 (1.2).
- `ltrev_60_13`: IC is persistently negative in DE at every k (-0.016 to -0.024, t about -1.6 to -2.2) and about -0.010 in GB and US_broad at k = 1..5; none above |t| 2.2. This is the pattern of a slow, wrong-sign signal; exploratory.

## 7. Overlap with the existing signals

Median per-date Spearman rank correlation at the formation dates (names with both values, at least 20), over all formation dates with both present (the signal's own start applies; same panels as the run, read offline). Signed as the lab defines each signal (`ltrev_60_13` is minus the past return; `max_dd_756` is the raw drawdown, negative for deep drawdowns).

| Candidate (market) | `mom_12_1` | `mom_6_1` | `rev_1m` | `pct_above_ma_200_tr` | `ma_slope_200_20_tr` | `max_dd_756` | other candidates |
|---|---|---|---|---|---|---|---|
| `season_1y` GB | **0.29** | 0.03 | 0.02 | 0.04 | 0.04 | 0.10 | 2_5: 0.03; ltrev: -0.03 |
| `season_1y` DE | **0.28** | 0.04 | 0.03 | 0.05 | 0.06 | 0.10 | 2_5: 0.01; ltrev: -0.04 |
| `season_1y` US_broad | **0.29** | 0.02 | 0.02 | 0.03 | 0.02 | 0.06 | 2_5: 0.01; ltrev: -0.01 |
| `season_2_5` GB / DE / US_broad | 0.00 / 0.01 / 0.01 | 0.00 / 0.02 / 0.01 | 0.02 / 0.01 / 0.01 | 0.02 / 0.01 / 0.02 | 0.00 / 0.01 / 0.01 | 0.05 / 0.06 / 0.01 | ltrev: -0.25 / -0.25 / -0.26 |
| `ltrev_60_13` GB / DE / US_broad | -0.04 / -0.09 / -0.05 | -0.03 / -0.05 / -0.03 | -0.01 / -0.02 / -0.01 | -0.03 / -0.07 / -0.04 | -0.03 / -0.08 / -0.05 | -0.36 / -0.34 / -0.26 | |

- **`season_1y` and `mom_12_1` overlap by about 0.29 in all three markets** (the registration measured 0.29 to 0.30 on the stored panels). The lag-12 month `m-11` lies inside momentum's 12-1 window (the return from 252 to 21 bars ago): the seasonal signal is one of the eleven months that sum to the momentum return, so the two share part of their information. **A lens must not count the same evidence twice**: `season_1y`'s GB finding is a result about one month of the window `mom_12_1` sums, and `mom_12_1` is about zero post-2009 and in the US (`signal-lab-momentum.md`), so the seasonal IC is not momentum under another name (correlation 0.29), but the two are not independent either.
- All other pairs are at or below 0.10, except `ltrev_60_13` with `max_dd_756` (-0.26 to -0.36, same long price history) and `season_2_5` with `ltrev_60_13` (-0.25; both use years-old returns, sign flipped by the reversal's definition).

## 8. Costs: turnover and net columns (EXPLORATORY; no verdict on lens use)

As registered (Novy-Marx and Velikov: seasonality about 91 % one-sided monthly turnover, net -0.20 to -0.72 %/mo in every design), the expectation was no standalone net spread. In this run the top-quartile turnover of both seasonal signals is **0.72 to 0.77 per month** (they re-rank every month). The h = 1 **net spread is negative in every market for both signals** (`season_1y`: GB -0.60 %, DE -0.51 %, US_broad -0.15 %; `season_2_5`: GB -0.65 %, DE -0.29 %, US_broad -0.17 %), matching the expectation. Two things to check rather than claim:

- The **net top excess at h = 1 is positive in US_broad** for both signals (`season_1y` +0.117 %, `season_2_5` +0.101 %, against the 20 bp round-trip assumed there), and in the pre_2009 US_broad `season_2_5` row (+0.414 %). The registration called a positive net top-quartile result "a surprise to be checked, not evidence of a tradable signal". It is a surprise on the sign only: the gross top excess is exploratory (t 2.61 and 2.50), the net has no t, and the IC behind it is a null (`season_1y` 0.0085, t 1.41), so a positive top excess with no rank IC is a statement about the top quartile's mean against the cross-section mean in a survivor-selected universe, not evidence of a signal. It is not checked further here.
- The turnover and net columns measure the signal as a **standalone** strategy. As one ranking input in a lens, `season_1y` does not carry that turnover (a lens's turnover follows its other inputs), so these columns are not a verdict on its use as lens evidence.

`ltrev_60_13` has top turnover 0.10 at h = 1 (it moves slowly), net columns close to gross, and no rank IC.

## 9. Verdict per signal

| Signal | Verdict | Basis |
|---|---|---|
| `season_1y` | **Carries a distinct signal in GB (tiered finding); nothing in DE or US_broad.** Not a duplicate of an existing signal. | Section 4: Holm over 3 passes in GB (IC 0.029, t 3.99, adjusted p 0.002), nulls in DE and US_broad; the "supportive" outcome (two markets at p < 0.05) is not met. Overlap with `mom_12_1` is 0.29 (partly the same months: do not double count). GB IC is twice the registered range, so it is not a confirmation of the registered size, and GB's profile is clean after k = 1 except one exploratory point at k = 12. No lens weight beyond GB, no cross-market claim, and nothing about use after costs (section 8). |
| `season_2_5` | **Nothing (exploratory only).** Distinct from the existing signals (overlap about 0.0 to 0.06) but not a result. | Secondary: GB IC 0.023 (t 3.37, p 0.0032) is the best cell and is not in P, DE (t 0.88) and US_broad (t 1.21) are null; the `*` US_broad pre_2009 sector cell is exploratory. Consistent with the registered weak large-cap evidence. |
| `ltrev_60_13` | **Nothing.** Distinct from the others (overlap below 0.1 except with `max_dd_756`), but with no rank effect at the registered sign. | All three h = 1 ICs are negative (DE -0.023, t -2.16: the wrong sign, exploratory); the positive 12-month spreads in GB and US_broad (t about 2) come with a zero rank IC. |

## 10. For the M11 lens and M12

1. Only the `season_1y` GB result is tiered, and it is one market. DE and US_broad are registered nulls at 7 to 50 % power, and "not shown at this power" is not evidence of absence.
2. Every other figure is exploratory and should be handed over labelled so; the lab's `*` markers are not tiered evidence here.
3. `season_1y` overlaps `mom_12_1` at 0.29 by construction (one of its months); report them together, not as two confirmations.
4. The seasonal signals are one-month signals (profile placebo), so they say nothing at h = 6 or 12.
5. Survivorship and the late-start caveats of the universes apply (`signal-lab-survivorship.md`).
