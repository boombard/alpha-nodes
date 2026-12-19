# M13.13 holdout: `equal_blend` against `base` on the last 60 months, and turnover control (TASK-283)

**Date:** 2026-12-19. **Question:** does the `equal_blend` result of the full-period backtest (research/m13-backtest.md: +0.77 %/month against `base`, EWC t 2.94, nominal p 0.011, Holm p 0.160 over 14 looks) survive on data it was not chosen on, and does turnover control (rebalance band, partial rebalance) cut the cost drag without costing return?
**Method:** `alpha_nodes.backtest` (design/finance/evaluation.md, Portfolio backtest), arm-vs-`base` rows (new in this task), turnover control (design/finance/portfolio.md, Turnover control).

## 1. Pre-registration (written and committed before the holdout was run)

- **Holdout:** the last 60 monthly formations the store supports, 2021-11-30 to 2026-10-30 (`runs/bt_holdout.yaml`, `start: 2021-11-01`). The method was developed and `equal_blend` was picked on the full period 2010-02 to 2026-10, which includes these months, so this is **not** a clean out-of-sample test: the arm was chosen on data that contains the holdout. What it adds is the same arm on a shorter, later window (recent regime) with a fresh Holm count. The note states the verdict with that caveat, and the user should read a pass as "not contradicted", not as confirmation.
- **Hypothesis H1:** `equal_blend` beats `base` net of costs: the mean monthly net return of `equal_blend` minus `base` is positive.
- **Test:** the report's arm-vs-`base` row for `equal_blend`: the Newey-West (EWC) t of the monthly active net return, and its Student p. **Reject the null (accept H1) if the active mean is > 0 and the one-sided p < 0.05**, where the one-sided p is `p_two_sided / 2` for t > 0 (the report prints the two-sided p, so the bar is two-sided p < 0.10 with t > 0). One test, so no multiplicity adjustment applies to H1.
- **Turnover arms** (`band_0.01`, `band_0.02`, `partial_0.5`) are **exploratory**: they are reported with their arm-vs-`base` rows, and the report's Holm p over the arm family of four comparisons, but they carry no pre-registered hypothesis and no decision rests on them alone. What would count as support: lower annual cost and turnover with an active mean not significantly below zero.
- **Not done afterwards:** no arm is added or dropped and no setting changed after seeing the result. Whatever it shows is recorded.
- **Defaults not touched:** nothing in `runs/mvp_live.yaml` changes in this task; section 6 only proposes rulings.

## 2. Runs

- Code: commit `f9865433` (the fix of section 4 included; the later commit that moves the settings to `TurnoverControl` changes the config keys, `turnover: {band: ...}`, not the results). Configs: `runs/bt_holdout.yaml` (sha256 `24b0e594f52a9781...`, first 16 hex) and `runs/bt_mvp.yaml` (sha256 `74aa227b365eb897...`; the three turnover arms added in this task, the first 15 arms unchanged).
- Commands (offline, prices already stored): `uv run alpha-nodes backtest runs/bt_holdout.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph --offline --out <scratch>.json`, and the same with `runs/bt_mvp.yaml`.
- **Holdout report `bt-452eb02ecaf2`**: 60 months, 2021-11-30 to 2026-10-30, 5 arms, 2 benchmarks; JSON `/Users/guy/projects/alpha-nodes/.lensgraph/backtest/m13_holdout-20261219.json`. About 2.5 min.
- **Full-period report `bt-293802b8e350`**: 201 months, 2010-02-26 to 2026-10-30, 18 arms; JSON `.../backtest/bt_mvp-20261219-turnover.json`. About 12.5 min. Its 15 old arms equal the TASK-266 run (`bt-919ec4f94b1c`) to the printed digit (`equal_blend` vs `base`: +0.77 %/mo, t 2.94, p 0.0114), which is the check that the new arm-vs-`base` rows reproduce the hand-computed table of research/m13-backtest.md; only the Holm p differs, because the family is now 17 comparisons (the 14 old arms and the three turnover arms), not 14 (`equal_blend`: 0.182 against 0.160).
- Superseded first runs (before the fix of section 4): holdout `bt-81b344d0f233`, full period `bt-ef7526966574`. Their `base`, `equal_blend` and band arms are identical to the final runs.
- Each holdout arm starts from cash at 2021-11-30, so the first months pay the one-off cost of building the book (the full-period run has the same, once, in 2010). The walk-forward evidence still uses all earlier months, as it would live.

