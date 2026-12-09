---
id: TASK-164
title: 'Signal lab: run the pre-registered candidate signals (TASK-162 shortlist)'
status: To Do
assignee: []
created_date: '2026-12-09T09:10:15Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-162
type: feature
ordinal: 160000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Run the pre-registered candidate signals from `documentation/research/signal-lab-candidates.md` (the research task this one depends on) through the signal lab. Test exactly the shortlist and the definitions fixed there: no additions, no changes to windows or signs after seeing results. If a definition can't be built as written, `ask` the coordinator before changing it.

## Design rules
- Each signal is an atomic numpy kernel with its own tests in `alpha_nodes.kernels` (the repo's pattern: kernel → `_SIGNAL_FUNCS` entry and `SignalDef` in `evaluation/signals.py`). A signal needs its full window, as the existing ones do (design/finance/evaluation.md, Signal lab, *Signals*). Sign convention: a high value is the predicted winner.
- No new runtime dependency (D28): no TA-Lib or similar library.
- Signals that need more than one ticker's own series (for example a market or sector series) are computed from the panel the lab already loads. If a signal needs data the panel doesn't carry, `ask` the coordinator instead of adding a source.
- The run is its own config, so its family (N, D) is separate from the M9 runs.

## The run
- New config `runs/lab_candidates.yaml`, with markets, horizons and rankings as proposed in the research note (default: GB, DE and US pinned 99, as in `runs/m9_lab.yaml`). Include `mom_12_1` and `rev_1m` as reference rows.
- Run it `--offline` on the shared store. **Store turn:** `ask` the coordinator for the store turn before any lab run on `/Users/guy/projects/alpha-nodes/.lensgraph`, even offline, and tell the coordinator when you're done.
- Results go in a new note `documentation/research/signal-lab-candidates-run.md`, in the style of signal-lab-momentum.md: header (date, command, config, report path, N, D, Holm and BHY counts), per-signal tables (IC, spread and top excess with EWC t and tier), the one-month profile for any signal at a tier, rank correlation with the existing signals at formation dates (to show overlap), and a verdict per signal: carries distinct signal, duplicates an existing one, or nothing.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/kernels/` (the module that fits each kernel; exports in `__init__.py` if the package exports kernels)
  - `packages/alpha_nodes/tests/` (kernel tests alongside the existing `test_kernels_*.py`)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/signals.py`, `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py` (signal names, if listed there)
  - `packages/alpha_nodes/tests/evaluation/`
  - `documentation/design/finance/evaluation.md` (Signal lab: the signal list only)
  - `notebooks/signal_lab_guide.py` (if it lists the signals)
- Create: `runs/lab_candidates.yaml`, `documentation/research/signal-lab-candidates-run.md`

## Steps
1. Read the research note's shortlist and design/finance/evaluation.md (Signal lab).
2. Tests first, per signal: the kernel on small hand-computed series (window edges, NaN handling, sign).
3. Add the kernels and register the signals; `scripts/lab_bench.py` stays under budget with the default signals (report the timing).
4. Update evaluation.md and the guide notebook.
5. Full run (`uv run pytest -m ""`), ruff, pyright.
6. Ask for the store turn, run the config offline, write the research note.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Each shortlisted signal is a numpy kernel with tests, registered in evaluation/signals.py, exactly as defined in signal-lab-candidates.md
- [ ] #2 runs/lab_candidates.yaml run offline; lab_bench stays under budget
- [ ] #3 documentation/research/signal-lab-candidates-run.md gives tiered results, overlap with existing signals and a verdict per signal
- [ ] #4 evaluation.md and signal_lab_guide.py updated in the same change
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
