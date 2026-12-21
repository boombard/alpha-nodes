---
id: TASK-268
title: 'Metric-major tables: tell the model rows carry their own scale'
status: Done
assignee: []
created_date: '2026-12-16T01:12:30Z'
updated_date: '2026-12-21T03:19:22Z'
labels:
  - lensgraph
  - ai-nodes
  - bug
milestone: m-18
dependencies: []
priority: medium
ordinal: 253000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Problem

An indexed frame renders metric-major (design/core/ai-nodes.md, Rendering): one row per field, and a scale suffix shared
by a row's cells (`m`, `bn`) is hoisted into that row's `unit` cell (`_hoist_suffix` in
`packages/lensgraph/src/lensgraph/context.py`). Rows of one table can therefore carry different scales (`USD bn` for
total assets, `USD m` for total liabilities). In the 2026-12-15 live run the `quality_value` model read this as figures
that do not reconcile and raised `accounting_concern` on it ("total liabilities are stated in USD m while total assets
and equity are in USD bn", MNTN.L; also FEML.L, PHP.L, SUPR.L, IPO.L, LGEN.L, STJ.L), lowering their stances. Evidence:
documentation/research/quality-value-claims-audit.md, accounting_concern.

## Fix

When the rows of one metric-major table carry more than one distinct hoisted scale, add one note line under the
"One column per ..." line telling the model that each row has its own scale, shown in its `unit` cell, and that values
on different rows are compared only after applying it. Generic wording: no finance terms (lensgraph rule). Tables
whose rows share one scale (or have none) render exactly as now.

## Files

- Modify: `packages/lensgraph/src/lensgraph/context.py` (`_transposed_body`)
- Test: `packages/lensgraph/tests/test_context.py`
- Modify: `documentation/design/core/ai-nodes.md` (Rendering, the metric-major bullet)

## Interfaces

- Consumes: nothing new.
- Produces: no signature change. Rendered text of metric-major tables with mixed row scales gains one note line
  (exported constant `MIXED_SCALE_NOTE: str` in `lensgraph.context`, so tests and lenses can match it).

## Steps

1. TDD in `test_context.py`, beside the existing metric-major tests:
   - `test_metric_major_mixed_row_scales_adds_scale_note`: an indexed frame with two money columns, one whose cells all
     format with `bn` and one with `m`: the rendered table contains `MIXED_SCALE_NOTE` once, directly after the
     "One column per" line.
   - `test_metric_major_single_scale_has_no_scale_note`: both columns format with `bn`: no note; the text is otherwise
     unchanged from today.
   - A row whose cells do not share a suffix (not hoisted) does not count as a scale.
   Run and see the first fail.
2. In `_transposed_body`, collect the non-empty `scale` of each row; when more than one distinct value, insert
   `MIXED_SCALE_NOTE` after the first line. Docstring states the rule.
3. Update the ai-nodes.md Rendering bullet (one sentence). Note there that the change alters rendered text, so it
   invalidates cached verdicts of lenses with indexed frames (memo salt), which is intended.
4. `uv run ruff check`, `uv run pyright`, `uv run pytest -m ""`.

## Out of scope

- Changing the scale choice itself (one common scale per table was rejected: small values such as `7k` would print as
  `0.000007bn`).
- Prompt changes in `quality_value` (TASK-270) and data defects such as negative revenue (TASK-269).
- Re-running any live campaign (coordinator, after landing).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A metric-major table whose rows hoist two or more distinct scales carries `MIXED_SCALE_NOTE` once, after the "One column per" line
- [x] #2 A table with one shared scale or none renders exactly as before (test)
- [x] #3 lensgraph stays free of finance terms; design/core/ai-nodes.md Rendering describes the note
- [x] #4 Full suite passes (`uv run pytest -m ""`)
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
Worker: dispatch ctx_c250f5aa02a0, worktree task-268

round 1 sent: 1 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-268: metric-major tables now add a note telling the model that rows carry their own scale, whenever a table hoists more than one distinct scale suffix. The constant is MIXED_SCALE_NOTE in lensgraph/context.py and contains no finance terms. The ai-nodes.md Rendering bullet is updated.

Worker summary: all 4 ACs met. Three new tests in test_context.py cover mixed scales (note shown), a single scale (no note) and an unhoisted row (doesn't count as a scale). Full suite 3498 passed, 3 skipped; ruff and pyright clean.

Rounds: 2. Round 1 had one nit (re-wrap the doc bullet), fixed in round 2 with re-wrapping only.

Verdict: approve.

Open points (deferred rulings):
- "Scale" means the hoisted suffix text, so a table that mixes a `%` row with a `bn` row also gets the note. This follows the task wording literally. Cost if wrong: the note shows on more tables than needed, which is harmless but invalidates more cached verdicts.
- No memo salt bump. Lens.memo_salt already hashes the source of context.py via _renderer_fingerprint, so every lens that renders context gets a new memo key, which is a wider invalidation than the doc's "lenses with indexed frames". The next run re-asks the model for all context-rendering lenses.

Landed 485e0796..485e0796 on main
<!-- SECTION:FINAL_SUMMARY:END -->
