---
id: TASK-126
title: M9.1 Signal-lab library evaluation and momentum spike
status: Done
assignee: []
created_date: '2026-12-08T03:34:57Z'
updated_date: '2026-12-08T04:39:12Z'
labels:
  - finance
  - research
milestone: m-9
dependencies: []
references:
  - documentation/design/finance/evaluation.md
  - documentation/research/price-behaviour.md
ordinal: 122000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A research task, not a build. Before any signal-lab code is written, survey factor-research tooling against writing our own, run a spike that reproduces a known result, and end with a recommendation the user approves. The remaining M9 tasks are detailed only after that decision (M9.2, plan).

The signal lab (design/finance/evaluation.md, Evaluation; milestone m-9) needs, per market: a point-in-time price panel from the source store, forward returns over several horizons, per-date ranking within peer groups (market, optionally sector), and metrics: rank IC with overlap-robust (Newey-West or equivalent) t-stats, quantile spreads, decay over horizons, period and market splits, and turnover with an assumed cost. The peer-rank kernel and metrics are reused by M10 (peer ranking in lenses) and M12 (lens backtests), so whatever is chosen must sit under `alpha_nodes` code without dragging research dependencies into the app.

## Files
- Create:
  - `documentation/research/library-evaluation-signal-lab.md` (the report)
  - `spikes/m9-signal-lab/` (throwaway spike: scripts and a README with the commands; data and stores under `spikes/m9-signal-lab/.spike_state/`, already gitignored)
- Modify:
  - `documentation/research/README.md` (a short "Library evaluations" section: what these reports are, the report outline below, and that M13 will add one)

No change to `packages/`, `pyproject.toml` or `uv.lock`. Candidate libraries are tried with `uv run --with <pkg>==<version> python spikes/m9-signal-lab/<script>.py`, never added to the workspace.

## Interfaces
- Consumes:
  - `lensgraph.sources.catalog.build_source_store(cfg, store_root, blobs, *, clock=None, offline=None, read_only=False)`, `SourceStore.ensure(dataset, entities, interval)` and `SourceStore.query(dataset, entity, interval, *, as_of=None)` (design/core/source-store.md, Source store); the `sources:` block of `runs/m4_prices.yaml` for the yfinance `prices` provider.
  - `alpha_nodes.series.total_return(prices)` and `alpha_nodes.kernels.returns.skip_return(x, lookback, skip)` for the 12-1 signal; `alpha_nodes.conventions` (`BARS_PER_MONTH`, `BARS_PER_YEAR`).
  - Ken French data library via the `quant-research` skill's scripts (6 portfolios formed on size and prior 12-2 return; the momentum factor).
- Produces: no code interface. The report, whose recommendation fixes the interfaces M9.2 will detail.

