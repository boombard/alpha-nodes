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
