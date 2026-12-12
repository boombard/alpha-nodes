---
id: TASK-194
title: >-
  Share-count trend: fall back to shares outstanding when diluted shares are
  missing
status: Done
assignee: []
created_date: '2026-12-11T04:31:32Z'
updated_date: '2026-12-11T09:00:07Z'
labels: []
dependencies: []
ordinal: 190000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run feedback (2026-12-11): cash_generation.share_count_cagr is null for every European candidate, so the brief's "avoid heavy dilution" priority can never be assessed (pilot 1: 19 of 19 reviews raised evidence_gap for it; pilot 2: 7 of 7). Cause: it is computed from shares_diluted, which the yfinance store holds for 40 of 4650 fundamentals rows; shares_outstanding is present in 4095.

User ruling: fall back to shares_outstanding when shares_diluted is not reported, with a field note saying which basis was used (never mix bases within one CAGR window without saying so; prefer one basis for the whole window). Update the glossary entry and design/finance/fundamentals.md.

**User ruling (planning, 2026-12-11): no new lens component for dilution.** `quality_value` already gets `cash_generation.share_count_cagr` and has the closed `dilution` flag (above 3%/yr; design/finance/lenses.md, Flag triggers). Once the field is filled, that lens speaks to the priority, which design/core/review.md asks for: a priority that needs a number is measured by a calc node and a lens, not by the reviewer.

## Decisions taken in planning (coordinator)

- **One basis per window.** Use `shares_diluted` when it gives a CAGR (2 or more periods with a value, as `values(annual, "shares_diluted")` returns them now). Otherwise use `shares_outstanding` over its own periods. Never mix the two columns within one window. The window span (`share_win`, which feeds `_span`) follows the basis used.
- **Field note** when the fallback is used: `field_notes["share_count_cagr"] = "basis: shares_outstanding (period-end count); shares_diluted not reported"`. No note for the diluted basis (the default, which the glossary describes).
- The split-step guard (`split_factor` on neighbours means no CAGR) applies to both bases unchanged. `statements._split_events` detects restated splits from `shares_diluted` only, so on the outstanding basis an unrestated split shows up as a split-sized step and the guard returns None. That is acceptable; say so in the glossary's pitfalls.
- `CashGeneration.version` goes from "2" to "3".
- No live LLM check. Measure offline from the shared store: how many of `live_full.yaml`'s European fundamentals rows or candidates now get a non-null `share_count_cagr`, against before. Put the numbers in the worker summary.
- The glossary prompt note is in `quality_value`'s system prompt, so this change invalidates cached `quality_value` verdicts once (expected, like TASK-190 and TASK-192).

## Files

- Modify: `packages/alpha_nodes/src/alpha_nodes/nodes/fundamental_calcs.py` (`CashGeneration.run`, version, docstring)
- Modify: `packages/alpha_nodes/src/alpha_nodes/glossary/share-count-cagr.md` (summary, How we calculate it, pitfalls, prompt note; `related` adds `shares-outstanding`)
- Test: `packages/alpha_nodes/tests/test_fundamental_calcs.py`
- Modify docs: `documentation/design/finance/fundamentals.md` (the share-count basis and fallback; the user ruling that quality_value measures dilution, so there is no separate component)

Not in Files: statements.py, providers, quality_value prompts or lens code, lenses.md (TASK-196 edits the reviewer section).

## Steps

1. Read fundamentals.md, `CashGeneration` and its helpers (`values`, `_span`, `split_factor`, `cagr`), `statements._to_latest_split_basis`, and the glossary entries share-count-cagr, shares-diluted and shares-outstanding. Check that `quality_value`'s rendered input shows `cash_generation.field_notes` (if it doesn't, `ask`: don't change the lens).
2. Tests first:
   - Diluted present in 2 or more periods: CAGR on diluted, no note (existing behaviour).
   - Diluted missing in every period, outstanding present: CAGR on outstanding, with the basis note, and the window span from the outstanding periods.
   - Diluted in 1 period only, outstanding in 4: the outstanding basis over its 4 periods, with the note. No mixing.
   - A split-sized step on the outstanding basis: None.
   - Neither column: None, no note.
3. Implement in `CashGeneration.run` with a small helper (kept inside the module) that picks the basis and returns rows, window and note.
4. Glossary and fundamentals.md.
5. Offline count from the store (read-only; one DuckDB reader, so `ask` for a store turn if a lab or live run may be using it).
6. Full run (`uv run pytest -m ""`), ruff, pyright.

## Out of scope

A deterministic dilution component (user ruling: no); changing the `dilution` flag cut; EPS (`shares_diluted` stays its basis); provider changes.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 share_count_cagr uses shares_diluted when it has 2+ periods, else shares_outstanding over its own periods; bases never mixed in one window (tests)
- [x] #2 Fallback basis stated in field_notes; split-sized step still gives None on either basis (tests)
- [x] #3 CashGeneration version bumped; glossary share-count-cagr and design/finance/fundamentals.md updated, including the no-new-component ruling
- [x] #4 Offline count of European candidates gaining a share_count_cagr reported in the worker summary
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
Worker: dispatch ctx_dd7f82f22591, worktree task-194

round 2 sent: 1 finding (user: add field_notes render test)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-194 summary (2 review rounds, verdict: NO FINDINGS)

Round 2 (user request): added test_share_basis_note_reaches_rendered_context in test_quality_value_lens.py; it runs quality_value with the fallback note in field_notes and asserts the note is in the rendered user prompt. pytest -m '' 2633 passed, ruff clean, pyright 0 errors.

Worker: share_count_cagr now uses diluted shares when 2+ annual periods exist, otherwise falls back to shares outstanding (never mixing bases) and writes a fallback note to field_notes. The split-size guard applies on either basis. CashGeneration.version bumped to 3. Glossary share-count-cagr and design/finance/fundamentals.md updated (no new component). Checks: pytest -m '' 2632 passed, ruff clean, pyright 0 errors.

Offline count (SQL approximation over the whole worktree sources.duckdb, not filtered to live_full's countries): 15 of 595 entities had 2+ diluted periods before; 593 have 2+ diluted-or-outstanding periods after.

Reviewer confirmed field_notes reach quality_value's rendered input (dict fields are citable, so cash_generation.field_notes gets its own context block); no end-to-end render test asserts this.

Open points (deferred rulings):
- Neither basis with 2+ periods: None, no note (unchanged behaviour).
- Fallback note is written whenever the outstanding basis has 2+ periods, even when the split guard then returns None.
- Glossary prompt-note change invalidates cached quality_value verdicts once (expected).

Landed a13e52f..a13e52f on main
<!-- SECTION:FINAL_SUMMARY:END -->
