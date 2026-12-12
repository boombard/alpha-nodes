---
id: TASK-163
title: >-
  Rev-1m cost study: does a long-only reversal portfolio survive costs in GB and
  DE?
status: Done
assignee: []
created_date: '2026-12-09T09:10:11Z'
updated_date: '2026-12-09T09:43:39Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies: []
type: feature
ordinal: 159000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Short-term reversal is the one M9 result that survives the family-wise bar. GB sector-ranked `rev_1m` at 1 month has IC -0.032 and EWC t -5.59 (documentation/research/signal-lab-momentum.md, section 5; signal-lab-inference.md, "Counts under the final methodology"). It has never been costed. It is a 1-month, high-turnover signal, and GB charges about 60 bps per buy (stamp duty plus spread). This task asks whether a long-only reversal portfolio survives costs, in the way TASK-142 asked it for momentum (documentation/research/signal-lab-gb-costs.md).

`rev_1m` is the raw 1-month return, so the reversal portfolio is its **bottom** quartile, while the lab's top excess, net and banded metrics cost the top quartile. Add a negated signal, `rev_1m_neg` (= -`rev_1m`, so a high value is the predicted winner), rather than changing the metrics.

## The study
- New config `runs/lab_rev_costs.yaml`: GB and DE as in `runs/m9_lab.yaml` (DE as a market with lower costs), signals `rev_1m_neg` plus `mom_12_1` as a reference, horizons `[1, 3]`, rankings `[market, sector]`, and costs as in `runs/m9_lab.yaml`. Run it once without a band and once with `band: {exit_pct: 0.5}` (the second from an uncommitted scratch copy, as TASK-142 did).
- Run `--offline` on the shared store. **Store turn:** `ask` the coordinator for the store turn before any lab run on `/Users/guy/projects/alpha-nodes/.lensgraph`, even offline, and tell the coordinator when you're done.
- Results go in a new note `documentation/research/signal-lab-rev-costs.md`, in the style of signal-lab-gb-costs.md:
  - header: date, commands, config, report paths, N, D, Holm and BHY counts
  - per market, ranking, horizon and period: top excess gross and net, banded gross and net (EWC t and tier), and buy and sell turnover
  - the break-even round-trip cost for each net excess
  - a verdict: does a long-only reversal portfolio survive costs in GB or DE, at which horizon, ranking and band, and in which period
  - limits: survivor-only universes (signal-lab-survivorship.md), and that bid-ask bounce inflates one-month reversal on close prices. Say how large that effect could be as an open question, without guessing a number.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/signals.py` (`rev_1m_neg`), `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py` (if signal names are listed there)
  - `packages/alpha_nodes/tests/evaluation/`
  - `documentation/design/finance/evaluation.md` (Signal lab: the signal list only)
  - `notebooks/signal_lab_guide.py` (if it lists the signals)
- Create: `runs/lab_rev_costs.yaml`, `documentation/research/signal-lab-rev-costs.md`

## Steps
1. Read signal-lab-gb-costs.md, signal-lab-momentum.md section 5 and design/finance/evaluation.md (Signal lab, *Band*).
2. Test first: `rev_1m_neg` equals `-rev_1m` on a small panel, with the same window and NaNs.
3. Register the signal; update evaluation.md and the guide notebook.
4. Full run (`uv run pytest -m ""`), ruff, pyright.
5. Ask for the store turn, run both configs offline, write the research note.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 rev_1m_neg signal (= -rev_1m) registered, with a test
- [x] #2 runs/lab_rev_costs.yaml run offline, with and without a band
- [x] #3 documentation/research/signal-lab-rev-costs.md gives gross and net excess, turnover, break-even costs and a verdict per market, horizon and ranking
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
Worker: dispatch ctx_8c9527941e88, worktree task-163

round 1 sent: 3 findings

round 2: all 3 findings fixed, no new findings

round 3 sent (user feedback): 1 finding, 54 bps headroom applies to banded only
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-163 review summary

Worker summary: registered rev_1m_neg (= -rev_1m) with test_rev_1m_neg_is_negated_rev_1m. Added runs/lab_rev_costs.yaml (GB and DE, mom_12_1 as the reference, 1m and 3m horizons, market and sector ranking). Ran it offline on the shared store twice, plain and with band exit 0.5 from a documented scratch copy. Wrote documentation/research/signal-lab-rev-costs.md and added a signal-list bullet to evaluation.md. pytest -m '' 2355 passed; ruff and pyright clean.

Result: market-ranked reversal does not survive costs in GB or DE. The best case is GB sector-ranked 3m: top net 0.13% and banded net 0.27% per quarter, with an exploratory gross t (not at a tier). GB sector 1m breaks even only with the band and is negative after 2009. DE survives only before 2009. Family: N=432, D=136, 6 Holm and 19 BHY discoveries.

Rounds: 3.
- Round 1 (3 findings, all fixed): two mom_12_1 comparison figures disagreed with the tables. The sells = buys assumption was described as wider than it is; banded sells are now implied from the banded net, within 0.02 of buys, and move break-evens by at most 1 bps. The banded-run recipe was not exact; the band line placement and the second command are now given.
- Round 2: fixes checked against the delta (docs and comments only).
- Round 3 (user feedback, 1 finding, fixed): the GB sector 3m verdict now states both cost margins, about 19 bps round trip for the plain portfolio and 54 bps on the buy for the banded one.

Verdict: ready for human review.

Open points:
- Index row in documentation/research/README.md added by the coordinator (fix commit 9dc9ec0).
- The 6 Holm and 19 BHY counts, and the N=432 and D=136 totals, were not independently rederived by the reviewer.
- Bid-ask bounce and survivorship bias are open questions with no number. The note proposes a one-day-skipped rerun as the bounce test.
- The banded report JSON is in the shared .lensgraph and its scratch YAML is not committed, by the TASK-142 convention.

Landed fb482fb..fb482fb on main
<!-- SECTION:FINAL_SUMMARY:END -->
