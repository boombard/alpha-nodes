---
id: TASK-160
title: Delisting sensitivity grid in the signal lab report
status: To Do
assignee: []
created_date: '2026-12-09T02:22:39Z'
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
  - documentation/design/finance.md
type: feature
ordinal: 156000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Print, per signal and horizon, how large the missing-delisting effect would have to be to move the result. This is a free bound on survivorship bias (TASK-145 note, documentation/research/signal-lab-survivorship.md, section 5 item 2 and proposed task 4). The user decided on 2026-12-09 not to buy data, so the grid is one of the two planned workarounds.

**What it bounds, and what it doesn't.** It covers one effect only: delisted losers missing from the bottom bucket, which makes the spread look smaller. It says nothing about selection on later success, which makes the spread and the top bucket look larger. The report must say so. It shows how large the bias *would have to be*, not how large it is.

**Design rules (finance.md, Signal lab conventions, a new *Delisting grid* bullet):**
- `DelistGridSpec(annual_shares: list[float], terminal_returns: list[float])` on `LabSpec.delist_grid: DelistGridSpec | None = None`. `None` means no grid, and the existing output is unchanged.
  - `annual_shares`: the assumed share of bottom-bucket names that delist per year. Each value is in (0, 1).
  - `terminal_returns`: the assumed return of a delisted name over its holding period. Each value is in [-1, 0).
  - The defaults come from Step 1 and cannot be set before it.
- **Share per holding period.** `p_h = 1 - (1 - s) ** (h / 12)` for an annual share `s` and horizon `h` months.
- **Spread adjustment** per row and grid cell: `delta = p_h * (m_bottom - R)`, where `m_bottom` is the mean bottom-bucket forward return over the formation dates. This is the amount by which the spread would have been *smaller*.
  - `m_bottom` and `R` must be on the same basis. If the lab's bucket means are excess over the cross-section mean, convert `R` to that basis, or state the approximation in the bullet. Check `bucket_means` first and say which basis applies.
- **Break-even share.** Per row and per terminal return, give the smallest annual share at which `delta` reaches one standard error of the spread (the spread's EWC se after TASK-148). Solve for it in closed form, not by searching the grid. Report "none" when `m_bottom <= R`.
- **Report.** A compact table under each market, shown only when a grid is set. Columns: signal, horizon, spread, se, then `delta` per grid cell, then the break-even share per `R`. The header line states the one-sided scope above.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py` (`DelistGridSpec`, `LabSpec.delist_grid`, the per-row grid fields or a separate result model)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/metrics.py`, or a new `evaluation/bounds.py` (pure numpy, its own tests)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/report.py` (the grid table only)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/__init__.py` (export `DelistGridSpec`)
  - `packages/alpha_nodes/tests/evaluation/test_models.py`, `test_metrics.py` (or a new `test_bounds.py`), `test_report.py`
  - `documentation/design/finance.md` (the *Delisting grid* bullet)
  - `documentation/research/signal-lab-survivorship.md` (section 6: the grid's defaults, with the confirmed sources)
  - `runs/m9_lab.yaml` (turn the grid on with the defaults)

## Steps
- [ ] **Step 1, confirm the fills.** Read Shumway (1997), "The delisting bias in CRSP data" (JF 52(1)), and Shumway and Warther (1999), JF 54(6), from the user's Zotero "finance" collection (PDFs under ~/Zotero/storage/<KEY>/). Confirm the about -30% (NYSE/AMEX) and about -55% (Nasdaq) performance-delisting returns, and the delisting codes they apply to. If either PDF is missing, `ask` and do not guess. Use the confirmed values as the default `terminal_returns`.
  - For `annual_shares`, use 0.005, 0.01, 0.02 and 0.04, the note's grid. Mark it as an assumption, not a measurement.
- [ ] Write the failing tests:
  - `p_h` at h = 12 equals `s`, and the h = 1 value checks by hand.
  - `delta` on a toy case.
  - The break-even share in closed form equals the share that gives `delta == se`.
  - "none" when `m_bottom <= R`.
  - Grid `None` leaves rows and the report unchanged.
  - The report shows the grid only with a grid, and the header states the one-sided scope.
  - `DelistGridSpec` validation.
- [ ] Implement.
- [ ] finance.md bullet; the note's section 6 defaults; turn the grid on in `runs/m9_lab.yaml`. `test_lab_configs_load` covers the config.
- [ ] Run `uv run python scripts/lab_bench.py` and check it is still within the TASK-134 budget. The grid is arithmetic on per-row means, so it should cost nothing measurable.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `feat(alpha_nodes): delisting sensitivity grid in the lab report (TASK-160)`.
- [ ] `worker_done` with the test output, the confirmed fills with page references, and a rendered grid excerpt from a test fixture.

## Out of scope
- Rerunning the lab on the shared store, or rewriting research-note conclusions (TASK-151).
- A terminal-return rule in the panel (TASK-155, parked).
- Selection-on-success bounds, and the Ken French and AQR benchmark (an option, not planned).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Default terminal returns are confirmed against Shumway (1997) and Shumway-Warther (1999) with page references, or the worker asked
- [ ] #2 With delist_grid None, rows and report are unchanged
- [ ] #3 The grid table gives delta per (annual share, terminal return) and a closed-form break-even share per terminal return, against the spread's se
- [ ] #4 The report and the finance.md bullet state that the grid bounds only the dropped-loser effect and shows required, not measured, bias
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
