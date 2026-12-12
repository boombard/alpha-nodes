---
id: TASK-134
title: M9.9 Signal-lab runner and speed benchmark
status: Done
assignee: []
created_date: '2026-12-08T04:50:11Z'
updated_date: '2026-12-08T09:00:52Z'
labels:
  - finance
milestone: m-9
dependencies:
  - TASK-131
  - TASK-132
  - TASK-133
references:
  - documentation/design/finance/evaluation.md
  - documentation/research/library-evaluation-signal-lab.md
type: feature
ordinal: 130000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The lab runner: load each market's panel, compute every signal, assemble metrics and return a `LabReport` with per-stage timings. Plus a synthetic panel generator and the speed benchmark the report proposed (documentation/research/library-evaluation-signal-lab.md, section 5, "Proposed speed budget"). Conventions: design/finance/evaluation.md, Evaluation, "Signal lab".

**Design rules (TASK-127 planning):**
- `run_lab` is async (the panel loader is); `evaluate_panel` is sync with no I/O, so the benchmark and tests can run it on a synthetic `PricePanel`.
- Stages are timed separately and named `panel:<market>`, `signals:<market>`, `metrics:<market>` so a regression is attributable.
- `notes` always carry: the survivorship statement (current listings only; dead losers missing, which understates a momentum spread, report section 5), the late-start count per market, the assumed costs per market, and the Newey-West lag rule.
- `created_at` comes from the store's clock (`store.clock.now()`), not the wall clock.
- **Speed budget** (report section 5): on a synthetic 3,000-symbol, 30-year daily panel with monthly formation, 5 signals (`mom_12_1`, `mom_6_1`, `rev_1m`, `vol_252`, `pct_above_ma_200`) x 4 horizons x (market + sector) finishes `evaluate_panel` in under 30 s and 3 GB peak RSS; 500 symbols in under 15 s. This is a script (`scripts/lab_bench.py`, exit 1 over budget), not a suite test: timing tests are flaky and 30 s is too long for every run. The suite has a smaller, untimed end-to-end check.

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/run.py`
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/synthetic.py` (lab code, never imported by the app; used by tests and the benchmark)
  - `scripts/lab_bench.py`
  - `packages/alpha_nodes/tests/evaluation/test_run.py`

## Interfaces
Consumes: contracts (`LabSpec`, `LabReport`, `PricePanel`, `StageTiming`, `MetricRow`, `PanelCoverage`); `load_panel` (panel task); `compute_signal`, `sample_levels` (signals task); `evaluate_signal` (metrics task); `SourceStore`.

Produces:
```python
# evaluation/run.py
class StageTimer:                       # collects StageTiming; `with timer.stage("signals:GB"): ...`
    def stage(self, name: str) -> AbstractContextManager[None]
    @property
    def timings(self) -> list[StageTiming]
def evaluate_panel(spec: LabSpec, market: MarketSpec, panel: PricePanel, timer: StageTimer) -> list[MetricRow]
async def run_lab(spec: LabSpec, store: SourceStore, *, offline: bool = False) -> LabReport

# evaluation/synthetic.py
def synthetic_panel(n_symbols: int, years: int, *, seed: int = 0, sectors: int = 11,
                    drift_dispersion: float = 0.0, listing_spread: float = 0.2) -> PricePanel
    # random-walk total-return index on business days; staggered listings/delistings
    # (listing_spread = share of symbols starting later); each symbol has a constant annual drift drawn with
    # std drift_dispersion (> 0 plants persistent winners, so 12-1 momentum has a positive IC);
    # close == tr (no dividends); formation = business-month ends
```

## Steps
- [ ] Write the failing tests:
  - `test_run_lab_on_fake_feed` (the `price_feed` fixture and `lab_spec`: a `LabReport` whose rows cover every market x signal x ranking x horizon x period, coverage per market, timings for every stage, `created_at` = fake clock)
  - `test_report_notes_always_include_survivorship_and_costs`
  - `test_report_roundtrips_json`
  - `test_synthetic_panel_shape_and_schema` (passes `PANEL_SCHEMA`; staggered first bars)
  - `test_planted_drift_gives_positive_momentum_ic` (synthetic 300 symbols x 12 years, `drift_dispersion=0.3`: `mom_12_1` 1-month market IC mean > 0 with NW t > 2; with `drift_dispersion=0` |t| < 3)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/evaluation/test_run.py -q`. Expected: FAIL.
- [ ] Implement `run.py`, `synthetic.py` and `scripts/lab_bench.py` (builds the panels, runs `evaluate_panel`, prints per-stage seconds and peak RSS via `resource.getrusage`, exits 1 over budget; `--symbols`, `--years` options; docstring with the command).
- [ ] Run `uv run python scripts/lab_bench.py` and paste its output (both sizes) into the worker report. If it is over budget, apply the first fix from the report (derive buckets from percentile ranks; already the kernel design) before anything else, and say what dominated.
- [ ] Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): signal-lab runner and speed benchmark (TASK-<n>)`.

Out of scope: the CLI, text report and run config (next task); daily formation dates; numba or polars.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 run_lab returns a LabReport covering every market x signal x ranking x horizon x period, with coverage and per-stage timings
- [x] #2 Report notes always state survivorship, late starts, assumed costs and the Newey-West lag rule; created_at comes from the store clock
- [x] #3 synthetic_panel with planted drift gives a positive 12-1 momentum IC with NW t above 2, and none without it
- [x] #4 scripts/lab_bench.py reports per-stage time and peak RSS and meets the budget: 3000 symbols x 30 years under 30 s and 3 GB, 500 symbols under 15 s (output in the worker report)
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
Worker: dispatch ctx_800d8da43494, worktree task-134

round 1 sent: 1 findings (head f5958db)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: signal-lab runner (evaluation/run.py) that evaluates every market x signal x ranking x horizon x period, with coverage and per-stage timings (panel, signals, metrics). The report always notes survivorship, late starts, costs and the Newey-West rule, and created_at comes from the store clock. A synthetic panel generator (evaluation/synthetic.py) plants drift so that momentum IC is positive (NW t > 2 planted, |t| < 3 null). scripts/lab_bench.py benchmarks it. A Runner bullet was added to documentation/design/finance/evaluation.md. Worker ran the full suite (2118 passed), ruff and pyright, all clean.

Bench (after the fix): 500 symbols x 30y 1.95 s (budget 15 s), 0.36 GB; 3000 symbols x 30y 13.46 s (budget 30 s), 0.98 GB (budget 3 GB).

Rounds: 2. Round 1 had one finding: synthetic delistings were half the late-listing count, not a tenth, and only late listings could delist. Fixed in round 2 (drawn independently, code and docs agree).

Verdict: ready to land.

Open points:
- StageTimer sums repeated entries of one stage name, giving three stages per market.
- Synthetic panel assumptions: 30% annual volatility, ends 2024-12-31, sectors named sector_i, close = tr. These affect only how realistic the benchmark is.
- The design/finance/evaluation.md Runner bullet is outside the Files list (the CLAUDE.md doc rule). It is in a different section from TASK-121's edits.

Landed f1865bf..f1865bf on main
<!-- SECTION:FINAL_SUMMARY:END -->
