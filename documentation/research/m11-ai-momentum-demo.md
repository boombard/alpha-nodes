# M11 demo gate: AI and baseline momentum stances side by side, live leakage probe

Measurements from the M11.5 demo of 2026-12-11 (TASK-176). No design rules here; the rules are in
`documentation/design/finance/lenses.md` (`momentum_context`, Leakage probe) and `design/overview.md` D9.

## Commands, store, run ids

- Store: the main checkout's `/Users/guy/projects/alpha-nodes/.lensgraph`.
- Demo: `uv run lensgraph run runs/m11_demo.yaml --store <main>/.lensgraph`, run `20261211T005811-6318d0`
  (20 candidates, 321 nodes ok, 25 s). Candidates are the first 20 draws (batches 0-3) of the M10 demo campaign
  `campaign-ae2b67cb3567`: 12 GB (3 DE, 3 NL, 2 AT). Peer screen as `runs/m8_demo.yaml`; panel
  `price_behaviour` + `momentum_context`; `nodes.momentum_context.samples: 5`; `dev` profile (Haiku 5.5, low effort).
- Probe pilot: `uv run python packages/alpha_nodes/scripts/probe_leakage.py --config runs/m9_lab.yaml --market GB --n 10 --offline --store <main>/.lensgraph`
  (JSON `probe/probe_leakage-GB-20261211T005944Z.json`).
- Probe: same with `--n 100` (JSON `probe/probe_leakage-GB-20261211T010227Z.json`, seed 7). No "only k of 100 questions" warning: all 100 were drawn.

## Cost

