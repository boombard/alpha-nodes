# M13 demo gate: walk-forward backtest of the live method, all arms (TASK-266)

**Date:** 2026-12-16. **This run (`bt-919ec4f94b1c`) replaces `bt-a938636302d2`** (and the earlier online run `bt-51335e9eca4d`): those used the IG worst-case flat fees (GB 8.0, US 10.0, user ruling 2026-12-13); the flat fees are now 0 for every country, set from the user's real IG fills (user ruling 2026-12-16; evidence in research/ig-dealing-costs.md, "Checked against real fills"). Nothing else in the config changed.
**Question:** is the live method (price signals -> IC blend -> `mu` -> mean-variance optimiser, costs on) better than simple alternatives after costs, and which settings hold up? Also TASK-231: does the uneven continental book hurt?
**Method:** `alpha_nodes.backtest` (design/finance/evaluation.md, Portfolio backtest), price-only (`mom_12_1`, `season_1y` for GB), walk-forward IC evidence (expanding, 36 months to be measured), 15 arms, 2 benchmarks. **Use case:** the MVP account (GBP 40,000, IG UK share dealing costs, monthly manual rebalance).

## 1. Run

- Config `runs/bt_mvp.yaml` (sha256 `d64487dcedcf4a68...`, first 16 hex), report id **`bt-919ec4f94b1c`**, run at commit `f2a4ca08` (the commit that sets the fees to 0, with the code changes of this task: arm `evidence`, exchange-MIC listing country).
- Command (offline, prices already stored): `uv run alpha-nodes backtest runs/bt_mvp.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph --offline --out <scratch>/m13_f0.json`. The prices were warmed online earlier with a base-only copy of the config (the first attempt died with `MissingCostEntry` for `ACGL` because the panel took the listing country from the company's domicile, BM; fixed in this task so the listing country is the exchange MIC's country, as in the live rank nodes).
- **JSON report:** `/Users/guy/projects/alpha-nodes/.lensgraph/backtest/bt_mvp-20261216T0416Z.json` (27 MB, git-ignored store; the same file as `--out`). Explore it with `BacktestReport` frames (`returns_frame`, `weights_frame`, `performance_frame`).
- **Period:** 201 monthly formations, 2010-02-26 to 2026-10-30 (evidence needs 36 months, so the first formation is 2010-02).
- **Wall time:** 10 min 11 s for the full run (15 arms, 2 benchmarks); a base-only run offline takes 2 min. So about 2 min is the one-off panel, signal and evidence preparation and each further arm costs about 35 s (201 solves of the QP plus its covariance and dispersion). The first, online warm run took 17 min, nearly all of it the yfinance price download (cpu 19%). No arm run is over 10 minutes, but the whole report is. This is read off timings, not a profile.

## 2. Coverage

| Market | Members | Excluded | Late starts |
|---|---|---|---|
| GB | 339 | 2 (no bars) | 105 |
| DE | 202 | 0 | 63 |
| NL | 54 | 0 | 22 |
| AT | 19 | 0 | 1 |
| US (top 500 by mcap) | 500 | 0 | 106 |

"Late start" = first bar more than 7 days after 2000-01-01. About a quarter of the panel is a late start, so the early years have a thinner screen (AT and NL are tiny, so their peer groups fall back to the pool).

## 3. Performance (net of costs for arms, gross for benchmarks)

Annualised, 201 months. "Active vs bench" is the monthly net active return of the arm against the benchmark with the Newey-West (EWC) t, from the report. Holm is over all 30 arm x benchmark tests; **no row reaches a tier** (every row is exploratory; the smallest Holm p is 0.115, `region_caps_none` against `candidates_equal`). The arm-vs-`base` tests below the table are a separate set (see there).

