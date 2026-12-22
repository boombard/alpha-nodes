---
id: TASK-286
title: 'Value lab run: pre-registered IC of value signals'
status: Done
assignee: []
created_date: '2026-12-19T10:03:40Z'
updated_date: '2026-12-22T06:11:26Z'
labels:
  - research
  - valuation
  - signal-lab
milestone: m-18
dependencies:
  - TASK-272
  - TASK-292
priority: medium
ordinal: 271000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
From TASK-272 (research/value-signals.md, section 8 tasks 2 and 8). Measure the value signals' rank IC before any of them carries weight in `mu`. This is a pre-registered lab run in the shape of research/signal-lab-candidates-run.md. **Planned 2026-12-22 (user rulings below); depends on TASK-292 (lab fundamental signals), which builds the signals.**

## Rulings (user, 2026-12-22)

- **Panel.** US_broad (top 1,000 US listings by market cap, as `runs/lab_us_broad.yaml`) on **EDGAR point-in-time fundamentals** carries the confirmatory tests. GB and DE run on yfinance fundamentals as an **exploratory appendix**: their stored history starts at FY2021 (about 5 annual periods, about 4 years of formation dates, `filed_at` null, so known from `period_end + 90 days`, and restatement look-ahead). They are labelled restatement-biased and too short to test, and no verdict is drawn from them.
- **Periods.** The whole window only, no split. EDGAR XBRL company facts start around FY2008/09, so the registered pre/post-2009 split is impossible. This supersedes "pre and post 2009" in AC #2 and in the note's task 2.
- **Signals.** The two production fields `earnings_yield` and `owner_earnings_yield`, plus four lab-only candidates: `ebit_ev_yield`, `book_to_market`, `cf_yield` and `earnings_yield_5y` (definitions frozen in TASK-292).
- **Confirmatory family (Holm over 4).** `earnings_yield` and `owner_earnings_yield`, **sector ranking** (sector within the market, the lab's `sector` ranking), rank IC, US_broad, whole window, **h = 1** (the horizon the blend uses) and **h = 12** (value's horizon in the literature). Everything else is exploratory: the candidates, h = 3 and 6, market ranking, spread and top excess, the horizon profile, and GB and DE.

## Facts that shape the run (checked 2026-12-22)

- The shared store holds EDGAR facts for 5 tickers only; the US_broad names need a one-off EDGAR fetch (network, `ALPHA_NODES_SEC_USER_AGENT` set locally, never committed; 5 requests/s, about 1,000 company-facts documents). The lab config's `sources.providers.fundamentals` must be `[edgar, yfinance]` (the MVP configs use `[yfinance]` only). Any US name that falls back to yfinance is not point-in-time: report the count and leave those names out of the tiered cells.
- Formation starts when EDGAR coverage is broad: pick `formation_start` from the fetched data (the first month-end with at least `min_names` names holding `earnings_yield` in enough sectors), record that choice in the pre-registration **before** computing any forward-return metric. Expect about 2010-01.
- Survivorship: current listings only. For value this likely flatters the IC (cheap names that later failed are missing); state it, with research/signal-lab-survivorship.md.
- Power: about 16 years of monthly dates at h = 12 gives few effective observations. A null is "not shown at this power", not absence. Pre-register the expected IC range from research/value-signals.md (post-2007 value is about zero in every free series) and the minimum detectable IC.

## Files

- Create: `documentation/research/value-lab-preregistration.md` (written and committed **before** the run: signals and definitions, markets and panel rules, `formation_start`, horizons, rankings, the confirmatory family and Holm, expected ranges, power, the verdict rule below, and the UK comparison plan)
- Create: `runs/lab_value.yaml` (US_broad with EDGAR; GB and DE screens as in `runs/lab_candidates.yaml`; horizons 1, 3, 6, 12; market and sector ranking; quartiles; costs as the existing lab configs; no `periods`)
- Create: `documentation/research/value-lab-run.md` (results note; TIERED and EXPLORATORY labels as in signal-lab-candidates-run.md, section 2)
- Modify: `documentation/research/value-signals.md` (a short "Measured" pointer in section 2 to the results note; do not rewrite the evidence)
- Modify: `documentation/research/README.md` (index the two new notes)
- Modify: `packages/alpha_nodes/tests/test_shipped_run_configs.py` (the new config parses)

## Steps

