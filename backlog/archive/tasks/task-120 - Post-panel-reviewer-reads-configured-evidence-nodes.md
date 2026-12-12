---
id: TASK-120
title: Post-panel reviewer reads configured evidence nodes
status: Done
assignee: []
created_date: '2026-12-07T03:46:40Z'
updated_date: '2026-12-07T06:42:58Z'
labels:
  - lensgraph
  - finance
dependencies: []
references:
  - documentation/design/core/review.md
  - documentation/design/finance/lenses.md
ordinal: 116000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The post-panel reviewer reports `evidence_gap` for the "avoid heavy dilution" brief priority on almost every dossier (M8 demo, campaign-ab681f633571). The reviewer sees only verdict status, claims and flags (`render_review_context` in `lensgraph/review.py`). The number that answers the priority, `cash_generation.share_count_cagr`, is a calc output that reaches it only if an AI lens happens to write a claim about it. design/core/review.md (Assessment brief and post-panel review) already says an independent fit judgement "should be given the evidence and claims, not the stances".

Replaces TASK-119 (dropped). That task forced `quality_value` to restate the share count on every candidate via a retry guard rail: extra LLM cost per campaign and a lens rubric bent to serve the brief.

Fix: the reviewer reads configured evidence nodes directly, as citable inputs next to the dossier.
- Generic in `lensgraph`: a reviewer evidence list (node names) on `Panel` and on the campaign review rule (`ReviewRule`). `panel_registry` wires each as an **optional** input of the `review` node, so a failed calc leaves the review running and shows the evidence as unavailable.
- Rendering and ids reuse the AI lens path (DRY): `citable_ids` and `render_context` (with units) for the evidence blocks, cited as `<input>.<field>` like lens cites. `review_citables` becomes dossier ids ∪ evidence ids; the existing cite guard rail covers both. The REVIEW_CITE_RULE text names the evidence ids.
- The reviewer gets the glossary data dictionary for the evidence fields, as AI lenses do (extract the dictionary derivation from `AINode.bind_upstream` into a shared helper rather than copying it).
- The evidence values are node inputs, so they are part of the review's memo key; confirm this and test it.
- The reviewer still has no stance and no score and never produces a scored number. It can only demote.
- Finance: the M8 demo and debug_review configs list `cash_generation` (and the balance-sheet frame behind "balance-sheet resilience", if one exists) as reviewer evidence. The finance reviewer prompt tells it to judge fit from cited evidence values as well as claims and flags, with neutral wording (AI prompt neutrality rule).

## Files
- Modify:
  - `packages/lensgraph/src/lensgraph/panel.py` (reviewer evidence list; optional inputs on `PanelReviewer`)
  - `packages/lensgraph/src/lensgraph/review.py` (evidence inputs: citables, rendering, dictionary; cite rule)
  - `packages/lensgraph/src/lensgraph/ai.py` (extract the glossary dictionary derivation into a shared helper)
  - `packages/lensgraph/src/lensgraph/glossary.py` (home for that helper, if it fits better there)
  - `packages/lensgraph/src/lensgraph/campaign/models.py` (`ReviewRule` evidence list)
  - `packages/lensgraph/src/lensgraph/campaign/loop.py` (validate evidence names in setup; pass them to the review run)
  - `packages/lensgraph/tests/test_review.py`, `packages/lensgraph/tests/test_panel_e2e.py`, `packages/lensgraph/tests/test_campaign_loop.py`, `test_campaign_models.py`
  - `packages/alpha_nodes/src/alpha_nodes/prompts/reviewer.md.j2`
  - `packages/alpha_nodes/tests/test_finance_reviewer.py` (reviewer test with evidence; scripted fakes in `m7_replay.py` / `test_m6_e2e.py` only if they break)
  - `runs/m8_demo.yaml`, `runs/debug_review.yaml`
  - `documentation/design/core/review.md` (Assessment brief and post-panel review), `documentation/design/finance.md` (Post-panel reviewer)