| Series | Ann ret % | Vol % | Sharpe | Max DD % | Turnover % | Cost %/yr | vs screen_equal %/mo (t) | vs candidates_equal %/mo (t) |
|---|---|---|---|---|---|---|---|---|
| **base** | 20.56 | 16.27 | 1.24 | -24.1 | 336 | 3.76 | 0.28 (0.91) | -0.46 (-2.09) |
| top_n_equal | 25.26 | 21.09 | 1.18 | -26.8 | 505 | 6.01 | 0.67 (1.91) | -0.06 (-0.42) |
| max_weight_0.07 | 20.22 | 15.92 | 1.24 | -26.4 | 340 | 3.85 | 0.25 (0.82) | -0.49 (-2.13) |
| region_caps_none | 16.75 | 17.35 | 0.98 | -30.0 | 637 | 4.78 | 0.02 (0.09) | -0.71 (-3.51) |
| screen_candidates | 16.92 | 13.22 | 1.26 | -20.4 | 99 | 0.87 | -0.02 (-0.09) | -0.75 (-2.71) |
| pool_0 | 17.46 | 16.21 | 1.08 | -25.8 | 339 | 3.82 | 0.06 (0.19) | -0.68 (-2.92) |
| pool_1 | 21.56 | 16.73 | 1.26 | -21.4 | 345 | 3.88 | 0.35 (0.99) | -0.38 (-1.60) |
| equal_blend | 30.65 | 22.20 | 1.32 | -22.6 | 365 | 3.76 | 1.05 (2.43) | 0.31 (1.27) |
| ridge_0.1 | 19.81 | 15.90 | 1.22 | -27.0 | 334 | 3.76 | 0.22 (0.69) | -0.51 (-2.14) |
| ridge_1 | 18.91 | 15.55 | 1.20 | -23.8 | 355 | 4.02 | 0.15 (0.52) | -0.58 (-2.62) |
| ridge_10 | 16.31 | 14.58 | 1.12 | -27.1 | 396 | 4.56 | -0.05 (-0.17) | -0.78 (-3.16) |
| cov_single_index | 18.22 | 15.23 | 1.18 | -25.7 | 359 | 4.07 | 0.10 (0.35) | -0.64 (-2.68) |
| cov_pca5 | 18.68 | 15.34 | 1.20 | -27.5 | 357 | 4.05 | 0.13 (0.43) | -0.60 (-2.44) |
| own_vol | 27.23 | 23.60 | 1.14 | -28.5 | 318 | 3.50 | 0.85 (1.88) | 0.11 (0.43) |
| rolling_60 | 16.02 | 15.02 | 1.07 | -28.4 | 316 | 3.84 | -0.06 (-0.25) | -0.80 (-3.12) |
| screen_equal (bench) | 17.26 | 12.77 | 1.32 | -22.5 | - | - | - | - |
| candidates_equal (bench) | 26.94 | 17.72 | 1.45 | -20.0 | - | - | - | - |

Arm vs `base`: the paired monthly net-return difference (arm minus `base`, same 201 months), tested exactly as the report tests an arm against a benchmark: `alpha_nodes.evaluation.metrics.tstats(pd.Series(arm_net - base_net), 1)`, its EWC t and Student p (13 degrees of freedom). **The report carries no arm-vs-arm rows, so these 14 tests were computed for this note from the report's monthly `net_return`, outside the Holm family of the first table.** The adjusted p is `evaluation.report.holm_adjusted` over these 14 p-values (a Holm family of its own; the Bonferroni bar is p 0.0036, |t| about 3.5 at 13 dof).

| Arm | Diff %/mo | EWC t | p | Holm p (14) |
|---|---|---|---|---|
| top_n_equal | +0.39 | 2.02 | 0.064 | 0.58 |
| max_weight_0.07 | -0.03 | -0.56 | 0.59 | 1.00 |
| region_caps_none | -0.26 | -1.42 | 0.18 | 0.90 |
| screen_candidates | -0.30 | -1.02 | 0.32 | 1.00 |
| pool_0 | -0.22 | -2.43 | 0.031 | 0.34 |
| pool_1 | +0.08 | 0.77 | 0.46 | 1.00 |
| equal_blend | +0.77 | 2.94 | 0.011 | 0.160 |
| ridge_0.1 | -0.06 | -0.91 | 0.38 | 1.00 |
| ridge_1 | -0.13 | -1.67 | 0.12 | 0.71 |
| ridge_10 | -0.32 | -2.70 | 0.018 | 0.217 |
| cov_single_index | -0.18 | -2.35 | 0.035 | 0.35 |
| cov_pca5 | -0.14 | -1.95 | 0.073 | 0.58 |
| own_vol | +0.57 | 1.78 | 0.099 | 0.69 |
| rolling_60 | -0.34 | -2.87 | 0.013 | 0.169 |

No arm has a Holm-adjusted p below 0.05; the smallest is 0.160 (`equal_blend`, better), then 0.169 (`rolling_60`, worse) and 0.217 (`ridge_10`, worse). None survives the correction for 14 looks.

## 4. Verdicts

**(a) Does `base` beat the benchmarks net of costs?** Not reliably. Against `screen_equal` (the whole screen, equal weight, gross): +0.28 %/mo, EWC t 0.91, p 0.38, Holm p 1, tier exploratory. Against `candidates_equal` (the quota candidates, equal weight, gross): -0.46 %/mo, t -2.09, p 0.057, Holm p 1, exploratory. So the optimiser, `mu` and the costs together do not add value over holding the candidates equally, but the shortfall is no longer nominally significant either; the pick (the composite and the quota) carries the result. Base's Sharpe (1.24) is below both benchmarks (1.32, 1.45). The benchmarks are gross and base pays 3.76 %/yr of costs on 336 % turnover (gross about 25.1 %/yr), so the comparison favours the benchmarks by about that much; with the cost added back base is still 1.8 points below `candidates_equal` (26.9 %). By period (a split chosen after seeing the data, so descriptive only; cut at the formation date, 2010-02-26 to 2017-12-29 = 95 months and 2018-01-31 to 2026-10-30 = 106 months), annual return base 26.7 then 15.3 %, `candidates_equal` 25.5 then 28.3 %, `screen_equal` 19.8 then 15.0 %: base is level with or ahead of `candidates_equal` before 2018 and falls far behind after it, so the gap is recent, not constant.

