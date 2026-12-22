---
id: TASK-291
title: >-
  Abstention kinds: a not-applicable lens leaves W_max and passes the lens gate
  (lensgraph core)
status: Done
assignee: []
created_date: '2026-12-22T02:14:24Z'
updated_date: '2026-12-22T08:50:55Z'
labels:
  - design
  - core
milestone: m-18
dependencies: []
ordinal: 276000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Why

Today every abstaining lens counts in the evidence-share denominator (`W_max`), and a lens gate set
to reject abstentions drops the name. Two different situations are treated the same way. In one,
the lens does not apply to the candidate at all (a fundamentals lens on a bank). In the other, the
lens should apply but lacked data. In campaign-63cadca9b6cd the gate dropped 64 of 532 names this
way (research/blend-gate-diagnostics.md, sections 3 and 6).

User rulings (2026-12-22): **split by kind**. A not-applicable abstention is ignored by the gate,
and its lens leaves `W_max`, so the name is judged on the lenses that do apply. A missing-data
abstention is still rejected by a gate that rejects abstentions, and still counts in `W_max`, so
the guard rail "no fundamentals, no book" stays. The kind is recorded as a **field on the abstained
verdict**, not as a new status. **No retune** of the evidence floor or the gate threshold.

This task builds the generic mechanism in lensgraph (no finance concepts) and updates the core
design. The finance lens fix and the measurement are the next part.

## Files

- Modify: `packages/lensgraph/src/lensgraph/verdict.py`
- Modify: `packages/lensgraph/src/lensgraph/lens.py`
- Modify: `packages/lensgraph/src/lensgraph/aggregate.py`
- Modify: `packages/lensgraph/src/lensgraph/campaign/policies.py`
- Modify: `documentation/design/core/verdicts.md`
- Modify: `documentation/design/core/campaigns.md`
- Test: `packages/lensgraph/tests/test_verdict.py`
- Test: `packages/lensgraph/tests/test_lens.py`
- Test: `packages/lensgraph/tests/test_aggregate.py`
- Test: `packages/lensgraph/tests/test_campaign_policies.py`

## Interfaces

- Produces: `AbstainKind = Literal["not_applicable", "missing_data"]` in `lensgraph.verdict`.
- Produces: `LensVerdict.abstain_kind: AbstainKind | None = None`. An `abstained` verdict with no
  kind validates as `"missing_data"` (so stored verdicts from before this change read as missing
  data). A kind on an `ok` or `failed` verdict is a validation error.
- Produces: `Lens.missing_data(self, inputs: Mapping[str, Any]) -> str | None`, a pre-check hook
  like `not_applicable`: it returns a domain-specific missing-data reason, or None. The default is None.
- Produces: `LensGate.reject_not_applicable: bool = False`. `LensGate.reject_abstained` now applies
  to `missing_data` abstentions only.
- Unchanged: `ShrunkMeanAggregator.combine` signature; `Dossier` fields (`weights` still lists a
  not-applicable lens, at 0).

## Steps

1. **Pin the field with failing tests** in `test_verdict.py`. `test_abstained_without_kind_reads_as_missing_data`
   and `test_kind_on_ok_verdict_rejected` should fail. Then add `AbstainKind` and the field with its
   validator so they pass. Commit.
2. **Set the kind in the lens template** (`Lens.run`). The `not_applicable` hook gives `not_applicable`.
   The new `missing_data` hook runs next, then the unmet critical input or low coverage check; all
   three of these give `missing_data`. An abstention returned by `assess` (an AI model abstaining,
   or a deterministic lens with no components) gives `missing_data`. Tests in `test_lens.py`:
   `test_not_applicable_hook_sets_kind`, `test_missing_data_hook_sets_kind_and_skips_assess`,
   `test_critical_input_abstention_is_missing_data`, `test_assess_abstention_is_missing_data`.
   Write the tests first and watch them fail. Commit.
3. **Drop not-applicable lenses from `W_max`** in `ShrunkMeanAggregator.combine`. `test_aggregate.py`:
   `test_not_applicable_lens_leaves_w_max` (one ok lens plus one not-applicable lens gives the same
   evidence share as the ok lens alone); `test_missing_data_lens_stays_in_w_max`;
   `test_all_not_applicable_gives_no_direction_and_zero_share` (`W_max` 0, so the share is 0.0 and
   the direction is None, with no division error). `VetoAggregator` inherits this; no change. Commit.
