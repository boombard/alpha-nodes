---
id: TASK-190
title: >-
  Render fundamental sector ranks beside their levels in the quality_value
  prompt
status: Done
assignee: []
created_date: '2026-12-11T04:27:18Z'
updated_date: '2026-12-11T06:47:03Z'
labels:
  - peer-ranking
  - ai
dependencies:
  - TASK-192
priority: low
ordinal: 186000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Prompt dump from the live run (2026-12-11, 10 names): the ten M15 sector ranks reach quality_value, but each is rendered as 9 separate blocks (~70 lines: field, fallback, note, peer_count, peer_set, percentile, quartile...) sorted alphabetically away from the level it ranks. The design rule is "the prompt reads each level beside its sector rank" (design/finance/lenses.md, Fundamental peer ranking, Lens use). Effect: only 19 of 198 claims across 30 calls mention a rank, peer or sector; most claims restate levels only. The blocks also cost tokens (user message ~11k chars).

Task: render the ranks compactly beside their levels (one table: field | value | sector percentile | quartile | peers | peer set or note), keep each rank citable, check the token saving and the share of claims that use ranks in a small live check (compare before/after on the same 10 names). Ranks still do not move the stance by themselves (yield ranks never).

Optional (user, 2026-12-11): lowest priority of the live-run tasks. It changes quality_value's prompt, so it invalidates cached quality_value verdicts: like TASK-192 it **lands after pilot 2**.

Design: design/finance/lenses.md (Fundamental peer ranking (M15), Lens use; quality_value), design/core/ai-nodes.md (Context assembly, Rendering), design/core/glossary-units.md (Units; read only).

## Decisions taken in planning (coordinator)

