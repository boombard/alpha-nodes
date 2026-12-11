# Live run pilots

Run log of the live pilots of `runs/live_full.yaml` (budget cap $0.20), one section per pilot or check. Later pilots append here. Decisions and rules go in the design docs, not here.

## Pilot 1: reviewer findings (2026-12-11)

Campaign `campaign-0610b8f7bf94`: 83 evaluated, 19 accepted, $0.16. Each accepted name got a post-panel review that read the lens verdicts and two evidence nodes (`cash_generation`, `balance_sheet`) with stances hidden (`show_stances: false`).

- The 19 reviews cited raw evidence fields 145 times (balance sheet, cash generation) and lens verdicts 105 times.
- The reviewer mostly restated `quality_value`'s numbers, dismissed `price_behaviour` as "not a brief priority", and never compared the lenses with each other.
- Its only flags were 20 `evidence_gap`, nearly all on dilution (the share count came from a fallback that yfinance often lacks; TASK-194).
- User ruling (2026-12-11): the reviewer compares lens outputs with each other and the brief; it is not for particulars in raw data. TASK-193 redesigned it (design/finance/lenses.md, Post-panel reviewer).

## TASK-193 live check: redesigned reviewer on five pilot 1 names (2026-12-11)

Config `runs/debug_review.yaml`: live_full's brief, sources and nodes; lenses `price_behaviour`, `momentum_context`, `quality_value`; finance reviewer with stances shown and no evidence nodes; `dev` profile (Haiku 5.5). Names, all accepted in pilot 1 (price_behaviour / quality_value stance there): IGG.L (-1 / +2), TAM.L (-1 / +2), BNR.DE (+1 / 0), EMG.L (+1 / +1), AJB.L (0 / +2). Command: `uv run lensgraph run runs/debug_review.yaml --dump-prompts <dir> --invalidate review`.

