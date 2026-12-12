---
id: TASK-197
title: >-
  Brief: drop 'above the cost of capital' from the durable profitability
  priority
status: Done
assignee: []
created_date: '2026-12-11T12:03:49Z'
updated_date: '2026-12-11T23:50:26Z'
labels: []
dependencies: []
priority: low
ordinal: 193000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run feedback (pilot 4, `campaign-bd06cb323a25`, 2026-12-11; see documentation/research/live-run-pilots.md): the reviewer raised `evidence_gap` "no cost of capital to compare returns with" on 4 of 14 accepted names. It follows from the brief priority "durable profitability: no loss years in the window and returns on capital well above the cost of capital". No lens or calc node measures a cost of capital, and with free data only (no paid feed) none will soon.

## Decision taken in planning (coordinator, user may override before start)

Soften the wording rather than add a hurdle rate: the priority becomes "durable profitability: no loss years in the window and high, stable returns on capital". A fixed hurdle rate (e.g. ROIC above a stated percentage) would be a scoring number the brief imposes on an AI lens, which needs its own design; it is out of scope here.

## Files

- Modify: `runs/live_full.yaml` (brief priority wording; header comment records the ruling)
- Modify: `runs/debug_review.yaml` (same wording; `test_debug_review_config_loads` asserts the briefs are equal)
- Modify docs: `documentation/design/finance/lenses.md` or wherever the live brief's priorities are quoted (grep for "cost of capital"; change only quotes of the live brief)
- Test: `packages/alpha_nodes/tests/test_finance_reviewer.py` only if an assertion quotes the old wording

Not in Files: lens prompts, reviewer prompt, glossary (a glossary entry that explains ROIC against cost of capital as a concept stays).

## Steps

1. `grep -rn "cost of capital"` over runs/, documentation/ and packages/; list which hits quote the brief.
2. Change the two run configs and the brief quotes.
3. Quick run, then full run (`uv run pytest -m ""`), ruff, pyright. No live LLM check.

## Out of scope

A hurdle rate or cost-of-capital calc node; the other pilot 4 evidence gaps (debt maturity, liquidity, single-lens support), which are real limits and stay.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_5a451c29bae8, worktree task-197
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: the durable profitability priority now reads "durable profitability: no loss years in the window and high, stable returns on capital" in runs/live_full.yaml and runs/debug_review.yaml; the live_full.yaml header records the ruling. test_debug_review_config_loads still passes (it asserts the two briefs are equal). No docs or tests quoted the live brief, so lenses.md and test_finance_reviewer.py are unchanged.

Rounds: 1. Reviewer: NO FINDINGS. Worker checks: pytest -m "" 2641 passed, 1 skipped; ruff and pyright clean.

Verdict: ready for human review.

Open points:
- Ruling (deferred): runs/m8_demo.yaml, runs/m7_universe.yaml, UI fixtures and research notes still quote the old "above the cost of capital" wording. They are outside Files and are not the live brief. Cost if wrong: demo configs keep the old text.

Landed cdb16ac..cdb16ac on main
<!-- SECTION:FINAL_SUMMARY:END -->
