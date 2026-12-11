# M7 pilot runs and the quality pre-gate measurement

Moved out of `documentation/design/finance.md` (live runs 2026-12-05 to 2026-12-06, TASK-80, TASK-108, TASK-112). Evidence only. The rulings that came out of it are in `documentation/design/finance/universe.md` (Universe campaign, Deterministic quality pre-gate) and `documentation/design/finance/lenses.md` (price_vs_fundamentals).

## Pilot runs, price_vs_fundamentals review and profile refresh

- **M7 pilot run (live 2026-12-05, TASK-80).** `runs/m7_universe.yaml` with the pilot values (10 accepted,
  $0.10 LLM cap, 60 evaluated, batches of 5), dev/Haiku, campaign `campaign-fdcafd57345e`, snapshot
  `e086503e0bbf`. The venue screens (all drift 0, so no snapshot notes): `GB:XLON` 3,472 quotes,
  `DE:XETR` 2,381, `NL:XAMS` 377, `AT:XWBO` 7,994. Snapshot: 607 members (XLON 344, XETR 191, XAMS 53,
  XWBO 19) after 10,505 `no market cap`, 1,820 `below min_adv_usd`, 1,142 `below min_mcap_usd`,
  117 `no sector` and the de-duplications; about 760 profiles were fetched. The first snapshot and the
  whole run took about 10 minutes (the first attempt on whole-country `DE`, before venue scoping, failed
  after 10 minutes). **Outcome: stop reason `budget_cost`, 0 accepted of 40 evaluated, cost $0.10**
  (about $0.0025 per evaluated candidate, two AI lenses; no review call was reached). 9 candidates were
  rejected at the price gate and all 31 that reached acceptance were rejected by `evidence_floor` (most
  directions were negative, the closest 0.44 and 0.34 against the 0.5 floor), so the review never ran.
  The shortfall is `stopped` for 8 strata and `exhausted` for 2. Drift notes: the stored profiles of ten
  listings carry Yahoo's own sector names (`Consumer Defensive`, `Technology`, `Healthcare`,
  `Consumer Cyclical`, `Financial Services`), from before the canonical mapping, so they formed extra
  strata (`Consumer Defensive`, `Financial Services`, `Technology`); renormalising the stored profiles
  fixes that. The pilot says nothing about the full demo gate: a $0.10 cap bought 40 evaluations and the
  `evidence_floor` of direction 0.5 passed none, so the full run needs the floor, the cost cap and the
  quota looked at together. The floor was then lowered to `min_direction: 0.3` (user ruling; 0 of 31 passed
  at 0.5; 2 of 31 would pass at 0.3).

- **M7 pilot run 2 (live 2026-12-05, TASK-80).** Same snapshot (`e086503e0bbf`), pilot values, `min_direction`
  0.3, and `price_vs_fundamentals` parked then (stages: `price_behaviour` gate, then `quality_value` alone), after
  the TASK-89 prompt change (data limits lower conviction, never move a stance); campaign
  `campaign-6ef3418984ef`, dev/Haiku. **Outcome: stop reason `budget_evaluated`, 5 accepted of 60 evaluated,
  cost $0.075** (about $0.0013 per evaluated candidate, review call included). Decisions: 17 rejected at the price gate
  (`lens_gate`), 37 at acceptance (`evidence_floor`), 6 passed acceptance, 1 of those rejected at review
  (`brief_conflict`, ENQ.L: heavy leverage with thin interest cover against the balance-sheet priority).
  Against the first pilot (`campaign-fdcafd57345e`, 40 evaluated, 0 accepted), the direction of the
  candidates that reached acceptance moved from min -1.33, quartiles -0.80 / -0.38 / -0.27, max 0.44 (n 31) to
  min -1.02, quartiles -0.40 / 0.00 / 0.31, max 1.24 (n 43); 11 of 43 clear 0.3 on direction (2 of 31 before)
  and 6 also clear the evidence share. `quality_value` stances went from -2 x7, -1 x19, 0 x4 (n 30) to -2 x7,
  -1 x22, 0 x11, +1 x1 (n 41), so the stance mass moved toward 0 with a single positive. Claims that
  mention a data limit (a rough keyword count: limited, thin, only N, history, periods, sparse and the like,
  which also catches "thin interest cover") were 49 of 150 before and 60 of 205 after, a share of 33% against
  29%; the claims still note the four-period depth but the stances no longer track it as hard. The shortfall
  is `exhausted` for `Consumer Defensive` and `Financial Services` (raw Yahoo sector names from stale
  profiles, still unrenormalised) and `stopped` for Communication Services, Energy and Information
  Technology. Projection: 5 accepted per 60 is about 8%, so a 400-candidate run lands near 33 accepted,
  still under 50.

