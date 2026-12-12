---
id: TASK-113
title: Re-render AAPL quality_value prompt and fix the data findings that still hold
status: Done
assignee: []
created_date: '2026-12-05T23:50:49Z'
updated_date: '2026-12-06T00:16:40Z'
labels:
  - finance
  - core
dependencies: []
references:
  - documentation/design/finance/fundamentals.md
  - documentation/design/core/ai-nodes.md
  - runs/debug_ai.yaml
priority: high
ordinal: 109000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A review of an old prompt dump (`/Users/guy/projects/alpha-nodes/.lensgraph/prompts/quality_value/AAPL.user.md`, written 2026-11-30 17:23, before TASK-82 landed) found data problems in what the quality_value lens is shown. Some may already be fixed (TASK-82 split basis, `field_depth`/`field_notes` on metric summaries). This task re-renders the AAPL prompt on current main, checks each finding and fixes the ones that still hold.

Findings from the old dump:
1. **Share count not split-adjusted.** `shares_diluted` was 5.25bn (FY2017) then 20bn (FY2018), across Apple's 2020 4:1 split. As a result `cash_generation.share_count_cagr` read **+12.2%/yr** when Apple's count has been falling (about -3%/yr). Expected fixed by TASK-82.
2. **ROIC/ROE over a thinner window than claimed.** `capital_returns` said `periods: 10`, but `total_assets`/`total_debt` existed only for FY2025-2026, so `roic_pretax_mean 99.4%` rested on about 2 periods, with `field_periods: {}` and nothing saying so. `roe_mean 118%` / `roe_std 54.6%` mixed equity values that may not be comparable. Check that `field_depth`/`field_notes` now record this, and that the mean is over the periods that actually exist.
3. **Depth note "annual_fundamentals: 10 of 8 desired items"** reads like an error when the data exceeds the target. It comes from `lensgraph/ai.py` `_depth_notes`: say it plainly or omit it when have >= desired. (This is core, generic wording only.)
4. **`filed_at` years after `period_end`** (FY2017 shown as filed 2019-10-31). It looks like the latest restating filing rather than the first one. Decide whether this breaks point-in-time use (design/finance/fundamentals.md, Fundamentals pinned conventions). If it does, `ask` before changing the source.

## Approach
1. Re-render: `uv run lensgraph run runs/debug_ai.yaml --no-report --invalidate quality_value --dump-prompts .lensgraph/prompts` (see the header of runs/debug_ai.yaml for the env it needs). This makes one live quality_value call per ticker on the `dev` profile, about a cent; there is no cheaper way to get the dump. Do not re-run it to iterate. Use unit tests for that, and one final re-render at the end.
2. For each finding, record in the task notes whether it still holds, quoting the new dump's lines.
3. Fix the ones that still hold: failing test first (kernel/calc tests for 1-2, `test_ai_lens.py` for 3). For 4, measure and `ask` only.
4. Re-render once more and confirm in the notes that the fixed findings are gone.

## Files
- Modify (only as needed): `packages/alpha_nodes/src/alpha_nodes/nodes/fundamental_calcs.py`, `packages/alpha_nodes/src/alpha_nodes/metrics.py`, `packages/alpha_nodes/src/alpha_nodes/kernels/*`, `packages/lensgraph/src/lensgraph/ai.py`, `documentation/design/finance/fundamentals.md`, `documentation/design/core/ai-nodes.md`
- Tests: the matching kernel/calc tests, `packages/lensgraph/tests/test_ai_lens.py`

## Steps
- [ ] Re-render AAPL (Approach 1) and triage findings 1-4 in the notes.
- [ ] Failing tests, then fixes for the findings that still hold.
- [ ] `ask` on finding 4 if it holds.
- [ ] Final re-render; note the before/after.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `fix: AAPL quality prompt data checks (TASK-113)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A fresh AAPL quality_value prompt dump from current main is examined, and the task notes record for each of findings 1-4 whether it still holds
- [x] #2 share_count_cagr for AAPL is negative and diluted share counts are on one split basis across all periods
- [x] #3 capital_returns/profitability fields computed over fewer periods than the window say so (field_depth/field_notes) and their means use only periods with data
- [x] #4 The input-depth note does not say 'N of M desired' when N >= M
- [x] #5 The user has ruled on filed_at point-in-time handling if finding 4 holds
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
Worker: dispatch ctx_661a1f2a5618, worktree task-113
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-113 review summary

Worker: re-rendered the AAPL quality_value prompt (fresh dump, 2026-12-06, dev profile, about $0.02) and triaged the four data findings.
1. Share count: already fixed by TASK-82. share_count_cagr is -3.88%/yr. shares_diluted goes from 21bn (FY17) to 14.7bn (FY26) on one split basis. AC2 is met by the existing tests in test_statements.py and test_fundamental_calcs.py.
2. ROIC/ROE window: resolved. total_assets, total_debt and equity are present for all 10 periods, so roic_pretax_mean of 67.9% covers 10 periods. roe_mean of 118% reflects real equity shrunk by buybacks. The field_depth tests for partial windows cover AC3.
3. Depth note: still held, and fixed. "annual_fundamentals: 10 of 8 desired items" now reads "annual_fundamentals: 10 items" when N >= desired. The shortfall wording and the limit suffix are unchanged. The test is test_depth_note_is_plain_when_desired_depth_is_met_or_exceeded, and design/core/ai-nodes.md is updated. AC4 is met.
4. filed_at: cosmetic. FY2017 shows 2019-10-31 because filed_at is the latest filing merged into the period. Point-in-time is intact, because statements.py merges only filings with filed_at <= day. AC5 is not triggered, and nothing changed.

Commits: f52d3cd, 835d599. Checks: pytest 1727 passed, ruff and pyright clean.
Rounds: 1, with no findings. The reviewer confirmed the claims on AC2, AC3 and AC5 against the code and tests.
Verdict: ready for human review.

Accepted rulings: toy-run.json was regenerated, outside the Files list, because test_ui_fixture_up_to_date embeds the note wording. The note reads "N items" when N >= desired.

Open points: should filed_at be relabelled (for example "last amended") so it no longer looks odd? The user decides; this task changes nothing there.

Landed 40e5f7e..40e5f7e on main
<!-- SECTION:FINAL_SUMMARY:END -->
