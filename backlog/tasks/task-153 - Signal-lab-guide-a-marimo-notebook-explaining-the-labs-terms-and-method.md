---
id: TASK-153
title: 'Signal lab guide: a marimo notebook explaining the lab''s terms and method'
status: Done
assignee: []
created_date: '2026-12-09T01:33:02Z'
updated_date: '2026-12-09T06:43:23Z'
labels:
  - docs
  - signal-lab
milestone: m-9
dependencies:
  - TASK-150
references:
  - documentation/research/signal-lab-inference.md
  - documentation/design/finance/evaluation.md
type: task
ordinal: 149000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A living guide to the signal lab for a human reader: a **marimo notebook** that explains what the lab measures and how it judges a signal, with worked examples, figures and simulated distributions (user request, 2026-12-09). It depends on TASK-150, the last task that changes the lab's statistics and method (TASK-147 to 150; overview D29). After that, the guide is kept current: any later change to the lab's conventions updates the notebook in the same change.

**Principle:** the guide computes with the lab's own code (`alpha_nodes.kernels.cross_section`, `alpha_nodes.kernels.inference`, `alpha_nodes.evaluation.*`, `evaluation.synthetic`) and never re-implements a formula. A formula shown in the text is the one the code runs, and the figures come from calling the code. So when the code changes and the guide doesn't, the guide shows it. It uses no network and no store by default, only seeded synthetic data.

## Audience and tone
- **Reader:** someone who knows what a stock return is but not what a HAC standard error is.
- **Each term:** plain words first, then the formula (marimo `mo.md` with KaTeX), then a worked example with numbers, then a figure.
- **Interactive controls** (`mo.ui.slider` and similar) where moving a parameter teaches something: horizon `h`, number of dates `n`, signal persistence `phi`, number of tests.
- **Sources:** where the guide states a finding from the literature, it cites the research notes (`documentation/research/signal-lab-inference.md`, `signal-lab-momentum.md`) rather than restating their evidence.

## Contents (sections, in order)
1. **What the lab asks.** A signal at formation date `t`, the return that follows, and why a cross-section (many names on one date) is used. Formation dates, the panel, the forward return over `h` months.
2. **Ranking within peers.** Peer percentile, buckets, the quartile spread and top excess (the long-only view). Figure: one synthetic date, signal percentile against forward return, buckets coloured.
3. **Rank IC.** Spearman against Pearson, with an outlier example. The per-date IC series as a time plot and as a histogram. Why one date's IC is noise (about `1/sqrt(N)`) and the mean over dates carries the evidence.
4. **The t-statistic.**
   - Mean, standard error, the naive t.
   - Its sampling distribution under no effect: simulated histogram against N(0,1) and Student t.
   - What a p-value and a 5 % test mean.
5. **Overlapping returns and autocorrelation.**
   - Why `h`-month returns on monthly dates share `h - 1` months.
   - Autocorrelation plot of the IC series for h = 1, 3, 6, 12.
   - Slider on `h`: the naive t's false-positive rate under the null rises.
6. **Newey-West.**
   - The HAC idea: add the autocovariances back.
   - Bartlett weights figure; the bandwidth rule the lab uses (`llsw_nw_lag`) and the overlap floor.
   - Why reading it against 1.96 still over-rejects.
   - Fixed-b: the simulated null distribution (`nw_fixed_b_null`) against N(0,1), and its 5 % critical value as `n` changes.
7. **EWC.**
   - The cosine basis figure (`j = 1..nu`), `nu = floor(0.4 n^(2/3))`.
   - The long-run variance as the average of squared cosine projections.
   - Why the reference is Student `t_nu`.
8. **Do the tests hold their size?** A small, adjustable version of check 2 from the research note, comparing the false-positive rates of naive, NW against 1.96, NW fixed-b and EWC across `h`. Default sizes run in seconds; a "full" toggle reproduces the note's numbers.
9. **Comparing horizons.** The one-month-return profile (k = 1..12, cum IC) on a synthetic panel with a planted month-3 effect, next to the h-month IC rows. Why raw 12m and 1m ICs aren't comparable.
10. **Many tests.** The family size and why t = 2 isn't enough after many looks: simulated maximum |t| over N null tests as N grows. Bonferroni and the t 3 bar, and the lab's tiers (`**`, `*`, exploratory).
11. **Reading a lab report.**
    - `render_text` output of a small synthetic run, annotated column by column.
    - An optional cell that loads a real `LabReport` JSON when the reader gives a path (`mo.ui.text`); skipped when empty.
12. **Glossary.** One line per term with a link back to its section: IC, rank IC, ICIR, spread, top excess, turnover, t-statistic, p-value, naive t, HAC, Newey-West, bandwidth, fixed-b, EWC, degrees of freedom, family-wise error, Bonferroni.

## Interfaces
- `notebooks/signal_lab_guide.py`: a marimo app (`app = marimo.App(...)`), runnable as `uv run --group notebooks marimo edit notebooks/signal_lab_guide.py` (or `marimo run` for read-only).
- Speed switch: the environment variable `SIGNAL_LAB_GUIDE_FAST=1` shrinks every simulation (replications, names, dates) so the whole notebook runs in a few seconds for the smoke test. The default sizes are for reading.
- No new code in `alpha_nodes`. If the guide needs something the lab doesn't expose, `ask`; don't add it inside the notebook.