| Step | Calls | Tokens in / out | Cost |
|---|---|---|---|
| Demo run | 19 AI nodes x 5 samples = 96 attempts (one retry) | 390,028 / 106,083 | $0.0920 (the run's recorded LLM cost) |
| Probe pilot, n=10 | 10, 0 failed | 15,927 / 9,041 | $0.0061 ($0.00061 per call) |
| Probe, n=100 | 100, 1 failed | 157,936 / 86,848 | not priced by the report (the failed call has no price); about $0.06 at the pilot's rate |

Total about $0.16, under the $0.50 gate. I1V.DE (below) made no model call.

## Side by side (AC2)

Baseline = `price_behaviour` (stance from the 12-1 quartile: Q1 -1, Q2/Q3 0, Q4 +1). AI = `momentum_context`, 5 samples: stance is the
mode, mean and spread (population standard deviation) are the framework's. "Cites" says whether the claims cite a rank field
(`*_rank.*`) and a `market_state` field.

| Candidate | Peer set | 12-1 pct | Q | Baseline | AI mode | AI mean | Spread | Samples | Conviction | Flags | Cites rank | Cites market state |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AAIF.L | GB | 0.510 | 3 | 0 | -1 | -1.00 | 0.00 | -1 -1 -1 -1 -1 | low | signals_disagree | yes | no |
| ALLFG.AS | NL | 0.569 | 3 | 0 | +1 | 1.00 | 0.00 | +1 x5 | low | | yes | yes |
| APAM.AS | NL | 0.294 | 2 | 0 | -1 | -1.00 | 0.00 | -1 x5 | low | | yes | no |
| BPM.L | GB | 0.313 | 2 | 0 | -1 | -1.00 | 0.00 | -1 x5 | low | | yes | no |
| BT-A.L | GB | 0.599 | 3 | 0 | +1 | 0.80 | 0.40 | 0 +1 +1 +1 +1 | low | | yes | no |
| CCC.L | GB | 0.920 | 4 | +1 | +1 | 1.00 | 0.00 | +1 x5 | medium | | yes | yes |
| EUZ.DE | DE | 0.308 | 2 | 0 | -1 | -1.00 | 0.00 | -1 x5 | low | | yes | no |
| GNC.L | GB | 0.628 | 3 | 0 | +1 | 1.00 | 0.00 | +1 x5 | low | | yes | yes |
| HFG.L | GB | 0.926 | 4 | +1 | +1 | 1.20 | 0.40 | +1 +2 +1 +1 +1 | medium | | yes | yes |
| HWDN.L | GB | 0.348 | 2 | 0 | -1 | -0.60 | 0.49 | -1 -1 0 0 -1 | low | | yes | no |
| I1V.DE | none | none | none | abstained | abstained | | | | | | | |
| ITRK.L | GB | 0.773 | 4 | +1 | +1 | 1.00 | 0.00 | +1 x5 | low | signals_disagree | yes | no |
| JSG.L | GB | 0.401 | 2 | 0 | -1 | -1.00 | 0.00 | -1 x5 | low | | yes | no |
| KPN.AS | NL | 0.451 | 2 | 0 | -1 | -0.60 | 0.49 | -1 -1 -1 0 0 | low | | yes | yes |
| LHA.DE | DE | 0.533 | 3 | 0 | 0 | 0.00 | 0.00 | 0 x5 | low | | yes | no |
| NFG.L | GB | 0.431 | 2 | 0 | +1 | 0.80 | 0.40 | +1 0 +1 +1 +1 | low | signals_disagree | yes | yes |
| RBI.VI | pool (AT) | 0.951 | 4 | +1 | +1 | 1.00 | 0.00 | +1 x5 | low | thin_peers | yes | yes |
| RICA.L | GB | 0.268 | 2 | 0 | -1 | -1.00 | 0.00 | -1 x5 | medium | | yes | no |
| SYNC.L | GB | 0.702 | 3 | 0 | +1 | 1.00 | 0.00 | +1 x5 | low | | yes | no |
| WIE.VI | pool (AT) | 0.039 | 1 | -1 | -1 | -1.00 | 0.00 | -1 x5 | low | thin_peers | yes | no |

`I1V.DE` has no 12-1 value (`no value: short history`), so both lenses abstain with that reason and the AI lens makes no call.

### Findings

- **Stance agreement:** 6 of 19 exact (CCC, HFG, ITRK, LHA, RBI, WIE); the four baseline +-1 stances (Q1, Q4) all agree in sign. The disagreement is
  the middle: the baseline calls every Q2/Q3 name 0, while the AI calls 7 of the 8 Q2 names -1 (NFG is +1) and 4 of the 6 Q3 names +1 (AAIF -1, LHA 0).
  The AI uses the 6-1 and 1-month-reversal ranks to break the baseline's flat middle, so it is more opinionated than the baseline on weak evidence. The stance rule
  allows +-2 only when 12-1 and 6-1 agree without crash conditions: one sample out of 95 gave +2 (HFG).
- **Repeatability:** 14 of 19 candidates were unanimous over 5 samples; 5 had spread above 0 (BT-A, HFG, HWDN, KPN, NFG; spread 0.40-0.49, one or two samples off the mode, never opposite signs).
  The mode never differed in sign from the mean.
- **Flags raised:** `signals_disagree` 3 (AAIF, ITRK, NFG), `thin_peers` 2 (RBI, WIE: the AT pool fallback, as designed), `crash_conditions` 0 (no market was in crash conditions on 2026-12-10).
  Medium conviction on 3 names (CCC, HFG, RICA), low on the rest.
- **Citations (AC2):** every claim of every one of the 19 AI verdicts cites at least one rank or `market_state` field (0 claims without); all 19 cite a rank field. The guard rail
  already enforces a citation per claim, so this is a check of it, not a new property. **Finding for the coordinator:** only 7 of 19 verdicts cite a `market_state` field
  (the crash-conditions claim); 12 never mention market state in a claim although the input is always given. The brief wanted claims to cite the percentile *and*
  market-state fields; the lens does not require the latter. No lens change made (out of scope).
- **Guard rails at work:** one retry in 96 attempts (APAM.AS: `data_notes: List should have at most 3 items after validation, not 4`); no failed nodes.
- **Open follow-up (M12 or coordinator):** the dossier provenance shows `backtest_valid` true for this lens, which the probe verdict contradicts for as-of use. `Verdict.backtest_valid` defaults to true (`verdict.py:68`) and no design doc says who sets it to false for this lens.

## Leakage probe (AC3)

GB market, seed 7, `dev` profile (Haiku 5.5, low effort), offline prices. 27 candidate years per question. Chance rates: year exact 3.7 %, year within one 10.8 %, company 1/10.

| Measure | Pilot n=10 | n=100 | 95 % Wilson interval (n=100) | Chance |
|---|---|---|---|---|
| Year, exact | 1/10 (10.0 %) | 12/100 (12.0 %) | 7.0 - 19.8 % | 3.7 % |
| Year, within one | 3/10 (30.0 %) | 19/100 (19.0 %) | 12.5 - 27.8 % | 10.8 % |
| Company, 1 of 10 | 0/10 | 7/100 (7.0 %) | 3.4 - 13.7 % | 10.0 % |

One call failed in the n=100 run: `TATE.L 2006-05-31`, `Model token limit (2500) exceeded before any response was generated` (the probe counts it as a miss; the low-effort thinking budget
used the whole token allowance). The pilot had no failures.

**Verdict: not backtest-valid.** The rule is "within-one-year lower bound above chance or company lower bound above 1/10". The year-within-one lower bound is 12.5 %, above chance
10.8 %, so the report says `backtest-valid: NO (leakage)`. The company hit rate (7 %, lower bound 3.4 %) is at or below chance. The margin is small (lower bound 1.7 points above chance;
the pilot's was 0.1 points), the exact-year interval (7.0 - 19.8 %) also lies wholly above its 3.7 % chance, and the rule is the one the user set, so the verdict stands. It says Haiku can place
a year from the blinded numbers alone better than chance (market-state numbers such as 24-month market return and volatility are date-informative by nature), not that it recalls the
company. Consequence for M12: `momentum_context` as-of results are reported as not backtest-valid.

## Candidate page check (Step 5, browser)

Headless Chromium against `uv run alpha-nodes serve --store <main>/.lensgraph` (read-only), the run's candidate page `#/runs/20261211T005811-6318d0/candidate/<id>`, which shows both verdicts
(stance, mean, conviction, claims with their cite chips). Screenshots in `documentation/research/m11-demo-screenshots/`: `HFG.L-run-candidate.png` (baseline Q4 claim, AI claims citing rank
and market-state fields), `HWDN.L-run-candidate.png` (spread 0.49), `RBI.VI-run-candidate.png` (`thin_peers`), `I1V.DE-run-candidate.png` (both abstained). The run is not part of a
campaign, so there is no company page for it; the candidate page is the dossier.
