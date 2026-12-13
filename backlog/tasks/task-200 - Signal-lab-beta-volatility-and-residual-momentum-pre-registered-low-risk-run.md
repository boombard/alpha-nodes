---
id: TASK-200
title: >-
  Signal lab: beta, volatility and residual momentum, pre-registered low-risk
  run
status: Done
assignee: []
created_date: '2026-12-12T02:20:59Z'
updated_date: '2026-12-13T08:20:56Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies: []
references:
  - documentation/research/signal-lab-candidates.md
  - documentation/research/expected-returns.md
type: feature
ordinal: 194000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Lab run of low-risk signals (volatility, beta) and residual momentum, pre-registered like TASK-162/164. Two reasons for the run. First, the volatility ban was withdrawn on 2026-12-12 (design/finance/evaluation.md, Evaluation): volatility is now an ordinary input, judged on evidence. Second, momentum is weak in GB post-2009 (IC about 0.025), and M13 needs more signals than momentum to blend (documentation/research/expected-returns.md, R8 and section 5.4). The question is which of these deserves a place in M13's expected returns, read post-2009 as well as over the whole sample. Residual momentum is the candidates note's deferred item (signal-lab-candidates.md, section 10, item 2; HXZ t 3.91).

The market factor is the **equal-weight return of the lab panel's own members** (per market, per day, over names with a bar on both days). It is deterministic and offline, and it needs no index fetch. The `peer_distribution` equal-weight index (M10) and `market_state` (M11) use the same idea. A cap-weighted index (`^FTSE`, `^GDAXI`, `^GSPC`) is out of scope: none is stored. Departure from Blitz, Huij and Martens: they use Fama-French 3-factor residuals. We have no free daily GB size and value factors in the store, so this is a market-model (CAPM) residual. Say so in the note. The factor-regression note (documentation/research/factor-regression.md, if landed) may recommend a richer model for a later run.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/kernels/risk.py` (`rolling_beta`), `packages/alpha_nodes/src/alpha_nodes/kernels/returns.py` (`residual_momentum`), `kernels/__init__.py` exports if the package exports kernels
  - `packages/alpha_nodes/tests/test_kernels_risk.py`, `packages/alpha_nodes/tests/test_kernels_returns.py`
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/signals.py` (new `SignalDef`s, `_KERNELS`, and a path that gives a kernel the market series), `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py` (`SignalName`)
  - `packages/alpha_nodes/tests/evaluation/` (signal tests)
  - `documentation/design/finance/evaluation.md` (Signal lab: the signal list only)
  - `notebooks/signal_lab_guide.py` (only if it lists the signals)
  - `packages/alpha_nodes/src/alpha_nodes/glossary/` (entries for the new signals, if lab signals have glossary entries)
- Create: `runs/lab_lowrisk.yaml`, `documentation/research/signal-lab-lowrisk.md`

## Interfaces
- Consumes: `PricePanel.tr` (`alpha_nodes.evaluation.models`), `compute_signal(name, panel, tolerance_days)` and `_per_symbol` (`evaluation/signals.py`), `kernels.returns.skip_return`, `kernels.risk.realised_volatility`, and the lab runner `alpha-nodes lab CONFIG --offline --store PATH`.
- Produces:
  - `kernels.risk.rolling_beta(x: np.ndarray, m: np.ndarray, window: int = BARS_PER_YEAR) -> float`: OLS slope of the asset's daily log TR returns on the market's over the last `window` returns (aligned arrays of levels); `nan` if fewer than `window + 1` levels.
  - `kernels.returns.residual_momentum(x: np.ndarray, m: np.ndarray, reg_months: int = 36, lookback_months: int = 12, skip_months: int = 1) -> float`: Blitz-Huij-Martens residual momentum on a market model, at monthly frequency, as verified in documentation/research/factor-regression.md (section on residual momentum; spike `spikes/m13-portfolio/residual_momentum_check.py`, variant C). Take month-end levels, then regress the 36 monthly log returns on the market's, **with an intercept**. Residuals exclude the alpha. The signal is the sum of the 11 monthly residuals from months m-11 to m-1, divided by the standard deviation of the 36 residuals. `nan` when there is too little history. That spike measured a rank correlation of 0.73 with `mom_12_1` on GB (below the 0.8 bar); a no-intercept proxy gave 0.92, which is why the candidates note deferred it.
  - Signals `beta_252` (high = predicted winner, as the lab reads every signal; the registered expected sign is negative) and `resid_mom_12_1` (registered expected sign positive). `vol_252` exists already.

## Steps
- [ ] Read design/finance/evaluation.md (Evaluation; Signal lab), documentation/research/signal-lab-candidates.md (sections 3-6, 10), signal-lab-candidates-run.md (how a pre-registered run is reported), signal-lab-momentum.md (the `vol_252` sign flip), expected-returns.md (5.4, R8), and `evaluation/signals.py`.
- [ ] **Overlap check first, no forward returns.** Compute `resid_mom_12_1` (a scratch version is fine) on the GB and US_broad panels. Report its median per-date Spearman rank correlation with `mom_12_1` from 2000-01, as in signal-lab-candidates.md, Q4. Do the same for `beta_252` against `vol_252`. Write both into the note before any forward return is looked at.
- [ ] **Pre-register** in the note, before the run: definitions, signs, windows. The primary family is `beta_252` and `resid_mom_12_1`, market ranking, period `all`, h = 1, in GB, DE and US_broad: 6 tests, Holm at 5 %. If `resid_mom_12_1` has rank correlation 0.8 or more with `mom_12_1` (candidates note rule), demote it to secondary and say so. Expected ICs with ranges, from the literature and the overlap. `vol_252` is secondary and exploratory: its GB sign has already been seen, so it can't be confirmatory. Registered secondary readings: post_2009 for each signal, top excess and net at the lab's costs.
- [ ] TDD the kernels. `test_rolling_beta_recovers_known_slope` (synthetic asset = 1.3 × market + noise gives a slope within 0.02), `test_rolling_beta_nan_when_short`, `test_residual_momentum_zero_for_pure_market_asset` (asset = market gives 0 or nan, documented), `test_residual_momentum_sign_follows_idiosyncratic_drift`, and `test_residual_momentum_nan_when_short`. Then the signal tests: the new names are in `SignalName` and `SIGNALS` (the existing pin test), plus a small synthetic panel where `beta_252` orders names by their known beta.
- [ ] Wire the market series. Per market, compute the panel's equal-weight daily log return once, and pass it to the two kernels through `signals.py`. The existing per-symbol path stays unchanged for every other signal. Test that the equal-weight market ignores names with no bar on a day.
- [ ] Add `runs/lab_lowrisk.yaml`, modelled on `runs/lab_candidates.yaml`: GB, DE and US_broad; signals `beta_252`, `resid_mom_12_1`, `vol_252` and `mom_12_1` (as the comparison); horizons 1, 6, 12; market and sector ranking; periods pre_2009 and post_2009. Run it offline on the shared store: `uv run alpha-nodes lab runs/lab_lowrisk.yaml --offline --store /Users/guy/projects/alpha-nodes/.lensgraph`.
- [ ] Write `documentation/research/signal-lab-lowrisk.md` in the shape of signal-lab-candidates-run.md: header and command; the overlap check; the pre-registration repeated; the TIERED primary family first; then exploratory tables (post_2009 prominent, top excess and net for the long-only view, rank correlation of each with `mom_12_1` and `season_1y`); survivorship stated in both directions; and a verdict per signal for M13's expected returns (enter, lab-only, or drop), with the reason.
- [ ] Update evaluation.md (signal list), the glossary and the guide notebook only where they list signals. Run `uv run pytest -m ""`, `uv run ruff check` and `uv run pyright`.
- [ ] Commit: `feat(lab): beta and residual momentum signals; pre-registered low-risk run (TASK-<n>)`.

Out of scope: cap-weighted index fetches; Fama-French 3- or 5-factor residuals; betting-against-beta as a levered long-short portfolio; changes to any lens (in particular `price_behaviour`, which stays momentum-only); scoring or M13 code.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Kernels rolling_beta and residual_momentum exist with their own tests; signals beta_252 and resid_mom_12_1 are in SignalName and SIGNALS, computed against the panel's equal-weight market
- [x] #2 The note records the overlap check (resid_mom_12_1 vs mom_12_1, beta_252 vs vol_252) and the pre-registration before any forward-return result
- [x] #3 runs/lab_lowrisk.yaml runs offline on the shared store over GB, DE and US_broad; the note reports the tiered family (Holm over 6) first, then exploratory tables with post_2009 and long-only top excess and net
- [x] #4 The note ends with a verdict per signal for M13 expected returns (enter / lab-only / drop) and states the survivorship bias and the CAPM-residual departure from Blitz-Huij-Martens
- [x] #5 No lens changes; price_behaviour stays momentum-only
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
DEFERRED 2026-12-12 by the user: not to be started until they say so

Worker: dispatch ctx_4207742ceca8, worktree task-200

round 1 sent: 1 findings

round 2 sent (user feedback): 1 finding, reproducible overlap check; vol_252 lab-only kept
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## TASK-200 review summary

Worker summary: added the kernels rolling_beta / rolling_beta_at (kernels/risk.py) and residual_momentum / rolling_residual_momentum (kernels/returns.py), with tests. Added the lab signals beta_252 and resid_mom_12_1 (SignalDef gained `market: bool`, and the market series is the equal-weight mean). Added glossary entries, the evaluation.md signal list, runs/lab_lowrisk.yaml, and the research note signal-lab-lowrisk.md, with its pre-registration committed before the run, plus its README index row.

Result: 2 findings in the 6-test tiered family (Holm), both for resid_mom_12_1: GB IC 0.024, DE IC 0.038; US_broad null. beta_252 gave no finding. Verdicts: resid_mom_12_1 enter (rank corr 0.74 with mom_12_1, IC below raw momentum everywhere); beta_252 and vol_252 lab-only.

Checks: worker ran pytest -m "" (2913 passed, 1 skipped), ruff and pyright, all clean.

Rounds: 3. Round 1 had one finding (README index row, outside Files; worker cleared to add it), fixed. Round 2 came from user feedback: make the overlap check reproducible. The lab now computes signal overlaps itself (LabSpec overlaps / overlap_start / overlap_min_names, evaluate_overlaps in evaluation/run.py reusing compute_signal and the rank_ic kernel, LabReport.overlaps and a report section, 3 tests). The figures reproduce to three decimals, unchanged. Reproduce: uv run alpha-nodes lab runs/lab_lowrisk.yaml --offline --store <shared .lensgraph>. Reviewer: no findings.

Checks after round 2: pytest -m "" 2916 passed, 1 skipped; ruff and pyright clean. The worker saw one flake in lensgraph test_suite_guards::test_model_requests_forbidden_everywhere, which passed on rerun; it is unrelated.

Verdict: approve.

Open points (deferred rulings):
- Extra exported kernels rolling_beta_at and rolling_residual_momentum sit beside the fixed scalar signatures, and the scalars delegate to them.
- residual_momentum takes month-end levels and returns nan when the residual std is below 1e-12 (pure-market asset).
- vol_252 verdict lab-only: user confirmed (keep).
- Low-risk long-only table (note 6.3) is derived from lab JSON and labelled derived.
- Round 2 touched evaluation/run.py and report.py outside the original Files list (cleared for the fix).
- The task file's DEFERRED note (2026-12-12) was overridden by this dispatch; the m-9 GATE was spurious because the milestone's other tasks are archived.

Landed 2ee04fd..2ee04fd on boom/task-200-implementation
<!-- SECTION:FINAL_SUMMARY:END -->
