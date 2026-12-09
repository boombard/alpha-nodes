---
id: TASK-160
title: Delisting sensitivity grid in the signal lab report
status: Done
assignee: []
created_date: '2026-12-09T02:22:39Z'
updated_date: '2026-12-09T06:44:18Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-159
  - TASK-142
  - TASK-149
  - TASK-150
references:
  - documentation/research/signal-lab-survivorship.md
  - documentation/design/finance/evaluation.md
type: feature
ordinal: 156000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add a delisting sensitivity grid to the signal lab report. For each signal and horizon it prints how large the missing-delisting effect would have to be to move the result. This is a free bound on survivorship bias. User decision 2026-12-09: no paid data, so this is one of the two planned workarounds.

**The spec is section 7 item 4 of documentation/research/signal-lab-survivorship.md (TASK-145).** It was checked against the full papers (Shumway 1997, Shumway and Warther 1999, Eisdorfer 2008). Implement it as written. In short:
- **Formula.** For each bucket b in {bottom quartile, top quartile, universe} and each horizon h: `delta_b = share_b(h) x (R_hp,b - m_b)`.
  - `m_b` is the survivors' mean forward return over h, which the lab already computes.
  - `R_hp = (1 + drift)(1 + terminal) - 1`, with zero return after delisting.
  - The restored mean is `m_b + delta_b`.
- **Spread change.** Report the bottom side alone, `-delta_bottom`, as the headline. The top side is shown in the top rows.
- **Top-excess change.** `delta_top - delta_universe`, with the pairing rule in the note.
- **Terminal returns.**
  - Failures: -30%, -55%, -100%.
  - Mergers: +1.94% (NYSE/AMEX) and +2.31% (Nasdaq).
- **Drift.** Four points, `k` in {0, 1/3, 2/3, 1}, times a cap.
  - `cap_fail(h) = -63% x min(h, 24)/24`.
  - `cap_merge(h) = +47% x min(h, 24)/24`.
- **Shares per bucket.** Anchors from Eisdorfer Table 2:
  - bottom: 11.1% at h=6, 20.0% at h=12;
  - top: 8.4% and 11.2%;
  - universe: 3.3% and 6.6%.

  Interpolate linearly through (0, 0) and between the anchors, and use `anchor_12 x h/12` beyond 12. The low cases are per year, scaled by h/12: 0.5%, 1.2% and 5.6%. The top bucket gets only the anchor and 0.5%.
- **Row sets per h.** Each grid cell is one return value combined with one share:

  | Row set | Return values | Shares | Cells |
  |---|---|---|---|
  | Bottom (failures only) | 12 | 4 | 48 |
  | Top, merger-only | 8 | 2 | 16 |
  | Top, mixed (`0.85 R_merger(k) + 0.15 R_fail(t, 0)`) | 12 | 2 | 24 |
  | Universe (`0.56 R_merger(k) + 0.44 R_fail(t, k)`) | 12 | 4 | 48 |

  The universe row is an independent assumption. The decile anchors are applied to quartiles as an upper-side assumption.
- **Break-even share.** For each row set and return value, give the smallest share at which the change reaches one standard error of the statistic: the spread's EWC se for the spread, and the top excess's se for the top excess. Solve it in closed form; report "none" when the sign can't get there.
- **Report wording.** The grid bounds only the dropped-delisting effect. It says nothing about selection on later success, which is the other effect. It shows the bias required to move the result, not a measured bias, and every value is an assumption. The report must say all of this.

**Config.** `DelistGridSpec` on `LabSpec.delist_grid: DelistGridSpec | None = None`. `None` means no grid, and the existing output is unchanged. The defaults are the note's values. Allow overriding the terminal values, the drift points and the low-case shares. Keep the anchors as module constants that cite the note.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py` (`DelistGridSpec`, `LabSpec.delist_grid`, a grid result model)
  - a new `packages/alpha_nodes/src/alpha_nodes/evaluation/bounds.py` (pure numpy and Python; the grid and the closed-form break-even)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/metrics.py` (expose the bottom, top and universe survivor means and the ses the grid needs, if they are not already on `MetricRow`)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/report.py` (the grid section only; compact, one summary line per row set, with ranges and break-evens; full cells in the JSON)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/run.py` (wiring)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/__init__.py` (export `DelistGridSpec`)
  - `packages/alpha_nodes/tests/evaluation/test_bounds.py` (new), `test_models.py`, `test_report.py`
  - `documentation/design/finance/evaluation.md` (a *Delisting grid* bullet in Signal lab conventions)
  - `runs/m9_lab.yaml` (turn the grid on)

