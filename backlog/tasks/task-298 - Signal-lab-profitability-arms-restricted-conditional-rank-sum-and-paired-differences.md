---
id: TASK-298
title: >-
  Signal lab: profitability arms (restricted, conditional, rank-sum) and paired
  differences
status: Done
assignee: []
created_date: '2026-12-22T09:43:27Z'
updated_date: '2026-12-23T05:31:01Z'
labels:
  - research
  - valuation
  - signal-lab
milestone: m-18
dependencies: []
ordinal: 283000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Why

The lab can only rank a single built-in signal. The value-within-quality run (TASK-289) needs three new
rankings: value among names with a profitability figure, value among the more profitable half, and value and
profitability ranked together. Each is built within the same peers the ranking uses. The run also needs to know whether
one ranking beats another: a paired, per-date difference with a proper t, not two ts eyeballed side by side. This
task adds both to the lab as configuration, so later runs can reuse them for any value and profitability pair.
Plan: `backlog/docs/doc-2 - Value-within-quality-plan.md`.

## Files

- Modify: `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/evaluation/metrics.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/evaluation/run.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/evaluation/report.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/evaluation/__init__.py` (exports)
- Modify: `packages/alpha_nodes/src/alpha_nodes/kernels/cross_section.py`
- Test: `packages/alpha_nodes/tests/test_kernels_cross_section.py`, `packages/alpha_nodes/tests/evaluation/test_models.py`, `packages/alpha_nodes/tests/evaluation/test_metrics.py`, `packages/alpha_nodes/tests/evaluation/test_run.py`, `packages/alpha_nodes/tests/evaluation/test_report.py`
- Modify: `documentation/design/finance/evaluation.md` (Signal lab conventions: arms, differences)
- Modify: `notebooks/signal_lab_guide.py` (a short section: what an arm is, reading a paired difference)

## Interfaces

```python
ArmKind = Literal["restricted", "conditional", "rank_sum"]

class ArmSpec(BaseModel):            # frozen, extra="forbid"
    name: str                        # ^[a-z][a-z0-9_]*$, unique, not a SignalName
    kind: ArmKind
    value: SignalName                # must be in LabSpec.signals
    profitability: SignalName        # must be in LabSpec.signals

class DifferenceSpec(BaseModel):     # a minus b; each a SignalName in signals or an arm name
    a: str
    b: str

LabSpec.arms: list[ArmSpec] = []
LabSpec.differences: list[DifferenceSpec] = []

class DifferenceRow(BaseModel):
    market: str; a: str; b: str; ranking: Ranking; horizon: int; period: str
    ic: TStats; spread: TStats; top_excess: TStats   # per-date a - b, dates where both defined
    spread_net: float | None                         # row a's spread_net - row b's
    top_excess_net: float | None

LabReport.differences: list[DifferenceRow] = []
# MetricRow.signal, ProfileRow.signal, DelistGrid.signal widen from SignalName to str.

# kernels/cross_section.py (numpy, own tests)
def top_share(values, filter, groups, min_group, min_pct=0.5) -> np.ndarray
def rank_mean(a, b, groups, min_group) -> np.ndarray
```

## Steps

1. **Kernels first.** Write failing tests in `test_kernels_cross_section.py`. A missing value or filter is NaN
   in every kernel.
   - `top_share` keeps `values` where the filter's peer percentile is `>= min_pct`, ranked over the names
     holding both, within `groups`. Cover a sector median against a market median, ties, groups below
     `min_group`, and NaNs.
   - `rank_mean` is the mean of the two peer percentiles over the names holding both.

   Implement them on `peer_percentile`, then commit.
2. **Spec validation.** Write failing tests in `test_models.py`. Each of these raises at load time: an arm
   name that clashes with a `SignalName` or another arm, an arm component not in `signals`, and a difference
   operand that is neither a signal nor an arm. Then implement and commit.
3. **Per-ranking arm frames.** In `metrics.py`, build each arm's frame per ranking from its components'
   frames. The peer group is the sector under `sector` ranking and the market under `market` ranking. A
   `restricted` arm is the value where the profitability is present. Let `evaluate_signal` and
   `evaluate_profile` take either one frame or a `Mapping[Ranking, DataFrame]`. Test that a sector-ranked
   conditional arm differs from a market-ranked one on a panel where sector profitability levels differ.
4. **Paired differences.** `evaluate_difference` computes the per-date series of both operands for each ranking,
   horizon and period, then the `tstats` of their difference over the dates where both are defined. Test it on
   a synthetic panel against a hand-computed per-date series, and check that `a - a` gives a mean of 0 with a
   None t.
5. **Run and report.** `evaluate_panel` evaluates the arms after the signals, and `run_lab` fills
   `LabReport.differences`. The text report prints arms in the existing tables and adds a "Differences (a minus
   b)" table: mean, EWC t, p, and the net differences. Difference p-values carry no tier marker and are kept
   out of the automatic family, with a note in the style of `BAND_NOTE`. Commit.
6. **Docs.** evaluation.md: arm kinds, the peer-group rule, the `>= 0.5` threshold, and paired differences.
   Add the guide section. Run the guide's static test.
7. **Checks.** `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Under sector ranking a conditional arm keeps the top half of each sector by profitability, not of the market (kernel and metrics tests).
- [x] #2 A difference of a series with itself has mean 0, and a known synthetic difference reproduces the hand-computed mean and t (metrics tests).
- [x] #3 A lab config with a misspelt arm component or difference operand fails at load with a clear error (models tests).
- [x] #4 The text report shows each arm beside the plain signals and a differences table without tier markers (report test).
- [x] #5 A run spec without arms produces the same report as before (existing run and report tests unchanged).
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
- [x] #9 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason
- [x] #10 documentation/design and the signal lab guide updated in the same change
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_b392acaf12bd, worktree task-298
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-298: Signal lab profitability arms and paired differences.

Worker summary: LabSpec gains `arms` (restricted, conditional, rank_sum) and `differences` (pairs of signals or arms). New numpy kernels `top_share` and `rank_mean` live in kernels/cross_section.py, with `metrics.arm_frames` as the pandas adapter. Arms print beside the plain signals. Differences get a per-market section after all the markets and carry no tier markers. All 5 ACs are met. Checks: pytest -m "" 3626 passed, 3 skipped; ruff and pyright clean.

Rounds: 1 (the reviewer found nothing).
Verdict: ready for human review.

Open points (rulings the task didn't dictate):
- Arms count in the multiple-testing family like signals. Differences are excluded and the report says so (DIFFERENCE_NOTE). TASK-289's pre-registration depends on this.
- `evaluate_panel` keeps its 2-tuple return. The new `run.evaluate_differences` recomputes the operand signals, so they are computed twice; this costs time only.
- The guide section is an unnumbered "Arms and paired differences" subsection before section 12, because test_guide_notebooks_static.py requires sections 1-12 exactly.
- The `restricted` arm is identical under both rankings, since no peer rank is involved.
- `top_share` has a parameter named `filter`, which shadows a builtin; the task's interface fixed the name.
- Outside the Files list: kernels/__init__.py exports the two new kernels.

Landed cd70a911..cd70a911 on main
<!-- SECTION:FINAL_SUMMARY:END -->
