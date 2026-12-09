---
id: TASK-119
title: quality_value always states the share-count reading (required cites)
status: In Review
assignee: []
created_date: '2026-12-07T03:13:51Z'
updated_date: '2026-12-07T03:46:44Z'
labels:
  - finance
  - lensgraph
dependencies: []
references:
  - documentation/design/finance.md
  - documentation/design/core.md
type: feature
ordinal: 115000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The post-panel reviewer reports `evidence_gap` for the "avoid heavy dilution" brief priority on almost every dossier (seen in the M8 demo, campaign-ab681f633571). The cause: `quality_value` already gets `share_count_cagr` (cash_generation), but it raises `dilution` only above 3%/yr and writes claims only for what drove its stance. When nothing is wrong, the dossier says nothing citable about the share count, and the reviewer cannot cite a flag that wasn't raised.

Fix inside `quality_value`, where the measure belongs (per-share change is part of owner earnings per share). Not a separate lens: that would double-count the same number with a second vote.
1. The rubric (both templates) asks for one claim on the per-share change every time `share_count_cagr` is present: falling count (buybacks) supports, flat is neutral, rising undermines; above 3%/yr also raises the existing `dilution` flag. Quote the value exactly (no computed numbers).
2. A generic guard rail enforces it: `AINode.required_cites: ClassVar[frozenset[str]]`, citable ids that at least one claim must cite **when the id is citable for this candidate** (a null or missing value isn't required). Otherwise `ModelRetry` with a precise message. `quality_value` sets it to the share-count cite id. The lens never sees the brief; the rule is part of the rubric, not brief-driven.

## Files
- Modify:
  - `packages/lensgraph/src/lensgraph/ai.py` (`guard_rail` gains a `required_cites` param; `AINode.required_cites` ClassVar, passed in `_sample`, and included in `memo_salt` like `computed_number_patterns`)
  - `packages/lensgraph/tests/test_ai_lens.py`
  - `packages/alpha_nodes/src/alpha_nodes/lenses/quality_value.py` (`required_cites`)
  - `packages/alpha_nodes/src/alpha_nodes/prompts/quality_value.md.j2`, `quality_value_buffett_persona.md.j2` (claim rule)
  - `packages/alpha_nodes/tests/test_quality_value_lens.py`
  - `documentation/design/core/ai-nodes.md` (AI nodes, guard rails: required cites), `documentation/design/finance.md` (`quality_value`: flag triggers / cites)

## Steps
- [ ] Check how a null field shows in the citables (is `<frame>.share_count_cagr` absent when the value is null?) and confirm the exact cite id. If a null field is still citable, make the requirement skip nulls in the lens, not in the generic rail.
- [ ] Test first (lensgraph, generic, toy ids): `guard_rail` rejects an answer missing a required id that is citable; accepts when a claim cites it; ignores a required id that isn't citable. A changed `required_cites` changes `memo_salt`.
- [ ] Implement the hook in `ai.py`. Expected: PASS.
- [ ] Test first (finance, `FunctionModel`): `quality_value` retries when no claim cites the share-count id, and passes once one does; with `share_count_cagr` null, no claim is required.
- [ ] Set `QualityValue.required_cites`, add the claim rule to both templates (neutral wording, no investor names; see the AI prompt neutrality rule). Expected: PASS.
- [ ] Update core.md and finance.md. Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Minimal live check (only with the user's go, dev profile, a few candidates): reviewer now has a `fit` point for the dilution priority instead of `evidence_gap`. Report the retry rate on the new rule.
- [ ] Commit: `feat(alpha-nodes): quality_value always states the share-count reading (TASK-<n>)`.

Out of scope: showing evidence values to the reviewer; other brief priorities; changing the 3%/yr trigger.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 quality_value writes a claim citing the share-count id whenever share_count_cagr is present, enforced by a generic AINode required_cites guard rail (ModelRetry otherwise)
- [ ] #2 A null or missing share_count_cagr requires no claim
- [ ] #3 required_cites is part of the memo salt; core.md and finance.md describe the rule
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
Worker: dispatch ctx_f13321f7b495, worktree task-119

dropped by user: replaced by TASK-120 (reviewer reads evidence directly); worktree task-119 kept
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-119 final summary

Worker summary: AINode gets a generic `required_cites` guard rail (ModelRetry when a required, citable id has no claim) with a `required_cites_for(inputs)` hook; QualityValue requires `cash_generation.share_count_cagr` only when its value is non-null. Rail applies to status ok only (abstentions exempt). required_cites is in memo_salt. Prompts (both quality_value templates) ask for the share-count claim. core.md and finance.md describe the rule. One commit b5ad8e4; pytest 1975 passed, ruff clean, pyright 0 errors.

Rounds: 1. Verdict: all 3 ACs met, NO FINDINGS.

Outside Files list: packages/alpha_nodes/tests/test_m6_e2e.py and tests/m7_replay.py scripted fakes add the share-count claim (13 tests failed otherwise); test-only, minimal.

Open points:
- Live LLM check not run; the retry rate the new rule causes on dev/Haiku is unmeasured.
- Cosmetic: mid-module SHARE_COUNT_CITE import in the two OUTSIDE test files; one over-long docstring line in guard_rail.
<!-- SECTION:FINAL_SUMMARY:END -->