4. **Split the gate by kind** in `LensGate.decide`. A missing-data abstention rejects when
   `reject_abstained` is set, with the reason `"<lens> abstained (missing data)"`. A not-applicable
   abstention rejects only when `reject_not_applicable` is set, with the reason `"<lens> not applicable"`;
   otherwise it passes. Tests in `test_campaign_policies.py`:
   `test_lens_gate_passes_not_applicable_by_default`, `test_lens_gate_rejects_missing_data_when_reject_abstained`,
   `test_lens_gate_reject_not_applicable_opt_in`. Commit.
5. **Update the core design** in the same change. In `verdicts.md`, update the `LensVerdict` schema
   block, "Critical inputs and minimum coverage", the `not_applicable` hook text and Aggregation:
   `W_max` sums over every panel lens except not-applicable abstentions, and say why (a lens that
   cannot apply is not missing evidence). In `campaigns.md`, document the `lens_gate` params by
   kind. Cite the 2026-12-22 user ruling.
6. **Full run.** This changes the verdict schema that dossiers hash, so run `uv run pytest -m ""`,
   `uv run ruff check` and `uv run pyright`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A verdict from the `not_applicable` hook has `abstain_kind == "not_applicable"`; one from an unmet critical input, low coverage, the `missing_data` hook or an abstaining `assess` has `"missing_data"` (step 2 tests).
- [x] #2 An abstained verdict stored without a kind loads as `missing_data` (`test_abstained_without_kind_reads_as_missing_data`).
- [x] #3 A dossier with one ok lens and one not-applicable lens has the same `evidence_share` as with the ok lens alone (`test_not_applicable_lens_leaves_w_max`).
- [x] #4 A dossier whose lenses all do not apply has `evidence_share` 0.0 and `direction` None (`test_all_not_applicable_gives_no_direction_and_zero_share`).
- [x] #5 `lens_gate` with `reject_abstained: true` passes a not-applicable abstention and rejects a missing-data one (step 4 tests).
- [x] #6 lensgraph still contains no finance concept (no industry, bank or fundamentals names in the change).
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest -m ""` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run without a reason
- [x] #5 design/core/verdicts.md and design/core/campaigns.md describe the new behaviour
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Refined into a worker spec (6a76e479); plan label removed on handed-off unleash.

Worker: dispatch ctx_314b6d68f4dc, worktree task-291
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## TASK-291 summary

**Worker:** All 6 ACs met with the named tests. The lensgraph changes:
- `AbstainKind` and `LensVerdict.abstain_kind`. An abstained verdict with no kind loads as missing_data, and a kind on an ok or failed verdict is rejected.
- A `Lens.missing_data` hook.
- Not-applicable lenses leave `W_max`. When `W_max` is 0, the share is 0.0 and the direction is None.
- `LensGate.reject_not_applicable` (default off). `reject_abstained` now applies to missing-data abstentions only.
- `verdicts.md` and `campaigns.md` are updated and cite the 2026-12-22 ruling.

Full run: 3598 passed, 3 skipped. Ruff and pyright are clean.

**Rounds:** 1 review round, no findings (the reviewer reran the full suite, ruff and pyright).

**Edits outside Files (coordinator-approved; they follow from the intended change):**
- The UI types were regenerated: `contracts.ts` and a new schema hash.
- `web/app/BUILD_INFO.json` was rebundled.
- In `test_finance_company.py`, the test was renamed to `test_quality_gate_passes_not_applicable_abstained_lens`, because no fixture abstains for missing data.
- `test_finance_table.py`: HSBA.L now goes pass/review/review.
- `test_m7_e2e.py`: the gate rejects SAP.DE and ASML.AS. ASML's reason is "quality_value abstained (missing data)", and HSBA.L is accepted.
- `web/conftest.py`: docstring change only.

**Verdict:** Ready for human review.

**Open points (deferred):**
- Worker ruling: the default kind is applied by a before-validator on dict input, so keyword construction and stored JSON both read as missing_data. When both hooks fire, the not_applicable hook wins. The reviewer accepts both.
- Behaviour change in live configs: banks now pass the quality gate and leave `W_max` in the `runs/*.yaml` configs that use `reject_abstained` (`live_full`, `m8_demo`, `m7_universe`, `mvp`, `mvp_live`). This is intended; TASK-294 measures it.
- Finance docs are now stale until TASK-294 lands, which is in its Files list:
  - `design/finance/lenses.md:86` still calls the momentum abstention not_applicable, but the code now gives missing_data.
  - `design/finance/universe.md:70` still says the stage-1 gate rejects an abstained quality_value.
- Minor: `design/core/ai-nodes.md:118` describes only the `not_applicable` hook. `verdicts.md` is the canonical place, so this is optional.

Landed 855636d0..855636d0 on main
<!-- SECTION:FINAL_SUMMARY:END -->
