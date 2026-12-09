---
id: TASK-141
title: Total-return basis for pct_above_ma_200 and ma_slope_200_20
status: In Review
assignee: []
created_date: '2026-12-08T12:25:14Z'
updated_date: '2026-12-09T01:51:19Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-139
type: feature
ordinal: 137000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`pct_above_ma_200` and `ma_slope_200_20` are the strongest technical components in GB and DE in the M9 lab (documentation/research/signal-lab-momentum.md section 5). They use the split-adjusted close, as the `Trend` node does. Every other price signal uses the total-return index, so a dividend payer's trend reads lower than its momentum (price-behaviour.md, section 4, the dividend bias). This task measures whether a total-return basis changes their evidence: follow-up 4 in signal-lab-momentum.md section 7, and the evidence half of price-behaviour.md section 7 task 2.

**Scope:** lab only. Add total-return variants beside the price ones, run both, compare. Changing the `Trend` node, the lens and the glossary is a follow-up the coordinator proposes from this result. Don't touch `nodes/`, `lenses/` or `glossary/`.

**Design rules:**
- Two new lab signals with the same kernels and windows as their price twins, reading `tr_index`:
  - `pct_above_ma_200_tr`: `pct_above_ma(tr, 200)`
  - `ma_slope_200_20_tr`: `ma_log_slope(tr, 200, 20, BARS_PER_YEAR)`
  - `bars_needed` as their twins
  - descriptions saying "total-return basis (lab only; the Trend node uses the close)"
- The existing signal names and their results must not change. A test pins that the price twins still read `close`.
- New config `runs/lab_trend_tr.yaml`: GB and DE (screens) and the US pinned 99, with settings and costs as in `runs/m9_lab.yaml` (after TASK-139 it holds all three). Signals: `pct_above_ma_200`, `pct_above_ma_200_tr`, `ma_slope_200_20`, `ma_slope_200_20_tr`, plus `mom_12_1` as the reference.
- Run it `--offline` on the shared store. Every name is already stored after TASK-139, and offline runs only read. If an offline run reports `not stored (offline)` exclusions, `ask` before running online.
- Results go in a new note `documentation/research/signal-lab-trend-total-return.md`:
  - header: date, command, config, report path
  - per market and period, a table of the 3m and 12m IC and spread (NW t) for price vs TR, and the rank correlation between the two bases (median over formation dates, from a small throwaway computation; say how it was computed)
  - how much the dividend bias shifts which names land in the top quartile
  - a verdict: does the basis matter for these two components, and in which markets
  - a recommendation for the `Trend` node (switch, keep and document why, or both), marked as a proposal

**Store turn:** before any lab run on the shared store, `ask` the coordinator for the store turn, even for `--offline` runs. DuckDB allows one writer and no readers alongside it, and other workers may be fetching into the same file. Tell the coordinator when you're done.

## Interfaces
- `SignalName` gains `"pct_above_ma_200_tr"` and `"ma_slope_200_20_tr"` (`evaluation/models.py`).
- `SIGNALS` and `_KERNELS` gain the matching entries (`evaluation/signals.py`).

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py` (`SignalName` only)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/signals.py`
  - `packages/alpha_nodes/tests/evaluation/test_signals.py`
  - `documentation/design/finance.md` (Signal lab conventions, *Signals* bullet: the TR variants exist for the basis comparison; the `Trend` node is unchanged)
- Create: `runs/lab_trend_tr.yaml`, `documentation/research/signal-lab-trend-total-return.md`

## Steps
- [ ] Write the failing tests:
  - `test_trend_tr_signals_read_tr_index`
  - `test_trend_price_signals_still_read_close`
  - `test_pct_above_ma_tr_differs_with_dividends`: on a toy series with a dividend, the TR variant is higher than the price one after the ex-date
  - `test_trend_tr_equals_price_without_dividends`
  - the existing test pinning `SIGNALS` keys to `SignalName` still passes
- [ ] Implement the two signals.
- [ ] Write the config. TASK-139's `test_lab_configs_load` covers it.
- [ ] `uv run alpha-nodes lab runs/lab_trend_tr.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph --offline`.
- [ ] Write the note and the finance.md line.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `feat(alpha_nodes): total-return trend signals in the lab, basis comparison (TASK-141)`.
- [ ] `worker_done` with the test output and the note's verdict and recommendation.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Lab signals pct_above_ma_200_tr and ma_slope_200_20_tr use the price twins' kernels and windows on the TR index; the price twins are unchanged
- [ ] #2 runs/lab_trend_tr.yaml ran offline on the shared store for GB, DE and US
- [ ] #3 documentation/research/signal-lab-trend-total-return.md compares the bases per market and period and proposes what to do with the Trend node
- [ ] #4 nodes/, lenses/ and glossary/ are untouched
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_cb04a1dfca0a, worktree task-141

round 1 sent: 3 findings

round 2 sent: 2 findings

round 3 sent: user decision, Trend node and price chart on total-return index

round 3 review sent: 2 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## TASK-141 review summary

**Worker summary.** Adds `pct_above_ma_200_tr` and `ma_slope_200_20_tr` to the signal lab. They use the same kernels and windows as the close-price signals but read `tr_index`. The task also adds `runs/lab_trend_tr.yaml` and an offline run over GB, DE and US, written up in `documentation/research/signal-lab-trend-total-return.md`, plus a finance.md Signals bullet. The worker reported pytest -m "" at 2178 passed, ruff clean and pyright 0 errors; these checks were not rerun after the round 1 and 2 edits, which changed only the note.

**Verdict.** The basis does not matter in any of the three markets:
- Rank correlation between the two bases is 0.99 or higher.
- Top-quartile overlap is 95 to 97%.
- IC shifts are at most 0.004 over the full period and about 0.006 in subperiods, inside the standard errors.
- The proposal is to keep the `Trend` node on close and add one sentence documenting the finding.

**Rounds.** 3 reviews, 2 rounds of fixes, all in the research note:
- Round 1: scoped the IC-shift bounds to the full period, tightened a loose "ranks change under 1%" claim, and documented the date-count handling of the uncommitted computation.
- Round 2: corrected the US bound from 0.002 to 0.003 and hedged two inferred explanations.
- The round 3 delta check found no further issues.

**Open points**
- The rank-correlation, top-quartile overlap and dividend-yield figures (for names that switch into the top quartile) come from an uncommitted scratch computation. Only the method is described in the note.
- The offline run excluded 2 GB and 2 US names that were not in the store.
- The proposed Trend-docs sentence (glossary, price-behaviour.md) is not applied here; that is follow-up work.
- The branch is 3 commits behind main (backlog commits only); it rebases at landing.
<!-- SECTION:FINAL_SUMMARY:END -->
