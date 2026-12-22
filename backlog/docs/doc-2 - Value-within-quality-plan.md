---
id: doc-2
title: Value within quality plan (TASK-289)
type: specification
created_date: '2026-12-22T12:00:00Z'
---

# Value within quality: plan (TASK-289, milestone m-18)

Planned 2026-12-22 with the user. Global rules: `doc-1 - Implementation-plan.md` (Global Constraints). Evidence:
`documentation/research/value-signals.md`, section 3.3 and section 8 task 4. Panel and its limits:
`documentation/research/value-lab-run.md` (TASK-286).

## Goal

Test, in the signal lab, whether value works better among profitable firms, the best-evidenced value follow-up.
Novy-Marx (2013) and Novy-Marx-Velikov find that conditioning value on gross profitability, or ranking on a
value-plus-profitability rank sum, beats value alone even after costs. We measure both on the TASK-286 panel,
with gross profits-to-assets (the papers' measure) as the confirmatory profitability measure and
`roic_pretax_mean` (the measure the live blend uses) as an exploratory one.

## Architecture

- **Data (t01).** The fundamentals dataset gains a canonical line item `gross_profit`. EDGAR fills it from the
  `GrossProfit` tag, or as revenue less cost of revenue. yfinance fills it from its "Gross Profit" row. Stored
  rows get the column through `lensgraph sources upgrade` and a renormalise from the stored raw responses, so
  nothing is downloaded again. The AI lenses see the new column in their fundamentals evidence (user ruling
  2026-12-22).
- **Lab signals (t02).** Two point-in-time profitability signals, `gross_profitability` and
  `roic_pretax_mean`, built on TASK-292's fundamental path. Neither is divided by market cap.
- **Lab arms and differences (t03).** `LabSpec.arms` builds a new ranked signal from a value signal and a
  profitability signal, within the same peer group the ranking uses:
  - `restricted`: value over the names that hold the profitability signal;
  - `conditional`: value over the names in the top half of profitability;
  - `rank_sum`: the mean of the two peer percentiles.

  `LabSpec.differences` reports paired per-date differences (a minus b) of rank IC, spread and top excess,
  with the lab's EWC t.
- **Run (t04 = TASK-289).** It is pre-registered, then run on `runs/lab_value_quality.yaml`, with a results note.
  The run changes no production config.

## Global Constraints

- Line item name `gross_profit`: money, nullable, null for banks and insurers. Never 0 for missing.
- Lab signal names `gross_profitability` (latest complete `gross_profit / total_assets`) and `roic_pretax_mean`
  (the production `CapitalReturns` field, known on the date).
- Arm kinds are exactly `restricted`, `conditional` and `rank_sum`. `conditional` keeps the names whose
  profitability peer percentile is `>= 0.5`. Every arm's peer group is the ranking's: the sector under `sector`
  ranking, the market under `market` ranking.
- The baseline for "value alone" in a confirmatory difference is the `restricted` arm (same names as the arms),
  not the plain value signal.
- Confirmatory family (pre-registered in t04, Holm over 4): the paired IC difference of
  `ey_gpa_conditional - ey_gpa_restricted` and `ey_gpa_rank_sum - ey_gpa_restricted`. Ranking is
  `sector`, the market is US_broad, the window is the whole window, and the horizons are h = 1 and h = 12.
  Everything else is exploratory.
- Normaliser versions: EDGAR company facts `"1"` → `"2"`; yfinance fundamentals `"3"` → `"4"`.
- Lab-only: no production `Valuation` field, blend weight, evidence row or `runs/mvp*.yaml` changes.
- Tests never fetch. The upgrade, the renormalise and the lab run are t04's operator steps.

## Review Focus

- **Look-ahead in the profitability signals.** They must follow the known-on rule and the 15-month staleness
  rule like the value signals. A restatement takes effect only from its filing date. (t02 tests)
- **`roic_pretax_mean` parity.** The lab value must equal production `CapitalReturns` on the periods known on
  the date, with the same guards (capital ≤ 0 skipped, the 1 % revenue scale). A third copy of the maths, rather than
  reuse of the production kernels, is a finding. (t02 parity test)
- **The `gross_profit` derivation.** Revenue less cost of revenue must use the same period and filing for both
  inputs, and never mix a tagged value with a derived one in one period. Banks and insurers stay null.
  (t01 tests on the KO/AAPL replay fixtures and a synthetic filing)
- **Schema change fallout.** Fixtures that build a full fundamentals frame need the column. Stored rows are NULL
  until renormalised. The AI lenses' evidence now carries `gross_profit` (expected, user ruling). (t01)
- **Peer group of the median.** Under sector ranking the conditional filter is a sector median, not a market
  median. A sector below `min_group` after filtering is absent. (t03 kernel and metrics tests)
- **Universe mismatch.** An arm minus the plain value signal mixes the filter with dropping the names that have no
  profitability, Financials among them. The confirmatory differences use `restricted`. (t03 and t04)
- **Paired differences.** Differences use only the dates where both series are defined, and the t comes from the
  per-date difference series, not from the difference of two ts. (t03 tests)
- **Pre-registration before results.** The note is committed before the first run, and the commit order is
  checked. `formation_start` is chosen from coverage only. (t04)

## Overlap between parallel tasks

t02 and t03 can run at the same time and share three files: `evaluation/models.py` (t02 adds two
`SignalName` entries; t03 adds new classes and `LabSpec` fields), `design/finance/evaluation.md` (separate
bullets) and `notebooks/signal_lab_guide.py` (separate sections). The hunks are disjoint, so a merge is cheap.

## Milestones

**m-18, value within quality.** Demo: `uv run alpha-nodes lab runs/lab_value_quality.yaml --offline` prints the
arms next to each signal alone (gross and net of costs) and the differences table. The results note
`documentation/research/value-quality-run.md` states the 4 Holm-adjusted confirmatory p-values and the verdict.

## Tasks

| Draft | Title | Depends |
|---|---|---|
| t01-gross-profit-line-item | Fundamentals: canonical `gross_profit` line item (EDGAR and yfinance) | none |
| t02-lab-profitability-signals | Signal lab: point-in-time `gross_profitability` and `roic_pretax_mean` | t01 |
| t03-lab-arms-and-differences | Signal lab: profitability arms and paired differences | none |
| t04-value-within-quality-run (refines TASK-289) | Value within quality: pre-registered lab run | t02, t03 |
