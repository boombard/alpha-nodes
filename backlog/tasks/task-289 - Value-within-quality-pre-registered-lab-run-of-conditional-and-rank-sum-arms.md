---
id: TASK-289
title: 'Value within quality: pre-registered lab run of conditional and rank-sum arms'
status: Done
assignee: []
created_date: '2026-12-19T10:03:47Z'
updated_date: '2026-12-24T02:48:34Z'
labels:
  - research
  - valuation
  - signal-lab
milestone: m-18
dependencies:
  - TASK-286
  - TASK-297
  - TASK-298
priority: medium
ordinal: 274000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Why

TASK-286 found no value signal with a confirmed IC. The best-evidenced follow-up is value among profitable firms.
In the US evidence, value conditioned on gross profitability, or a value-plus-profitability rank sum, beats value
alone, also after costs. This run tests that on the TASK-286 panel, pre-registered, and also when value alone
shows nothing. Gross profits-to-assets, the papers' measure, carries the confirmatory tests. Pre-tax ROIC, the
measure our blend uses, is exploratory. The answer says whether profitability should shape how value enters
the blend; this task changes no config. Plan: `backlog/docs/doc-2 - Value-within-quality-plan.md` (rulings
2026-12-22).

## Files

- Create: `documentation/research/value-quality-preregistration.md` (committed before the first run)
- Create: `runs/lab_value_quality.yaml`
- Create: `documentation/research/value-quality-run.md`
- Modify: `documentation/research/value-signals.md` (a "Measured" pointer in section 3.3; evidence not rewritten)
- Modify: `documentation/research/value-lab-run.md` (one-line pointer in section 9)
- Modify: `documentation/research/README.md` (index the two notes)
- Modify: `packages/alpha_nodes/tests/test_shipped_run_configs.py` (the config parses)

## Interfaces

- Consumes: `gross_profitability`, `roic_pretax_mean` (t02); `ArmSpec`, `DifferenceSpec`, `DifferenceRow`,
  arm kinds `restricted`, `conditional` and `rank_sum` (t03).

## Steps

1. **Read.** value-signals.md (3.3, 8), value-lab-preregistration.md and value-lab-run.md (shape, panel, data
   limits, open points), and design/finance/evaluation.md (arms, differences, Multiple testing).
2. **Operator: bring the store up to the new schema.** On main: `lensgraph sources upgrade --config
   runs/lab_value.yaml` (`--dry-run` first), then `lensgraph sources renormalise fundamentals edgar` and
   `... yfinance` (offline, from stored raw responses). Over the 791 US_broad names, record how many have
   `GrossProfit` tagged, derived or none, and how many hold `gross_profitability` and `roic_pretax_mean`. Choose
   `formation_start` from coverage only, with TASK-286's rule plus "and holding `gross_profitability`". Read no returns.
3. **Write and commit the pre-registration** before any run. It holds:
   - **Signals:** `earnings_yield`, `book_to_market`, `ebit_ev_yield`, `gross_profitability`, `roic_pretax_mean`.
   - **Arms:** for each value signal × profitability measure, `restricted`, `conditional` and `rank_sum` (18
     arms, named `<ey|btm|ebitev>_<gpa|roic>_<kind>`, e.g. `ey_gpa_conditional`).
   - **Differences:** per pair, conditional - restricted, rank_sum - restricted, and rank_sum - the
     profitability signal alone.
   - **Confirmatory family** (Holm over 4): the IC differences `ey_gpa_conditional - ey_gpa_restricted` and
     `ey_gpa_rank_sum - ey_gpa_restricted`, sector ranking, US_broad, h = 1 and h = 12, expected sign positive.
     Everything else is exploratory, including GB and DE.
   - **Expected ranges:** take them from value-signals.md 3.3 (Novy-Marx 0.54 against 0.40 %/month; NMV net 0.77
     against 0.42). Check the sketch's "0.68 against 0.41" against the paper (Zotero) and quote the table used.
   - **Power:** the minimum detectable IC difference at the nu of h = 12, using TASK-286's per-date IC
     variance (a fact already seen, not these arms' results).
   - **Verdict rule:** "conditioning improves value (measured)" when a cell passes Holm at 5 % with the
     expected sign; otherwise "not shown at this power". A pass names the evidence row for a follow-up task.
   - **Caveats:** GP/A versus `roic_pretax_mean`; the evidence is mostly US, with Europe on a pooled
     ex-North America sample (1990-2009); TASK-286's panel limits (791 EDGAR names, from 2010, current
     listings); and the restricted baseline's reason.