## Steps
- [ ] Read design/finance/evaluation.md (Evaluation; Calculation layers; Prices and point-in-time; Known data limitations), overview.md D9, D20, D24, documentation/research/price-behaviour.md (sections 3.4, 5 and 7), and `alpha_nodes/kernels/` and `alpha_nodes/series.py`.
- [ ] **Survey.** Starting points, not a closed list: alphalens-reloaded (looks thinly maintained), its siblings pyfolio-reloaded and empyrical-reloaded, statsmodels (HAC / Newey-West), linearmodels (Fama-MacBeth with kernel covariance), and writing our own on numpy/scipy. Search for others actively used for cross-sectional factor research in Python (e.g. single-factor IC / quantile tear-sheet tools, Qlib's analysis module) and include each credible one; record what was searched and what was dropped with a one-line reason.
- [ ] For each candidate, record with sources and the date checked: latest release and date, commits and active maintainers over the last 12 months, open issues and response, licence, Python 3.13 and pandas 3 support (install it with `uv run --with` and import it; record the result), install weight (transitive dependencies, wheel sizes), statistical correctness (how it computes IC and its t-stat; whether overlapping forward returns are handled; read the code, not the docs), group-wise ranking (per-date ranks within market / sector), and fit with our conventions (numpy kernels, pandera-validated frames, pydantic models, no pickle).
- [ ] Break the lab into components and give a verdict per component (use library X / write our own / wrap X): panel loader from the source store, forward returns, peer-rank, rank IC, overlap-robust t-stat, quantile spreads, decay, turnover and cost, period / market splits, report output (CLI text, notebook, HTML). The panel loader and peer-rank are expected to be ours; say if the evidence points otherwise.
- [ ] **Spike.** With the leading option per component, compute monthly 12-1 momentum (formation at month-end, skip one month, 252/21 bars as in `skip_return`) on a pinned list of about 100 current US large caps (e.g. today's S&P 100 members with prices back to 1994; list kept in the spike), prices fetched into a spike-only store under `.spike_state/` (never the user's `.lensgraph`). Over 1995-01 to 2008-12 report: mean monthly rank IC at a 1-month horizon with its t-stat; top-minus-bottom quartile spread per month, its mean and Newey-West t-stat (lag stated); and at a 3-month horizon with overlapping returns, the naive and the Newey-West t-stats side by side.
- [ ] Cross-check the spike: (a) recompute the 1-month rank IC series in plain numpy/scipy (`scipy.stats.spearmanr` per date) and show it matches the library's to 1e-9, or explain the difference; (b) compare the quartile spread with Ken French's large-cap winners minus large-cap losers (6 portfolios on size and prior 12-2, Big High minus Big Low) over the same months: both means, signs and the correlation of the two monthly series. Expected: a positive spread in both. State the survivorship bias (current members only, so dead losers are missing) and which way it pushes the result.
- [ ] Write the report: (1) header (date, question, scope); (2) requirements, from design/finance/evaluation.md and the milestone; (3) candidates table, one row per library, columns as in step 3; (4) component verdicts; (5) spike results and the cross-checks, with the commands to reproduce them; (6) **recommendation**: the choice per component, package placement (a new workspace package such as `packages/signal_lab`, or an optional dependency group on `alpha_nodes`, with the reason) and which pieces go into `alpha_nodes` proper for M10/M12 reuse; (7) risks and what would change the choice; (8) a proposed task list for the rest of M9 (title, Files, one-line scope each) up to the demo gate; (9) sources.
- [ ] Add the "Library evaluations" section to `documentation/research/README.md`. Run `uv run pytest -q`, ruff, pyright (nothing in `packages/` changed, so they pass as before).
- [ ] Commit: `docs(research): signal-lab library evaluation and momentum spike (TASK-<n>)`. Commit the spike scripts and README; `.spike_state/` stays ignored.

Out of scope: any code in `packages/`; adding a dependency to the workspace; the UK / European demo markets (M9 build tasks); a full tear-sheet; deciding M13's portfolio libraries; changing glossary entries.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 documentation/research/library-evaluation-signal-lab.md compares every credible candidate and writing our own on maintenance, licence, Python 3.13 / pandas 3 support (tried, not assumed), dependency weight, statistical correctness, group-wise ranking and fit, with sources and dates
- [x] #2 The report gives a verdict per lab component and one recommendation: library choices, package placement, and which pieces go into alpha_nodes for M10/M12 reuse
- [x] #3 The spike reports 1995-2008 US large-cap 12-1 momentum: rank IC with t-stat, quartile spread with Newey-West t-stat, and naive vs Newey-West t-stats for an overlapping 3-month horizon
- [x] #4 The spike's IC matches a plain scipy recomputation, and its spread is compared with Ken French's large-cap momentum (means, signs, correlation), with the survivorship bias stated
- [x] #5 The report ends with a proposed task list for the rest of M9; packages/, pyproject.toml and uv.lock are unchanged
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
Worker: dispatch ctx_58d5aa0d88d8, worktree task-126

round 1 sent: 6 findings (head af790dc)

round 1 addendum: +2 findings (ml4t-diagnostic candidate, ml4t-backtest for M12)

round 1 addendum: +1 finding (speed benchmark, vectorbt for M12)

round 2 sent: 3 findings (head 9939eb8)

User approved the recommendation (own signal lab) 2026-12-08; round 4 sent: record approval, make spike French fetch self-contained (head 5b42450)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-126 review summary

Worker summary: research report documentation/research/library-evaluation-signal-lab.md, the research README section "Library evaluations", and a throwaway spike in spikes/m9-signal-lab/ (fetch, universe, lab, run_spike, bench). Commits af790dc, 8a131b8, 9939eb8, 5b42450, b1b727a. spikes/m9-signal-lab/french.py downloads the Ken French data directly (no skill dependency). No change to packages/, pyproject.toml or uv.lock. Checks: pytest 1983 passed, ruff clean, pyright 0 errors.

Recommendation: write the signal lab ourselves in alpha_nodes (numpy kernels plus an evaluation/ subpackage), with no new runtime dependency. statsmodels goes in the dev group as a Newey-West test oracle. alphalens-reloaded (maintenance mode) and ml4t-diagnostic 0.2.1 are spike-only cross-checks. ml4t-diagnostic adds 36 packages and 520 MB (polars and pyarrow mandatory), has one maintainer, reports a naive IC t-stat in analyze_signal, and has no sector ranking. Its compute_ic_hac_stats equals our Newey-West t exactly with use_correction=False. ml4t-backtest and vectorbt are noted for M12.

Spike: 12-1 momentum on 89 current US large caps, 1995-2008. 1m rank IC 0.031 (NW t 1.95, lag 4). Quartile spread 0.84%/month (NW t 1.85). Ken French Big High minus Big Low 0.72%/month, correlation 0.86. Survivorship bias judged to understate the spread.

Speed (synthetic data, monthly formation): 3000 tickers x 30y 12.8 s / 1.6 GB; 500 tickers 6.1 s / 0.4 GB. Daily formation: 281 s / 3.1 GB at 3000 tickers. Quartile spreads (per-date qcut) dominate; the fix (derive them from percentile ranks) is proposed, not built. ml4t is no faster (23.5 s / 2.1 GB). Proposed M9.2 budget: under 30 s and 3 GB at 3000 tickers monthly, under 15 s at 500.

Rounds: 4. Round 1 had 6 review findings plus 3 from the user (add ml4t-diagnostic, note ml4t-backtest/vectorbt for M12, speed benchmark). Round 2 had 3 (memory figure, typo, vol_63 mask). Round 3 had no findings. Round 4 (user feedback): record the approval, make the French fetch self-contained; reviewed with no findings.

Verdict: meets the acceptance criteria. Started despite the m-8 milestone wait (TASK-118 open), on the user's instruction.

Open points:
- The user approved the recommendation on 2026-12-08 (recorded in the report). The spike lands; TASK-127 has a note to delete it in M9's final cleanup.
- Rulings: HAC small-sample correction on by default in our future kernel (the spike headline is off, to match statsmodels); NW lag rule clamped to [1, n//2]; universe trimmed to 89 tickers; file-level pyright directives on spike files; the speed budget comes from synthetic data and should be re-checked on real UK/European data.
- Findings for M9 to plan: the store calendar starts 2006-12-08, so it can't serve earlier history (patched in the spike only); a ticker with no bars in a batch trips the circuit breaker and aborts ensure; renamed tickers lose their history.
- Nits not worth a round: the bench.py load_panel docstring says .npy but the file is .npz; the cached panel goes stale if make_panel changes (delete .spike_state/).

Landed 4351d94..4351d94 on main
<!-- SECTION:FINAL_SUMMARY:END -->
