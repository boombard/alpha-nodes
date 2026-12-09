---
id: TASK-108
title: Calibrate price_vs_fundamentals and restore it to the M7 campaign
status: Done
assignee: []
created_date: '2026-12-05T23:03:23Z'
updated_date: '2026-12-05T23:57:24Z'
labels:
  - finance
dependencies: []
references:
  - documentation/design/finance/lenses.md
priority: medium
type: bug
ordinal: 104000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`price_vs_fundamentals` was parked in the M7 campaign (TASK-80, user ruling 2026-12-05) because it was negative in 22 of 30 pilot-1 candidates. Some causes are already fixed for every AI lens: data-limit claims (TASK-89, TASK-91), provider history depth, and framework thin_history. Others were never reviewed for this lens:
- `valuation_change` compares P/E at two dates that use the same fiscal period, so a "re-rating" is price movement alone (ULVR in pilot 1);
- a GBP price is set against EUR financials;
- it has no stance rule like quality_value's (TASK-92);
- its flag codes have no explicit triggers.

TASK-90's valuation inputs (3-year median owner earnings, guarded ratios, stale-period rule) also changed what it sees.

## Approach
1. **Review first (no fixes yet).** Read the lens, its prompt and its inputs (`valuation_change`, `fundamental_trend`, momentum and trend). Review the stored price_vs_fundamentals verdicts from pilots 1 and 2 (campaign-fdcafd57345e, campaign-6ef3418984ef; run reports under `.lensgraph/reports/<run_id>/run.json`), as the quality_value review did:
   - stance and conviction distribution;
   - claim types that are near-always one sign;
   - factual accuracy on 10 or more candidates;
   - currency handling;
   - flag use;
   - prompt wording that primes a direction.

   Then `ask` with the ranked findings and proposed fixes.
2. **Fix what the user rules.** Deterministic issues go in the calcs: for example, `valuation_change` should compare different fiscal periods, or say when it can't. Prompt issues go in the template: a stance rule and flag triggers in the TASK-92 style.
3. **Pilot and restore.** One live pilot with price_vs_fundamentals back in the second stage, using the pilot values. Then `ask` whether to keep it in `runs/m7_universe.yaml`.

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/lenses/price_vs_fundamentals.py`, `packages/alpha_nodes/src/alpha_nodes/prompts/price_vs_fundamentals.md.j2`, `packages/alpha_nodes/src/alpha_nodes/nodes/valuation_calcs.py`, `packages/alpha_nodes/src/alpha_nodes/kernels/fundamentals.py` (if a kernel changes), `packages/alpha_nodes/src/alpha_nodes/glossary/` (entries touched), `runs/m7_universe.yaml`, `documentation/design/finance/lenses.md`
- Tests: `packages/alpha_nodes/tests/test_price_vs_fundamentals_lens.py`, `packages/alpha_nodes/tests/test_valuation_calcs.py`, `packages/alpha_nodes/tests/test_kernels_fundamentals.py`, `packages/alpha_nodes/tests/test_m7_e2e.py`

## Steps
- [ ] Review (Approach 1), then `ask` and wait for the ruling.
- [ ] Failing tests first for the ruled fixes; implement; bump calc node versions where outputs change.
- [ ] One live pilot (pilot values, dev/Haiku), recorded in documentation/research/yfinance-live-findings.md Live findings; `ask` about restoring the lens.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `fix(alpha_nodes): calibrate price_vs_fundamentals (TASK-108)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A written review of price_vs_fundamentals verdicts from the stored M7 pilots, with counts and examples, is recorded in documentation/research/yfinance-live-findings.md Live findings
- [x] #2 The fixes ruled on by the user are implemented, with offline tests (calcs as numpy kernels; prompt rules checked on the rendered prompt)
- [x] #3 runs/m7_universe.yaml puts price_vs_fundamentals back in the second stage only if the user rules so after a pilot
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
Worker: dispatch ctx_eee3f7943170, worktree task-108

review ruling: A (pe_change null on same period + period_end fields, v3), B (stance rule, data_notes, flag triggers 20%/25%), C (neutral wording) approved by user

pilot campaign-4646d7e6977d: 63% positive stances (was 73% negative); user ruled restore to M7 stage 2

round 1 sent: 1 findings (head 2aa5b14)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-108 review summary

Worker: reviewed the price_vs_fundamentals verdicts from pilot 1 (29 verdicts; 73% negative stances, 78% negative claims). Implemented the user-ruled fixes:
- A: ValuationChange v3. It adds period_end_now and period_end_then, and pe_change is None when both sides use the same fiscal period.
- B: a stance rule, the data_notes rule, null growth is not evidence, no currency claims about momentum, and numeric flag triggers at ±20% momentum and ±25% pe_change.
- C: symmetric wording.
Live pilot campaign-4646d7e6977d, run on a copy of the store with dev/Haiku for $0.09: 41 verdicts, 63% positive, 0 bad-pattern claims, 0.29 flags per verdict (was 0.93). The user ruled to restore the lens to stage 2 of runs/m7_universe.yaml.

Commits: c4635e0 fix(alpha_nodes): calibrate price_vs_fundamentals; feat(alpha_nodes): restore price_vs_fundamentals to the M7 campaign; 17e57ed docs(design): describe the calibrated price_vs_fundamentals lens.
Checks: pytest 1720 passed, ruff and pyright clean. These were run at round 1; round 2 changed docs only.

Rounds: 2. Round 1 had 1 finding: design/finance/lenses.md lens 3 section did not describe the new rules. It was fixed in round 2.
Verdict: ready for human review.

Accepted rulings: the metrics.py edit outside the Files list (ValuationChangeResult lives there); the same-period check is a date equality in the node, not a kernel; the -20% and -25% mirror thresholds; momentum.total_return is the 12-1 momentum.

Open points: stances now lean positive (63%) and should be watched in the full M7 run. The branch is 4 commits behind main; converge rebases it.

Landed dc552d2..dc552d2 on main
<!-- SECTION:FINAL_SUMMARY:END -->