**(b) Which arms differ from `base` beyond noise?** None clear multiple testing. Against `base`, with the report's EWC t and a Holm adjustment over the 14 comparisons (section 3, second table), the smallest Holm-adjusted p is 0.160 (`equal_blend`). `equal_blend` is the best candidate (+0.77 %/mo, t 2.94, nominal p 0.011) and `rolling_60` and `ridge_10` the worst (-0.34 and -0.32 %/mo, t -2.87 and -2.70, p 0.013 and 0.018, Holm p 0.169 and 0.217); all three are exploratory, not established. **No row in the report has a Holm tier any more** (with the flat fees at 0, `region_caps_none` against `candidates_equal` is t -3.51, p 0.0038, Holm p 0.115, exploratory; with the worst-case fees it had been the one "strong" row). Read everything else as "no evidence of a difference".

**(c) TASK-231, even against uneven continental books.** `top_n_equal` (equal weights at 1/k, so the evenest book) returns +0.39 %/mo more than `base` (t 2.02, p 0.064, not significant) with more volatility (21.1 against 16.3 %), more turnover (505 against 336 %) and a lower Sharpe (1.18 against 1.24), so it is no better after costs. `max_weight_0.07` (a flatter book) is level with `base` (-0.03 %/mo, t -0.56). **What this can show is limited.** The region caps (30/30/40) are binding in 196 of the 201 base months and in every arm the regional totals stay at about 30/30/40 (base GB 0.30, DE+NL 0.30, US 0.40; `top_n_equal` 0.29/0.30/0.40; `max_weight_0.07` 0.30/0.30/0.40), so `top_n_equal` and `max_weight_0.07` only change the split inside each region, not between regions. The two arms test whether an even book inside the caps helps, and the answer is that they are indistinguishable from `base`; they cannot say whether a different continental share would. The one arm that moves the regional weights, `region_caps_none`, goes to about 75 % GB (average weight; US 3 %), returns 16.8 %/yr against 20.6, draws down -30 % and doubles turnover (637 %), but it moves everything at once. So there is no evidence that the thin continental names cost return inside the current caps, and TASK-231 is answered only to that extent.

