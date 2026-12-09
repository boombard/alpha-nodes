---
id: TASK-114
title: Metric-major frame rendering and no duplicated fields in AI lens prompts
status: Done
assignee: []
created_date: '2026-12-05T23:51:09Z'
updated_date: '2026-12-06T03:41:04Z'
labels:
  - core
dependencies:
  - TASK-113
references:
  - documentation/design/core/ai-nodes.md
  - packages/lensgraph/src/lensgraph/context.py
priority: medium
ordinal: 110000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`render_context` (`packages/lensgraph/src/lensgraph/context.py`) shows a frame input as raw row-per-period CSV. For `annual_fundamentals` that means 20 columns, with long runs of empty cells (`,,,`) wherever balance-sheet fields are missing. The model has to count commas to know which column a value is in, which small models (default `dev` = Haiku) get wrong. It also has to collect a metric's history from the same column position across N lines, while the lens's questions are mostly per-metric trends. Constant columns (`period_type`, `currency`) and the unit repeated in every cell (`USD 229bn`) add tokens and no information.

Separately, every model input renders twice: a node-level JSON block holding all fields, then one `### [node.field]` block per field with the same values. That roughly doubles the summary sections.

## Proposed rendering (generic, no finance concepts)
- **Metric-major frames:** a frame input can declare an index column (e.g. a period end). The renderer transposes it: one row per field, one column per index value, as a markdown table. Missing cells show an explicit marker ("—"). Columns that are the same in every row are moved into a one-line header note, and so is a shared unit/scale where every value in a row has the same one (e.g. "USD bn"). Frames that declare nothing render as today.
- **Optionally** make each transposed row citable (`annual_fundamentals.revenue`), so a cite names the metric it relied on. This is a change to citations.py and design/core/ai-nodes.md, Context assembly. `ask` before doing it.
- **No duplicated model fields:** the node-level block of a model input carries only a header (or nothing) when its fields have their own blocks, like list inputs with ids already do. Keep every citable id rendered exactly once with its value.

## Approach
1. Baseline: use the AAPL dump from TASK-113's final re-render (or re-render once as in TASK-113 Approach 1, about a cent). Save its token count.
2. Failing tests in `packages/lensgraph/tests/test_context.py` (transpose, missing marker, constant-column hoist, no duplicate field values, every citable id still present once), then implement.
3. Declare the index on the finance frame input(s) that use it (annual_fundamentals; check others).
4. Re-render AAPL once. Compare readability and token count with the baseline, and record the comparison in the notes. If budget allows, run m6_fundamentals' quality_value on `dev` before and after to check the stance/claim distribution doesn't drift. `ask` before spending on that.

## Files
- Modify: `packages/lensgraph/src/lensgraph/context.py`, `packages/lensgraph/src/lensgraph/citations.py` (only if per-row ids are ruled in), the finance node/lens that declares the frame index, `documentation/design/core/ai-nodes.md` (Context assembly)
- Tests: `packages/lensgraph/tests/test_context.py`, `packages/lensgraph/tests/test_ai_lens.py`

## Steps
- [ ] Baseline dump and token count.
- [ ] `ask`: per-row citable ids, yes or no.
- [ ] Failing tests, then implementation; update design/core/ai-nodes.md.
- [ ] Declare the index on the finance frame(s).
- [ ] Re-render AAPL; record the before/after in the notes.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `feat(lensgraph): metric-major frame rendering in AI prompts (TASK-114)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A frame input with a declared index renders transposed (one row per field, one column per index value) with an explicit missing-value marker and constant columns/units moved into a header note
- [x] #2 Frames without a declared index render unchanged
- [x] #3 Model inputs no longer repeat each field's value in both the node-level block and the field block; every citable id still appears exactly once
- [x] #4 annual_fundamentals renders metric-major in the AAPL quality_value prompt, with the before/after token count recorded in the notes
- [x] #5 design/core/ai-nodes.md, Context assembly describes the new rendering; lensgraph contains no finance concepts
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
Worker: dispatch ctx_958c0b71e753, worktree task-114

round 1 sent: 2 findings (head bac5350). AC4 before/after (offline char estimate, AAPL quality_value dump): frame block 1945 chars CSV -> 1788 table; whole prompt ~8116 -> ~7269 (~10% fewer, ~18% vs current main excluding the new cite note); no live render, no tokenizer

round 2 sent: 1 finding (design/core/ai-nodes.md Rendering rule; head df38751)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker: indexed frames (frame model declares an index via Config.metadata, e.g. FundamentalsSchema index=period_end) render metric-major: one row per field, one column per index value, — for gaps, shared unit in a unit cell, constant non-unit columns hoisted into a note (only with 2+ rows). Non-indexed or duplicate-index frames stay CSV. Model node blocks no longer repeat fields that have their own citable block. Cites stay whole columns. design/core/ai-nodes.md Rendering paragraph added. pytest 1739 passed, ruff and pyright clean. Head 497ccd8.
Rounds: 3. Round 1: hoist dropped unit formatting and the missing marker, and a single-row frame emptied the table; fragile e2e marker. Round 2: design/core/ai-nodes.md out of date with the new hoist rule. Round 3: clean.
Verdict: accepted.
Open points: AC4 before/after is an offline character estimate on the stored AAPL quality_value prompt (8116 -> about 7269 chars, about 10% fewer), not a live token count; it is recorded in the task notes. Files touched outside the list, all forced: datasets.py, units.py, lens.py, ai.py, test_m7_e2e.py, toy-run.json (regenerated, prompt hash changed). Per-row citable ids not done (follow-up if wanted).

Landed c3a539e..c3a539e on main
<!-- SECTION:FINAL_SUMMARY:END -->