1. Read research/value-signals.md (sections 2, 3.5, 6, 8), research/signal-lab-candidates.md (its pre-registration) and signal-lab-candidates-run.md (the results-note shape), and design/finance/evaluation.md (Multiple testing, Running it).
2. Fetch EDGAR fundamentals for the US_broad members (operator step: the lab's loader with network on; record the count fetched, empty and failed). Choose `formation_start` from coverage only (no returns read).
3. Write and commit the pre-registration note. Verdict rule per signal: **enter `mu` (measured)** only if it is in the confirmatory family, passes Holm at 5 % and has the expected (positive) sign at the horizon the blend would use; **lab-only** if its sign is as expected with unadjusted p < 0.05 somewhere, or it is a candidate; otherwise **drop** (state the reason). A verdict that enters `mu` names the evidence row (market, horizon, IC) for a follow-up task to write; this task does not edit run configs.
4. Write `runs/lab_value.yaml`, run `uv run alpha-nodes lab runs/lab_value.yaml`, then rerun `--offline` to confirm the report is reproducible.
5. UK comparison (note task 8): report the GB value IC (exploratory, FY2021+ window) next to the AQR `HML FF` GBR and Northumbria UK value series over the same months, fetched to a temp directory as in research/value-signals.md 3.5 (licences unclear: not committed). Say plainly that the overlap is about 4 years and cannot settle which series our screen resembles.
6. Write the results note: tiered table, exploratory tables, data limits (EDGAR start, yfinance depth and restatement, fallback names, survivorship), and the per-signal verdict. Per the TASK-287 note below, rerun the TASK-287 correlation and ridge comparison (blend-gate-diagnostics.md, section 8 script) with the measured ICs and record whether `weighting: ic` still fits.
7. `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.

Results set the `earnings_yield` evidence row (measured or still unmeasured; TASK-285 set it unmeasured). They also gate note tasks 3, 7, 9 and 10 (EV field, value horizon in the blend, Ep conventions, composite arms) and TASK-289, which reuses this config and panel.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Pre-registration fixed before results: signals, markets, horizons, periods, Holm family
- [x] #2 IC per value signal per market and horizon, pre and post 2009, with the data limits stated
- [x] #3 GB value IC reported next to the AQR and Northumbria UK series
- [x] #4 Verdict per signal: enter mu (measured), lab-only, or drop
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-21, from TASK-287 (documentation/research/blend-gate-diagnostics.md, section 5.3 and follow-up D): a correlation-aware (ridge) live blend is parked until this run measures the ROIC and earnings-yield ICs. On the current priors, ridge changes at most 3 of the top 20 per market, and per-market rank correlations of the signals are -0.28 to +0.38. Once this run has measured ICs, rerun the TASK-287 correlation and ridge comparison (script in its section 8) with them, and record whether `weighting: ic` still fits.

Worker: dispatch ctx_af408d76ec45, worktree task-286

round 1 sent: 4 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## Summary (TASK-286)

The value lab run is done and no value signal enters mu.

**Commits**
- The pre-registration (`value-lab-preregistration.md`), `runs/lab_value.yaml` and a config-shape test were committed before the run.
- `value-lab-run.md` holds the results. The research README index and a pointer in `value-signals.md` are updated.

**Results**
- All 4 confirmatory cells fail Holm, with an adjusted p of 1.0. These are `earnings_yield` and `owner_earnings_yield`, sector-ranked, US_broad, at h = 1 and h = 12. Their ICs run from 0.007 to 0.017.
- All 48 US IC cells are positive but small. Only `ebit_ev_yield` (market, h = 1) has an unadjusted p below 0.05.

**Verdicts**
- `earnings_yield` and `owner_earnings_yield` are dropped. Here "Drop" means not shown at this power and not admitted to mu. It is not evidence against value, and the evidence row stays unmeasured.
- The other 4 signals stay lab-only.

**Review**
- Round 1 had 4 doc findings: a reproducible UK-series source, the detectable-IC figures at nu = 13, a table spacing point (already fine, so no change) and a note on what "Drop" means.
- The reviewer checked the commit order and spot-checked the numbers against the report JSON.

**Verdict:** ready for human review. The full run had 3585 passed and 3 skipped, and ruff and pyright are clean.

## Open points / rulings

1. US_broad is pinned to the 791 names that have EDGAR statements. The screened top 1,000 had 207 names with yfinance-only data, which is not point-in-time. The panel is therefore a fixed list tilted to large US-GAAP 10-K filers, from 2010 onward. TASK-289 inherits this unless its planning changes it.
2. The formation start is the first month-end with at least 20 names and at least 8 sectors holding 5 or more names. That date is 2010-02-26.
3. Section 7 of the registration said "somewhere (any market)". This contradicts the ruling that no verdict is drawn from GB/DE. The verdict was applied to US_broad only, and the literal reading is shown as a row in the verdict table.
4. The registration said survivorship flatters value. The results note corrects this: the top-by-current-market-cap rule also keeps expensive winners, so the net sign is unknown.
5. Sector-ranked top-minus-bottom quartile spreads are negative for both production yields (-7.9 % at h = 12, t -2.3) while the IC is positive. Any long-only top-quartile value screen needs this investigated first.
6. The TASK-287 ridge rerun is a sketch only. It used a raw IC of 0.0074 for every market, and ROIC is still a prior. Its result is that `weighting: ic` still fits.
7. Operator step: EDGAR data for 1,000 US names and GB/DE yfinance fundamentals were fetched into the shared `.lensgraph` store. EDGAR runs need `ALPHA_NODES_SEC_USER_AGENT` exported from `.env`, even with `--offline`, because the settings do not read `.env`.

Landed 7d31c871..7d31c871 on main
<!-- SECTION:FINAL_SUMMARY:END -->