**(d) Regression blend against the IC blend.** The ridge Fama-MacBeth blend does not beat the IC blend: ridge_0.1 -0.06, ridge_1 -0.13, ridge_10 -0.32 %/mo against `base` (EWC t -0.91, -1.67, -2.70; p 0.38, 0.12, 0.018), worse as the penalty grows. With two weakly correlated signals the regression coefficients are close to the IC ones, so there is nothing for the correction to fix. Keep the IC blend. The pooling arms (`pool_0` worse by 0.22, `pool_1` better by 0.08) show no benefit to moving off 0.5 (neither survives Holm). The notable result is the other direction: `equal_blend` (equal weights across the signals, still shrunk and pooled) beats `base` at t 2.94, nominal p 0.011, Holm p 0.160 over 14 comparisons, so a best candidate and not an established result (30.7 against 20.6 %/yr, with 22.2 against 16.3 % volatility; Sharpe 1.32 against 1.24, drawdown -22.6 against -24.1 %). One hypothesis (not tested here: the report stores no blend coefficients) is that the walk-forward IC weights are noisy and no better than equal weights. The report does show a different book: the regional totals are the same as `base` (GB 0.30, US 0.40, DE+NL 0.30), so equal weighting does not put more into GB overall, but inside the capped regions it moves weight from NL to DE (DE 0.22 and NL 0.08, against 0.12 and 0.19 for `base`; each is the mean over the 201 formations of that country's total weight). This is one run with one pair of signals, so it is a lead for TASK-180 and not a settled finding.

**(e) Covariance and scale arms.** Neither alternative covariance beats Ledoit-Wolf (single-index -0.18 %/mo, t -2.35, p 0.035; PCA-5 -0.14 %/mo, t -1.95; neither survives Holm; volatility slightly lower at 15.2 and 15.3 %). `own_vol` (scaling `mu` by each name's own volatility instead of the cross-sectional dispersion) raises return (27.2 %) and volatility (23.6 %): +0.57 %/mo at t 1.78 (p 0.099), but the Sharpe is lower than base's (1.14 against 1.24): more return comes with proportionally more risk. Turnover and cost are slightly lower (318 %, 3.50 %). A rolling 60-month evidence window is worse than expanding (-0.34 %/mo, t -2.87, p 0.013, Holm 0.169): shorter evidence is noisier. `screen_candidates` (no quota, the whole screen) has the lowest turnover (99 %) and cost (0.87 %), a drawdown of -20.4 % and a Sharpe of 1.26 (level with base's 1.24), but 16.9 %/yr; the quota's top-composite pick matters for return.

**Biases (from the report) and their likely direction.**

- *Survivorship* (current listings only; research/signal-lab-survivorship.md): every series is flattered, and a momentum arm picks winners so it is probably flattered more than the equal-weight benchmarks. Sign of the net bias on the base-versus-benchmark gap unknown.
- *Screen uses today's market cap* (look-ahead in selection): the US top 500 are today's winners, so US results are too good, and `candidates_equal` and `screen_equal` (which hold the same names) share the bias.
- *Price-only signals*: the live method adds fundamental signals (not in the backtest). This backtest says nothing on whether they help.
- *No AI gate*: candidates are the top names by composite, so the live candidate set differs.
- *Whole shares ignored*: on GBP 40,000 with 20 names, whole-share rounding makes live costs and tracking worse than here.
- *Costs*: commission is 0 (real fills, user ruling 2026-12-16), so the 3.76 %/yr of base's cost is the assumed spreads (bps by country), UK stamp duty on buys and the 70 bps FX markup per side on non-GBP trades; the worst-case flat fees had added about 0.65 points (4.41 %/yr before). The 0.5 % SDRT is confirmed by fills but AIM shares are exempt and not modelled, so the GB buy cost is overstated for AIM names; the spreads are still assumptions. The benchmarks are gross and rebalance monthly at no cost, which favours them over every arm.
- *Backtest-only*: 15 arms are 15 looks at one history; picking the best arm after the fact (`equal_blend`) overstates it, and the 14-way Holm in section 3 is the check on that.

## 5. Recommendations (rulings for the user; no default was changed)

1. **Keep `mean_variance`, the IC blend, Ledoit-Wolf and the dispersion scale as the live defaults for now**: `top_n_equal`, ridge, other covariances, pool 0 or 1, `max_weight_0.07` and the rolling window give no significant gain over `base`, so there is no reason to change (none survives Holm over 14 looks). Ruling: keep.
2. **Keep the region caps.** Without them the book is 75 % GB and worse (16.8 against 20.6 %/yr, drawdown -30 %), but with the flat fees at 0 this is no longer a tiered result (against `candidates_equal` t -3.51, Holm p 0.115, exploratory), so it is a sensible guard and not a proven necessity. Ruling: keep 30/30/40.
3. **Decide on `equal_blend` (the best candidate, nominal p 0.011, Holm p 0.160 over 14 looks, so not clear of multiple testing).** Options: (a) switch the live `weighting` to `equal` (the measured result, with the selection caveat); (b) keep `ic` and wait for TASK-180's fundamental IC to say whether IC weighting earns its keep once more signals are in; (c) first rerun with a pre-registered holdout (the last 60 months) so the choice is not made on the data that chose it. Recommended: (c), then (a) if it holds.
4. **TASK-231 closes with no change**: even and uneven books inside the 30/30/40 caps show no difference (the caps bind, so this does not test other continental shares). Ruling: close for the current caps.
5. **The optimiser does not beat equal weight of the candidates after IG costs** (section 4a; the shortfall is -0.46 %/mo, p 0.057, no longer nominally significant). Ruling needed on whether to keep optimising at all or to hold the top candidates equally, which `top_n_equal` approximates with more turnover. The cheapest honest test is the same run with `top_n_equal` cost-matched to `base` (a monthly rebalance band). Recommended: keep the optimiser while TASK-180 and the holdout run are pending.
6. **Cost drag is still the largest single item (3.76 %/yr on 336 % turnover), and the flat fees were a small part of it (0.65 points).** A lower-turnover rule (rebalance band or less frequent trading) is the likeliest improvement and deserves a task; `screen_candidates` shows turnover can be 99 % (0.87 % cost).

## 6. Proposed tasks

- A holdout rerun of `equal_blend` against `base` (config only: `end`/`start` split) and a note.
- A turnover-control arm family (rebalance band, partial rebalance) in the backtest. Files: `backtest/models.py`, `backtest/loop.py`, `portfolio/models.py`.
- Arm-vs-arm paired tests in the report (Holm family beside the benchmark rows), so section 3's second table is produced by the code instead of by hand.
- Model the AIM stamp-duty exemption (a per-symbol buy cost) so GB buy costs are not overstated for AIM names.