## 3. Results

### `equal_blend` against `base` (pre-registered test)

Holdout, 60 months (`bt-452eb02ecaf2`), net of costs:

| Series | Ann ret % | Vol % | Sharpe | Max DD % | Turnover % | Cost %/yr | vs `base` %/mo (EWC t) | p (two-sided) | Holm p (4) |
|---|---|---|---|---|---|---|---|---|---|
| base | 14.20 | 15.41 | 0.94 | -19.0 | 166 | 1.99 | | | |
| equal_blend | 24.14 | 24.38 | 1.01 | -22.1 | 186 | 2.07 | +0.84 (1.98) | 0.0956 | 0.382 |

Active mean > 0 and the one-sided p is 0.0956 / 2 = **0.048 < 0.05, so H1 is accepted on the pre-registered rule, barely**. The result is the same size as in the full period (+0.77 %/mo, t 2.94, 201 months) but with fewer months, so t and p are weaker (6 degrees of freedom of the EWC t at 60 months, so the Student p is wide). The Sharpe edge is small (1.01 against 0.94): most of the extra return is extra volatility (24.4 against 15.4 %), as in the full period (22.2 against 16.3 %). `equal_blend` also holds 19.1 names on average against 20.0 and has the same cost drag, so it is not buying its return with turnover. Against the benchmarks it is not significant (t 1.25 vs `screen_equal`, 0.31 vs `candidates_equal`, Holm p 1).

**Caveats, as pre-registered.** (1) The holdout is inside the period on which `equal_blend` was chosen, so this is a consistency check, not out-of-sample evidence. (2) The pass is marginal: a one-sided p of 0.048 on 60 months of a single window; the same test with a two-sided p, or with the Holm adjustment over the four arm comparisons (0.382), would not pass. (3) Survivorship, today's market cap and price-only signals apply as in every report (the Biases block).

### Turnover control

Full period, 201 months (`bt-293802b8e350`); holdout in brackets (`bt-452eb02ecaf2`). Cost and turnover per year, active return against `base` (EWC t, two-sided p). The Holm p is over the 17 (holdout: 4) arm comparisons.

| Arm | Ann ret % | Sharpe | Turnover % | Cost %/yr | Mean cash % | vs `base` %/mo (t) | p | Holm p |
|---|---|---|---|---|---|---|---|---|
| base | 20.56 [14.20] | 1.24 [0.94] | 336 [166] | 3.76 [1.99] | 0.1 [0.8] | | | |
| band_0.01 | 18.60 [12.63] | 1.13 [0.88] | 333 [168] | 3.73 [2.02] | 0.5 [0.8] | -0.14 (-2.42) [-0.12 (-1.33)] | 0.031 [0.231] | 0.398 [0.462] |
| band_0.02 | 19.17 [13.96] | 1.19 [0.95] | 318 [158] | 3.56 [1.89] | 2.7 [2.1] | -0.10 (-2.23) [-0.02 (-0.64)] | 0.044 [0.543] | 0.437 [0.543] |
| partial_0.5 | 15.39 [11.91] | 1.20 [0.97] | 237 [125] | 2.80 [1.54] | 21.9 [20.8] | -0.41 (-3.46) [-0.20 (-1.72)] | 0.0042 [0.135] | 0.072 [0.406] |

(Mean cash is the average uninvested weight after trading, from the reports' months; cash earns the spec's `cash_rate_annual`, 0.)

