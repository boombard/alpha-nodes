---
id: TASK-150
title: Signal lab multiple-testing tiers and top-excess t in the summary
status: Done
assignee: []
created_date: '2026-12-09T00:23:26Z'
updated_date: '2026-12-09T04:00:57Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-149
references:
  - documentation/research/signal-lab-inference.md
type: feature
ordinal: 146000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add a multiple-testing bar to the signal lab report, and show the top-excess t in the summary (TASK-146 plan; research note documentation/research/signal-lab-inference.md, section 3 Q3 and section 7 items 5 and 6).

**Decision (user, 2026-12-09): two tiers.** A full lab run prints hundreds of t-statistics, so t = 2 means little on its own. Every report states the number of tests and marks each one:
- **Family size `N`:** the number of defined EWC p-values (`p_ewc` not None) in the report: for every `MetricRow` (all rankings and periods) its IC, spread and top excess, plus every profile point's IC (TASK-149). Every test the run made counts. Bonferroni over correlated tests is an upper bound, and the header says so.
- **Tiers, judged on `p_ewc`:**
  - `strong` (marker `**`): `p < min(0.05 / N, P_T3)`, which clears Bonferroni at 5 % family-wise and t 3
  - `t3` (marker `*`): `p < P_T3 = 2 * norm.sf(3)`, about 0.0027. This is the Harvey-Liu-Zhu (2016) bar for a new factor, as quoted by Hou-Xue-Zhang (2017)
  - `exploratory` (no marker): everything else, including undefined p
- The marker follows the t in each cell, e.g. `0.031 (4.12)**`.
- **Header**, after the formation line:
  `multiple testing: N tests; ** = Bonferroni 5 % (p < X, about |z| Y; an upper bound, the tests are correlated) and t 3; * = t 3 (p < 0.0027); unmarked = exploratory`
  X is `0.05 / N` and Y its two-sided normal equivalent, both printed with 3 significant digits.
- **Item 6:** the per-market summary block (TASK-143) gains `<period> top excess % (EWC t)` after the spread for every period. The long-only view (top bucket against the cross-section mean) is the measure the user's account trades. The `disagree` flag stays IC against spread.

## Interfaces
Consumes: `LabReport`, `MetricRow`, `ProfileRow`, `TStats` (TASK-148, TASK-149).
Produces, in `evaluation.report`:
- `P_T3: float` (computed from scipy, not typed in)
- `Tier = Literal["strong", "t3", "exploratory"]`
- `family_size(report: LabReport) -> int`
- `tier(p: float | None, family: int) -> Tier`
- `render_text(report)`: same signature. `_with_t` gains the family size so it can add the marker.
No model changes.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/report.py`
  - `packages/alpha_nodes/tests/evaluation/test_report.py`
  - `documentation/design/finance/evaluation.md` (Signal lab: a *Multiple testing* convention bullet; Running it: the header line, markers and the summary's top-excess column)

## Steps
- [ ] Write the failing tests:
  - `test_family_size_counts_defined_ewc_p` (rows x 3 statistics plus profile points; None p not counted)
  - `test_tier_boundaries`: parametrised, including a small family where `0.05 / N > P_T3`, so `strong` needs `P_T3`
  - `test_tier_none_is_exploratory`
  - `test_header_states_family_and_bars`
  - `test_cells_carry_markers` (signal table, summary and profile cells)
  - `test_summary_has_top_excess_per_period`
  - `test_disagree_flag_unchanged_by_top_excess`
- [ ] Implement.
- [ ] design/finance/evaluation.md: the *Multiple testing* bullet (family definition, tiers, sources: Harvey-Liu-Zhu via Hou-Xue-Zhang, the research note) and the report text.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `feat(alpha_nodes): multiple-testing tiers and top-excess t in the lab report (TASK-150)`.
- [ ] `worker_done` with the test output and a rendered report excerpt from a test fixture.

## Out of scope
Per-signal pre-registration (not chosen). Rerunning lab configs or rewriting notes (TASK-151).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 family_size counts every defined EWC p in the report (IC, spread, top excess per row, plus profile points)
- [x] #2 tier marks strong (p < min(0.05/N, P_T3)), t3 (p < P_T3) and exploratory, shown as ** / * / none on every t cell
- [x] #3 The report header states N and both bars; the summary shows top excess % (EWC t) per period
- [x] #4 design/finance/evaluation.md has a Multiple testing convention bullet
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
Worker: dispatch ctx_36d341b7d3fe, worktree task-150

post-review: asked worker to render a small real lab report and check it

round 2 sent: 1 finding (header/docs must note tests counted in N but only in the JSON)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: multiple-testing tiers in the signal lab report. family_size counts the defined EWC p-values over IC, spread and top excess of every row, plus the profile-point ICs. Every t cell (signal table, summary, profile) carries ** (Bonferroni 5 % and t 3), * (t 3 only) or nothing (exploratory). The header states N and both bars, and when some counted tests are not printed it says how many and which (e.g. "720 tests (180 of them sector-ranking profile points, in the JSON only)"). That count uses the same _profile_printed predicate that picks the printed profile tables. The summary gained top excess % (EWC t) per period. design/finance/evaluation.md has a Multiple testing bullet and an updated Running it section.
Commits: 4bbccad, 571a129. Checks (worker): pytest -m '' 2281 passed; ruff and pyright clean.
Rounds: 2. Round 1: no findings. After review, the user asked for a real render: the worker rendered a US-only copy of runs/lab_trend_tr.yaml offline (5 signals, 720 tests). N was correct and the layout was fine, but N did not reconcile with the printed tables (180 sector-ranking profile points were in the JSON only). Round 2 fixed that in the header and design/finance/evaluation.md, with a test for each case; review found no findings.
Verdict: ready to land.
Open points:
- Banded excess is outside the family and the strong bar, but its cell is still marked from the same tier (user: keep).
- For N <= 18 the * tier is empty (0.05/N > P_T3). This is documented.
- The real data had no cell below the t3 bar, so markers were checked only by the unit tests, not on a real render.
- The "(market ranking)" table title is still a literal next to the PRINTED_PROFILE_RANKING constant. Changing the constant would also need a title edit.

Landed 7e0a49e..7e0a49e on main
<!-- SECTION:FINAL_SUMMARY:END -->