4. **Run.** Write `runs/lab_value_quality.yaml` (TASK-286's panel and costs; horizons 1, 3, 6, 12; market and
   sector ranking; quartiles; no `periods`). Run `uv run alpha-nodes lab runs/lab_value_quality.yaml --store
   <main store>`, then rerun with `--offline` and confirm the report is the same.
5. **Results note.** A TIERED table with the 4 confirmatory cells and their Holm-adjusted p. EXPLORATORY
   tables: every arm against its value signal alone and its profitability alone, with IC, spread and top excess
   gross and **net** (`spread_net`, `top_excess_net`); ROIC arms; GB and DE. Then the data limits, the verdict,
   and a short pointer for TASK-293: what the conditional arm says about loss-makers, labelled exploratory.
6. **Checks.** `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The pre-registration commit precedes the first commit holding any arm result (git log).
- [x] #2 The results note gives the 4 confirmatory IC differences with EWC t and Holm-adjusted p, and a verdict per cell.
- [x] #3 Each arm is compared with each of its signals alone, gross and net of costs (results note tables).
- [x] #4 The measure and sample differences from the literature (GP/A against ROIC, US-heavy evidence, panel limits) are stated in both notes.
- [x] #5 `runs/lab_value_quality.yaml` parses (`test_shipped_run_configs.py`), and the `--offline` rerun reproduces the report.
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest -m ""` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-22, from TASK-286 planning: the value lab panel is US_broad on EDGAR (tiered) with GB/DE as an exploratory yfinance appendix, whole window only (EDGAR starts ~FY2009, so no pre/post-2009 split), config runs/lab_value.yaml, lab signals from TASK-292. The fundamentals schema has no gross-profit or COGS line, so a gross profits-to-assets arm needs a new canonical line item first (EDGAR GrossProfit / CostOfRevenue tags, yfinance Gross Profit); until then roic_pretax_mean is the only profitability arm, and the lab needs it as a point-in-time signal too (TASK-292's path).

Worker: dispatch ctx_a5bb1582a38b, worktree task-289

round 1 sent: 3 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-289: Value within quality, pre-registered lab run of the conditional and rank-sum arms.

Worker summary: the pre-registration (df80326e) was committed before the config and the results. runs/lab_value_quality.yaml has 18 arms and 18 differences over GB, DE and US_broad, with formation_start 2012-02-01 (chosen from coverage only). A test pins the config to the pre-registration. Results are in documentation/research/value-quality-run.md.
- Confirmatory: all four IC differences are positive (+0.004 to +0.010, t 0.5 to 1.3) with Holm-adjusted p 0.93 to 1.0. That reads as "not shown at this power": the differences are inside the registered range and not distinguishable from zero. With EWC nu=12, the minimum detectable IC is 0.019-0.021 at h=1 and 0.043-0.071 at h=12.
- Exploratory: conditional beats restricted in 12 of 12 US sector IC cells, strongest with roic_pretax_mean (ebitev_roic_conditional h=12 +0.048, unadjusted p 0.008). It also fixes the negative spread that loss-makers cause (pointer to TASK-293).
- Checks: pytest -m "" 3655 passed, 3 skipped; ruff and pyright clean. The --offline rerun reproduced identical results.

Rounds: 2. Round 1 had three wording findings: unrecorded departures, conditional overclaimed against rank_sum, and the confirmatory differences overclaimed as literature-sized. All were fixed in round 2.
Verdict: ready for human review.

Open points:
- The worker ran the TASK-296 operator steps (sources upgrade, offline renormalise of edgar v2 and yfinance v4) from the task-289 worktree against the shared .lensgraph store. Cached quality_value and price_vs_fundamentals verdicts will re-run with LLM spend.
- Both lab runs were --offline with a placeholder SEC user agent, so prices were not topped up online. The pre-registration said online then offline; this is recorded as a departure.
- formation_start 2012 is two years later than TASK-286, so power is lower.
- The run-wide Holm count (1 of 3,312) is the DE earnings-yield spread cell, marked not a finding.
- Report JSONs: .lensgraph/lab/lab_value_quality-20261223T054851Z.json and ...T055038Z.json.

Landed cd8252d6..cd8252d6 on main
<!-- SECTION:FINAL_SUMMARY:END -->
