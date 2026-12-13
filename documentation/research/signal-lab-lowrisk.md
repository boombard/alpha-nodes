# Signal lab run of the pre-registered low-risk signals (TASK-200)

## 1. Header

- **Date:** 2026-12-13. **Task:** TASK-200. **Questions:** which of beta, volatility and residual momentum deserves a place in M13's expected returns, read post-2009 as well as over the whole sample (`expected-returns.md`, R8 and 5.4: the low-risk signals are lab candidates, "not yet in mu"; M13 needs more signals than momentum, whose GB IC is about 0.025 post-2009). The residual-momentum rule of the candidates note (`signal-lab-candidates.md`, section 5: defer it above a 0.8 rank correlation with `mom_12_1`) is applied in section 2; the faithful specification is the one `factor-regression.md`, section 6, queued.
- **Command:** `uv run alpha-nodes lab runs/lab_lowrisk.yaml --offline --store /Users/guy/projects/alpha-nodes/.lensgraph`
- **Config:** `runs/lab_lowrisk.yaml`: GB, DE, US_broad (top 1000 US listings by market cap; the pinned US 99 stays out), signals `beta_252`, `resid_mom_12_1`, `vol_252` and `mom_12_1` (the comparison), horizons 1, 6, 12, market and sector ranking, quartiles, `formation_start` 1995-01, `history_start` 1993-06, periods pre_2009 / post_2009, profile 12 months, no band, no delisting grid. Costs are those of `runs/lab_candidates.yaml` (GB 60 bps buy and 10 bps sell, DE 15 and 15, US_broad 10 and 10).
- **Order of work:** sections 1 to 4 (header, definitions, overlap check, registration) were written and committed **before the run** (commit `d2d3686`); no forward return of the four signals had been computed or read. Sections 5 to 9 were written after it. The run's report JSON is named in section 5.

## 2. Definitions

Every signal is read as the lab reads all of them: a high value is the predicted winner. The registered sign is the sign of the rank IC we expect.

| Signal | Definition (code: `evaluation/signals.py`, kernels `rolling_beta_at`, `rolling_residual_momentum`) | Window | Registered sign |
|---|---|---|---|
| `beta_252` | OLS slope (with intercept) of the symbol's 252 daily log total-return returns on the market's, on the symbol's own bars. Raw beta, not sign-flipped. | 252 returns, so 253 own bars | **negative** (low beta wins: the low-risk anomaly) |
| `resid_mom_12_1` | Month-end total-return levels; regress the 36 monthly log returns that end one month before the formation month on the market's, **with an intercept** (alpha excluded from the residual); sum the last 11 residuals (months m-11 to m-1) and divide by the standard deviation of the 36 residuals. Absent if any level of the 37 in the window is absent. A fit with no residual (an exact copy of the market) is absent, not a ratio of rounding noise. | 38 month-end rows | **positive** |
| `vol_252` | Annualised standard deviation of 252 daily log total-return returns (the existing lab signal and Volatility node). | 253 bars | negative if read as a low-risk effect; **exploratory only** |
| `mom_12_1` | Total return from 252 to 21 bars ago. The comparison. | 253 bars | positive |

**The market** is the equal-weight return of the panel's own members, per market and per day, over the names with a bar on both that day and the day before (`market_levels`, built on the existing `equal_weight_index` kernel). It is deterministic, offline and needs no index fetch; it is the same idea as the `peer_distribution` index (M10) and `market_state` (M11). It includes the symbol being scored. A cap-weighted index (`^FTSE`, `^GDAXI`, `^GSPC`) is out of scope: none is stored.

