---
id: TASK-285
title: Set earnings_yield evidence to unmeasured until the lab measures it
status: Done
assignee: []
created_date: '2026-12-19T10:03:39Z'
updated_date: '2026-12-21T03:22:53Z'
labels:
  - finance
  - valuation
milestone: m-18
dependencies:
  - TASK-272
priority: high
ordinal: 270000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
From TASK-272 (research/value-signals.md, section 8 task 1; user 2026-12-19). The `earnings_yield` evidence rows are `prior` with IC values copied from the `roic_pretax_mean` priors (`prior:mvp-2026-12-12`). No measurement supports them, and the value evidence since 2007 is about zero in our markets. Because value is anti-correlated with momentum, the prior pulls the blend away from momentum names, which do have measured ICs, and it moves `mu` directly. Mark the rows `unmeasured` (weight 0 in the blend) until a lab run measures them (the value lab run task).

## Files

- Modify: `runs/mvp.yaml`, `runs/mvp_live.yaml`, `runs/mvp_warmup.yaml` (the five `earnings_yield` evidence rows each: `status: unmeasured`, source naming `research/value-signals.md`)
- Modify: `packages/alpha_nodes/tests/test_shipped_run_configs.py` (assert that no `earnings_yield` row is admitted in the MVP configs)
- Modify: `documentation/design/finance/portfolio.md` (the MVP signals line: `earnings_yield` is unmeasured, with the reason and a link to the note)

Do not edit the run logs in `documentation/research/` (mvp-demo.md and the others record what was run at the time).

## Steps

1. Read design/finance/portfolio.md (Evidence, `blend_coefficients`) and section 2 and section 8 of research/value-signals.md.
2. Write the test first: in each MVP config, `earnings_yield` evidence is `unmeasured` and gets weight 0 from the blend (use the existing config fixture).
3. Change the rows in the three configs. Keep the `signal_scores` signal entry, so the rank is still computed and shown.
4. Update the portfolio.md line.
5. `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The earnings_yield evidence rows in mvp.yaml, mvp_live.yaml and mvp_warmup.yaml are unmeasured, sourced to research/value-signals.md
- [x] #2 A test asserts earnings_yield gets weight 0 in the MVP configs' blend
- [x] #3 design/finance/portfolio.md MVP signals line updated
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_35c236db9d3e, worktree task-285
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-285: earnings_yield evidence rows in runs/mvp.yaml, mvp_live.yaml and mvp_warmup.yaml are set to unmeasured (ic_mean 0.0, source citing research/value-signals.md). The signal is still computed and ranked, but gets no blend weight in any market. The portfolio.md MVP signals line is updated.

Worker summary: all 3 ACs met. The new test test_mvp_earnings_yield_is_unmeasured_and_gets_no_blend_weight covers the 3 configs: no row admitted, coefficient 0 in every market, and the signal still listed. Full suite 3498 passed, 3 skipped; ruff and pyright clean.

Rounds: 1 (no findings). Verdict: approve.

Open points (deferred rulings):
- ic_mean on the unmeasured rows is 0.0, matching backtest/evidence.py. The value is never read, because _admitted skips unmeasured rows.
- The test calls the private scoring._admitted and scoring._coefficients, since there is no public per-market coefficient API. Cost if wrong: a small test edit if those names change.

Landed 64b096eb..64b096eb on main
<!-- SECTION:FINAL_SUMMARY:END -->
