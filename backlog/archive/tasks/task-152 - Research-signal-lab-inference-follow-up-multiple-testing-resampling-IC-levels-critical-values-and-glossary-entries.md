---
id: TASK-152
title: >-
  Research: signal-lab inference follow-up (multiple testing, resampling, IC
  levels, critical values) and glossary entries
status: Done
assignee: []
created_date: '2026-12-09T00:23:27Z'
updated_date: '2026-12-09T08:34:23Z'
labels:
  - research
  - signal-lab
milestone: m-9
dependencies:
  - TASK-151
references:
  - documentation/research/signal-lab-inference.md
type: spike
ordinal: 148000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Research follow-up to TASK-144 (documentation/research/signal-lab-inference.md, sections 5, 6 and 7 item 7): the questions that note left open. Planned in TASK-146.

Use /quant-research. This task concerns the lab's statistics, not a lens component. Write the findings as a new section of `signal-lab-inference.md` ("Follow-up, TASK-152"), dated, and update its section 8 (Sources). Rules for research tasks: documentation/research/README.md. Any approach is in scope, including changing what the lab measures. Answer the evidence first; compare with our implementation only afterwards.

Context: monthly formation dates, 144 to 360 dates per period, per-date rank IC and bucket-return series, forward horizons of 1 to 12 months (overlapping), cross-sections of 80 to 1000 names, and a run that makes hundreds of tests. Use case: the research README default (long-only personal account). Papers the user supplies are in Zotero ("finance" collection, `~/Zotero/storage/<KEY>/`; newest folders are the new ones; read in place, never copy into the repo). If a paper you need isn't there, say so in worker_done and ask the coordinator; the user can add it.

## Open questions
1. **Multiple testing.** The note quotes Harvey, Liu and Zhu (2016) only via Hou, Xue and Zhang (2017). What do Harvey, Liu and Zhu actually propose, read in full: which hurdle, under what assumptions, and for which kind of test? How does it apply to a single research lab that runs many correlated signal x horizon x period tests on its own data?
2. **Resampling.** Is there tier 1-3 evidence on resampling-based inference for the mean of a series built from overlapping returns? How does it perform in samples of this size, and what would it add next to the HAC tests the lab uses?
3. **IC and ICIR levels.** Is there tier 1-3 evidence on what size of rank IC or information ratio of an IC series is economically meaningful, for monthly equity signals, beyond statistical significance?
4. **Critical values.** The lab simulates the fixed-b reference distribution of its Newey-West (Bartlett) t (TASK-147: 20,000 iid normal series, `b = S/n`). Are there published fixed-b critical values for the Bartlett kernel that the simulated values (about 2.26 at n = 144, S = 16; 2.19 at n = 288, S = 23) can be checked against? Do they agree?
5. **Constants.** The lab's constants come from the July 2018 LLSW manuscript ("har_JBES_v8"): NW `S = ceil(1.3 sqrt(T))`, EWC `nu = floor(0.4 T^(2/3))`, and the rounding in footnote 3. Do they match the published JBES 36(4) version? Check only if the user has added the published PDF to Zotero; otherwise record that the check is still open.

## Then (after the evidence)
- Compare with the lab as built by TASK-147 to 150 (design/finance/evaluation.md, Signal lab, *Inference* and *Multiple testing*). For each question, state where ours departs from the evidence and how much it matters. Propose backlog tasks in the note; don't create them.
- Glossary: write entries for the lab's rank IC and its significance tests in `packages/alpha_nodes/src/alpha_nodes/glossary/`, in the format of `momentum-12-1.md`. Use ids that fit the existing naming, `implemented_by` pointing at the kernels, sources from what you read, and `status: verified` only for claims checked against a full text. `uv run pytest packages/alpha_nodes/tests/test_glossary_finance.py` must pass.

## Files
- Modify: `documentation/research/signal-lab-inference.md`
- Create: new glossary entries under `packages/alpha_nodes/src/alpha_nodes/glossary/` (rank IC; the lab's significance tests, as one or more entries)

## Steps
- [ ] Answer questions 1 to 5 from sources (cheap web searches via Sonnet subagents; full texts from Zotero).
- [ ] Compare with the lab; write the section and the sources.
- [ ] Write the glossary entries; run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `docs(research): signal-lab inference follow-up, glossary entries for rank IC and its tests (TASK-152)`.
- [ ] `worker_done` with a short answer per question and the proposed tasks.

## Out of scope
Code changes to the lab.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 signal-lab-inference.md has a dated TASK-152 follow-up section answering questions 1-5 from sources, with a comparison to the lab and proposed tasks
- [x] #2 Glossary entries exist for the lab's rank IC and its significance tests and the glossary tests pass
- [x] #3 Section 8 (Sources) lists what was read in full and what only in excerpt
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
Worker: dispatch ctx_2a8e29f97b20, worktree task-152

round 1 sent: 2 findings (head 4d1a2d9)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-152 review summary

Worker summary: section 9 (2026-12-09) of documentation/research/signal-lab-inference.md answers Q1-Q4 from sources (HLZ 2016 in full; Kiefer-Vogelsang 2005 in part; Goncalves-Vogelsang 2011 abstract only; Zhang-Shao 2013 in part), with comparison table 9.7 and 6 proposed tasks in 9.9 (not created). Sources (section 8) mark full / excerpt / abstract-only per source. Glossary: rank-ic (draft), hac-t-tests (verified against the July 2018 Lazarus et al. manuscript and Kiefer-Vogelsang 2005 Table I). Full run 2344 passed, ruff and pyright clean (round 1 head); round 2 docs-only, glossary tests 18 passed.

Rounds: 2. Round 1: 2 findings (verified-status contradiction for hac-t-tests; rank-ic min_names/zero-variance/grouped wording). Round 2: both resolved, no new findings.

Verdict: ready to land.

Coordinator fixes after review (user-approved rulings): 11e40ad research README index row now lists rank-ic and hac-t-tests; ebb4bf0 drops the arbitrary 60-entry upper bound in test_glossary_finance.py (floor of 40 kept; glossary tests 18 passed).

Rulings: hac-t-tests kept verified on the July 2018 manuscript (user: keep). Section 9.9 items 1, 2, 3 and 5 created as one task, TASK-161; items 4 and 6 stay in the note.

Open points:
- Q5 parked (7f106eb): the user has no access to the published JBES Lazarus et al.; note 9.6/9.9/9.10 and the hac-t-tests Sources say so. hac-t-tests stays verified on the July 2018 manuscript (user ruling). TASK-161 no longer includes the check.
- Papers the user could add to Zotero for a full read: Lazarus et al. JBES 36(4) published version, Goncalves-Vogelsang 2011, Ding-Martin 2017, Romano-Wolf 2005.

Landed b439a00..b439a00 on main
<!-- SECTION:FINAL_SUMMARY:END -->
