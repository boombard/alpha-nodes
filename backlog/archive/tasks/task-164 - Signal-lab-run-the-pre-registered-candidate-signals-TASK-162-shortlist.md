---
id: TASK-164
title: 'Signal lab: run the pre-registered candidate signals (TASK-162 shortlist)'
status: Done
assignee: []
created_date: '2026-12-09T09:10:15Z'
updated_date: '2026-12-10T05:19:31Z'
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

## The registration (from signal-lab-candidates.md, sections 4 and 6; the note wins on any detail)
- Signals: `season_1y` (primary), `season_2_5` and `ltrev_60_13` (registered secondaries; `season_2_5` demoted by user ruling, 2026-12-09). Definitions, absent-value rules, month-end grid and first valid formation months as in section 4.
- Primary family P: market-ranked rank IC, period `all`, h = 1, for `season_1y` in GB, DE and US_broad (3 tests), two-sided EWC p, Holm at 5 % over the 3. Computed from the run JSON in the run note; the lab itself is unchanged. Secondaries and every other cell are reported as exploratory.
- State the registered expected ICs and power from section 4 next to the results, so a null reads as a result.

## Design rules
- Each signal is an atomic numpy kernel with its own tests in `alpha_nodes.kernels` (the repo's pattern: kernel → `_SIGNAL_FUNCS` entry and `SignalDef` in `evaluation/signals.py`). A signal needs its full window, as the existing ones do (design/finance/evaluation.md, Signal lab, *Signals*). Sign convention: a high value is the predicted winner.
- No new runtime dependency (D28): no TA-Lib or similar library.
- Signals that need more than one ticker's own series (for example a market or sector series) are computed from the panel the lab already loads. If a signal needs data the panel doesn't carry, `ask` the coordinator instead of adding a source.
- The run is its own config, so its family (N, D) is separate from the M9 runs.

## The run
- New config `runs/lab_candidates.yaml`, exactly as proposed in section 6 of the research note: markets GB, DE and US_broad (not US pinned 99), the three signals only (N = 1,134). Do **not** rerun the existing seven signals (no `mom_12_1`/`rev_1m` reference rows): their results are in the M9 notes, and adding them would change the registered N.
- Run it `--offline` on the shared store. **Store turn:** `ask` the coordinator for the store turn before any lab run on `/Users/guy/projects/alpha-nodes/.lensgraph`, even offline, and tell the coordinator when you're done.
- Results go in a new note `documentation/research/signal-lab-candidates-run.md`, in the style of signal-lab-momentum.md: header (date, command, config, report path, N, D, Holm and BHY counts), per-signal tables (IC, spread and top excess with EWC t and tier), the one-month profile for any signal at a tier, rank correlation with the existing signals at formation dates (to show overlap), and a verdict per signal: carries distinct signal, duplicates an existing one, or nothing.
- In the results note, label every figure **tiered** (P, Holm over 3) or **exploratory**; these results will be handed to the M11 momentum AI lens as evidence, and it must not weigh an exploratory t like a tiered one.
- Report the overlap of `season_1y` with `mom_12_1` explicitly (its lag-12 month lies inside momentum's 12-1 window), so a lens doesn't count the same evidence twice.
- Report quartile turnover and net columns for the seasonal signals against the registered expectation (no standalone net spread; Novy-Marx and Velikov), but don't frame them as a verdict on the signal's use as a lens input: as one ranking input it doesn't carry the standalone turnover.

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
- [x] #1 Each shortlisted signal is a numpy kernel with tests, registered in evaluation/signals.py, exactly as defined in signal-lab-candidates.md
- [x] #2 runs/lab_candidates.yaml run offline; lab_bench stays under budget
- [x] #3 documentation/research/signal-lab-candidates-run.md gives tiered results, overlap with existing signals and a verdict per signal
- [x] #4 evaluation.md and signal_lab_guide.py updated in the same change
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
Worker: dispatch ctx_ea6c40586d5b, worktree task-164

store blocked: offline GB 6 / DE 0 members (was 345/203 on 2026-12-09); worker holding

cause: offline _fx_rates gap (FX ends 12-08) drops GBP/EUR listings; user ruled fix in TASK-164 (universe.py added to Files); store turn granted for the rerun

round 2 sent: 1 finding (glossary entries, user ruling); FX fallback kept as-is (user ruling)

round 3 sent: 2 findings (season-2-5 overlap wording, bar tolerance wording)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: three candidate signals (ltrev_60_13, season_1y, season_2_5) as numpy kernels plus lab signals on a month-end grid; runs/lab_candidates.yaml run offline on the shared store (GB 345, DE 203, US_broad 1000; N 1134, D 360); research note documentation/research/signal-lab-candidates-run.md. Also, by user ruling, a fix to universe._fx_rates: offline, it falls back to the latest stored FX rate on or before today (it used to exclude every GBP/EUR listing when the store's FX ended before today), with two tests; universe.md updated.

Results: the primary family (season_1y, h=1, all, Holm over 3) passes in GB (IC 0.029, t 3.99, adj p 0.002); DE and US_broad are null, so the registered "supportive" outcome is not met. Holm over N=1134 gives 0 discoveries; BHY 0 of 360. Verdicts: season_1y is distinct and tiered in GB only; season_2_5 and ltrev_60_13 show nothing.

Rounds: 3. Round 1 had no findings. Round 2 (user ruling) added draft glossary entries season-1y.md, season-2-5.md and ltrev-60-13.md, as the TASK-162 registration asked. Round 3 fixed two wording errors in them: the season_2_5 overlap is now about -0.25 with ltrev_60_13, and the bar tolerance is named as a default. Round 3 review: no findings, glossary tests pass. Reviewer recomputed the P-family numbers and N from lab_candidates-20261210T042101Z.json and found the run follows the TASK-162 registration with no post-hoc reframing.
Checks (worker): pytest -m '' 2370 passed, ruff clean, pyright 0 errors; lab_bench 500 symbols 5.4 s (budget 15), 3000 symbols 28.0 s (budget 33).

Verdict: ready to land.

Open points:
- Kept by user ruling: the _fx_rates fallback also applies online when a fetch raises SourceUnavailable, so an online run could silently use a rate up to the lookback old.
- Month-end grid = last bar date per month in the panel (no market calendar); SignalDef gained a grid field.
- Not reviewed: the BHY count and the overlap correlations (scratch script, not committed).

Landed 03a3e65..03a3e65 on main
<!-- SECTION:FINAL_SUMMARY:END -->
