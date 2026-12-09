---
id: TASK-136
title: >-
  M9.11 Demo gate: momentum in GB, DE and US before and after 2009; delete the
  spike
status: Done
assignee: []
created_date: '2026-12-08T04:50:12Z'
updated_date: '2026-12-08T13:27:46Z'
labels:
  - finance
  - research
  - demo
milestone: m-9
dependencies:
  - TASK-138
references:
  - documentation/research/price-behaviour.md
  - documentation/research/library-evaluation-signal-lab.md
type: feature
ordinal: 132000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M9 demo gate: run `alpha-nodes lab runs/m9_lab.yaml` against Yahoo for GB, DE and the pinned US large caps, write up what it shows, cross-check against the spike, re-check the speed budget on real data, and delete the spike. The user signs off on the research note before M10 is planned. Milestone m-9 demo gate: 12-1 momentum IC and quartile spreads for the UK, one European market and the US, before and after 2009, with an assumed cost, from one CLI command. The questions to answer come from documentation/research/price-behaviour.md, section 7 task 1 (the calibration itself is M10 or later).

**Design rules (TASK-127 planning):**
- Live network run, done by a Sonnet worker in the task's worktree with `--store /Users/guy/projects/alpha-nodes/.lensgraph` (the shared store; prices already fetched by campaigns are reused). No LLM calls. The first fetch is long (GB about 600 and DE about 300 listings at 2 requests/s, plus history); run it in the background and resume from the store if it stops.
- If the fetch aborts on a `GlobalFailure` from the error streak (spike finding 2 not fully covered by the loader's listing-date clip), stop and report the symbols and messages: the fix is a provider decision for the coordinator and user, not a workaround in the run.
- Results are reported as found. A weak or negative result is a result.

## Files
- Create:
  - `documentation/research/signal-lab-momentum.md` (the research note; the outline below)
- Modify:
  - `documentation/research/README.md` (list the note)
  - `documentation/research/library-evaluation-signal-lab.md` (a line under Header: the spike was deleted in this task; the last commit that has it, `git log -1 --format=%h -- spikes/m9-signal-lab`)
  - `runs/m9_lab.yaml` only if the run shows a config problem (say what and why)
- Delete: `spikes/m9-signal-lab/` (whole directory; the `.spike_state/` data is gitignored and goes too)

## Interfaces
Consumes: `alpha-nodes lab` (CLI task), `scripts/lab_bench.py` (runner task), the store at `/Users/guy/projects/alpha-nodes/.lensgraph`.

Produces: no code interface. The research note and the saved `LabReport` JSON (path quoted in the note; the JSON stays in the store, not the repo).

## Steps
- [ ] **Stale holiday filler bars (TASK-138).** The store only appends versions, so yfinance price rows fetched before TASK-138 still hold holiday filler bars, and renormalise or a re-fetch can't remove them. Before the run, count the stored yfinance price rows the current normaliser would drop as fillers (`filler_bar_days` in `providers/yfinance/history.py`, run over the stored raw payloads). If the count is above zero, stop and report the count per market. Deleting the rows or rebuilding the shared store is a decision for the coordinator and user (campaigns share the store). Don't delete anything yourself.
- [ ] Run `uv run alpha-nodes lab runs/m9_lab.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph` (background; log to a scratch file). Then re-run it `--offline` and check the numbers are identical (the store serves everything).
- [ ] **Spike cross-check.** From the US pinned rows (`mom_12_1`, market ranking, `pre_2009`, h=1 and h=3), compare with the spike (report section 5: IC 0.0309, NW t 1.95; spread 0.842 %/month, NW t 1.85; 3-month IC 0.0418, NW t 1.78; the lab uses the small-sample factor, the spike headline did not, so expect t lower by about 0.3%). Expect agreement within 0.003 on IC and 0.1 %/month on the spread; explain any larger difference (universe, formation calendar, tolerance) before going on.
- [ ] **Speed.** Record the wall time per stage from the report's timings for GB and the `scripts/lab_bench.py` output; compare with the budget (report section 5). Synthetic vs real: say which stage differs and why.
- [ ] Write `documentation/research/signal-lab-momentum.md`: (1) header (date, command, config, store report path); (2) universe and coverage per market (members, exclusions by reason, late starts, first year with at least `min_names` names; survivorship and rename limits); (3) **12-1 momentum** per market: IC and quartile spread with NW t, pre and post 2009, market vs sector ranking, h = 1, 3, 6, 12 (decay), turnover and net of the assumed costs, top excess (the long-only view); (4) the other components alone (`mom_6_1`, `rev_1m`, `vol_252`, `pct_above_ma_200`, `ma_slope_200_20`, `max_dd_756`), one compact table; (5) answers to price-behaviour.md section 7 task 1 as far as the lab can: which components carry signal in which market and period, ranked (sector) vs market-wide, the post-2009 decay, what costs do; and what it cannot answer yet (combined lens score: M12; absolute vs ranked scoring inside the lens: M10); (6) spike cross-check and speed; (7) proposed follow-ups (not created).
- [ ] Delete `spikes/m9-signal-lab/`; add the last-commit line to the library-evaluation report; `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `docs(research): M9 signal-lab demo, momentum in GB, DE and US (TASK-<n>)`.

Out of scope: changing `price_behaviour` thresholds, weights or scoring (M10 and later); a second European market; creating backlog tasks for the follow-ups (the coordinator proposes them to the user).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 alpha-nodes lab runs/m9_lab.yaml completes against the shared store and an --offline rerun gives identical numbers
- [x] #2 documentation/research/signal-lab-momentum.md reports 12-1 momentum IC and quartile spreads with NW t for GB, DE and US, pre and post 2009, market and sector ranking, all horizons, net of the assumed costs, with coverage and survivorship stated
- [x] #3 The note answers price-behaviour.md section 7 task 1 as far as the lab can and lists what needs M10/M12
- [x] #4 The US pinned pre-2009 rows agree with the spike (IC within 0.003, spread within 0.1 %/month) or the difference is explained
- [x] #5 Real-data stage timings and the benchmark are compared with the speed budget
- [x] #6 spikes/m9-signal-lab/ is deleted and the library-evaluation report names its last commit
- [x] #7 The run uses a store with no holiday filler bars left over from before TASK-138 (checked, or cleaned with the user's approval)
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
Worker: dispatch ctx_1ab3e8bc54c6, worktree task-136

Stale fillers in shared store (XETR 182/47 payloads, XWBO 72, XPAR 1; GB/US clean). User chose: DE runs against a fresh store .lensgraph-m9-de; shared store untouched.

round 1 sent: 6 findings (head 792bdf8)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-136 review summary

Worker summary: M9 signal-lab demo run and written up in documentation/research/signal-lab-momentum.md; spikes/m9-signal-lab/ deleted; library-evaluation report names the last spike commit 4351d94. Holiday filler bars from before TASK-138 were found in the shared store (XETR 182 bars in 47 symbols, XWBO 72, XPAR 1; GB and US clean). By the user's decision DE ran against a fresh store .lensgraph-m9-de (0 fillers), GB+US on the shared store. Config split into runs/m9_lab.yaml (GB+US) and runs/m9_lab_de.yaml (DE); .gitignore gains .lensgraph-*/; test_m9_lab_yaml_loads updated; design/finance/evaluation.md Signal lab section describes the split. Offline reruns identical. US pre-2009 cross-check agrees with the spike (1m IC 0.0310 vs 0.0309, spread 0.884 vs 0.842 %/mo, 3m IC 0.0420 vs 0.0418).
Headline: 12-1 momentum IC positive pre-2009 in GB, DE and US, about halved or gone post-2009; quartile spreads weak, costs decide in GB; vol_252 flips sign post-2009 (survivorship caveat).

Rounds: 2. Round 1: 6 findings (design/finance/evaluation.md not updated, .gitignore broke scratch/ ignore, two wrong numbers in the note, unsupported speed claim, unexplained t-stat cross-check). Round 2: all resolved, no findings.

Verdict: ready for human review.

Open points:
- The lab's NW t-stats are not lower than the spike's as the task predicted (1m spread t +0.10); cause unknown, recorded as follow-up 7 in the note.
- Shared store still holds the stale DE/XWBO/XPAR filler rows; cleanup proposed as follow-up 1 in the note (no backlog task created yet).
- Outside the Files list (authorised): .gitignore, runs/m9_lab_de.yaml, test_report.py, design/finance/evaluation.md.
- Branch is 3 commits behind main; converge rebases.
- Demo reports: .lensgraph/lab/m9_lab-20261208T110237Z.json and .lensgraph-m9-de/lab/m9_lab_de-20261208T110811Z.json.

Landed 92a09c9..92a09c9 on main
<!-- SECTION:FINAL_SUMMARY:END -->