**Departure from Blitz, Huij and Martens (2011).** They regress on the Fama-French market, size and value factors. We have no free daily GB size and value factors in the store (`factor-regression.md`, section 7: French Europe and AQR GBR exist as downloads but are neither stored nor point-in-time to rebuild from our data), so `resid_mom_12_1` is a **market-model (CAPM) residual** against an equal-weight, survivor-only market, not a three-factor residual. `factor-regression.md` section 6 measured the two against raw 11-1 momentum on GB: rank correlation 0.731 for the panel's own mean (variant C, the one implemented) against 0.726 for French's Europe market and 0.670 for FF3, so the CAPM version is at least as distinct from momentum as the paper's own specification, but the paper's evidence (US, 1926 to 2009) is for the three-factor version, and the result here is a test of ours, not a replication. Two further departures: log returns (the paper's text is on returns; the choice is immaterial at monthly scale) and no risk-free rate (it drops out of a regression with an intercept up to a small term).

## 3. Overlap check (return-free; before any forward return)

Median per-date Spearman rank correlation of the two pairs of signals across the names with both values, at the formation dates from 2000-01 with at least 40 names (as `signal-lab-candidates.md`, Q4), on the stored panels read offline. Computed by the lab itself (`LabSpec.overlaps`, `evaluate_overlaps` in `evaluation/run.py`, the `overlap_*` keys of `runs/lab_lowrisk.yaml`; the report prints them under `signal overlap` and stores them in the JSON's `overlaps`): the same panels, `compute_signal` and the `rank_ic` kernel applied to two signals; **no forward return is read**. The figures were first computed before the run by a scratch script and are reproduced to three decimals by the lab's own output. **To reproduce:** `uv run alpha-nodes lab runs/lab_lowrisk.yaml --offline --store /Users/guy/projects/alpha-nodes/.lensgraph` and read the `signal overlap` section (or `overlaps` in the JSON); the overlap rows do not depend on the forward-return rows. GB 338 of 340 members with prices, DE 200 of 202, US_broad 1,000 of 1,000.

| Pair | GB | DE | US_broad | Rule |
|---|---|---|---|---|
| `resid_mom_12_1` vs `mom_12_1` | **0.738** (quartiles 0.688 to 0.775; 322 dates) | 0.733 (0.667 to 0.773; 299) | 0.773 (0.712 to 0.815; 322) | demote to secondary at 0.8 or more |
| `beta_252` vs `vol_252` | 0.513 (0.369 to 0.582; 322) | 0.644 (0.509 to 0.719; 322) | 0.693 (0.643 to 0.766; 322) | none registered |
| `beta_252` vs `mom_12_1` (extra) | -0.127 | -0.052 | 0.004 | |
| `resid_mom_12_1` vs `vol_252` (extra) | -0.059 | 0.028 | -0.057 | |

- **`resid_mom_12_1` stays in the primary family in all three markets**: the median rank correlation with `mom_12_1` is 0.73 to 0.77, below the 0.8 bar everywhere. GB (0.738) reproduces `factor-regression.md`'s 0.731 for the same specification on a monthly grid (the lab's signal uses the formation dates' month-ends and the daily-bar `mom_12_1`).
- The earlier deferral rested on a no-intercept proxy at 0.89 to 0.90 (`signal-lab-candidates.md`, Q4); with the intercept the regression removes each stock's own mean return, including the last 11 months, which is why the faithful signal is a different ranking.
- `beta_252` and `vol_252` overlap by 0.51 (GB) to 0.69 (US_broad): related but not the same ranking; GB beta is the more distinct. Beta is nearly unrelated to momentum (-0.13 to 0.00), and residual momentum to volatility (-0.06 to 0.03).

## 4. Pre-registration

Fixed before the run (commit `d2d3686`); the numbers in section 3 were read first, the forward-return tables not at all.

### 4.1 The primary family P (6 tests)

`beta_252` and `resid_mom_12_1`; **market ranking, period `all`, h = 1 month**; in GB, DE and US_broad: 6 tests. Two-sided EWC p-value from the lab's JSON (`p_ewc`), **Holm at 5 % over these 6** (first-step bar t about 2.98 at nu 17 and 2.93 at nu 20). A primary test **counts as a finding** only if Holm passes **and** the IC has the registered sign (negative for `beta_252`, positive for `resid_mom_12_1`). Only this family is confirmatory. The overlap check did not demote `resid_mom_12_1`.

### 4.2 Registered expectations and power

IC standard error at h = 1 is about 0.01 (150 to 360 monthly dates). Power of one primary test against the 6-test first-step bar (noncentral Student t, nu 17 to 20, SE 0.01): about 2 % at |IC| 0.005, 4 % at 0.010, 10 % at 0.015, 20 to 21 % at 0.020, 35 to 36 % at 0.025, 52 to 54 % at 0.030, 69 to 71 % at 0.035 and 83 to 84 % at 0.040; the detectable IC at 80 % power is about 0.039.

| Signal | Expected IC at h = 1 (central; range) | Basis | Expected power |
|---|---|---|---|
| `resid_mom_12_1` | **+0.015** (+0.005 to +0.030), all three markets | Raw `mom_12_1` GB IC at h = 1 is 0.058 pre-2009 and 0.025 post-2009 (EWC t 1.61) and 0.007 post-2009 in US_broad (`signal-lab-momentum.md`, `signal-lab-us-broad.md`). HXZ's residual 11-1 earns 0.67 %/month at t 3.91 against 1.19 %/month at t 4.06 for raw 11-1 (`signal-lab-candidates.md`): similar t, about 0.56 times the return. Rank correlation 0.74 with `mom_12_1` means it is a different ranking but shares much of its information, and the US evidence is mostly long-short and pre-2010 (`factor-regression.md`, section 6) | 2 to 36 %; about 10 % at the centre |
| `beta_252` | **-0.005** (-0.015 to +0.005), all three markets | HXZ: Frazzini-Pedersen beta about -0.2 %/month, within one standard error; Frazzini and Pedersen UK BAB excess 0.23 %/month at t 0.54; Lewellen: beta's own slope is positive in a conditional regression; our GB `vol_252` IC is -0.007 (EWC t -0.78) over the whole sample, +0.007 post-2009, and `beta_252` overlaps it by 0.5 to 0.7 (`expected-returns.md`, 5.4) | 2 to 10 %; about 2 % at the centre |

**The most likely outcome of each primary test is "sign as registered or not, not distinguishable from zero".** A null on a primary test is registered as a result ("not shown at this power"); it is not evidence of absence. The value of the run is that its readings are fixed in advance.

### 4.3 Secondary and exploratory readings (registered, not confirmatory)

- **`vol_252` is exploratory.** Its GB sign has already been seen (negative pre-2009, positive post-2009 at 3 months, `signal-lab-momentum.md`, section 3), so no test of it can be confirmatory; it is reported with the sign negative as the low-risk reading, labelled EXPLORATORY.
- **Post-2009 for each signal**, market ranking, h = 1 (and 6, 12): the IC and its t. The registered post-2009 reading is whether `resid_mom_12_1` keeps a positive IC where `mom_12_1` is about 0.025 (GB) or 0.007 (US_broad), and whether `beta_252` and `vol_252` show a negative IC after 2009 (when the volatility sign flips).
- **Long-only view:** top-quartile excess return and the net top excess (after the lab's assumed costs and measured turnover), for every signal and market, all periods. For `beta_252` and `vol_252` the top quartile is the **high-beta, high-volatility** quartile, so the low-risk reading is the negative of the bottom side: the lab's tables read raw values, so a negative spread or negative IC is the low-risk effect. The bottom-quartile mean (`bottom_mean`) is reported next to it.
- **Rank correlation** of each new signal with `mom_12_1` and `season_1y` (return-free; section 7 after the run).
- Horizons 6 and 12, sector ranking, the one-month horizon profile (k = 1 to 12) and every other cell are exploratory.
- **Survivorship** is stated in both directions in section 8 (the same universes as `signal-lab-candidates-run.md`: current listings only).

### 4.4 Verdict rule for M13's expected returns

Fixed now, applied in section 9 per signal.

- **enter**: a primary finding (Holm over 6 passes at the registered sign) in at least **two of three** markets, **and** the post-2009 IC in those markets is not of the opposite sign.
- **lab-only**: not "enter", but the IC has the registered sign in at least two markets and an unadjusted p < 0.05 in at least one, or the long-only top excess (net) is positive in a market with a registered-sign IC; it stays a lab signal for M12 and a labelled prior in M13, with no weight on this evidence.
- **drop**: otherwise (IC at the opposite sign, or about zero everywhere, with no net long-only benefit). A drop on a null is "no evidence at this power", not a refutation; for a risk preference the route is `lambda`, a cap or a risk target (`expected-returns.md`, 5.4), not a signal.

Because `resid_mom_12_1` overlaps `mom_12_1` at 0.74, an "enter" verdict also asks for the incremental statement: the part of its IC not shared with momentum is read from the two signals' ICs side by side (no regression is run in this task).

## 5. Results (written after the run)

- **Run:** 2026-12-13, offline on the shared store, `/Users/guy/projects/alpha-nodes/.lensgraph/lab/lab_lowrisk-20261213T060359Z.json` (a rerun after the overlap output was added to the lab; its metric and profile rows equal the first run's, `...T050648Z.json`, exactly). Coverage: GB 340 members, 338 with prices (2 `not stored (offline)`), 219 late starts; DE 202 / 200, 200 late starts; US_broad 1,000 / 1,000, 588 late starts. The universes are current listings: see section 8.
- **Family:** 1,512 p-values (432 of them sector-ranking profile points, in the JSON only), 480 distinct hypotheses. **The lab's own tier, Holm 5 % over all 1,512: 0 discoveries; BHY (FDR 5 %) over 480: 0.** The registered primary family below is a second reading of the same JSON, fixed in section 4.
- **Code the run needed:** the two kernels and the market path in `evaluation/signals.py` (this task); nothing else in the lab changed.
- **How to read the labels:** as in `signal-lab-candidates-run.md`, section 2. **TIERED (P)** is only section 5.1; every other figure is **EXPLORATORY**, including each `*` the lab prints (a p-value bar over the whole 1,512-test family, which no cell passes after Holm).

### 5.1 TIERED: the primary family P (market ranking, `all`, h = 1; Holm at 5 % over 6)

| Market | Signal | IC | EWC t (nu) | n dates | p (two-sided) | Holm-adjusted p | Registered sign | Holm at 5 % |
|---|---|---|---|---|---|---|---|---|
| GB | `beta_252` | -0.0168 | -2.23 (21) | 381 | 0.0368 | 0.147 | yes (-) | no |
| DE | `beta_252` | -0.0122 | -0.79 (19) | 328 | 0.440 | 0.440 | yes (-) | no |
| US_broad | `beta_252` | +0.0137 | 1.35 (21) | 381 | 0.193 | 0.400 | **no** | no |
| GB | `resid_mom_12_1` | +0.0244 | 3.60 (20) | 363 | 0.00179 | **0.0107** | yes (+) | **passes** |
| DE | `resid_mom_12_1` | +0.0379 | 3.56 (18) | 303 | 0.00224 | **0.0112** | yes (+) | **passes** |
| US_broad | `resid_mom_12_1` | +0.0096 | 1.56 (20) | 363 | 0.134 | 0.400 | yes (+) | no |

- **Result under the registered rule: two findings of six, both `resid_mom_12_1`** (GB and DE: Holm passes and the sign is as registered). **No `beta_252` finding.** `resid_mom_12_1` in US_broad is a registered-sign null.
- **Against the registered expectations** (section 4.2): `resid_mom_12_1` GB 0.024 is inside the range (central 0.015, range 0.005 to 0.030), DE 0.038 is **above** its top, US_broad 0.010 is inside. `beta_252`: GB -0.017 is more negative than the registered range (-0.015 to +0.005), DE -0.012 is inside, US_broad +0.014 is **the opposite sign** and above the range. With a registered power of about 10 % at the centre for `resid_mom_12_1` and about 2 % for `beta_252`, two findings of three for the first is a better outcome than the power predicted; it is a result for GB and DE and not for US_broad.
- **Not in P and so exploratory:** GB `beta_252` is the only beta cell with a nominal p below 0.05 (0.037); it does not survive the Holm step (0.147). Its sector-ranked IC at 6 and 12 months (GB, p 0.0012 and 0.0007) is starred by the lab and exploratory; the pre-2009 / post-2009 split below shows where it sits.

## 6. EXPLORATORY: per-signal tables

Everything in this section is exploratory (the tiered cells of 5.1 repeat in the `all`, one-month, market-ranking rows and are marked).

### 6.1 One-month horizon, market ranking, all three periods

IC is the mean rank IC; spread (top minus bottom quartile) and top excess (top quartile minus the cross-section mean) are in % per month with the EWC t; net columns are after the lab's assumed costs; turnover is the top quartile's share new since t - 1. For `beta_252` and `vol_252` the top quartile is the **high-risk** quartile.

**`resid_mom_12_1`**

| Market | Period | IC (t) | Spread % (t) | Top excess % (t) | Net spread % | Net top excess % | Top turnover |
|---|---|---|---|---|---|---|---|
| GB | all | 0.024 (3.60) | 0.66 (3.58) | 0.28 (2.09) | 0.32 | 0.11 | 0.25 |
| GB | pre_2009 | 0.038 (3.09) | 1.14 (2.88) | 0.35 (0.99) | 0.79 | 0.17 | 0.25 |
| GB | post_2009 | 0.015 (1.36) | 0.32 (0.86) | 0.24 (1.60) | -0.01 | 0.07 | 0.24 |
| DE | all | 0.038 (3.56) | 0.96 (3.28) | 0.55 (3.28) | 0.82 | 0.47 | 0.25 |
| DE | pre_2009 | 0.071 (3.49) | 1.67 (2.99) | 0.91 (3.54) | 1.52 | 0.83 | 0.26 |
| DE | post_2009 | 0.024 (2.42) | 0.66 (1.95) | 0.39 (2.00) | 0.52 | 0.32 | 0.24 |
| US_broad | all | 0.010 (1.56) | 0.38 (2.20) | 0.25 (2.41) | 0.28 | 0.20 | 0.25 |
| US_broad | pre_2009 | 0.019 (1.57) | 0.71 (1.93) | 0.46 (2.05) | 0.60 | 0.40 | 0.26 |
| US_broad | post_2009 | 0.003 (0.37) | 0.16 (0.64) | 0.11 (0.91) | 0.06 | 0.06 | 0.25 |

**`beta_252`**

| Market | Period | IC (t) | Spread % (t) | Top excess % (t) | Net spread % | Net top excess % | Top turnover |
|---|---|---|---|---|---|---|---|
| GB | all | -0.017 (-2.23) | -0.56 (-1.58) | -0.16 (-0.96) | -0.69 | -0.22 | 0.09 |
| GB | pre_2009 | -0.034 (-2.92) | -1.24 (-1.96) | -0.45 (-1.59) | -1.40 | -0.52 | 0.11 |
| GB | post_2009 | -0.003 (-0.31) | -0.02 (-0.07) | 0.07 (0.35) | -0.12 | 0.01 | 0.08 |
| DE | all | -0.012 (-0.79) | -0.52 (-1.03) | -0.08 (-0.41) | -0.58 | -0.11 | 0.09 |
| DE | pre_2009 | -0.043 (-1.22) | -0.55 (-0.67) | -0.29 (-0.62) | -0.63 | -0.33 | 0.12 |
| DE | post_2009 | 0.004 (0.31) | -0.50 (-0.89) | 0.03 (0.15) | -0.55 | 0.01 | 0.07 |
| US_broad | all | 0.014 (1.35) | 0.84 (2.81) | 0.53 (2.68) | 0.82 | 0.52 | 0.07 |
| US_broad | pre_2009 | 0.005 (0.32) | 0.69 (1.30) | 0.48 (1.31) | 0.66 | 0.47 | 0.07 |
| US_broad | post_2009 | 0.021 (1.48) | 0.97 (2.54) | 0.57 (2.79) | 0.94 | 0.56 | 0.07 |

**`vol_252`**

| Market | Period | IC (t) | Spread % (t) | Top excess % (t) | Net spread % | Net top excess % | Top turnover |
|---|---|---|---|---|---|---|---|
| GB | all | -0.007 (-0.74) | 0.30 (0.67) | 0.37 (1.61) | 0.21 | 0.33 | 0.07 |
| GB | pre_2009 | -0.025 (-1.72) | -0.62 (-0.85) | 0.00 (0.01) | -0.72 | -0.05 | 0.07 |
| GB | post_2009 | 0.007 (0.64) | 1.03 (1.98) | 0.66 (2.05) | 0.95 | 0.62 | 0.06 |
| DE | all | -0.005 (-0.31) | 0.29 (0.64) | 0.38 (1.61) | 0.25 | 0.36 | 0.07 |
| DE | pre_2009 | -0.056 (-2.44) | -0.71 (-1.13) | -0.31 (-0.81) | -0.77 | -0.34 | 0.10 |
| DE | post_2009 | 0.023 (1.58) | 0.83 (1.52) | 0.76 (3.01) | 0.80 | 0.74 | 0.06 |
| US_broad | all | 0.013 (1.22) | 1.35 (3.68) | 0.85 (3.67) | 1.33 | 0.84 | 0.05 |
| US_broad | pre_2009 | 0.003 (0.21) | 1.15 (1.96) | 0.74 (1.95) | 1.13 | 0.73 | 0.04 |
| US_broad | post_2009 | 0.021 (1.31) | 1.51 (2.87) | 0.94 (3.10) | 1.49 | 0.93 | 0.05 |

**`mom_12_1`**

| Market | Period | IC (t) | Spread % (t) | Top excess % (t) | Net spread % | Net top excess % | Top turnover |
|---|---|---|---|---|---|---|---|
| GB | all | 0.039 (4.47) | 0.21 (0.68) | 0.33 (2.97) | -0.08 | 0.18 | 0.21 |
| GB | pre_2009 | 0.058 (3.97) | 0.39 (0.62) | 0.38 (1.77) | 0.10 | 0.23 | 0.21 |
| GB | post_2009 | 0.024 (1.54) | 0.07 (0.11) | 0.28 (1.12) | -0.22 | 0.13 | 0.21 |
| DE | all | 0.048 (4.42) | 0.26 (0.37) | 0.39 (1.57) | 0.13 | 0.33 | 0.21 |
| DE | pre_2009 | 0.085 (4.18) | 1.23 (1.98) | 0.68 (2.09) | 1.09 | 0.61 | 0.23 |
| DE | post_2009 | 0.028 (2.05) | -0.27 (-0.28) | 0.23 (0.68) | -0.39 | 0.17 | 0.20 |
| US_broad | all | 0.018 (2.68) | 0.20 (0.92) | 0.32 (2.58) | 0.12 | 0.27 | 0.22 |
| US_broad | pre_2009 | 0.032 (2.62) | 0.60 (1.37) | 0.55 (2.11) | 0.51 | 0.51 | 0.22 |
| US_broad | post_2009 | 0.007 (0.55) | -0.11 (-0.23) | 0.13 (0.66) | -0.19 | 0.09 | 0.22 |

### 6.2 Rank IC at 6 and 12 months, market ranking (EWC t)

| Signal | Market | 6m all | 6m post_2009 | 12m all | 12m post_2009 |
|---|---|---|---|---|---|
| `resid_mom_12_1` | GB | 0.055 (3.22) | 0.036 (1.75) | 0.052 (2.72) | 0.049 (2.55) |
| `resid_mom_12_1` | DE | 0.072 (3.00) | 0.039 (1.95) | 0.071 (2.49) | 0.037 (1.53) |
| `resid_mom_12_1` | US_broad | 0.013 (0.92) | 0.002 (0.12) | 0.005 (0.26) | 0.002 (0.09) |
| `beta_252` | GB | -0.048 (-3.03) | -0.022 (-1.00) | -0.065 (-3.33) | -0.046 (-1.75) |
| `beta_252` | DE | -0.038 (-1.03) | 0.000 (0.01) | -0.059 (-1.30) | -0.010 (-0.25) |
| `beta_252` | US_broad | 0.031 (1.15) | 0.057 (1.56) | 0.035 (0.94) | 0.072 (1.45) |
| `vol_252` | GB | -0.004 (-0.18) | 0.029 (1.06) | -0.002 (-0.08) | 0.035 (1.06) |
| `vol_252` | DE | 0.001 (0.03) | 0.062 (1.76) | -0.002 (-0.05) | 0.071 (1.52) |
| `vol_252` | US_broad | 0.034 (1.26) | 0.055 (1.42) | 0.038 (1.04) | 0.064 (1.25) |
| `mom_12_1` | GB | 0.069 (2.88) | 0.044 (1.44) | 0.065 (2.30) | 0.057 (1.80) |
| `mom_12_1` | DE | 0.089 (3.95) | 0.065 (2.23) | 0.079 (2.86) | 0.065 (2.17) |
| `mom_12_1` | US_broad | 0.017 (0.93) | 0.005 (0.20) | 0.010 (0.41) | 0.005 (0.16) |

### 6.3 Long-only low-risk view: the lowest-risk quartile (derived)

The lab costs only the top quartile. For the two risk signals the low-risk book is the **bottom** quartile, so its excess is `bottom_mean - universe_mean` from the JSON (survivor means, no t-statistic), its turnover is derived from the lab's own spread-net identity (`spread_net = spread - (top + bottom turnover) x round trip`, round trip GB 70, DE 30, US_broad 20 bps), and its net excess is the excess less turnover x round trip. A derived table, not a lab output; cross-checked: `top_mean - universe_mean` equals the lab's `top_excess` in every row.

| Signal | Market | h | Period | Bottom-quartile excess %/mo | Net of costs %/mo | Bottom turnover |
|---|---|---|---|---|---|---|
| `beta_252` | GB | 1 | all | 0.40 | 0.34 | 0.09 |
| `beta_252` | GB | 1 | post_2009 | 0.09 | 0.04 | 0.07 |
| `beta_252` | GB | 12 | all | 5.27 | 4.97 | 0.43 |
| `beta_252` | GB | 12 | post_2009 | 3.62 | 3.38 | 0.34 |
| `beta_252` | DE | 1 | all | 0.44 | 0.41 | 0.09 |
| `beta_252` | DE | 1 | post_2009 | 0.53 | 0.51 | 0.07 |
| `beta_252` | DE | 12 | all | 0.19 | 0.06 | 0.44 |
| `beta_252` | DE | 12 | post_2009 | -1.18 | -1.28 | 0.36 |
| `beta_252` | US_broad | 1 | all | -0.31 | -0.33 | 0.07 |
| `beta_252` | US_broad | 1 | post_2009 | -0.39 | -0.41 | 0.06 |
| `beta_252` | US_broad | 12 | all | -3.92 | -3.99 | 0.35 |
| `beta_252` | US_broad | 12 | post_2009 | -5.90 | -5.96 | 0.33 |
| `vol_252` | GB | 1 | all | 0.07 | 0.03 | 0.06 |
| `vol_252` | GB | 1 | post_2009 | -0.37 | -0.41 | 0.06 |
| `vol_252` | GB | 12 | all | -2.09 | -2.33 | 0.34 |
| `vol_252` | GB | 12 | post_2009 | -3.86 | -4.09 | 0.32 |
| `vol_252` | DE | 1 | all | 0.09 | 0.06 | 0.08 |
| `vol_252` | DE | 1 | post_2009 | -0.08 | -0.10 | 0.06 |
| `vol_252` | DE | 12 | all | -2.62 | -2.75 | 0.43 |
| `vol_252` | DE | 12 | post_2009 | -4.41 | -4.52 | 0.37 |
| `vol_252` | US_broad | 1 | all | -0.50 | -0.51 | 0.06 |
| `vol_252` | US_broad | 1 | post_2009 | -0.57 | -0.58 | 0.05 |
| `vol_252` | US_broad | 12 | all | -6.79 | -6.85 | 0.31 |
| `vol_252` | US_broad | 12 | post_2009 | -7.15 | -7.21 | 0.30 |

### 6.4 Sector ranking, h = 1, all periods (IC, EWC t)

| Signal | GB | DE | US_broad |
|---|---|---|---|
| `resid_mom_12_1` | 0.015 (2.82) | 0.027 (3.73) | 0.007 (1.72) |
| `beta_252` | -0.016 (-3.13) | -0.013 (-1.10) | 0.009 (1.19) |
| `vol_252` | -0.004 (-0.54) | 0.001 (0.11) | 0.011 (1.22) |
| `mom_12_1` | 0.036 (4.84) | 0.039 (3.81) | 0.014 (2.37) |

### 6.5 Reading

- **`resid_mom_12_1` (the findings, read past the whole window).** At h = 1 the IC is positive in every market and period; post-2009 it is GB 0.015 (t 1.36), DE 0.024 (t 2.42), US_broad 0.003 (t 0.37); pre-2009 GB 0.038, DE 0.071, US_broad 0.019. **It does not repair the weak GB post-2009 momentum**: raw `mom_12_1` is 0.024 there (t 1.54; the earlier note read 0.025, the screen's membership has moved), above the residual's 0.015. In every market and at h = 1 its whole-window IC is **below** raw momentum's (GB 0.024 against 0.039, DE 0.038 against 0.048, US_broad 0.010 against 0.018) and so is its post-2009 IC (0.015 / 0.024 / 0.003 against 0.024 / 0.028 / 0.007). At 6 and 12 months it is positive and similar to momentum's in GB and DE (GB 6m 0.055 against 0.069; DE 12m 0.071 against 0.079; post-2009 GB 12m 0.049, t 2.55). Net of the lab's assumed costs the one-month long-only top quartile still beats the universe: GB +0.11 %, DE +0.47 %, US_broad +0.20 % a month (net top excess; gross GB 0.28, t 2.09; DE 0.55, t 3.28; US_broad 0.25, t 2.41), against +0.18, +0.33, +0.27 for raw momentum; the top-quartile turnover is 0.25 a month (momentum 0.21). These net figures are exploratory and carry no t-statistic.
- **`beta_252`.** GB: IC -0.017 at one month, **concentrated before 2009** (pre-2009 -0.034, t -2.92; post-2009 -0.003, t -0.31), and the same pattern at 6 and 12 months (6m pre -0.081, post -0.022; 12m pre -0.088, post -0.046). DE: negative before 2009 (-0.043, t -1.22), about zero after (+0.004). US_broad: the **opposite sign** at every horizon after 2009 and in the whole window: the high-beta quartile earned 0.53 % a month more than the average name (t 2.68; spread 0.84 %, t 2.81 at h = 1; the same at 6 and 12 months, t 2.3 to 2.8, post-2009 at 12 months +8.9 %, t 2.68). So the effect is clearly negative only in GB before 2009 (t -2.92); after 2009 the IC is at or above zero (GB -0.003, DE +0.004, US_broad +0.021).
- **`vol_252` (exploratory throughout).** The sign flip of `signal-lab-momentum.md` repeats: IC negative pre-2009 (GB -0.025, DE -0.056, t -2.44) and positive after (GB +0.007, DE +0.023, US_broad +0.021), with the high-volatility quartile winning post-2009 (GB top excess 0.66 % a month, t 2.05; DE 0.76 %, t 3.01; US_broad 0.94 %, t 3.10). The lab's `*` cells for `vol_252` are all US_broad spreads and top excesses (p 0.0014 to 0.0022 at 1, 6 and 12 months), exploratory and survivor-selected (section 8).
- **Long-only low-risk book (6.3).** The lowest-beta quartile beat the universe in GB (+0.40 % a month gross, +0.34 % net at h = 1) and DE (+0.44 / +0.41) and trailed it in US_broad (-0.31 / -0.33); after 2009 GB +0.09 / +0.04, DE +0.53 / +0.51, US_broad -0.39 / -0.41. The lowest-volatility quartile: GB +0.07 / +0.03, DE +0.09 / +0.06, US_broad -0.50 / -0.51 at h = 1 over the whole window and negative in all three markets post-2009 (-0.41, -0.10, -0.58 net) and at 12 months in all three (-2.3 % to -6.9 % net over the whole window). No t-statistics: these are survivor means. A low-beta quartile that beats the universe gross and net in GB and DE at h = 1 is more than `expected-returns.md`, 5.4 expects (lower risk at about the market return); but it has no t-statistic, GB's excess is about zero after 2009 (+0.04 % net) and the US_broad quartile trails. The low-volatility quartile gives no such return benefit.
- **Sector ranking (6.4).** `resid_mom_12_1` sector-ranked IC: GB 0.015 (t 2.82), DE 0.027 (t 3.73), US_broad 0.007 (t 1.72): the same pattern at a lower level (the lab stars GB at 6 and 12 months and DE at 1 month in this ranking; exploratory). `beta_252` GB -0.016 (t -3.13) and `vol_252` about zero everywhere.

## 7. Rank correlation with `mom_12_1` and `season_1y`

Median per-date Spearman rank correlation at the formation dates from 2000-01, at least 40 names, same panels and method as section 3 (return-free; the lab's `signal overlap` section, same run as section 5; sections 3 and 7 together show its 8 pairs per market).

| Signal | `mom_12_1` GB / DE / US_broad | `season_1y` GB / DE / US_broad |
|---|---|---|
| `resid_mom_12_1` | **0.74 / 0.73 / 0.77** | 0.23 / 0.22 / 0.24 |
| `beta_252` | -0.13 / -0.05 / 0.00 | -0.01 / 0.02 / -0.01 |
| `vol_252` | -0.11 / -0.05 / -0.02 | -0.05 / -0.01 / -0.01 |

- `resid_mom_12_1` is a different ranking from `mom_12_1` but a **closely related** one; `season_1y` overlaps it at 0.22 to 0.24, a little less than it overlaps `mom_12_1` itself (0.29, `signal-lab-candidates-run.md`, section 7), because the month `season_1y` reads lies inside both windows. A model that blends `mom_12_1`, `resid_mom_12_1` and `season_1y` reads the score correlation `R` (`expected-returns.md`) and must not count the GB `season_1y` finding, `mom_12_1` and `resid_mom_12_1` as independent confirmations.
- `beta_252` and `vol_252` are close to unrelated to both (|rho| at most 0.13), so their evidence, were there any, would be new information; there is little.

## 8. Survivorship and method caveats

- **Survivorship, two directions** (as `signal-lab-survivorship.md` and `signal-lab-candidates-run.md`; neither is measured here). The universes are **current listings**. (i) **Delisted names are missing**: mostly dead losers, and high-beta, high-volatility names are probably over-represented among them (not measured), so the high-risk quartile's returns are biased **up** and the low-risk effect (a negative IC for `beta_252` and `vol_252`) is understated; in the same channel the momentum spread is understated, since delisted losers add to it (Eisdorfer, US 1975 to 2000). (ii) **The set is selected on later success**: US_broad is the top 1,000 listings by *today's* market cap, and every market keeps names that are still listed, which biases past winners, and in particular high-volatility names that grew, **up**: it overstates `mom_12_1`, `resid_mom_12_1` and any "high risk wins" reading. The positive US_broad `beta_252` and `vol_252` results (high-risk quartile ahead, the opposite of the registered sign) are exactly where both biases point the same way, so they are **not** evidence that high risk is rewarded; and the GB and DE `resid_mom_12_1` findings are read with the sign of the net bias undetermined.
- **The market is a survivor-only, equal-weight average of the panel**, not a cap-weighted index: betas are relative to it (their cross-section is the true betas over their mean), and the residuals of `resid_mom_12_1` remove that series' moves, which are the small and mid names' moves.
- **CAPM residual, not the paper's three factors.** `resid_mom_12_1` is not a replication of Blitz, Huij and Martens (2011), whose residuals come from the Fama-French market, size and value factors (US, 1926 to 2009). Section 2 gives the departures. Factor regressions with a richer model (`factor-regression.md`, if a later run takes them) may change the ranking: FF3 against raw momentum was 0.67 on GB (this run's CAPM 0.74).
- **Late starts and suspect bars** are as in `signal-lab-candidates-run.md`: 219 GB, 200 DE and 588 US_broad names start after `formation_start` (the early cross-sections hold fewer, more survivor-selected names, so pre-2009 against post-2009 is not like for like); the panels flag 2,236 GB bars as suspect, none of them removed.
- **Costs** are the lab's per-market assumptions (GB 60 bps buy and 10 bps sell, DE 15 and 15, US_broad 10 and 10); the long-only low-risk table of 6.3 is derived, not a lab output.
- **Power.** A null in P is "not shown at this power" (registered). The two findings' p-values (0.0018, 0.0022) are below the lab's p < 0.0027 star bar, but no cell passes Holm over the 1,512 tests; it is the registered family P that makes them findings.

## 9. Verdict per signal for M13's expected returns

Applied from the rule fixed in 4.4.

| Signal | Verdict | Basis |
|---|---|---|
| `resid_mom_12_1` | **enter** | Primary finding in two of three markets (GB adjusted p 0.0107, DE 0.0112, both at the registered sign), and the post-2009 IC is positive in both (GB 0.015, t 1.36; DE 0.024, t 2.42). Caveats that belong with the verdict: it is a market-model residual, not the paper's factor residual; its IC is **below raw `mom_12_1`'s in every market and period** and the two rank at 0.73 to 0.77, so it is a close cousin of momentum, not a second source of return; it is a null in US_broad and about zero there after 2009 (0.003); the GB post-2009 IC (0.015) is not a fix for momentum's 0.024. For the blend this means it enters as a measured signal whose weight the IC blend with `R` decides (a high `R` with momentum gives it little weight), not as a diversifier. The incremental information beyond `mom_12_1` is **not** measured here (no regression was run). |
| `beta_252` | **lab-only** | Registered sign in GB (IC -0.017, nominal p 0.037, Holm-adjusted 0.147) and DE (-0.012, null), the opposite sign in US_broad (+0.014); the effect sits before 2009 (GB -0.034 against -0.003 after) and the lowest-beta quartile's net excess is positive in GB and DE and negative in US_broad (6.3). Meets the lab-only clause by its letter (registered sign in two markets, one nominal p below 0.05), no confirmatory finding and no post-2009 support. No weight in M13 on this evidence; low risk stays a `lambda`, cap or risk target, not a signal (`expected-returns.md`, 5.4). |
| `vol_252` | **lab-only (marginal; exploratory)** | Not part of P and not confirmatory. IC about zero over the whole window (GB -0.007, DE -0.005, US_broad +0.013) with the known pre/post sign flip; it reaches lab-only only through the second clause of 4.4 (a small positive derived net excess of the lowest-volatility quartile in GB and DE at h = 1: +0.03 and +0.06 % a month, no t), while the same quartile loses after 2009 in every market and at 12 months everywhere. Not a candidate for expected returns on this evidence; the sign flip and the survivor-selected US_broad result are why the delisting-aware check of `signal-lab-momentum.md`, section 7 stays open before any scoring use. |

For M12 and the M11 lens: hand `resid_mom_12_1` over as "two Holm findings (GB, DE), one registered-sign null (US_broad), lower than raw momentum and 0.74 correlated with it"; hand `beta_252` and `vol_252` over as exploratory with the sign flip. `price_behaviour` is unchanged: it stays momentum-only, and no lens was touched.
