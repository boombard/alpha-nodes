---
id: TASK-189
title: >-
  Stop counting the provider depth limit twice in quality_value (coverage and
  conviction)
status: Done
assignee: []
created_date: '2026-12-11T04:27:18Z'
updated_date: '2026-12-11T08:58:20Z'
labels: []
dependencies: []
ordinal: 185000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run pilot 1 (campaign-0610b8f7bf94): the acceptance evidence_share took only two values over 29 candidates, 0.600 and 0.483. price_behaviour always contributes 0.5 (conviction low by design). quality_value coverage is 0.933 for every candidate, because yfinance supplies 4 annual periods against desired=8 (lenses/quality_value.py depth). Its conviction (medium 0.75 / low 0.5) decides the rest. The prompt also tells the model to lower conviction for the depth shortfall (DATA_LIMIT_RULE, quality_value.md.j2), so the same known provider limit is counted twice: in coverage and in conviction. Low vs medium came from near-identical data notes.

User ruling: the live run uses min_evidence_share 0.45 (was 0.5). This task removes the double count: a depth shortfall that is a known provider maximum ("the data source supplies at most 4") should not also lower the model's conviction (or desired depth follows the provider, as price_vs_fundamentals does). Document the structural shares in documentation/design/finance/universe.md where the acceptance floor is described.

## Decisions taken in planning (coordinator)

- **Fix the conviction side and keep coverage.** Coverage stays an honest measure of depth against `desired` (8 annual periods is still what the lens wants; a deeper provider would raise it). The framework already treats depth at the provider's maximum as no shortfall for `thin_history` (`AINode._depth_flags`). The depth note now says the same thing, so the model is no longer told there is a shortfall.
- **Generic, in lensgraph.** `AINode._depth_notes`: when the input has fewer items than `desired` but at least the provider's declared `history_limit`, the note reads `"<name>: N items, the most the data source supplies (M desired); not a shortfall"`. Below the limit, the current text stays (`"N of M desired items; the data source supplies at most L"`). With no declared limit, the current text stays. The rule lives in the note text, not in `DATA_LIMIT_RULE`, so the system prompt of every AI lens is unchanged.
- **Lens templates.** `quality_value.md.j2`'s Input depth bullet says a shortfall lowers conviction. Add that a depth note marked "not a shortfall" does not. Check the other AI lens templates (`prompts/*.j2`) for the same wording and align them in the same way.
- **Cache.** The note text is in the user message, so `quality_value` verdicts on providers with a declared limit miss their memo once. That is expected. glossary-units.md's point that the note names the limit (so a provider with a different limit does not reuse cached verdicts) still holds.
- **Structural shares (doc).** In universe.md, next to the acceptance floor, state the evidence_share values the current `live_full.yaml` panel can produce, from the formula in design/core/verdicts.md. Show which part is fixed (a deterministic lens's low conviction, `quality_value`'s 0.933 coverage on yfinance) and which part varies (AI conviction). Give pilot 1's 0.600 / 0.483 as the example, and say why the floor is 0.45.

## Files

- Modify: `packages/lensgraph/src/lensgraph/ai.py` (`_depth_notes` and its docstring)
- Modify: `packages/alpha_nodes/src/alpha_nodes/prompts/quality_value.md.j2` (Input depth bullet), plus any other AI lens template with the same depth wording
- Test: `packages/lensgraph/tests/test_ai_lens.py` (the depth-note tests only; TASK-195 edits the sampling section of the same file), `packages/alpha_nodes/tests/test_quality_value_lens.py`
- Modify docs: `documentation/design/core/ai-nodes.md` (depth note), `documentation/design/core/verdicts.md` only if it describes the note text, `documentation/design/finance/universe.md` (acceptance floor: structural shares)

Not in Files: DATA_LIMIT_RULE, DepthRequirement, coverage computation (lens.py), quality_value.py depth values, runs/*.yaml.

## Steps

1. Read design/core/ai-nodes.md (AI nodes: depth note and `thin_history`), verdicts.md (evidence_share, depth note), `_depth_notes`, `_depth_flags`, `_history_limit`, and the existing depth-note tests (`test_depth_note_*` in test_ai_lens.py, and `_LimitStore`).
2. Tests first:
   - `test_depth_note_at_provider_limit_is_not_a_shortfall`: 4 items, desired 8, limit 4 gives the "not a shortfall" text.
   - `test_depth_note_below_provider_limit_keeps_shortfall_text`: 3 items, limit 4 keeps the current text.
   - Existing no-limit and met-depth tests are unchanged.
   - The quality_value template states that a "not a shortfall" note does not lower conviction.
3. Implement; align the templates.
4. Docs: ai-nodes.md, and universe.md structural shares (compute the values; don't guess them).
5. Full run (`uv run pytest -m ""`), ruff, pyright. No live LLM call. Whether conviction actually changes is for the next pilot to show.

## Out of scope

Changing coverage, `desired` depths or `min_evidence_share`; making `quality_value` depth follow the provider; the price_behaviour conviction.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A depth note at the provider's declared limit says it is the most the data source supplies and not a shortfall; below the limit or with no limit the text is unchanged (tests)
- [x] #2 quality_value.md.j2 (and any AI lens template with the same depth wording) says a not-a-shortfall note does not lower conviction (test)
- [x] #3 Coverage, desired depths and DATA_LIMIT_RULE unchanged
- [x] #4 design/core/ai-nodes.md updated; design/finance/universe.md documents the structural evidence_share values beside the acceptance floor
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
Worker: dispatch ctx_da57abbc6a42, worktree task-189

round 1 sent: 3 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-189 summary (2 review rounds, verdict: NO FINDINGS)

Worker: the AI-lens depth note now says an input at the provider's depth limit is "the most the data source supplies (N desired); not a shortfall", and the quality_value templates (default, buffett_persona) plus price_vs_fundamentals tell the model such a note does not lower conviction. Coverage, desired depths and DATA_LIMIT_RULE are unchanged. ai-nodes.md, verdicts.md, universe.md (structural share table, W_max=3, pilot 1 values 0.600/0.483 reproduced) and providers.md updated. Checks: pytest -m '' 2631 passed, ruff clean, pyright 0 errors.

Round 1 fixed: stale providers.md wording, verdicts.md wrap, missing price_vs_fundamentals template test.

Open points (deferred rulings, reviewer judged all sound):
- universe.md table assumes momentum_context coverage 1.0 (reviewer verified: rank inputs count 1.0; flagged in the doc).
- price_vs_fundamentals.md.j2 and quality_value_buffett_persona.md.j2 also changed (allowed by the task); their memo entries miss once.
- verdicts.md example changed from 4 of 8 to 3 of 8 so it still illustrates a real shortfall.

Landed 2f02c25..2f02c25 on main
<!-- SECTION:FINAL_SUMMARY:END -->