**Memo hits.** `price_behaviour` hit the memo for all 5. `momentum_context` (not in pilot 1's panel) ran for all 5 (5 samples each, $0.0256) and `quality_value` re-ran for 4 of 5 (the lens prompt or its inputs changed since pilot 1; $0.0103). The five reviews cost $0.0049 in total (one attempt each). The whole run cost about $0.041.

**Cites.** The 5 reviews made 60 cites, all of verdict ids, claim ids and flag ids (`verdict.<lens>`, `verdict.<lens>.claim[i]`, `flag.<lens>.<code>`); none of raw evidence ids (pilot 1: 145 of 250, 58 %).

**Flags.** `lens_disagreement` on 4 of 5 (IGG.L, TAM.L, BNR.DE, AJB.L; IGG.L, TAM.L and AJB.L twice, once between lenses and once within a lens's own claims); `evidence_gap` on all 5, always "no lens speaks to dilution". No `brief_conflict`. So nothing is rejected, and the flags are recorded.

**Summaries compare the lenses.** All five open with where the lenses agree and differ and tie that to the brief. `price_behaviour` is compared, not dismissed. EMG.L (both price lenses and quality_value positive) correctly raised no disagreement.

Excerpt, BNR.DE summary:

> Price behaviour and momentum context agree: 12-1 momentum sits in the top quartile of 182 DE peers (80th percentile), 6-1 momentum is quartile 3, and the 1-month reversal rank is low, so both are constructive. The quality_value lens is neutral (stance 0, conviction low) and its claims are mixed: [...] The lenses therefore differ in direction: the momentum lenses read the price trend positively, while the fundamentals lens sees deteriorating earnings and thin margins. [...] dilution is not addressed by any lens.

Observations: the within-lens contradictions (a negative incremental ROIC next to a high average ROIC) are raised as `lens_disagreement`; the definition says "a claim of one lens contradicts a claim of another", so the reviewer stretches it slightly. Dilution is now a standing `evidence_gap` until a lens measures it (TASK-194), which is the intended place for it.

## Pilot 2 (2026-12-11)

Campaign `campaign-e81696e3e52b`, `runs/live_full.yaml` after TASK-191 and TASK-193 landed (no ROIC pre-gate, `min_evidence_share` 0.45, `momentum_context` in stage 0 with 5 samples), `dev` profile (Haiku 5.5). Snapshot `94ca0e9c6f48`.

- Stopped on `budget_cost`: 30 evaluated, 7 accepted, $0.23. The cap is checked between batches, so batch 3 ran past $0.20. That is about $0.008 per candidate, against about $0.002 in pilot 1 (83 evaluated, 19 accepted, $0.16). Most of the rise comes from `momentum_context`'s 5 samples on every candidate. `quality_value` also missed its memo, as in the TASK-193 check.
- Accepted: GAMA.L, GLB.L, TTE.L, EMG.L, FIE.DE, SCT.L, BNR.DE. Six strata fell short because the budget stopped the run.
- Rejections:
  - **Quality gate (stage 1), 17 of 30:** `quality_value` stance -1 on 12 and -2 on 4. RSW.L's `quality_value` call failed. TFIF.L abstained.
  - **Evidence floor at acceptance, 6 of 13:** direction from -0.68 to 0.08, all below 0.3.
  - **Review:** none.
- Reviewer, first live run of the TASK-193 design:
  - `lens_disagreement` was raised on 7 of 7. Two cases stretch the definition. GLB.L was flagged for one lens disagreeing with itself (12-1 against 6-1 momentum ranks). EMG.L was flagged although all three lenses had stance +1 and only their conviction differed. So the flag does not discriminate yet; a follow-up task tightens the prompt.
  - `evidence_gap` was raised on 7 of 7, always dilution (TASK-194).
  - `brief_conflict` on none.
  - The summaries compare the lenses with each other and with the brief, as intended.

### TASK-196 check: tightened `lens_disagreement` on pilot 2's 7 accepted names (2026-12-11)

Run `20261211T071320-1dd908`: a scratch copy of `runs/debug_review.yaml` (not committed; `debug_review.yaml` unchanged) over GAMA.L, GLB.L, TTE.L, EMG.L, FIE.DE, SCT.L, BNR.DE, `dev` profile (Haiku 5.5), `--invalidate review`.

- **Cost $0.034:** `quality_value` $0.0183, `momentum_context` (one sample) $0.0068, `finance_reviewer` $0.0090. None was a memo hit (TASK-190 and TASK-192 changed the lens prompts), so the lenses reran as well as the reviewer.
- **`lens_disagreement` on 2 of 7** (pilot 2: 7 of 7), both real cross-lens oppositions: SCT.L (`quality_value` +2 against `momentum_context` -1) and FIE.DE (`quality_value` +2 against `momentum_context` -1). Each cites one claim or verdict from each lens.
- **EMG.L raised none** (stances +1, +1, +1). The other five names had no opposite-sign pair. GLB.L (stances +1, 0, 0) is no longer flagged for `momentum_context`'s own 12-1 against 6-1 split; its summary says that conflict is internal to the lens. BNR.DE's summary records a conviction-only difference between agreeing lenses instead of a flag.
- Lens stances differ from pilot 2's for some names (the lenses reran on new prompts), so the check is on the flag's behaviour, not the same inputs.
- `evidence_gap` was raised on 6 of 7 (dilution, TASK-194); `brief_conflict` on none.

## Pilot 3 (2026-12-11)

Campaign `campaign-f939660c5f1a`, `runs/live_full.yaml` after TASK-189 and TASK-194 landed (stage 0 `price_behaviour` and `momentum_context`; the brief still lists "avoid heavy dilution"), `dev` profile (Haiku 5.5). Snapshot `94ca0e9c6f48`.

- Stopped on `budget_cost`: 60 evaluated, 19 accepted, $0.215. Short: Financials 3 of 4, Real Estate 0 of 1.
- Accepted: AJB.L, BAMNB.AS, BNR.DE, BOWL.L, EMG.L, FIE.DE, GAMA.L, GLB.L, HBH.DE, IAG.L, IMCD.AS, JHD.L, PETS.L, RS1.L, RSW.L, SCT.L, STEM.L, TAM.L, TTE.L.
- Rejections: quality gate 32, evidence floor at acceptance 8, review none.
- **TASK-194 works:** 53 of 60 names get a `share_count_cagr`. Seven come out at exactly 0.0 on the `shares_outstanding` basis (BC8.DE, DWNI.DE, P911.DE, R3NK.DE, SREI.L, VIG.VI, WEIR.L): the store holds a constant count over four periods, which looks like a provider quirk rather than a real flat count.
- **Dilution in the reviewer:** `evidence_gap` for dilution was raised on exactly the 10 of 19 accepted names where `quality_value` wrote no claim citing the share count, although the field was in its input. User ruling: drop "avoid heavy dilution" from the brief.
- **Missed flag:** WHA.AS grew its share count 4.8% a year and `quality_value` did not raise `dilution` (trigger above 3%). User ruling: raise the flag in code (computed flags, commit 717bb06).
- `lens_disagreement` on 4 of 19. User ruling: drop `price_behaviour` from stage 0, as it reads the same peer ranks as `momentum_context` (commit e1fa542).

## Pilot 4 (2026-12-11)

Campaign `campaign-bd06cb323a25`, `runs/live_full.yaml` after the pilot 3 rulings (stage 0 `momentum_context` only, no dilution priority, `dilution` computed in code), `dev` profile (Haiku 5.5). Snapshot `b0da252a8707`.

- Stopped on `budget_cost`: 60 evaluated, 14 accepted, $0.206. Short: Consumer Discretionary 2 of 3, Financials 1 of 4, Industrials 3 of 4, Real Estate 0 of 1.
- Cost: `quality_value` $0.133 (52 calls, 65 attempts), `momentum_context` $0.059 (62 calls), review $0.014 (14). Dropping `price_behaviour` did not lower the cost per candidate noticeably; `quality_value` is about 70% of it.
- Accepted: ASME.DE, BNR.DE, CMCX.L, FIE.DE, GAMA.L, GFT.DE, GLB.L, HBH.DE, IAG.L, IMCD.AS, PETS.L, RS1.L, STEM.L, TTE.L.
- Rejections:
  - **Quality gate, 37 of 60** (pilot 3: 32), mostly a different draw: Financials and Real Estate rejected almost everything.
  - **Evidence floor at acceptance, 9.** Four sit at direction exactly 0.17 (BOWL.L, OXIG.L, WISE.L, 4S0.DE): `momentum_context` -1 low against `quality_value` +1 medium. With a two-lens panel a negative momentum read blocks any name `quality_value` rates only +1. Others at 0.00, -0.03 and -0.42.
  - **`quality_value` failure:** BAMNB.AS (accepted in pilot 3) exhausted its retries on the computed-number guard rail: the model kept writing "capex averages about 0.67 times D&A".
- **Computed `dilution` flag** on 8 names: CHG.DE (14.1%/yr), SRC.L (19.8%), TUI1.DE, LU2.DE, ENR.DE (3.9%), OHB.DE (3.3%), WHA.AS (missed by the model in pilot 3) and NCYF.L. NCYF.L's `quality_value` abstained, but the computed flag was still added. Every flagged name with a stance was -1 or -2.
- Reviewer: no dilution gaps, no `lens_disagreement` (no accepted name had opposite-sign lenses), no `brief_conflict`. `evidence_gap` 8 times on 7 of 14 names: no cost of capital to compare returns with (4), no debt maturity or liquidity detail (3), durable profitability resting on one lens (2). The cost-of-capital gap follows from the brief's "returns on capital well above the cost of capital", which no lens can measure.