## Dependencies
- Add a `notebooks` dependency group in the root `pyproject.toml` (not a runtime dependency of any package): `marimo` and `altair` (marimo renders altair charts natively and interactively).
- Use matplotlib only if a figure can't be done in altair, and say why in worker_done.
- Pin exact versions at least two weeks old, and update `uv.lock`.
- Before adding them, check that both are actively maintained (recent commits and releases on their repos, not only PyPI) and report this in worker_done.

## Files
- Create:
  - `notebooks/signal_lab_guide.py`
  - `packages/alpha_nodes/tests/evaluation/test_guide_notebook.py`
- Modify:
  - `pyproject.toml` (the `notebooks` group; ruff/pyright settings for `notebooks/` only if marimo's cell style needs them, e.g. per-file ignores)
  - `uv.lock`
  - `scripts/orca-setup.sh` (sync the `notebooks` group too, if it doesn't sync all groups)
  - `documentation/design/finance/evaluation.md` (Signal lab: a *Guide* paragraph naming the notebook, how to open it, and the rule that a change to the lab's conventions updates the guide in the same change)
  - `documentation/README.md` (one line pointing to the guide)
  - `CLAUDE.md` (Commands: how to open the guide)

## Steps
- [ ] Check maintenance of marimo and altair, then add the `notebooks` group and run `uv sync --all-groups`.
- [ ] Write the failing smoke test `test_guide_notebook_runs`. It loads `notebooks/signal_lab_guide.py` by path, sets `SIGNAL_LAB_GUIDE_FAST=1` with `monkeypatch`, runs `app.run()` and asserts it completes without an error in any cell. Add `test_guide_uses_lab_kernels`: the notebook source imports from `alpha_nodes.kernels.inference` and `alpha_nodes.evaluation`, and defines no function named like a lab kernel (`rank_ic`, `ewc_t`, `newey_west_t`, ...). If marimo is missing, the test is skipped with a clear reason, so a plain `uv sync` without the group still passes.
- [ ] Write the notebook section by section, in the order above. Every number in the prose that comes from a computation is rendered from that computation, not typed in.
- [ ] Read it in a real browser: export with `uv run --group notebooks marimo export html notebooks/signal_lab_guide.py -o <scratchpad>/guide.html` and open it from file:// (Orca browser). Screenshot each section. Check that every figure renders, has axis labels and units, and that formulas display.
- [ ] Docs: the design/finance/evaluation.md *Guide* paragraph, the README line, the CLAUDE.md command.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `docs(alpha_nodes): signal lab guide as a marimo notebook (TASK-153)`.
- [ ] `worker_done` with the test output, the screenshots' paths, the library maintenance check, and the full-mode runtime.

## Out of scope
Changing lab behaviour. Results from real markets beyond the optional JSON loader (the research notes hold those). Publishing the notebook anywhere.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 notebooks/signal_lab_guide.py covers the 12 sections in order, with formulas, worked examples, figures and interactive controls
- [x] #2 Every computation in the guide calls the lab's own kernels and evaluation code; no formula is re-implemented (test)
- [x] #3 A smoke test runs the whole notebook in fast mode without a cell error; it is skipped with a reason when marimo is absent
- [x] #4 marimo and altair are in a notebooks dependency group (pinned, maintenance checked), not a runtime dependency
- [x] #5 design/finance/evaluation.md states the guide and the rule that convention changes update it in the same change; README and CLAUDE.md say how to open it
- [x] #6 Read in a real browser from an HTML export; every figure and formula renders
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
Worker: dispatch ctx_7d2e4e95a3f8, worktree task-153

round 1 sent: 3 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: notebooks/signal_lab_guide.py, a 12-section marimo guide to the signal lab (formulas, worked examples, altair figures, sliders) using lab kernels only; Bartlett weights and cosine basis drawn by hand and checked in-notebook against newey_west_t and ewc_t. Smoke test test_guide_notebook.py (4 tests). notebooks dependency group pinned marimo==0.26.0, altair==6.3.0, now a uv default group. Docs: evaluation.md Guide paragraph, README line, CLAUDE.md command. Browser-checked HTML export (all 12 sections render). Commits a1f704e, a71d3f2. pytest -m "" 2285 passed, ruff and pyright clean.

Rounds: 2 (round 1: smoke test silently skipped on plain uv sync -> default-groups; hard-coded 20,000 -> FIXED_B_REPS; .gitignore notebooks/__marimo__/). All resolved.

Verdict: ready to land.

Open points:
- uv default-groups now includes notebooks, so every uv sync installs marimo and altair (makes the smoke test run in the full suite).
- .gitignore edited outside the Files list (coordinator approved).
- Per-file ruff ignores (B018, PLR1711) for notebooks/*.py and a pyright header comment in the notebook, for marimo cell style.
- Section 9's planted-effect panel is labelled mom_12_1 because SignalName is a closed literal (commented as label only).
- Easy overlap with TASK-160 on documentation/design/finance/evaluation.md (different sections).

Landed e8a5754..e8a5754 on main
<!-- SECTION:FINAL_SUMMARY:END -->