- **A rebalance band barely lowers turnover.** The optimiser's monthly moves are mostly large (the book turns over 3.4 times a year), so a 1 or 2 % band blocks few trades: turnover 336 to 333 and 318 %, cost 3.76 to 3.73 and 3.56 %/yr (0.2 point at best), while return falls 1.4 to 2.0 points (the held-back names are the small positions that had been working; the band-0.01 difference is nominal p 0.031, not Holm significant). No band beats `base` after costs on either window.
- **A partial rebalance does cut cost (3.76 to 2.80 %/yr, turnover 336 to 237 %) but costs more return than it saves**: -0.41 %/month (t -3.46, nominal p 0.0042, Holm p 0.072; the one arm close to the Holm bar, in the wrong direction). The reason is visible in the cash column: a half step towards the target leaves on average 22 % of NAV uninvested (the sells go half way, the buys go half way, and names never reach their target weight before the next month's target moves), which earns nothing. Volatility and drawdown fall for the same reason (12.7 against 16.3 %; -19 against -24 %), so the Sharpe is 1.20 against 1.24 with less return, not more efficiency.
- On the holdout none of the turnover arms differs from `base` at conventional significance, and the cost reductions are smaller in absolute terms because the holdout's turnover is lower (166 %, so a cost drag of 2.0 %/yr; the holdout starts from cash and has the build cost once).

## 4. A defect found and fixed during the run

The first runs (`bt-81b344d0f233`, `bt-ef7526966574`) gave `partial_0.5` strikingly good numbers (holdout: Sharpe 1.46, turnover 49 %, cost 0.65 %/yr, max drawdown -8 %; full period: 69 % turnover, 0.92 %/yr), not an effect of the setting but of a rule flaw: a name leaving the target was only halved each month, never reaching zero, and a residual below `min_trade_value` is never traded, so the book filled with dust positions (an average of 55 names in the holdout, about 300 over the full period, against `max_names` 20) and most of the "turnover saved" was trades never made. That is both a wrong result and a book nobody could hold by hand. The rule now sells a name that leaves the target in full (portfolio.md, Turnover control, Full exits) and a test pins it; the arm was rerun, and the figures in section 3 are from the rerun. The first-run numbers are kept here so the correction is visible, not to be used. The band arms never hit this (exits were always allowed) and are identical across the two runs. Pre-registration is unaffected: it covered `equal_blend` against `base`, which does not involve turnover control, and the turnover arms were exploratory.

## 5. Verdicts

- **`equal_blend`: consistent with the full-period result, and marginally passes the pre-registered test** (+0.84 %/mo, t 1.98, one-sided p 0.048) on a window that is not independent of the choice. It is a better candidate than before (two windows with the same sign and size, no extra turnover), but not an established result: the selection effect is untouched, the holdout pass is thin, and most of the return gain is added risk (Sharpe 1.01 against 0.94; 1.32 against 1.24 over the full period). The TASK-266 reservation stands: one pair of price signals, an IC-weight noise hypothesis not tested.
- **Turnover control: do not adopt either form as built.** A band of 1 or 2 % saves almost nothing (up to 0.2 points of cost) and costs return. A partial rebalance saves 1 point of cost but leaves about a fifth of the account in cash and loses 5 points of return a year; it would need to move the target weights proportionally (stay fully invested) to be a fair test, which this rule does not do. The cost drag (3.8 %/yr) is therefore mostly the price of the optimiser's monthly turnover, which is a property of the policy (`mean_variance`, no turnover term) and not removable by a trading rule after the fact. Where turnover is cheap to lower is the target: `screen_candidates` (turnover 99 %, cost 0.87 %/yr, research/m13-backtest.md) is the lowest-cost arm and was not significantly worse than `base`.

## 6. Rulings for the user (no live default changed)

1. **`equal_blend` in the live config (`runs/mvp_live.yaml`, `blend.weighting: equal`).** Option A: switch now (two windows agree; no extra turnover or cost; the gain is mostly extra volatility). Option B: keep `ic` and revisit when TASK-180's fundamental signals are in the blend, since the IC weights then have more to weigh. Recommended: **B unless you want the higher-risk book now**; if A, accept that Sharpe barely moves and drawdown is about 3 points deeper on the holdout (-22.1 against -19.0 %).
2. **Turnover control.** Recommended: **keep the defaults (off), do not put a band or partial rebalance in the live config.** The mechanism stays in the code as a backtest arm only (the live trade list does not apply it).
3. **Follow-ups worth a task if you want the question closed:** (a) a turnover term in the optimiser (a penalty on trades or a cap on turnover per month) instead of a rule applied after it; (b) a partial rebalance that rescales the weights to stay fully invested; (c) a lower-cost look at `screen_candidates` (more names, 99 % turnover) with `equal_blend`.

## 7. Limits

- One window of 60 months, 6 degrees of freedom on the EWC t, one pair of price signals, current-listing survivorship, today's market cap: the holdout adds consistency, not independence.
- The turnover arms are single settings of two knobs (bands 1 and 2 %, fraction 0.5); other values were not tried, on purpose (no tuning after seeing results).
- Cash earns 0 (`cash_rate_annual: 0.0`), which penalises the partial rebalance; at a few per cent it would narrow but not close the gap (about 22 % of NAV x 3-4 % = under 1 point against a 5 point shortfall).
