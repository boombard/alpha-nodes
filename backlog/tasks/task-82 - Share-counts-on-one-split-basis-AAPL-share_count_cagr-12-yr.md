---
id: TASK-82
title: Share counts on one split basis (AAPL share_count_cagr +12%/yr)
status: In Progress
assignee: []
created_date: '2026-11-30T09:37:52Z'
updated_date: '2026-11-30T10:06:54Z'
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
- Modify: `documentation/design/finance.md` (fundamentals: share counts are on the latest split basis known on the as-of day)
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
- [ ] #1 Within one annual_fundamentals frame all share counts are on the latest split basis known on the as-of day, or the mix is flagged, as ruled
- [ ] #2 A split filed after the as-of day is not applied
- [ ] #3 AAPL share_count_cagr is negative in a dumped prompt
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_e971d6b23c64, worktree task-82

Ruling (user, 2026-11-30): option 1 (infer splits from restated filings, rescale per filing before the TASK-81 merge) + option 3 guard; split-factor check moved from yfinance history.py into a provider-neutral kernel (Files widened: providers/yfinance/history.py, kernel module + tests); reverse splits handled. Live dump check pre-approved.
<!-- SECTION:NOTES:END -->
