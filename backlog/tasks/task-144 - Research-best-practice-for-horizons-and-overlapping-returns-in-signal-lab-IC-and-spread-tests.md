---
id: TASK-144
title: >-
  Research: best practice for horizons and overlapping returns in signal-lab IC
  and spread tests
status: Done
assignee: []
created_date: '2026-12-08T13:20:40Z'
updated_date: '2026-12-09T01:28:19Z'
labels:
  - research
  - signal-lab
milestone: m-9
dependencies:
  - TASK-136
type: spike
ordinal: 140000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Use /lens-research (it wraps /quant-research for a method we already implement) to work out the best way for the signal lab to evaluate a signal across horizons when the forward returns overlap. The lab currently uses h = 1, 3, 6, 12 months on monthly formation dates. Start from the problem, not from our current method. Any approach is in scope, including changing what we measure, how we sample dates, or how we test significance.

Context: about 25 to 30 years of monthly formation dates per market (GB, DE, US), cross-sections of 80 to 350 names (up to about 1000 for the broad US screen), several signals × horizons × rankings × periods per run. The results feed lens design (M10, M12) for a long-only personal account (the default use case in documentation/research/README.md).

Questions:
1. How should significance be tested for overlapping multi-period returns with about 25 years of monthly data, and how reliable are the available approaches?
2. How should horizons be compared fairly?
3. What IC, ICIR and t levels does the literature treat as convincing, including multiple-testing hurdles?
4. Which small-sample issues matter here, and how are they handled?

Only after the evidence, compare with the current implementation:
- `kernels/cross_section.py`: `rank_ic`, `forward_returns`
- `kernels/inference.py`: `nw_lag`, `newey_west_t`
- `evaluation/metrics.py`: `tstats`
- design/finance/evaluation.md, Signal lab, Conventions (Inference)
- the M9 results in documentation/research/signal-lab-momentum.md

Related: TASK-143 (lab NW t vs the spike; the spread t next to the IC t), which may land first. Read its findings in signal-lab-momentum.md section 6 if it has.

**Output:** a research note following the template in documentation/research/README.md (Note template), adapted to an evaluation method: a verdict per question, where our method departs from best practice (the gap table), and proposed changes as numbered proposed tasks with the files involved. Changes are proposed, not implemented, and not created in the backlog. Glossary changes only if the note's sources verify an existing entry (e.g. a rank-IC or Newey-West entry, if one exists).

## Files
- Create: `documentation/research/signal-lab-inference.md`
- Modify (only if verified): glossary entries under `packages/alpha_nodes/src/alpha_nodes/glossary/` that the note's sources verify

## Steps
- [ ] Run /lens-research on "signal-lab inference across horizons with overlapping returns". Answer questions 1 to 4 from the evidence before reading our code.
- [ ] Extract our spec with `file:line` references, then write the gap table and the verdicts.
- [ ] Quick checks on free data (Ken French library) only if one settles a question cheaply. Say what was run.
- [ ] Write the note and any glossary upgrades.
- [ ] Run `uv run pytest -m ""` (glossary coverage tests), `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `docs(research): signal-lab inference across horizons and overlapping returns (TASK-144)`.
- [ ] `worker_done` with the verdicts and the proposed tasks, one line each.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 documentation/research/signal-lab-inference.md answers questions 1 to 4 from the evidence before comparing with our code
- [x] #2 The note has a gap table against kernels/inference.py, kernels/cross_section.py and evaluation/metrics.py with file:line references
- [x] #3 Proposed changes are listed as tasks with files, not implemented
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
Worker: dispatch ctx_c25d807a95f9, worktree task-144

round 1 sent: 5 findings (head f5256a6)

round 3 sent (user supplied LLSW, Hodrick, HXZ full texts): verify unverified claims (head 1cb5e67)

round 3 review sent: 5 findings (head 03c37a6)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: the deliverable is the research note documentation/research/signal-lab-inference.md, plus one index row in documentation/research/README.md. The note answers Q1-4 before comparing them with our code. Hodrick 1992, LLSW 2018 (July 2018 working paper) and Hou-Xue-Zhang (June 2017 working paper) were read in full from the PDFs the user supplied through Zotero. Harvey-Liu-Zhu was read as the abstract only.

Findings by question:
- Q1 overlap: the lab NW t over-rejects. The main fault is the critical value (1.96), not the lag. The worker's own null simulation (one data-generating process, scratch, not committed) gave these rejection rates against a nominal 5%:
  - lab NW t: 8-13 % at h >= 3
  - NW with S = ceil(1.3 sqrt(n)) and normal critical values: still 9-12 % at h >= 6
  - NW with S = ceil(1.3 sqrt(n)) and simulated fixed-b critical values (2.26 at n=144, 2.19 at n=288): 6-8 %
  - EWC with nu = floor(0.4 n^(2/3)) (10 and 17) and a t_nu reference: 4.8-6.6 %
- Q2 horizons: raw IC and spread are not comparable across horizons. This is the worker's judgement, not sourced.
- Q3: the bar is Harvey-Liu-Zhu t > 3. Under HXZ 2017 (microcaps handled by NYSE breakpoints and value-weighted returns), 286 of 447 anomalies are insignificant at 5 %, and 380 (85 %) fail t > 3. No credible source was found for IC or ICIR levels. A run has up to 336 cells.
- Q4: HAC over-rejects in small samples. Hodrick shows Hansen-Hodrick 5 % critical values rising from 1.97 at 1m to 3.83 at 48m.

Proposed tasks (section 7) are captured in TASK-146 (plan). The key one is task 2: EWC t_nu as the main test, with NW S = ceil(1.3 sqrt(n)) plus a simulated fixed-b critical value as the alternative. The h-1 overlap floor is kept as a safeguard, but LLSW does not derive it.

Checks (worker): pytest -m '' 2139 passed (round 1); ruff clean in every round. Docs only.

Rounds: 5.
- Round 1: 5 findings (refs, a cross-link, a t range, unverified attributions, an unlabelled judgement).
- Round 2: no findings.
- Round 3 (user supplied the full papers): the worker checked each claim. Several were corrected: Hodrick tested Hansen-Hodrick, not NW; LLSW has no NW fixed-b table; the HXZ 64 %/85 % figures are conditional. The Q1 verdict changed to EWC or fixed-b.
- Review of round 3: 5 findings, including the LLSW rounding (ceil S, floor nu), the Hodrick 1B range, the lag at n=288 and stale text.
- Round 4: no findings.

Verdict: ready to land.

Open points:
- The LLSW constants come from the 2018 working paper. Check them against the published JBES version before task 2 is implemented.
- The over-rejection sizes rest on one simulated data-generating process.
- Harvey-Liu-Zhu was not read in full.

Landed a72ed4b..a72ed4b on main
<!-- SECTION:FINAL_SUMMARY:END -->
