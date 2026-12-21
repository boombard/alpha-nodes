---
id: TASK-270
title: quality_value cross_statement prompt variant
status: Done
assignee: []
created_date: '2026-12-16T01:12:31Z'
updated_date: '2026-12-21T04:35:46Z'
labels:
  - quality_value
  - ai-nodes
milestone: m-18
dependencies:
  - TASK-268
  - TASK-269
priority: medium
ordinal: 255000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Problem

The 2026-12-15 audit (documentation/research/quality-value-claims-audit.md) found that `quality_value` claims are
per-principle summaries ("Returns are high and steady: ROIC mean X, minimum Y"). Reasoning across statements
(earnings against operating cash flow, operating against net income, capex against D&A and margins, debt against
interest, equity change against net income and share count) shows up only in `accounting_concern`, and there the
findings are good (CORD.L, MNTN.L, SMIN.L, CGEO.L, PAH3.DE). The prompt sets a checklist and never asks the model to
look for divergences across statements, and data defects crowd the one flag that carries them.

## Change

Add a prompt variant `cross_statement` (design/core/ai-nodes.md, Variants) with the same output contract, flag list,
stance rule and principles as the default, plus:
- Read `annual_fundamentals` across years and statements **before** the summary calcs, and look for divergences
  between the income statement, the cash flow statement and the balance sheet. Name the pairs to check (the list
  above), as things to look at, not thresholds.
- At least two claims each cite fields from two different statements and say how they relate, or state that the
  statements agree when nothing diverges. Values are still quoted, never computed (the existing rule).
- Figures that look like data errors (negative revenue, an impossible value, a value that breaks an accounting
  identity by orders of magnitude) go in `data_notes`, not `accounting_concern`; `accounting_concern` is for
  company-level inconsistencies.
- A cross-statement divergence that weakens earnings quality may lower the stance (it is part of quality), as
  consistency and cash conversion already do.

Neutral wording: no investor or source names (design/finance/lenses.md; the prompt-neutrality rule). No new flag
codes: `flag_codes` is shared by every variant.

Comparison set for the operator: a run config `runs/qv_cross_statement.yaml` (pattern of `runs/m6_fundamentals.yaml`,
with a header explaining the two runs and `compare_variants.py`) over 20 candidates from the audit, its `nodes:` block
(peer screens, fundamental peer distribution) copied from `runs/mvp_live.yaml` so ranks match the live run:
CORD.L, MNTN.L, SMIN.L, CGEO.L, PAH3.DE (real cross-statement findings); EQNR, BESI.AS, CCC.L, LNG, CPAY, CME, G24.DE,
MRK, WST, EOG (rule-vs-model disagreements); LLY, GWW, ROST (clean high quality); IWG.L, FTS (weak).

## Files

- Create: `packages/alpha_nodes/src/alpha_nodes/prompts/quality_value_cross_statement.md.j2`, `runs/qv_cross_statement.yaml`
- Modify: `packages/alpha_nodes/src/alpha_nodes/lenses/quality_value.py` (`variants`, class docstring)
- Test: `packages/alpha_nodes/tests/test_quality_value_lens.py`
- Modify: `documentation/design/finance/lenses.md` (`quality_value`, variants), `documentation/operations.md` (how to
  run the comparison)

## Interfaces

- Consumes: TASK-268 (scale note) and TASK-269 (negative revenue rejected) should land first so the comparison is
  not polluted by those defects; the code does not depend on them.
- Produces: `QualityValue.variants["cross_statement"]` -> the new template path. Config:
  `nodes: {quality_value: {variant: cross_statement}}`.

## Steps

1. TDD in `test_quality_value_lens.py`, with the existing fake-model helpers (`make_model`, `run_lens`, `parts`):
   - the variant is declared and renders (system prompt contains the cross-statement instruction and the data_notes
     rule for data errors);
   - the existing variant-wide tests (no news, neutrality, flag list, computed-number rule) cover the new template:
     extend their parametrisation if they list variants explicitly;
   - the variant changes the memo key (as `buffett_persona` does).
2. Write the template from the default one (share text through a Jinja include or block if the default is split that
   way; otherwise copy and keep the shared parts word for word, and add a test that the shared principles text is
   identical in both).
3. Add `runs/qv_cross_statement.yaml`; make sure `test_shipped_run_configs.py` accepts it.
4. Docs: one paragraph in lenses.md (what the variant asks, that it is under evaluation), operations.md steps:
   default run, variant run `--offline`, `compare_variants.py`.
5. `uv run ruff check`, `uv run pyright`, `uv run pytest -m ""`.

## Out of scope

- Running the comparison (live LLM spend: the coordinator asks the user, then runs both on `dev`; a stronger-profile
  pass only with the user's OK).
- Changing the default prompt, the stance rule, flag codes or any shipped campaign config.
- Output validators enforcing the cross-statement claims (decide after the comparison).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `quality_value` declares variant `cross_statement`; its template keeps the default's principles, stance rule and flag triggers and adds the cross-statement and data-error instructions
- [x] #2 Variant-wide tests (no news, no investor names, flag list) cover the new template; the variant changes the memo key
- [x] #3 `runs/qv_cross_statement.yaml` holds the 20 audit candidates with the live config's nodes and passes the shipped-config tests
- [x] #4 lenses.md and operations.md describe the variant and the comparison steps
- [x] #5 Full suite passes (`uv run pytest -m ""`); no live LLM call made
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
Worker: dispatch ctx_47b3f0d34226, worktree task-270
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-270: quality_value cross_statement prompt variant

Worker summary: added QualityValue.variants["cross_statement"], a template that copies the default and adds four instructions on reading across statements and spotting data errors. Added runs/qv_cross_statement.yaml (20 candidates, the mvp_live fundamental_peer_distribution screen), a paragraph in lenses.md and comparison steps in operations.md. The variant is covered by the variant parametrisation, the neutrality and no-news tests, and a memo-salt/prompt-hash test. No live LLM call was made. Worker checks: pytest -m "" 3526 passed, 3 skipped; ruff and pyright clean.

Rounds: 1. Verdict: NO FINDINGS.

Open points (rulings, all accepted by review):
- The yaml has no peer_distribution block, because build_plan rejects stray params for a node the quality_value-only panel does not use. Ranks still match the live run (a test asserts the fundamental_peer_distribution params equal mvp_live.yaml).
- The template is a copy of the default, not a Jinja include. A test keeps the Principles section and flag list identical.
- The variant run config is generated with sed in the operator steps (same pattern as m6), not committed. The sed replacement uses a GNU-style `\n`, which BSD sed on macOS may not expand. Check the generated file on first use.
- test_shipped_run_configs.py (outside the Files list) gained one test, as step 3 requires.
- The ranks test condition changed from `variant == default` to `variant != buffett_persona`.

Landed 64a33735..64a33735 on main
<!-- SECTION:FINAL_SUMMARY:END -->
