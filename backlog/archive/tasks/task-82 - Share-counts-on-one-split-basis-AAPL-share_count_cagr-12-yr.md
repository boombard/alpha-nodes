---
id: TASK-82
title: Share counts on one split basis (AAPL share_count_cagr +12%/yr)
status: Done
assignee: []
created_date: '2026-11-30T09:37:52Z'
updated_date: '2026-11-30T10:22:43Z'
labels:
  - finance
dependencies:
  - TASK-81
priority: high
ordinal: 82000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Found with `--dump-prompts` on run 20261130T092354-282dd8 (AAPL, `quality_value`, 2026-11-30). `cash_generation.share_count_cagr` is **+12.2%/yr** for AAPL, whose share count falls every year. The lens prompt mixes split-adjusted and unadjusted counts: FY2017 `shares_diluted` is 5.25bn, while FY2018 onward is about 4× larger (20bn falling to 14.7bn). Haiku noticed the conflict, but another model could raise a false `dilution` flag. `eps` and any per-share figure built on the oldest periods have the same problem.

Cause (checked in `.lensgraph/sources.duckdb`): Apple split 4:1 in August 2020. Filings from before the split report unadjusted counts. Filings from after it restate the comparatives (FY2019 is 4.65bn filed 2019-10-31, then 18.6bn filed 2020-10-30). FY2017's latest filing is from 2019, so it stays unadjusted, and `annual_periods` mixes the two bases.

Split adjustment is an as-of question. As of 2019 the unadjusted counts are consistent; as of today every count must be on the post-split basis. So the adjustment belongs in the as-of view, using only splits known on `day`. Options; recommend one with `ask` before implementing:
1. **Infer from the filings (provider-neutral):** when two filings of the same period differ in share count by a split-sized ratio (`SPLIT_JUMP_TOLERANCE`-style check, as in the yfinance price history), take that as a split known from the later filing date. Scale every count from older filings, for periods before the split, to the latest basis. Needs no extra data, but finds only splits that some later filing restated.
2. **Use a split-events dataset:** a provider-neutral `splits` dataset (yfinance has it) as an extra input of `annual_fundamentals`. More complete, but adds a dependency between datasets; the provider must stay swappable.
3. **Guard only:** keep the data as is, and mark the period suspect / set `share_count_cagr` to None when consecutive periods jump by a split-sized ratio. Cheap, and a sensible backstop for 1 or 2 anyway.

Depends on TASK-81 (same function, `annual_periods`).

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/statements.py` (option 1), or the dataset/catalog files for option 2 as ruled
- Modify: `packages/alpha_nodes/src/alpha_nodes/nodes/fundamental_calcs.py` (`CashGeneration` guard, option 3)
- Modify: `documentation/design/finance/fundamentals.md` (Fundamentals: share counts are on the latest split basis known on the as-of day)
- Test: `packages/alpha_nodes/tests/test_statements.py`, `test_fundamental_calcs.py`

## Steps
- [ ] `ask` with the recommended option. Wait.
- [ ] Failing tests: `test_split_restated_in_later_filing_rescales_older_counts` (the AAPL shape: 5.25bn / 5.0bn / 4.65bn then 18.6bn), `test_split_after_as_of_day_not_applied`, `test_share_count_cagr_none_on_split_sized_jump` (guard).
- [ ] Run. Expected: FAIL.
- [ ] Implement. Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS. Commit: `fix(alpha_nodes): share counts on one split basis (TASK-82)`.
- [ ] Re-run `runs/debug_ai.yaml` with `--dump-prompts` (ask first) and confirm AAPL `share_count_cagr` is negative.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Within one annual_fundamentals frame all share counts are on the latest split basis known on the as-of day, or the mix is flagged, as ruled
- [x] #2 A split filed after the as-of day is not applied
- [x] #3 AAPL share_count_cagr is negative in a dumped prompt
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
Worker: dispatch ctx_e971d6b23c64, worktree task-82

Ruling (user, 2026-11-30): option 1 (infer splits from restated filings, rescale per filing before the TASK-81 merge) + option 3 guard; split-factor check moved from yfinance history.py into a provider-neutral kernel (Files widened: providers/yfinance/history.py, kernel module + tests); reverse splits handled. Live dump check pre-approved.

Ruling (user): split factors stay 2,3,4,5,8,10,20 (+ inverses); 3:2 splits not handled, since adding 1.5 to the shared list would flag ~-33%/+50% price days as split-like.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker: share counts on one split basis. annual_periods infers splits from filings of one period whose shares_diluted differ by a split-sized ratio (dated at the later filing), and scales shares_diluted/shares_outstanding of every earlier filing, per filing and before the TASK-81 field merge; splits filed after the as-of day are not applied; reverse splits handled. Backstop: CashGeneration share_count_cagr is None when neighbouring periods step by a split-sized ratio (SPLIT_STEP_TOLERANCE 0.1). Split-factor check moved from providers/yfinance/history.py into the provider-neutral kernel kernels/splits.py (split_factor), used by both; yfinance history tests unchanged. finance.md updated. pytest 1334 passed, ruff and pyright clean.
Live check: run 20261130T101155-db3082 (dev/Haiku, after rebase onto TASK-81): AAPL share_count_cagr -3.88%/yr (was +12.2%).
Review: 1 round. Findings: (1) worktree cut from cc100f4, before TASK-81: worker was allowed to rebase, rescale now runs per filing before the field merge, new test for a count taken from an older pre-split filing; (2) split helpers and kernel added to AnnualFundamentals.code_deps; (3) needless import reflow reverted; (4) live check re-run after rebase. All resolved.
Verdict: approve. Open points: SPLIT_STEP_TOLERANCE 0.1 blanks share_count_cagr on a genuine 1.8-2.2x (or 2.7-3.3x, ...) issuance year; split factors limited to 2,3,4,5,8,10,20 (and inverses), so a 3:2 or 7:1 split is missed by both inference and guard.

Landed 9f01c05..bb72161 on main (squashed to bb72161).
<!-- SECTION:FINAL_SUMMARY:END -->