## Steps
- [ ] Read design/core/review.md (Assessment brief and post-panel review, Citations, Glossary) and finance.md (Post-panel reviewer). Check that test file names above exist; use the existing ones.
- [ ] Test first (lensgraph, toy nodes): a panel with reviewer evidence wires them as optional inputs of `review`; the review context has a `### [<input>.<field>]` block per evidence field with units; a claim citing an evidence id passes the guard rail; an unknown evidence id is retried; a failed evidence node leaves the review running and the evidence unavailable; a changed evidence value changes the review's memo key; the dictionary block lists the evidence fields' glossary terms.
- [ ] Test first (campaign): an unknown evidence node name fails at setup (ParamsError), before any fetch.
- [ ] Implement. Extract the dictionary helper from `AINode`; AI lens tests still pass unchanged. Expected: PASS.
- [ ] Finance: add evidence to both run configs and update `reviewer.md.j2`. A `FunctionModel` test shows a review citing `cash_generation.share_count_cagr` in a `fit` point for the dilution priority.
- [ ] Update design/core/review.md and design/finance/lenses.md. Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Minimal live check (only with the user's go, dev profile, debug_review.yaml): the dilution priority gets a `fit` point citing the share-count evidence instead of `evidence_gap`.
- [ ] Commit: `feat(lensgraph): post-panel reviewer reads configured evidence nodes (TASK-<n>)`.

Out of scope: changing any lens rubric or `quality_value`; showing stances; new flag codes; other campaign stages.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The review node takes configured evidence nodes as optional inputs (Panel and campaign ReviewRule); their fields are citable as <input>.<field> under the existing cite guard rail, rendered with units via the shared lens rendering
- [x] #2 The reviewer prompt carries the glossary dictionary for evidence fields via a helper shared with AINode; evidence values are in the review memo key; an unknown evidence node fails at setup
- [x] #3 M8 demo and debug_review configs give the reviewer cash_generation; a FunctionModel test shows a dilution fit point citing cash_generation.share_count_cagr; design/core/review.md and design/finance/lenses.md describe it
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
Worker: dispatch ctx_fb566ecc19e7, worktree task-120
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker: the post-panel reviewer now reads configured evidence nodes (Panel.reviewer_evidence / ReviewRule.evidence). They are wired as optional inputs of the review node. Each block is rendered with its ids and can be cited; unknown cites are retried. Absent or failed evidence is marked unavailable and cannot be cited. Evidence values are part of the memo key. A shared glossary.bind_dictionary helper, also used by AINode, binds the evidence glossary terms. The run configs (m8_demo, debug_review) give the reviewer cash_generation and balance_sheet. FinanceReviewer has glossary=FINANCE_GLOSSARY_DIR. design/core/review.md and design/finance/lenses.md are updated. Commits 874856b, a5a7f6a. pytest 1981 passed; ruff and pyright clean.
Review: 1 round, no findings. packages/alpha_nodes/src/alpha_nodes/review.py is outside Files but needed (FinanceReviewer glossary); the coordinator accepted it.
Verdict: approve.
Open points: (a) Ruling: balance_sheet added as evidence beyond the task's cash_generation (for the resilience priority). (b) With a glossary set, the dictionary now follows REVIEW_CITE_RULE, so the finance test was adjusted. (c) Units are optional on evidence (formatted only when declared). (d) Live check (coordinator, user's go): runs/debug_review.yaml on dev/Haiku, run 20261207T040428-fa0931, 37 nodes ok. Both reviews cite evidence ids: AAPL cites cash_generation.share_count_cagr (-3.88%/yr, buybacks) and balance_sheet.*. BP.L flags share_count_cagr null as an evidence_gap. (e) The evidence blocks also carry bookkeeping fields (skipped_periods, field_depth {}, field_periods {}, periods, suspect_periods, first/last_period_end), which add prompt noise.

Landed a269b47..a269b47 on main
<!-- SECTION:FINAL_SUMMARY:END -->
