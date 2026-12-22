---
id: TASK-294
title: >-
  Abstention kinds in finance: momentum_context's missing 12-1 rank is missing
  data; measure the live effect
status: Done
assignee: []
created_date: '2026-12-22T06:34:35Z'
updated_date: '2026-12-22T09:27:21Z'
labels:
  - design
milestone: m-18
dependencies:
  - TASK-291
ordinal: 279000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Why

TASK-291 makes a not-applicable abstention leave the evidence share and pass the lens gate, while
missing data still rejects. `momentum_context` currently reports a missing 12-1 momentum rank
through the "does not apply" hook. That is missing data, so after TASK-291 those names (AMC.L in
campaign-63cadca9b6cd) would wrongly leave the evidence share and look stronger than they are.
This task moves that check to the missing-data hook.

It also records what the 2026-12-22 rulings change in the live book, without a new LLM call. It
re-applies the new aggregator and gate to the stored dossiers of the last live campaign and counts
which names newly pass: the excluded industries, where `quality_value` does not apply, and
the names judged on `momentum_context` alone. The user ruled that the floor is not retuned now. The
count is the evidence for any later ruling. The live config (`runs/mvp_live.yaml`) is not changed:
`reject_abstained: true` keeps its meaning for missing data.

## Files

- Modify: `packages/alpha_nodes/src/alpha_nodes/lenses/momentum_context.py`
- Modify: `documentation/design/finance/lenses.md`
- Modify: `documentation/design/finance/universe.md`
- Create: `documentation/research/abstention-kinds-replay.md`
- Test: `packages/alpha_nodes/tests/test_momentum_context_lens.py`
- Test: `packages/alpha_nodes/tests/test_quality_value_lens.py`

## Interfaces

- Consumes: `Lens.missing_data(self, inputs: Mapping[str, Any]) -> str | None`,
  `LensVerdict.abstain_kind`, `LensGate.reject_not_applicable` and the not-applicable `W_max` rule
  of `ShrunkMeanAggregator`, all from TASK-291.
- Produces: `MomentumContextLens.missing_data` (replaces its `not_applicable`); same reason text as today.

## Steps

1. **Pin the kind with a failing test.** `test_missing_momentum_rank_abstains_as_missing_data`: a
   12-1 rank with no percentile gives an abstained verdict with `abstain_kind == "missing_data"`, the
   rank's note as `error`, and no model call (`TestModel`/`FunctionModel`). Watch it fail.
2. **Move the check** from `not_applicable` to `missing_data` in `MomentumContextLens`, and update its
   docstring. Check `quality_value`: its industry exclusion stays in `not_applicable`, and its missing
   `annual_fundamentals` stays a critical input (missing data). Run the quick suite. Commit.
3. **Update the finance design.** In `lenses.md`, describe the two kinds for `quality_value` and
   `momentum_context`. In `universe.md`, state the gate rule in force for the live configs: an
   excluded-industry name passes the `quality_value` gate and is judged on the remaining lenses; a
   name without fundamentals is still rejected. Add the floor ruling: no retune (user, 2026-12-22).
4. **Replay the last live campaign offline** (`campaign-63cadca9b6cd`, with the repeat
   `campaign-9b692f76a07c` as a check). Read the stored stage-2 dossiers from the run index as in
   research/blend-gate-diagnostics.md, section 8. Infer each abstention's kind from its reason
   string ("not applicable to industry" is not applicable; everything else, including
   `momentum_context`'s note, is missing data). Then re-apply `ShrunkMeanAggregator.combine`, the
   live `lens_gate` and `evidence_floor`. No LLM call and no network beyond the local Postgres.
5. **Write the note** `documentation/research/abstention-kinds-replay.md`: the gate and floor
   outcomes before and after by abstention kind; each newly passing name with its industry,
   momentum stance and evidence share; and how many pass on `momentum_context` alone. Include the
   script and the run ids. Commit.
6. **Full run**: `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A candidate with no 12-1 percentile gets a `momentum_context` verdict that is abstained with `abstain_kind == "missing_data"`, and no model is called (`test_missing_momentum_rank_abstains_as_missing_data`).
- [x] #2 A bank-industry candidate still gets a `quality_value` abstention with `abstain_kind == "not_applicable"` (the existing not-applicable test in `test_quality_value_lens.py`, extended to assert the kind).
- [x] #3 The research note lists, for campaign-63cadca9b6cd, the names that newly pass the gate and floor, and how many of them rest on `momentum_context` alone.
- [x] #4 `runs/mvp_live.yaml` and `runs/mvp.yaml` are unchanged.
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
- [x] #6 `uv run pytest -m ""` passes (whole workspace)
- [x] #7 `uv run ruff check` and `uv run pyright` are clean
- [x] #8 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #9 design/finance/lenses.md and universe.md updated; the measurement is in documentation/research/
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Refined spec; plan label removed on user approval 2026-12-22 to chain after TASK-291.

Worker: dispatch ctx_eac15172c9ad, worktree task-294

round 1 sent: 2 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## TASK-294 summary

**Worker:** All 4 ACs are met.
- When `momentum_context` has no 12-1 rank, it now abstains through the `missing_data` hook, with no model call. The kind is `missing_data`, and it still counts in the evidence share.
- The `quality_value` tests pin both kinds: an excluded industry is `not_applicable`, and a name without fundamentals is `missing_data`.
- `lenses.md` has a new "Abstention kinds" bullet. `universe.md` has a new "Gate rule in force" bullet, which records the 2026-12-22 ruling not to retune the floor.
- The research note `abstention-kinds-replay.md` holds the replay of the last live campaigns. It quotes the replay script, which was kept in /tmp, outside the repo.
- `runs/mvp_live.yaml` and `runs/mvp.yaml` are unchanged.

Checks: the full run gave 3598 passed and 3 skipped. Ruff and pyright are clean.

**Rounds:** 2. Round 1 found 2 wording issues: `universe.md:70` still said the gate rejects an abstained quality_value, and the `momentum_context` docstring said the gate rejects it unconditionally. Both are fixed. The task was then restacked onto main after TASK-291 landed.

**Verdict:** ready for human review.

**Replay result (campaign-63cadca9b6cd, 532 stage-2 names):**
- Gate passes rise from 68 to 129. All 61 newly passing names are excluded-industry names (37 banks and 24 insurers).
- Accepted names rise from 67 to 116 (+49).
- The repeat campaign-9b692f76a07c gives gate passes 65 → 119 and accepted 65 → 113.
- The 3 names without fundamentals are still rejected. AMC.L, which has no 12-1 rank, passes the gate and is rejected at the floor (share 0.344).

**Open points:**
- **Ruling for later:** all 49 newly accepted financials are accepted on `momentum_context` alone, with share 0.50 or 0.75 and stance +1. So the 0.45 floor never binds for them. For financials, acceptance becomes "momentum is positive", and no lens sees their fundamentals. This follows from the 2026-12-22 no-retune ruling. The options are to keep it, retune the floor, or require a second lens for not-applicable names. The research note is the evidence.
- The worker did not watch the new test fail before changing the code. This is low risk: it asserts a kind the old code could not give.
- The replay infers abstention kinds from the reason text, and this limit is disclosed in the note.
- Optional doc touch: `design/core/ai-nodes.md:118` does not mention the `missing_data` hook. It is not wrong, and `verdicts.md` is the canonical place.

Landed 7ee8e790..7ee8e790 on main
<!-- SECTION:FINAL_SUMMARY:END -->
