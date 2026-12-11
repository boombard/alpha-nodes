---
id: TASK-193
title: >-
  Redesign the dossier reviewer: compare lens outputs with each other and the
  brief, no raw evidence
status: Done
assignee: []
created_date: '2026-12-11T04:31:31Z'
updated_date: '2026-12-11T05:58:55Z'
labels:
  - review
  - ai
dependencies: []
priority: high
ordinal: 189000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
User ruling (2026-12-11, live run feedback): the post-panel reviewer is not fit for purpose. Its job is to compare the lenses' outputs with each other and against the brief's priorities (and later macro signals), not to look for particulars such as dilution in raw data. This reverses the TASK-120 approach (reviewer reads evidence nodes).

Pilot 1 evidence (campaign-0610b8f7bf94, 19 reviews): 145 cites of raw evidence fields (balance_sheet, cash_generation) vs 105 of lens verdicts; it mostly restated quality_value's numbers, dismissed price_behaviour as "not a brief priority", never compared lenses, and its only flags were 20 evidence_gap (nearly all dilution, see TASK-194).

Rulings (user, 2026-12-11; do not re-litigate):
- The reviewer sees each lens's stance, conviction, claims and flags (stances shown), plus the brief. It still gives no stance or score of its own and can only demote.
- Remove reviewer evidence nodes from the finance runs and the prompt's evidence instructions. **The generic lensgraph mechanism stays, unused by finance** (user, 2026-12-11, planning session): `Panel.reviewer_evidence`, `ReviewRule.evidence`, evidence rendering and the reviewer glossary binding keep their code and tests; design/core/review.md re-describes them as optional *context inputs* (the slot a later macro-context input such as `market_state` will use), not raw candidate evidence.
- New closed flag `lens_disagreement` (lenses point different ways, or one lens's claims contradict another's). It is recorded in the review and the campaign decision and shown in the app; it does **not** reject. Only `brief_conflict` (lens outputs clearly contradict a stated priority) rejects, as now. A priority no lens speaks to stays an `evidence_gap` (non-rejecting).
- Leave room for a later macro-context input (no code for it now).

Design: design/core/review.md (Assessment brief and post-panel review), design/finance/lenses.md (Post-panel reviewer), design/core/campaigns.md (Acceptance; read only).

Gate: pilot 2 of the live run (runs/live_full.yaml, budget cap stays $0.20) waits on this task. Do not run pilot 2.

## Decisions taken in planning (coordinator)

- `lens_disagreement` is generic (a panel of lenses can disagree in any domain): it joins the core `DossierReviewer.flag_codes`, next to `brief_conflict` and `evidence_gap`. No finance flag codes.
- Stances: finance configs stop setting `nodes.review.show_stances: false`, so the core default `True` applies. The `show_stances` param and its anchoring-guard test stay in lensgraph.
- "Recorded in the campaign decision": a review that passes with non-rejecting flags gets a pass decision whose reason lists them (`no rejecting flags; lens_disagreement: <text>`), instead of only "no rejecting flags". Rejection behaviour is unchanged.
- App: `ReviewCard` already renders every review flag and the verdict strip counts them, so no UI source change is expected. If the company page needs a change to show `lens_disagreement`, stop and `ask` (UI is out of Files).

## Files