## Steps
- [ ] Read section 7 item 4 of the note. If anything is ambiguous to implement, `ask` before guessing.
- [ ] Write the failing tests:
  - The share interpolation: h=6 and h=12 give the anchors; h=3 gives half the 6-month anchor; h=24 gives twice the 12-month anchor.
  - The drift-cap scaling.
  - `R_hp` and the tied mixes on hand values.
  - `delta` sign per bucket.
  - Each row set's cell count.
  - The top-excess pairing.
  - The closed-form break-even equals the share that makes the change equal one se, and "none" when the sign is wrong.
  - Grid `None` leaves rows and the report unchanged.
  - The report header states the scope.
  - `DelistGridSpec` validation.
- [ ] Implement.
- [ ] Add the design/finance/evaluation.md bullet. Turn the grid on in `runs/m9_lab.yaml`; `test_lab_configs_load` covers it.
- [ ] Run `uv run python scripts/lab_bench.py` and check the result is within the TASK-134 budget.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `feat(alpha_nodes): delisting sensitivity grid in the lab report (TASK-160)`.
- [ ] `worker_done` with the test output, the bench timing and a rendered grid excerpt from a test fixture.

## Out of scope
- Rerunning the lab on the shared store, and rewriting research-note conclusions (TASK-151).
- A terminal-return rule in the panel (TASK-155, parked).
- Bounds on selection on later success.
- The Ken French and AQR benchmark (an option, not planned).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The grid implements section 7 item 4 of signal-lab-survivorship.md: formula, terminal and drift axes, per-bucket shares with interpolation, tied mixes, row sets and pairing
- [x] #2 With delist_grid None, rows and report are unchanged
- [x] #3 Break-even shares are closed-form per row set and value, against the statistic's se, with none when unreachable
- [x] #4 The report and the design/finance/evaluation.md bullet state the grid bounds only the dropped-delisting effect and shows required, not measured, bias; all values are assumptions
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
Worker: dispatch ctx_97344eacd4f2, worktree task-160

round 2 sent (user feedback): 3 findings

round 3 sent: 1 finding (cosmetic wrap)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: delisting sensitivity grid (bounds.py) computed in run_lab from MetricRows, one grid per row in JSON, compact text section (market ranking, period all). Adds TStats.se_ewc and MetricRow bottom/top/universe means. DelistGridSpec with validated overrides; turned on in runs/m9_lab.yaml (delist_grid: {}). pytest -m "" 2340 passed, ruff and pyright clean. Commits afefd2d, c9d4b7e (two in round 2), and a re-wrap commit.

Rounds: 3.
- Round 1: review, no findings.
- Round 2 (user feedback on rulings): top-row break-even now includes the paired universe term (universe share tied to top share by the cells' share ratio, so the change stays linear and the closed form se/coef holds; one BreakEven per return value and share kind, new BreakEven.share_kind; test_break_even_top_matches_cell_changes checks every top cell). lab_bench 3000-symbol budget re-baselined to 33 s (main median 28.55 s + 15%; branch 28.61 s; 500 budget stays 15 s). Banded-excess t printed without a tier marker (outside the multiple-testing family), noted in the report.
- Round 3: cosmetic re-wrap of DELIST_GRID_NOTE.

Verdict: ready to land.

Open points:
- Two test files (test_metrics.py, test_run.py) and scripts/lab_bench.py edited outside the Files list (justified / approved).
- Break-even share is not capped: it can exceed 1 and extrapolates along the path beyond the cell's share (stated in the docs).
- Easy overlap with TASK-153 on documentation/design/finance/evaluation.md.

Landed 7b6761a..7b6761a on main
<!-- SECTION:FINAL_SUMMARY:END -->
