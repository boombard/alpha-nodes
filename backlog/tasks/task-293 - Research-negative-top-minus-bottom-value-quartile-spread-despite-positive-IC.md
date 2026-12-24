---
id: TASK-293
title: 'Research: negative top-minus-bottom value quartile spread despite positive IC'
status: In Progress
assignee: []
created_date: '2026-12-22T06:04:54Z'
updated_date: '2026-12-24T03:24:12Z'
labels:
  - signal-lab
  - valuation
milestone: m-18
dependencies:
  - TASK-286
ordinal: 278000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Why

The value lab run found something that looks contradictory. In the broad US panel, cheaper
stocks tend to rank slightly higher on later return (a positive rank IC), yet the cheapest
quarter returned about 8 % less over twelve months than the most expensive quarter. The
results note blames loss-making companies among today's winners, but nobody tested that.

Until it is explained we cannot safely build a long-only screen that buys the cheapest
quarter. This task finds out where in the ranking the return comes from, whether loss-makers
cause the negative spread, whether other value measures behave the same way, and roughly how
much could come from the panel holding only companies that are large today. The output is a
short research note. It is exploratory: it explains an earlier result and does not admit any
signal to the blend.

## Files

- Create: `documentation/research/value-spread-diagnosis.md`
- Modify: `documentation/research/README.md`
- Modify: `documentation/research/value-lab-run.md`

## Interfaces

- Consumes (existing, unchanged): `load_lab_config`, `build_source_store`, `load_panel`,
  `compute_signal`, `sample_levels`, `sector_codes`, `tstats`, and the kernels
  `peer_percentile`, `bucket_means`, `present_mean`, `forward_returns`, `rank_ic`.
- Produces: the note only. No production code, tests, run config or lab option. The analysis
  script lives in a temp directory while you work and is printed in full in the note's last
  section, as `blend-gate-diagnostics.md` section 8 does.

## Steps

1. **Load the panel offline and reproduce the known result first.** Use `runs/lab_value.yaml`,
   market `US_broad` only, against the shared store
   `/Users/guy/projects/alpha-nodes/.lensgraph` with `offline=True` (open it as `lab_command`
   in `cli.py` does; the edgar provider needs a placeholder `ALPHA_NODES_SEC_USER_AGENT`).
   Read only: never fetch into, upgrade or write to that store. Sector-ranked
   `earnings_yield` must give a spread near -0.37 % (h = 1, 200 dates) and -7.89 % (h = 12,
   189 dates), and an IC near 0.0074 and 0.0166. If newer bars add dates, pin
   `formation_end` to restore those counts. If it still differs by more than rounding,
   explain why in the note before going on; if you can't, ask the coordinator.
2. **Show where in the ranking the return sits.** For `earnings_yield`,
   `owner_earnings_yield`, `ebit_ev_yield`, `book_to_market` and `cf_yield`, at h = 1 and 12,
   market and sector ranking: mean forward return by quartile and by decile. Beside each
   mean give the median return, the mean within-date percentile rank of the return, and the
   mean after winsorising returns at the 1st and 99th percentile of each date. IC sees only
   ranks while the spread sees means, so a few very large winners can split the two; say
   whether they do. Sector deciles are thin: state the names per bucket.
3. **Place the loss-makers.** For each signal, count the names with a negative value per date
   and per bucket, and give their return against the non-negative names in the same bucket.
   For `book_to_market` and `ebit_ev_yield`, also split by the sign of `earnings_yield`, as
   their own negatives mean something else (negative equity, negative operating profit).
4. **Test whether removing them flips the spread.** Set negative values to absent **before**
   ranking, so names are re-ranked among non-loss-makers, and recompute IC, spread and top
   excess with EWC t. Report the paired per-date change in spread against the full ranking.
   Do the same with loss-makers defined by `earnings_yield` for all five signals. State the
   answer for each signal as flips, shrinks or unchanged.
5. **Split by size at the time.** Rank names by market cap at each formation date and repeat
   the spread, with and without loss-makers, in the larger and smaller half. The lab does
   not expose market cap; one way is a copy of the panel with every non-null annual
   `net_income` set to a constant, so cap = constant / `earnings_yield` (clear the copy's
   `_memo` first; keep USD reporters only). Check the derived cap of three known names. A
   negative spread found mostly in the smaller half fits "the panel kept names that grew
   later". Both halves are still survivors, so this shows a direction, not a size.
6. **Compare with a survivorship-free benchmark.** Download
   `https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Portfolios_Formed_on_E-P_CSV.zip`
   to a new empty temp directory (don't commit it; record the download date and last month).
   It is built on CRSP, which includes delisted stocks, and has a separate `<= 0` earnings
   bucket. Over the months of our h = 1 returns, compare the `<= 0` bucket, the quintiles
   of positive earners and their top-minus-bottom spread with the same cut of our panel
   (market ranking), equal- and value-weighted. Name the differences that are not
   survivorship: French's NYSE breakpoints, June rebalancing, lagged price, and all stock
   sizes. Call the gap "indicative", never "the survivorship bias".
7. **Write the note.** Sections: header (date, data, command, reproduction check), the answer in
   five lines or fewer, one section per question in the order of steps 2 to 6, what it means
   for a long-only top-quartile value screen, limits, script. Label every result exploratory,
   state how many cells were looked at, and separate what was measured from what is
   inferred. Compare with `value-quality-run.md` section 8, where conditioning on ROIC
   removed the effect and conditioning on gross profitability did not.
8. **Link it and commit.** Add the README index row in the table's format, and one line in
   `value-lab-run.md` section 9, item 4, pointing to the note. Change no other text or
   verdict there. If the finding suggests follow-up work, list it in the note as a proposal.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The note reproduces the published sector-ranked `earnings_yield` spread and IC at h = 1 and h = 12, or explains the difference.
- [ ] #2 Quartile and decile returns (mean, median, mean return rank, winsorised mean) are given for all five signals at h = 1 and 12.
- [ ] #3 For each of the five signals the note says whether excluding loss-makers flips, shrinks or leaves the spread, with the paired change and its t.
- [ ] #4 The note says whether the negative spread sits in the larger or smaller half by market cap at the time.
- [ ] #5 The Ken French E/P comparison covers the same months, includes the `<= 0` bucket, and lists the non-survivorship differences.
- [ ] #6 The note states what the result means for a long-only top-quartile value screen, and what remains unexplained.
- [ ] #7 The full script is in the note, and running it again offline (with the French file downloaded) gives the note's figures.
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Only the three files under Files changed; nothing was written to the shared store.
- [ ] #2 `uv run pytest -m ""`, `uv run ruff check` and `uv run pyright` pass.
- [ ] #3 README index row and the pointer from `value-lab-run.md` are in the same commit.
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_025f92addd20, worktree task-293

round 1 sent: 8 findings
<!-- SECTION:NOTES:END -->