- **M7 pilot run 3 (live 2026-12-05, TASK-80).** Pilot values and `min_direction` 0.3 as in pilot 2, after the
  quality_value calibration (TASK-89 data-limit rule, TASK-90 owner earnings and guarded ratios, TASK-91
  `data_notes`, abstain on Banks, Insurance and Investment Funds, TASK-92 stance rule) and the profile
  renormalisation to v5 (the raw Yahoo sector names are gone; 10 strata with members plus Utilities); campaign
  `campaign-45dc4bad6ec1`, snapshot `49c7ede03769` (607 members), dev/Haiku, 250 s. **Outcome: stop reason
  `quotas_met`, 10 accepted of 60 evaluated, cost $0.098** (about $0.0016 per evaluated candidate, review
  included; no review rejections). Decisions: 22 rejected at the price gate, 28 at acceptance
  (`evidence_floor`), 10 passed acceptance and review. Pilots 1 / 2 / 3: accepted 0/40, 5/60, 10/60.
  - Direction at acceptance (n 31 / 43 / 38): min -1.33 / -1.02 / -1.16, quartiles -0.80, -0.38, -0.27 /
    -0.40, 0.00, 0.31 / -0.52, 0.13, 0.86, max 0.44 / 1.24 / 1.29; at or above 0.3: 2 / 11 / 16.
  - quality_value stance (pilot 1 / 2 / 3): -2 x7, -1 x19, 0 x4 / -2 x7, -1 x22, 0 x11, +1 x1 /
    -2 x11, -1 x9, 0 x7, +1 x7, +2 x2. Conviction medium / low / high: 21 / 7 / 2, 23 / 16 / 2,
    24 / 11 / 1. Abstentions in pilot 3: 2, both `not applicable to industry 'Banks'` (earlier pilots
    abstained 1 and 2 times, free text on a bond fund and a bank).
  - Guard-rail retries (pilot 3, 36 quality_value calls, 13 of them retried, 16 extra attempts): unknown
    citation ids 8, answer list too long 5 (claims over 5, `data_notes` over 3), data-limit claim 2,
    computed number 1, unknown priority 1. No quality_value node failed after exhausting its retries.
    Three `prices` nodes failed, all Vienna lines (`VOE.VI`, `WIE.VI`, `CAI.VI`) with
    `ValueError: unknown MIC: 'XWBO'`; `alpha_nodes.markets` has no calendar for XWBO, a gap to close
    before Austria is worth including (pilot 2 had one such failure).
  - Flags (pilot 1 / 2 / 3): `thin_history` 30 / 39 / 2 (the framework flag now), `stretched_valuation`
    24 / 27 / 15, `high_leverage` 9 / 16 / 14, `inconsistent_earnings` 15 / 18 / 24,
    `accounting_concern` 1 / 0 / 5, `dilution` 1 / 1 / 0. `data_notes`: 103 over the 36 verdicts (none before).
  - Claims that mention a data limit (the same rough keyword count): 49 of 150 / 60 of 205 / 27 of 180,
    33% / 29% / 15%.
  - Accepted (direction, quality_value stance, conviction): MOON.L Moonpig (1.25; +1 medium; pre-tax ROIC mean
    85%, minimum 35%), AUTO.L Autotrader (0.96; +2 medium; ROIC mean 60%), RKT.L Reckitt (1.00; +2 medium;
    high steady ROIC), SNW.DE Sanofi (0.97; +1 medium; ROIC held in a tight 10-11% band), STEM.L SThree
    (1.02; +1 low; ROIC mean 36%), DCC.L DCC (0.49; -1 medium; steady ROIC, flagged stretched valuation, accepted
    on a strong price_behaviour of +2), SGE.L Sage (0.89; +1 medium; ROIC 21%, flags high leverage), EMG.L Man
    Group (1.08; +1 medium; ROIC mean 24%), CRDA.L Croda (0.61; 0 medium; ROIC 10.7%, no loss years),
    SUPR.L Supermarket Income REIT (0.50; 0 low; two loss years, accepted on price behaviour). The
    last two and DCC are the weak acceptances: direction comes mostly from price_behaviour, not quality.
  - Projection for the full run (607 members): 10 of 38 that reached acceptance, 10 of 60 evaluated (17%),
    so 400 evaluated would give about 65 accepted and about $0.65 of lens cost. The sector balance is the
    limit, not the count: the pass rate per sector runs from 0.07 (Real Estate: 26 drawn for 1 accepted, 30
    members) to 0.67, so the small, low-yield strata (Real Estate, Utilities with 14 members, Energy with 19)
    would fall short of an equal share of 50 (about 4 to 5 each) and report an honest shortfall.