- lensgraph gets one generic hook, no finance concept: `AINode.render_inputs(inputs, depth_notes)` builds the user message (default: today's `render_context` call, unchanged output). `QualityValue` overrides it: the ten `<field>_rank` inputs leave the generic per-field blocks and are rendered as one `### Sector ranks` table placed right after the level inputs' blocks.
- Citable ids do not change (they come from `citable_ids`, not the renderer). Each table row shows the ids to cite: the level id (`<source>.<field>`, from `FUNDAMENTAL_FIELD_SOURCES`) and the rank id `<field>_rank`. The node-level id `<field>_rank` is enough to cite a rank; the per-field rank ids (`<field>_rank.percentile`, ...) stay valid but are not printed. Check `CITE_RULE`/`_cite_hint` still give a correct hint for a cite such as `op_margin_mean_rank.percentile` (it is valid, so no hint is needed) and for an invented suffix.
- Values in the table use the bound units (percent for percentile, counts as integers), as the blocks did. An unavailable rank input (`Absent`, failed peer node) is one row saying `NOT AVAILABLE (<reason>)` and is not citable, as now.
- `revenue_cagr_3y`'s level comes from `fundamental_trend`, which is not a quality_value input: its row shows the rank only, with level "not an input". Do not add the input.
- The prompt template's long "Sector ranks" bullet is shortened to point at the table; meanings stay in the glossary entries (no new fields, so no new entries).

## Files

- Modify: `packages/lensgraph/src/lensgraph/ai.py` (`AINode.render_inputs` hook; `assess` calls it)
- Modify: `packages/alpha_nodes/src/alpha_nodes/lenses/quality_value.py` (override, table builder; docstrings)
- Modify: `packages/alpha_nodes/src/alpha_nodes/prompts/quality_value.md.j2` (Sector ranks bullet)
- Test: `packages/lensgraph/tests/test_ai_lens.py` (hook default = previous output byte for byte; an override is used and its output is what the model sees), `packages/alpha_nodes/tests/test_quality_value_lens.py` (table rows, order after the levels, ids printed, NOT AVAILABLE row, no `### [<field>_rank.percentile]` blocks left, a valid rank cite passes the guard rail)
- Modify docs: `documentation/design/core/ai-nodes.md` (Context assembly: the hook), `documentation/design/finance/lenses.md` (Fundamental peer ranking, Lens use: the table), `documentation/research/fundamental-peer-ranks-m7.md` (new section: the before/after live check)

Not in Files: `lensgraph/context.py` (reuse its helpers, e.g. unit formatting, without changing them; if a helper must become public, `ask`), the buffett_persona variant template (leave it; its ranks render through the same override), `lensgraph/review.py`.

## Interfaces

```python
# lensgraph/ai.py
class AINode(LensNode):
    def render_inputs(self, inputs: Mapping[str, Any], depth_notes: Mapping[str, str]) -> str:
        """The user message: the lens's inputs as citable evidence. Default: `render_context` with the bound units and frame indexes."""
```
Consumes: `FUNDAMENTAL_PEER_FIELDS`, `FUNDAMENTAL_FIELD_SOURCES`, `PeerRankResult` (alpha_nodes.peers), `format_value` / bound units.

## Dependencies and sequencing

Depends on TASK-192 (both edit `lensgraph/ai.py`; start from 192's tree). `design/finance/lenses.md` is also edited by TASK-191 (Peer ranking, Memoization and cost) and TASK-193 (Post-panel reviewer); this task touches only Fundamental peer ranking, Lens use, so the hunks are disjoint and converge rebases them.

## Steps

1. Read lenses.md (Fundamental peer ranking, Lens use), ai-nodes.md (Context assembly, Rendering), `AINode.assess`, `render_context` and `_blocks`, `QualityValue`, its prompt, and one dumped quality_value user message if the main checkout has one.
2. Tests first, per Files.
3. Implement the hook (no behaviour change by default), then the override and template edit.
4. Live check (`dev` profile, worktree `.env`; ~20 quality_value calls, a few cents): pick 10 names that have ranks (from pilot 1, campaign-0610b8f7bf94, via `lensgraph campaign-report ... --store <worktree>/.lensgraph`), write a throwaway run config in the scratch dir (live_full's `sources`, `brief`-free panel `[quality_value]`, live_full's `nodes` peer screens), and run it twice with `--dump-prompts` and `--invalidate quality_value`: once on `main`'s code (before; e.g. `git stash` or a second checkout of the base commit) and once on this branch. Report per run: mean user-message chars, mean input tokens, failed calls, and the share of claims that cite a `*_rank` id or mention rank/peer/sector. Record both in the research note; no threshold is required to pass, but say if the share did not rise.
5. Docs; full run (`uv run pytest -m ""`), ruff, pyright.

## Out of scope

Rank-based flags or stance rules; adding `fundamental_trend` as an input; price peer ranks (M10) in other lenses; changing `render_context` for other lenses; the quality_value prompt beyond the ranks bullet.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 AINode.render_inputs exists; its default output equals the previous render_context output (test)
- [x] #2 quality_value renders the ten sector ranks as one table after the level blocks, each row printing the level id and the rank id; no per-field rank blocks remain; an unavailable rank shows NOT AVAILABLE (tests)
- [x] #3 Citable ids are unchanged and a rank cite passes the guard rail (test)
- [x] #4 Before/after live check on 10 ranked names recorded in documentation/research/fundamental-peer-ranks-m7.md: user-message chars, input tokens, failures, share of claims using ranks
- [x] #5 design/core/ai-nodes.md (Context assembly) and design/finance/lenses.md (Lens use) updated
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

Worker: dispatch ctx_e06ade2464b5, worktree task-190
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-190 review summary (stacked on TASK-192)

Worker summary:
- New generic hook AINode.render_inputs in lensgraph/ai.py. Its default equals render_context.
- quality_value overrides the hook to render fundamental sector ranks as one '### Sector ranks' table after the level blocks:
  - Each row has both cite ids.
  - An unavailable rank shows as a NOT AVAILABLE row, not citable.
  - Depth notes follow the table.
- Citable ids and citation validation are unchanged.
- The default prompt's Sector ranks bullet points at the table.
- Docs: design/core/ai-nodes.md (Context assembly), design/finance/lenses.md (Lens use). Research note: fundamental-peer-ranks-m7.md, with a before/after live check.

Live check: 10 pilot 1 names, dev/Haiku, one sample each, so weak evidence. Total cost about $0.05.
- User message 10,883 -> 8,536 chars (-22%).
- Mean input tokens per call 18.2k -> 13.7k.
- Failed calls 0 -> 0.
- Claims citing a *_rank id 0/48 -> 15/50.

Checks: pytest -m '' 2597 passed; ruff clean; pyright 0 errors.
Rounds: 1. Verdict: NO FINDINGS.
- The hook stays generic.
- Cache invalidation holds, because the node hashes its MRO source.
- Prompt neutrality kept.

Open points (rulings to check):
- Rank rows print only the node-level ids (level id + <field>_rank). Per-field rank ids stay valid but are not printed.
- The buffett_persona template is untouched, so it still lists the ten input names. test_prompt_reads_ranks_as_position_not_grade checks the names only for the persona variant.
- revenue_cagr_3y shows 'not an input' in its row, as planned.
- This invalidates cached quality_value verdicts, so land after pilot 2 together with TASK-192.

Landed bd461c4..bd461c4 on main
<!-- SECTION:FINAL_SUMMARY:END -->