- Modify: `packages/lensgraph/src/lensgraph/review.py` (`flag_codes` adds `lens_disagreement`; docstrings: evidence inputs become "context inputs"; `REVIEW_CITE_RULE` wording only if it mentions evidence in a way that is now wrong, keep it generic)
- Modify: `packages/lensgraph/src/lensgraph/campaign/loop.py` (`_review`: pass reason lists non-rejecting flags)
- Modify: `packages/lensgraph/src/lensgraph/campaign/models.py` (`ReviewRule.evidence` docstring: context inputs)
- Modify: `packages/lensgraph/src/lensgraph/panel.py` (`Panel.reviewer_evidence` comment/docstring only)
- Modify: `packages/alpha_nodes/src/alpha_nodes/review.py` (docstring: compares lens outputs with each other and the brief; no evidence nodes in finance runs)
- Modify: `packages/alpha_nodes/src/alpha_nodes/prompts/reviewer.md.j2` (rewrite, see Steps)
- Modify: `runs/live_full.yaml`, `runs/m8_demo.yaml` (drop `evidence:` from `campaign.review`, drop `nodes.review.show_stances: false`, fix header comments that mention reviewer evidence)
- Modify: `runs/debug_review.yaml` (drop `reviewer_evidence` and `show_stances: false`; switch the brief to live_full's brief and the panel lenses to live_full's final-stage lenses `price_behaviour`, `momentum_context`, `quality_value`; candidates = 4-5 of pilot 1's accepted names, see Step 6; copy live_full's `sources` and `nodes` blocks (minus `review.show_stances`) so the lens verdicts are memo hits)
- Modify: `runs/m7_universe.yaml` (drop `nodes.review.show_stances: false`)
- Test: `packages/lensgraph/tests/test_review.py`, `packages/lensgraph/tests/test_campaign_loop.py`, `packages/alpha_nodes/tests/test_finance_reviewer.py`, `packages/alpha_nodes/tests/test_m7_e2e.py` (its `show_stances` assertion), `packages/alpha_nodes/tests/m7_replay.py` only if the prompt change breaks it
- Modify docs: `documentation/design/core/review.md`, `documentation/design/finance/lenses.md` (Post-panel reviewer section only), `documentation/design/finance/universe.md` (only the sentence on the reviewer, if it mentions evidence or hidden stances)
- Create: `documentation/research/live-run-pilots.md` (live run note: pilot 1 reviewer findings from this description, then this task's before/after live check; later pilots append here). Add it to `documentation/research/README.md`'s list.

Not in Files (other tasks in flight): `lensgraph/ai.py`, `lensgraph/llm.py`, executor, `cost.py` (TASK-192); `design/core/ai-nodes.md`, `design/core/nodes.md`, `design/core/campaigns.md`; any `packages/alpha-nodes-ui` file.

## Interfaces

Consumes (unchanged): `DossierReviewer`, `render_review_context(dossier, *, show_stances=True, evidence=None, ...)`, `review_citables`, `ReviewRule(reviewer, reject_on_flags, evidence=[])`, `Decision(outcome, rule, reason)`.

Produces:
```python
# lensgraph/review.py
class DossierReviewer(Node):
    flag_codes: ClassVar[frozenset[str]] = frozenset({"brief_conflict", "evidence_gap", "lens_disagreement"})
```
`reject_on_flags: [lens_disagreement]` stays a valid config (it is a flag code), but no shipped config uses it.

## Steps

1. Read review.md, lenses.md (Post-panel reviewer), `lensgraph/review.py`, `alpha_nodes/review.py`, the prompt, `campaign/loop.py::_review`, and the dumped reviewer prompts of pilot 1 if any exist in the main checkout (read only).
2. Tests first (lensgraph, toy reviewer, `FunctionModel`):
   - `test_lens_disagreement_is_a_core_flag_code`: a review answer with `lens_disagreement` passes the guard rail; an unknown code is still retried.
   - In `test_campaign_loop.py`: a review raising only `lens_disagreement` (toy reviewer) passes the candidate, and the pass decision's reason names `lens_disagreement` and its text; `brief_conflict` still rejects; `reject_on_flags: [lens_disagreement]` is accepted at setup (it is a flag code).
   - Existing evidence-input tests stay green unchanged (mechanism kept).
3. Tests first (finance, `test_finance_reviewer.py`): the rendered system prompt names all three codes and states that `lens_disagreement` is for lenses that point different ways or contradict each other; it has no evidence-value instructions; `runs/live_full.yaml`, `m8_demo.yaml`, `debug_review.yaml` have no reviewer evidence and no `show_stances: false`; the user message of a finance review built from those configs contains lens stances and convictions (`render_review_context` with the default). Replace the old assertions that pinned evidence and hidden stances.
4. Rewrite `prompts/reviewer.md.j2` (instructions only; field meanings stay in glossary entries; no investor or source names; no persona). It must say:
   - The job: compare the lenses' outputs with each other and with the brief. Each lens's stance, conviction, claims and flags are shown; the reviewer gives no stance or score and does not re-score or overrule a lens.
   - `summary`: where the lenses agree, where they differ, and how that bears on the brief.
   - `fit`: per brief priority, which lens claims or flags bear on it (cite them), and whether lenses agree on it. A lens whose subject is not a stated priority (e.g. price behaviour) is still compared with the others, not dismissed.
   - `gaps` + `evidence_gap`: a priority no lens speaks to.
   - `lens_disagreement`: lenses point different ways, or a claim of one lens contradicts a claim of another; cite the claims or verdicts on both sides. It is a note, not a rejection.
   - `brief_conflict`: only when cited lens claims or flags clearly contradict a stated priority; not for a weak or mixed fit, and not for disagreement alone.
   - Never compute new numbers; quote claims as written. Keep the `{% if brief %}` branches and the flag-code line.
   - Leave a clearly marked place (a Jinja `{% if context %}` block is NOT needed now; a one-line comment in the template is enough) where a later macro-context input would be described.
5. Configs and code per Files; docstrings per CLAUDE.md. Update docs:
   - review.md: `lens_disagreement` in the closed list (non-rejecting by default; acts only through `reject_on_flags`); the anchoring note now says stances are shown on purpose when the job is comparison, and hidden (`show_stances=False`) only for an independent fit re-judgement; rename "Evidence nodes" to "Context inputs" and say they are for run-level context such as later macro signals, not raw candidate data (finance uses none).
   - lenses.md, Post-panel reviewer: the new job, stances shown, no evidence nodes (state the TASK-120 reversal and why, citing the pilot 1 numbers in one line and linking the research note), the three flags and which one rejects.
6. Live check (small, `dev` profile, the worktree's `.env`; about a cent per review). Find pilot 1's accepted names from the campaign's stored decisions (`uv run lensgraph campaign-report campaign-0610b8f7bf94 --store <main checkout>/.lensgraph`, read only; the worktree's clone of the store has them too). Put 4-5 of them, including at least one where price_behaviour and quality_value pointed different ways if any, in `runs/debug_review.yaml`. Run `uv run lensgraph run runs/debug_review.yaml --dump-prompts <scratch dir> --invalidate review` (lens verdicts should be memo hits in the worktree clone; say if they were not and what it cost). Record in the research note: cites of verdict/claim ids vs other ids, the flags raised, whether the summaries compare lenses, and one short excerpt. If a review fails the guard rail, report the rejection text; do not loosen guard rails.
7. Full run (`uv run pytest -m ""`), ruff, pyright.

## Out of scope

Pilot 2 itself; TASK-194 (share-count fallback) and any dilution data for the reviewer; macro-context inputs; a `refer` outcome; changing which flags reject in shipped configs (only `brief_conflict`); UI source changes; the AI-call failure handling (TASK-192).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 DossierReviewer.flag_codes includes lens_disagreement; a review raising only it passes the campaign review and the pass decision's reason names it (tests)
- [x] #2 brief_conflict still rejects; evidence_gap and lens_disagreement never reject in shipped configs (tests)
- [x] #3 runs/live_full.yaml, m8_demo.yaml and debug_review.yaml have no reviewer evidence; no finance config sets nodes.review.show_stances false; the finance reviewer's user message shows each lens's stance and conviction (tests)
- [x] #4 prompts/reviewer.md.j2 asks for comparison of lens outputs with each other and the brief, defines lens_disagreement and brief_conflict as specified, and has no evidence-value instructions (test on the rendered prompt)
- [x] #5 The generic evidence mechanism is kept with its tests green; design/core/review.md describes it as context inputs for later macro signals
- [x] #6 design/core/review.md and design/finance/lenses.md (Post-panel reviewer) describe the redesign, the stance-anchoring rationale and the TASK-120 reversal
- [x] #7 documentation/research/live-run-pilots.md records pilot 1's reviewer findings and the live check on 4-5 pilot 1 accepted names (cite mix, flags, an excerpt)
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
Planned 2026-12-11 (coordinator). Wave: 193, 191, 192 in parallel (WIP cap 3; disjoint code files); 190 after 192 (both edit lensgraph/ai.py). Doc overlap: design/finance/lenses.md is edited by 191 (Peer ranking), 193 (Post-panel reviewer), 190 (Fundamental peer ranking, Lens use): disjoint sections, rebased at converge. Landing: 193 and 191 before pilot 2 (193 gates it; budget cap stays $0.20); 192 and 190 converge after pilot 2, since both invalidate every cached AI lens verdict.

Worker: dispatch ctx_dcb9175ab8e1, worktree task-193

round 1 sent: 1 finding (head 6a02b64)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-193 review summary

Worker summary: The dossier reviewer now compares lens outputs with each other and with the brief. It reads no raw evidence.
- Finance run configs drop reviewer evidence and show stances/convictions.
- The prompt is rewritten around comparison.
- New core flag lens_disagreement is recorded but doesn't reject. Only brief_conflict rejects in the finance configs.
- The pass reason lists the non-rejecting flags.
- The evidence mechanism stays generic as "context inputs".
- Docs: design/core/review.md and design/finance/lenses.md (Post-panel reviewer, TASK-120 reversal, stance-anchoring note).
- Research note: documentation/research/live-run-pilots.md (indexed).

Live check (5 pilot 1 names) cost about $0.041 in all; the 5 reviews were $0.0049 of that.
- 60 cites, all verdict/claim/flag ids, none of raw evidence. Pilot 1 had 145 of 250 citing raw evidence.
- Flags: lens_disagreement 4/5, evidence_gap 5/5, brief_conflict 0.

Checks: pytest -m '' 2590 passed; ruff clean; pyright 0 errors.
Rounds: 2.
- Round 1: one finding. Core docstrings said "a later macro signal", a finance concept in lensgraph.
- Round 2: fixed in review.py, panel.py, campaign/models.py and review.md.

Open points (rulings to check):
- Pass decision reason is 'no rejecting flags; <code>: <text>; ...' when there are non-rejecting flags.
- debug_review.yaml adds momentum_context to the final-stage lens set to match live_full stage 0.
- Test helper campaign_helpers._services gained an optional flagged_payload param. That file is outside the task's Files; the change is test-only and accepted.
- The model also raises within-lens contradictions as lens_disagreement, a slight stretch of the definition. This is noted in the research note; the prompt is unchanged.
- Pilot 2 has not been run. It waits on this task landing.

Landed 08246c0..08246c0 on main
<!-- SECTION:FINAL_SUMMARY:END -->