- **M7 pilot run 4 (live 2026-12-05, TASK-80).** Pilot 3 plus the user's quality floor: a `lens_gate` on
  quality_value in stage 2 (`reject_at_or_below: -1`, `reject_abstained: true`) and the "durable profitability"
  priority made explicit ("no loss years in the window and returns on capital well above the cost of capital").
  `campaign-03f825ecb88c`, same snapshot as pilot 3 (`49c7ede03769`), dev/Haiku. Stop reason `budget_evaluated`,
  9 accepted of 60 evaluated, 0.019 USD (52 of the 60 candidates were drawn in pilot 3 too, so their lens calls were
  memo hits and only the reviews and 8 new candidates were paid; the cost is not comparable with pilot 3's 0.098).
  Rejections: 23 at the price gate, 20 at the quality gate (9 at stance -2, 9 at -1, 2 abstained: VLK.AS and
  NBS.L, "not applicable to industry 'Banks'"), 7 at evidence_floor, 1 at review. Offline from pilot 3's stored
  decisions the gate would have rejected only DCC.L (stance -1) of the 10 accepted; the two abstentions were already
  rejected at the evidence floor, so the gate only moves them earlier. Pilot 4 confirms it: DCC.L is out. The
  accepted nine, with quality_value stance: AUTO.L 2, RKT.L 2, EMG.L 1, MOON.L 1, SGE.L 1, SHEL.L 1, SNW.DE 1,
  STEM.L 1 (low conviction), CRDA.L 0. SUPR.L (stance 0 in pilot 3) was not drawn before the evaluation cap; SHEL.L
  is new. The tighter brief produced the first review rejection with a concrete reason: VPK.AS (Energy),
  `brief_conflict`, "the window contains a loss year (2022, ROE -5.64%)". Real Estate again drew 19 candidates and
  accepted none (shortfall 0/1, 30 members). The four Vienna names (VOE.VI, OMV.VI, WIE.VI, CAI.VI) were rejected
  at the price gate because their price nodes failed on the missing XWBO calendar; the calendar was added after
  this run (TASK-80), so the next run prices them.
  Projection (snapshot 607 members): 9 of 60 is 15 percent, so 400 evaluated gives about 60 accepted, but the
  equal quotas still bind: Real Estate, Utilities (14 members) and Energy (19) would fall short, and the gate
  removes candidates without removing their lens cost. The gate trims about 1 in 10 accepted, so expect 50 to 60
  at the full run, close to the demo gate of 50; below it the report states an honest shortfall.

- **price_vs_fundamentals review (TASK-108, 2026-12-06).** Written review of the only stored verdicts, pilot 1
  (`campaign-fdcafd57345e`; the lens was parked in pilots 2 to 4). 29 verdicts with claims out of 31 dossiers.
  - Stance -2 x7, -1 x15, 0 x7, +1 x1 (73% negative); conviction medium 23, low 7. Claims 110 negative, 31
    positive (78%). The prompt called a price run without matching fundamentals "a divergence, not a positive"
    and anchored -2 on "price ran well ahead", with no stance rule.
  - `pe_change` rested on the same fiscal period at both dates when no filing fell between them, so it was
    price movement alone. The model noticed in 7 of 29 verdicts (ULVR, TATE, SEPL, HSBA, GKP); elsewhere it
    scored the move as a re-rating (MICC +189%, DGE +60%) and raised `rerating_despite_deterioration` 10 times.
  - "EPS growth is null" appeared in 22 of 29 verdicts, usually as a negative claim. 18 of 29 had data-limit
    claims (four periods, single valuation period) scored as negative; the prompt had no `data_notes` rule.
  - Currency: valuation fx-converts market cap, so P/E and yields are consistent; 2 verdicts (ULVR, GKP)
    wrote negative claims about GBP prices against EUR or USD financials, but momentum is a percentage.
  - Flags 27 in all: `price_up_fundamentals_down` 13, `rerating_despite_deterioration` 10,
    `derating_despite_improvement` 3, `price_down_fundamentals_up` 1; none had a numeric trigger. Several fired
    on weak premises (a null P/E, FCF growth off a negative base). FEVR.L was scored on FY2024 fundamentals
    against December 2026 prices.
  - Fixes (user ruling): `ValuationChange` v3 (same-period `pe_change` None), a stance rule, `data_notes`,
    null-growth and currency rules, numeric flag triggers, symmetric wording (see design/finance/lenses.md, price_vs_fundamentals).
- **M7 pilot run 5 (live 2026-12-06, TASK-108).** Pilot values and `min_direction` 0.3 with
  `price_vs_fundamentals` back in stage 2 (`[quality_value, price_vs_fundamentals]`, quality gate kept), after
  the fixes above; `campaign-4646d7e6977d`, snapshot `49c7ede03769`, dev/Haiku, run on a copy of the store.
  **Stop reason `quotas_met`, 10 accepted of 50 evaluated, cost $0.090.** 41 price_vs_fundamentals verdicts
  (all `ok`), against 29 in pilot 1.
  - Stance +2 x7, +1 x19, 0 x4, -1 x9, -2 x2 (63% positive, was 73% negative); conviction medium 37, low 4.
    Claims 96 positive, 79 negative (55% / 45%, was 22% / 78%). The skew flipped rather than flattened: the
    lens now leans positive on this sample, since 15 of the 31 that reached stage 2 passed the quality gate,
    so these are quality names. Worth a look at the full run, not a reason to change the prompt yet.
  - `data_notes` on 41 of 41; keyword counts for claims that mention EPS null 0 (was 22), a data limit 2 (was
    18), a currency mismatch 0 (was 2), a same-period re-rating 0 (was 7).
  - Flags 12: `rerating_despite_deterioration` 6, `price_up_fundamentals_down` 3, `derating_despite_improvement`
    3; the flag texts state their trigger (momentum above 20% or `pe_change` beyond 25% on different periods,
    with net income moving the other way), which I read but did not recompute from the inputs; `thin_history` 1.
    Flags per verdict fell from 0.93 to 0.29.
  - Decisions: 19 rejected at the price gate, 16 at the quality gate, 5 at evidence_floor, 10 accepted and
    passed review.
  - **Ruling (user, 2026-12-06): restore.** `price_vs_fundamentals` is back in stage 2 of
    `runs/m7_universe.yaml` (`lenses: [quality_value, price_vs_fundamentals]`); the quality gate is unchanged.
    Superseded after pilot 7 (below).
- **M7 pilot run 6 (live 2026-12-06).** Committed config (pilot values, ROIC pre-gate from TASK-112,
  `price_vs_fundamentals` in stage 2), AI memo entries deleted first so every verdict was a fresh call;
  `campaign-eb823bcd822e`, dev/Haiku. Stop reason `budget_cost`, 9 accepted of 50 evaluated, $0.11. The snapshot
  was still `49c7ede03769`: the stored profiles were at normaliser v1/v4/v5 against the code's v8, so TASK-109
  (fund classification, primary-listing lookup) and TASK-115 (secondary lines) had no effect, and Financials
  drew 19 of 50 (banks, insurers, investment trusts) chasing a quota of 2. The pre-gate rejected 3 (ATG.L,
  EVK.DE, TUN.L); review rejected MOON.L (loss year 2025). Uncached AI cost: about 0.002 USD per candidate.
- **Profile refresh (2026-12-06).** `lensgraph sources renormalise profile yfinance` (offline, v8): 760 raw
  responses read, 71 rows written (the funds now `Investment Funds`). The 42 sector-less operating-company
  lines (the `0XXX.L` International Order Book lines and `LIN.DE`) were expired with `lensgraph sources expire
  profile yfinance --entities-file ...` and re-fetched by the next run: all 42 now have a sector and a
  `primary_listing`. The 4 sector-less funds without a fund word (`AAS.L`, `JEMI.L`, `JMGI.L`, `UKW.L`) were left.
- **M7 pilot run 7 (live 2026-12-06).** After the profile refresh, AI memo deleted again, stage 2
  `quality_value` alone; `campaign-d78ff0933b03`, snapshot `3f04a66ecafa`, dev/Haiku. **Stop reason
  `quotas_met`, 10 accepted of 45 evaluated, $0.05**, no node failures. Rejections: 20 price gate, 3 pre-gate,
  8 quality gate (2 abstained, VLK.AS and NBS.L; 6 at stance -1 or -2), 4 evidence floor (three at evidence
  share 0.48), 0 review. Financials drew 13. Accepted: AUTO.L, HWDN.L, RKT.L, EMG.L, CMCX.L, SNW.DE, STEM.L,
  LUCE.L, SGE.L, BHP.L. Investment trusts that Yahoo gives a sector (FEML.L, GCP.L) are still scored by
  quality_value (stance -1) rather than abstained on. Per-sector availability is unchanged (607 members).
  - **Ruling (user, 2026-12-06): remove.** `price_vs_fundamentals` is out of `runs/m7_universe.yaml`; stage 2 is
    `lenses: [quality_value]` with the quality gate. The lens itself stays in the registry.

## Pre-gate offline measurement (TASK-112, 2026-12-06)

Computed offline from the stored pilot runs' node results and decisions; no live run was made for it; stage-2 candidates only; "caught" = candidates the quality gate also rejects or abstains on; "false" = candidates that the gate or acceptance would have kept.

- Pilot 3, `campaign-45dc4bad6ec1`: n = 38 reached stage 2; quality gate equivalent rejects 20 plus 2 abstained;
  10 accepted. Pilot 4, `campaign-03f825ecb88c`: n = 37; gate rejected 18 plus 2 abstained; 9 accepted.
  The same snapshot (`49c7ede03769`) and seed, so the candidates largely overlap.

| Rule | Pilot 3: drops / caught / false stance >= 0 / false accepted | Pilot 4: same columns |
|---|---|---|
| A: `loss_years >= 2` | 9 / 8 / 1 / 1 | 7 / 7 / 0 / 0 |
| **B: `roic_pretax_mean < 0.05`** | 13 / 13 / 0 / 0 | 9 / 9 / 0 / 0 |
| C: `roic_pretax_min < 0.03` | 13 / 13 / 0 / 0 | 10 / 10 / 0 / 0 |
| D: A or B | 15 / 14 / 1 / 1 | 11 / 11 / 0 / 0 |

Also measured: `loss_years >= 1` is too blunt (19 / 16 / 3 / 2 and 18 / 15 / 3 / 1), and
`roic_pretax_mean < 0.08` drops 2 (pilot 3) and 3 (pilot 4) names with a quality stance >= 0.
Four (pilot 3) and three (pilot 4) candidates have no `roic_pretax_mean`.

Why B (see the design note): it had no false drop in either pilot and caught 13 of 22 and 9 of 20 of the quality rejects (abstentions included). A's `loss_years >= 2` wrongly dropped one finally-accepted name in pilot 3 for a gain of one catch, so D was not chosen. C ties B in pilot 3 and catches one more in pilot 4 (10 against 9), also with no false drop. Of the 4 candidates with no ROIC in pilot 3 and 3 in pilot 4, the quality gate rejected 2 in each (both abstained, banks: VLK.AS and NBS.L, "not applicable to industry 'Banks'"); the others (BPM.L, SUPR.L in pilot 3) were left to the AI lenses. Effect: the pre-gate removes 34 percent (pilot 3) and 24 percent (pilot 4) of stage-2 candidates, all ones the quality gate would have rejected anyway, saving about 0.003 USD per name (about 0.0016 per AI lens).

## Real Estate row of the pre-gate measurement (TASK-188, 2026-12-11)

Why: live pilot 1 (`campaign-0610b8f7bf94`, `runs/live_full.yaml`, snapshot `94ca0e9c6f48`) had the rule B pre-gate and rejected 24 of 30 Real Estate members with 0 accepted. Pretax ROIC of a property company is operating income over fair-valued invested capital, about the rental yield, so the global 0.05 floor sits above the sector's middle.

Method (offline, no LLM spend; `scratchpad` script over the stored index and blobs): `capital_returns.roic_pretax_mean` of all 30 Real Estate members, read from the stored `capital_returns` node results of pilot 1 (the 24 gated names too; the gate's reason holds the same value at 4 digits). Quality verdict per name = its stored `quality_value` result, newest first: pilot 1 (`campaign-0610b8f7bf94`), pilot 2 (`campaign-e81696e3e52b`, run without the pre-gate), then pilots 3 and 4 (`campaign-45dc4bad6ec1`, `campaign-03f825ecb88c`, older prompts and a different snapshot, so a weaker signal). "Caught" = the quality gate (`lens_gate`, stance <= -1 or abstained) rejects the name; "false" = it keeps it (stance >= 0). A drop with no stored verdict is "unknown". Names with no ROIC pass, as for every `metric_gate` (SREI.L, PHP.L, SUPR.L).

ROIC of the 30: min -0.007 (PAT.DE), median 0.036, max 0.100 (SVS.L). 3 below 0.01, 5 below 0.02, 10 below 0.03, 17 below 0.04, 24 below 0.05 (SGRO.L 0.028, LAND.L 0.040, VNA.DE 0.002, as in the task).

Real Estate names with a stored verdict: 8 on the live snapshot (pilots 1 and 2: 7 gate rejects, 1 keep), 18 with pilots 3 and 4 (16 rejects, 2 keeps: SUPR.L stance 0, WHA.AS stance 0 in pilots 3 and 4).

| Floor (`reject_below`) | Drops (of 30) | Pilots 1+2 verdicts: caught / false / unknown | With pilots 3+4: caught / false / unknown |
|---|---|---|---|
| exempt | 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| 0.01 | 3 | 0 / 0 / 3 | 2 / 0 / 1 |
| 0.02 | 5 | 1 / 0 / 4 | 3 / 0 / 2 |
| 0.03 | 10 | 1 / 0 / 9 | 6 / 0 / 4 |
| 0.04 | 17 | 2 / 0 / 15 | 9 / 0 / 8 |
| 0.05 (global, as run) | 24 | 3 / 0 / 21 | 12 / 0 / 12 |

Reading: no floor has a known false drop, and the quality gate rejects 16 of the 18 names with a verdict anyway. The only two keeps (SUPR.L, WHA.AS) have ROIC 0.054 (WHA.AS) or none (SUPR.L), so the global floor never dropped a name the quality lens would have kept. The 0.05 floor is therefore not what left Real Estate with 0 accepted; the quality stance did (and pilot 1's 6 survivors: 5 rejected at `quality_value`, 1 at acceptance). The global floor's drops are thinly tested: 12 of its 24 have no stored verdict, so they are untested in either direction. Caveat: the evidence is small (n 30, 8 on the live snapshot) and the older verdicts come from earlier prompts.

**Ruling (user, 2026-12-11): the Real Estate floor is 0.03**, as recommended from this table (10 drops of 30; 6 caught, 0 false among the 6 with a stored verdict). No `runs/*.yaml` carries it yet; restoring the pre-gate in a live run is a later decision.
