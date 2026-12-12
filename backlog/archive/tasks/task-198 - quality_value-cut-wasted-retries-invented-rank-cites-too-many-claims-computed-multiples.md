---
id: TASK-198
title: >-
  quality_value: cut wasted retries (invented rank cites, too many claims,
  computed multiples)
status: Done
assignee: []
created_date: '2026-12-11T12:03:50Z'
updated_date: '2026-12-11T23:54:24Z'
labels: []
dependencies: []
priority: medium
ordinal: 194000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run feedback (pilots 3 and 4, 2026-12-11; see documentation/research/live-run-pilots.md): `quality_value` needed 65 attempts for 52 calls in pilot 4, and BAMNB.AS (accepted in pilot 3) failed outright after 3 attempts, each rejected for a different reason. Rejections over both pilots' `quality_value` calls (from `llm_calls.rejections_json`):

- 8 unknown citation ids, mostly invented `_rank` fields such as `capital_returns.roic_pretax_mean_rank`, `cash_generation.fcf_conversion_rank`, `profitability.op_margin_mean_rank`.
- 6 computed numbers ("Interest cover of about 12.8 times", "capex averages about 0.67 times D&A"), caught by `COMPUTED_MULTIPLE_PATTERNS`.
- 6 too many claims (6 against a maximum of 5).
- 2 data limits stated as claims.

Goal: fewer wasted attempts and no failures from fixable causes, without loosening any guard rail (AI nodes never produce numbers; schema and citation validation stay strict).

## Steps

1. Find where the model sees `_rank` names. Check the rendered `quality_value` input (and its glossary notes) for rank fields, for example in a peer or sector context, that have no citable id. Report what you find before changing anything if the cause is not in the `quality_value` input or prompt (`ask`).
2. Tests first, then fix by cause:
   - **Rank ids:** if the input shows ranks, make them citable under the ids the model uses, or stop showing them; otherwise add a `_cite_hint` case in lensgraph for a `<field>_rank` id whose `<field>` is citable (generic: no finance names in lensgraph).
   - **Too many claims:** state the limit of 5 claims in the `quality_value` prompt next to the claims rule, if it is not already there; check the schema description carries it.
   - **Computed numbers:** make the retry message name the allowed form ("quote the cited field's value, e.g. `interest_cover` 12.8, or drop the number"), in lensgraph, generic.
3. Update documentation/design/core/ai-nodes.md (guard rail retry messages) and design/finance/lenses.md if the prompt rules change.
4. Full run (`uv run pytest -m ""`), ruff, pyright. No live LLM check by the worker; put in the summary which prompt hashes change (cached `quality_value` verdicts are invalidated once).

## Files

- Modify: `packages/lensgraph/src/lensgraph/ai.py` (`_cite_hint`, retry message text)
- Modify: `packages/alpha_nodes/src/alpha_nodes/prompts/quality_value.md.j2`, `packages/alpha_nodes/src/alpha_nodes/prompts/quality_value_buffett_persona.md.j2`
- Modify (only if step 1 finds rank fields there): `packages/alpha_nodes/src/alpha_nodes/lenses/quality_value.py`
- Test: `packages/lensgraph/tests/test_ai_lens.py`, `packages/alpha_nodes/tests/test_quality_value_lens.py`
- Modify docs: `documentation/design/core/ai-nodes.md`, `documentation/design/finance/lenses.md`

## Out of scope

Raising `max_retries` or changing the profile; loosening `COMPUTED_MULTIPLE_PATTERNS`; other lenses.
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
Worker: dispatch ctx_1aec4fa0e45d, worktree task-198

round 1 sent: 3 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: cuts three causes of wasted quality_value retries seen in pilots 3 and 4.
1. Invented rank cites: lensgraph _cite_hint now hints "cite <name>_rank" for an id p.<name>_rank when the bare id is citable; both quality_value prompts say rank ids are bare.
2. Too many claims: both prompts state "at most {{ max_claims }} claims" beside the claims rule. AINode now passes max_claims to the template render (generic, finance-free).
3. Computed numbers: the retry message names the allowed form ("quote the cited field's value exactly (e.g. `<field>` 12.8), or drop the number").
Docs: design/core/ai-nodes.md and design/finance/lenses.md updated.

Rounds: 2. Round 1 had 3 findings, all fixed: a finance example (interest_cover) in the lensgraph retry text was replaced with a neutral `<field>`, a lensgraph test was added for max_claims template rendering, and a doc line was re-wrapped.
Checks: pytest -m "" 2648 passed, 1 skipped; ruff and pyright clean.

Verdict: ready for human review.

Open points:
- Ruling (deferred): step 1 found that the rank table already renders citable ids, so quality_value.py is unchanged. The cause is the model prefixing a block name, so the fix is the hint plus the prompt.
- Prompt hashes change for the quality_value default and buffett_persona variants, so cached quality_value verdicts are invalidated once. Other AI lenses' prompts are unchanged.
- No live LLM check was run, so the effect on the retry rate is unmeasured until the next pilot.

Landed d15fd23..d15fd23 on main
<!-- SECTION:FINAL_SUMMARY:END -->
