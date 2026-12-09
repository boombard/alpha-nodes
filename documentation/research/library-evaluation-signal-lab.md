# Signal-lab library evaluation and momentum spike (M9.1, TASK-126)

## 1. Header

- **Date:** 2026-12-08. Library facts were checked on this date (PyPI JSON, GitHub API, release notes, installs).
- **Question:** which factor-research tooling, if any, should the signal lab (design/finance/evaluation.md, Evaluation;
  milestone m-9) use, against writing our own on numpy/scipy? A spike reproduces a known result to test the leading option.
- **Scope:** per-market price-based signal evaluation. Out of scope: portfolio libraries (M13), UK/European demo markets
  (M9 build tasks), a full tear sheet, any change in `packages/`. Reproduce with `spikes/m9-signal-lab/README.md`.
- **Spike deleted:** `spikes/m9-signal-lab/` was deleted in TASK-136 (M9.11); the last commit that has it is `4351d94` (`git show 4351d94:spikes/m9-signal-lab/README.md`). The paths below refer to that commit. The demo-gate results are in `signal-lab-momentum.md`.
- **Status:** the recommendation (write our own signal lab; statsmodels in `dev` as the test oracle) was **approved by the user on 2026-12-08**.
- **Recommendation in one line:** write the lab ourselves on numpy/scipy, inside `alpha_nodes`, with no new runtime
  dependency; statsmodels goes in the workspace `dev` group as a test oracle for the Newey-West kernel; alphalens-reloaded (maintenance mode) and its successor ml4t-diagnostic stay spike-only (section 6).

## 2. Requirements

From design/finance/evaluation.md (Evaluation) and milestone m-9, per market:

| # | Component | Requirement |
|---|---|---|
| R1 | Panel loader | Point-in-time price panel from the source store (`known_at` = trade date; closes + dividends, no adjusted close) |
| R2 | Forward returns | Total returns over several horizons, never visible to a run (D20) |
| R3 | Peer rank | Per-date ranks/percentiles within market, optionally sector; reused by M10 in the lens path |
| R4 | Rank IC | Per-date Spearman IC, mean over dates |
| R5 | Overlap-robust t | Newey-West (or equivalent) t-stats; horizons longer than the sampling step overlap |
| R6 | Quantile spreads | Top-minus-bottom quantile return per date |
| R7 | Decay | IC and spread across horizons |
| R8 | Turnover and cost | Turnover of the top group with an assumed cost |
| R9 | Splits | By period and by market |
| R10 | Output | CLI text, notebook or HTML |
| C | Constraints | R3-R5 reused by M10/M12; no research dependencies in the app; pydantic-first, numpy kernels (design/finance/lenses.md, Calculation layers); no pickle; tests offline |

## 3. Candidates

Checked 2026-12-08. "12m" = commits since 2025-12-08 / distinct authors (bots included). "Tried" = `uv run --python 3.13 --with "pandas>=3" --with <pkg>`
and an import (plus a small use for alphalens, statsmodels HAC, linearmodels). Install weight is installed `site-packages`
for the package in a bare env; a bare pandas 3 env is 70 MB, so subtract that.

| Library | Latest release | 12m activity, maintainers | Open issues / response | Licence | Python 3.13 / pandas 3: tried | Install weight | IC and t-stat correctness (code read) | Group-wise ranking | Fit with our conventions |
|---|---|---|---|---|---|---|---|---|---|
| **alphalens-reloaded** (maintenance mode: README says it is kept for "bug, security and compatibility fixes" and "our new development focuses on ML4T Diagnostic") | 0.5.1, 2026-10-26 | 21 / 7 (one maintainer, stefan-jansen: 10, plus dependabot) | 1 open (0 comments); median 4.5 d to close | Apache-2.0 | Imports on 3.13 + pandas 3.1.2; `get_clean_factor_and_forward_returns` and `mean_information_coefficient` ran on synthetic data | 42 pkgs, 293 MB (matplotlib, seaborn, ipython, statsmodels, empyrical) | IC = `scipy.stats.spearmanr` per date (`performance.py:64-69`), correct. t-stat = naive `ttest_1samp` on the per-date ICs (`plotting.py:214`), display only. No Newey-West or overlap handling anywhere. `filter_zscore` uses full-sample mean/std (docstring admits look-ahead) | `groupby` dict/Series; per-group quantiles (`utils.py:91-176`); group-neutral IC by demeaning forward returns per (date, group); `by_group=True` | Wants tz-aware wide `prices` and a (date, asset) factor Series; calendar-inferred period labels (`1D`); matplotlib tear sheets. Frames, not pandera/pydantic |
| **pyfolio-reloaded** | 0.10.3, 2026-12-02 | 33 / 7 (same maintainer) | 0 open | Apache-2.0 | Imports on 3.13 + pandas 3.1.2 | 40 pkgs, 290 MB (adds scikit-learn) | Time-series performance tear sheets; no cross-sectional IC | n/a | Portfolio return analysis: wrong layer for a signal lab (M13-adjacent) |
| **empyrical-reloaded** | 0.7.3, 2026-11-16 | 179 / 8 (same maintainer: 162) | 0 open | Apache-2.0 | Imports on 3.13 + pandas 3.1.2 | 9 pkgs, 144 MB | Return/risk ratios (Sharpe, drawdown, alpha/beta); no IC | n/a | Overlaps our own risk kernels; nothing the lab needs |
| **statsmodels** | 0.15.0, 2026-08-27 | 3000+ / 57 (bashtage 2672: effectively 2 core maintainers) | ~2,560 open (response not measured) | BSD-3 | Imports on 3.13 + pandas 3.1.2; `OLS(...).fit(cov_type="HAC")` ran | 13 pkgs, 189 MB | HAC: `base/covtype.py:70`, Bartlett weights `1-k/(L+1)` (`stats/sandwich_covariance.py:523-543`), `maxlags` required, no small-sample correction on `.fit`. On a constant-only regression the t equals a hand-written Newey-West to 1e-15 (T=500 AR(1) test: naive 2.93, HAC(5) 2.05) | n/a | Mature, widely used; heavy for one 6-line formula; pandas 3 claim partial ("first release that imports with pandas 3" was 0.14.6) |
| **ml4t-diagnostic** (alphalens-reloaded's successor, same author) | 0.2.1, 2026-11-13 (0.1.0 on 2026-08-08; betas from 2026-04) | 262 / 2: stefan-jansen 246, dependabot 16; repo created 2026-01-20; single maintainer | 6 open, none from outside users in the last 50 issues/PRs, so response time is unmeasured; IC/RAS confidence methodology corrections in Nov 2026 (#283, #287) | MIT | `>=3.12,<3.15`. Imports on 3.13 + pandas 3.1.2 (polars 2.2.0, numpy 2.5.5, scipy 1.18.1); `analyze_signal` and `compute_ic_hac_stats` ran on pandas input. Alphalens `compat` layer not import-tested | **36 pkgs, 520 MB** (polars 144, pyarrow 127, scipy 70, pandas 44, statsmodels 43, sklearn 31; mandatory: arch, joblib, pydantic, pandas-market-calendars, ml4t-specs) | IC per date = average-rank Pearson in polars (`metrics/ic.py:176`, ties averaged), correct. **`analyze_signal`'s `ic_t_stat` is naive** (`signal/signal_ic.py:254` -> `metrics/ic_inference.py:39-82`, `mean/(std/sqrt(n))`, t(n-1)); HAC is a separate function. `compute_ic_hac_stats` (`ic_inference.py:85`) = statsmodels `OLS` + `cov_hac`, lag `max(1, min(max(h-1, floor(4 (n/100)^(2/9))), n//2))`, `use_correction` default True. Quantile returns are pooled over all (date, asset) rows; the spread test is a two-sample `ttest_ind` on the pooled observations (`signal/quantile.py:482-549`), ignoring date clustering and serial dependence, so anti-conservative. Turnover = 1 - overlap of bucket sets across dates (`signal/turnover.py:412-468`), no cost model. Forward returns shift by rows (`signal/_utils.py:220-270`) | `analyze_signal` has no group/sector parameter; `group_adjust` / `by_group` exist on `compute_signal_ic` (demean the outcome within date and group, not the factor); the alphalens compat layer has `groupby` and `binning_by_group` | Polars-first (pandas accepted and converted); long-format frames, pydantic/TypedDict results; plotly tear sheets; Python capped below 3.15 |
| **linearmodels** | 7.1, 2026-10-16 | 695 / 22 (bashtage 611) | 27 open; oldest from 2017 | NCSA (BSD-like) | Imports on 3.13 + pandas 3.1.2; `FamaMacBeth.fit(cov_type="kernel", bandwidth=5)` ran | 16 pkgs, 195 MB (statsmodels, formulaic, pyhdfe) | Fama-MacBeth: per-date cross-sectional OLS, mean of slopes, kernel (Bartlett/Parzen/QS) covariance on the slope series (`panel/covariance.py:856`), t(T-1) inference. Right inference, but regresses returns on a signal (slope), not rank IC; 7.0 changed p-value and bandwidth behaviour | n/a (groups only via extra regressors) | A different estimator (slope, not IC); useful as a robustness check, not as the lab's core |
| **qlib (pyqlib)** | 0.9.7, 2025-08-15 (no release in 16 months; main active) | 22 / 10 | ~312 open | MIT | **Not installable on 3.13**: no cp313 wheel for 0.9.7 (only cp38-cp312) | mlflow, redis, pymongo, lightgbm, gym, cvxpy, ... | Dropped on installability (no cp313 wheel) before any code was read | n/a | Platform, not a library; invasive. Dropped |
| **Write our own** (numpy/scipy; pandas for frame glue) | n/a | ours | n/a | ours | Runs on the workspace env (3.13, pandas 3) by construction; spike below | 0 new packages | Rank IC = Pearson of cross-sectional ranks, equal to `scipy.stats.spearmanr` to 2e-16 and to alphalens' IC to 2e-16 (section 5); Newey-West 6 lines of numpy equal to statsmodels HAC to 10 decimals | Ours by design (`groupby(date, group)` ranks) | Fits: numpy kernels, pandera frames, pydantic results (design/finance/lenses.md, Calculation layers) |

**Searched and dropped** (one line each; sources in section 9): quantrocket-moonshot (backtester tied to a vendor platform);
alphalens-tej (data-vendor fork, stale, classifiers stop at 3.9); original `alphalens` and `pyfolio` (Quantopian, abandoned 2019-2020, break on current pandas);
a Gitee alphalens fork (unverified, pandas version unknown); bt (backtester, no IC); vectorbt (vectorised backtesting, no IC);
skfolio, riskfolio-lib (portfolio optimisation, M13 scope); quantstats (strategy tear sheets, overlaps pyfolio); finlab (GPL-3, vendor SaaS client);
jaqs (abandoned 2018); factor-analyzer (psychometric factor analysis, unrelated); alphaspace (name collision with a docking tool);
alphalens-core (event-driven backtester, name collision); toraniko (factor risk model, stale since 2024-08); qlib-lite (stub); ml4t-backtest and vectorbt (backtesters, not signal evaluators; noted for M12 in section 7);
"Factor Engine" (arXiv 2602.14138; no package, it delegates analysis to alphalens). No separate pandas-3 alphalens fork was found:
alphalens-reloaded 0.5.x is the last line of that library (maintenance mode; declared `pandas<4`; the pandas 3.1 issue #73 closed 2026-10-25); its development moved to ml4t-diagnostic, which is a candidate above.

## 4. Component verdicts

| Component | Verdict | Why |
|---|---|---|
| Panel loader (R1) | **Own** | Reads `SourceStore.query("prices", ...)` and `alpha_nodes.series.total_return`; no library knows our store. Spike did this in ~10 lines |
| Forward returns (R2) | **Own** | Month-end to month-end ratios of our total-return index. alphalens' version is calendar-label based and ships a look-ahead outlier filter |
| Peer rank (R3) | **Own** | A per-date, per-group rank kernel is a few lines and must live in `alpha_nodes` for M10; alphalens' group handling is bound to its factor-data frame |
| Rank IC (R4) | **Own** | Vectorised Pearson of ranks; matched `spearmanr` and alphalens to 2e-16. alphalens adds 42 packages, ml4t-diagnostic 36 packages / 520 MB, for the same number |
| Overlap-robust t (R5) | **Own kernel, statsmodels as test oracle** | Newey-West is one formula; our numpy version equals statsmodels HAC to 10 decimals. Keeping statsmodels out of the app avoids 13 packages / ~120 MB. alphalens does not do this at all. ml4t-diagnostic does it in `compute_ic_hac_stats`, which is statsmodels `cov_hac` underneath; our kernel equals it to 0.0 with `use_correction=False` (section 5, check a). The one thing worth copying is its lag rule, which caps the lag at n//2 |
| Quantile spreads (R6) | **Own** | Equal-weight mean of top and bottom quantile per date. Read `alphalens.performance.mean_return_by_quantile` and `compute_mean_returns_spread` (0.5.1): the quantile means are per date and the standard error is the std across dates over sqrt(count), i.e. naive; the spread helper returns (upper - lower) / 2 with a joint naive error. So it cannot give the overlap-robust t that R5 needs, and the halving is a convention we would have to undo. ml4t-diagnostic's version pools all (date, asset) rows per bucket and tests the spread with a two-sample t-test, also not date-clustered or overlap-robust |
| Decay (R7) | **Own** | A loop over horizons calling R2/R4/R5 |
| Turnover and cost (R8) | **Own** | Share of the top group that is new since the previous date, times an assumed one-way cost. Read `alphalens.performance.quantile_turnover`: it computes exactly that share (names in the quantile now and not in the previous period) from its (date, asset) factor frame, with no cost model; ml4t-diagnostic's `signal/turnover.py` is the same idea (1 minus set overlap). The idea is the same and the cost part is ours anyway |
| Period / market splits (R9) | **Own** | `groupby` over the result frames |
| Report output (R10) | **Own, CLI text and a pydantic result model first** | alphalens/pyfolio tear sheets are matplotlib and notebook oriented; ml4t-diagnostic's are plotly. HTML can reuse the repo's chart path later; no notebook dependency |

The expected result (panel loader and peer rank ours) holds, and the evidence extends it to everything else: no candidate does the
one thing we cannot get cheaply (overlap-robust inference on IC), and the ones that do the rest cost 290 MB.

**ml4t-diagnostic specifically.** It is the credible competitor: MIT, Python 3.13 and pandas 3 work, the IC and quantile code is sensible, and it has an HAC IC function. It still loses on four counts:
(1) **weight**: 36 packages and 520 MB installed against 70 MB for bare pandas 3 (polars 144 MB and pyarrow 127 MB are mandatory, plus statsmodels, scikit-learn, arch, joblib), against 0 for our own kernels;
(2) **frame model**: it is polars-first with long-format (date, asset, value) frames and converts pandas input; our contracts are wide pandas frames, pandera schemas and numpy kernels, and M10 needs the peer-rank in the lens path, where a polars/pyarrow dependency is unwanted;
(3) **what `analyze_signal` reports**: a naive `ic_t_stat`, a pooled two-sample test for the spread, no sector or peer-group option, and row-shift forward returns; the only overlap-robust piece is the separate `compute_ic_hac_stats`, which we replicate in six lines;
(4) **maturity**: one human maintainer, repo created 2026-01-20, 0.x for 8 months, and IC confidence methodology still being corrected in Nov 2026 (#283, #287). The ones that would make it attractive (turnover, quantile and alphalens-compat tooling) are things we write in a few lines. It stays a **spike-only cross-check**.
The same suite's `ml4t-backtest` and the numba-based `vectorbt` are backtesters, not signal evaluators: out of scope for M9, noted for M12 in section 7.

## 5. Spike: 12-1 momentum on US large caps, 1995-2008

**Setup.** 99 pinned current large caps (`spikes/m9-signal-lab/universe.py`, S&P 100-style list frozen 2026-12-08), minus 8 listed after the window
(GM, META, PYPL, TSLA, AVGO, CHTR, TMUS, ABBV: yfinance returns no bars, so they were dropped up front) leaves 91; 89 of those had data
(BK and WBA returned none). Prices came through the real `prices` provider into a spike-only store
(`spikes/m9-signal-lab/.spike_state/`). Signal: `skip_return(tr_index, 252, 21)` at each month-end, with `tr_index` from `alpha_nodes.series.total_return`. Forward returns:
month-end to month-end total return. 168 formation months (1995-01..2008-12), 71-87 names ranked per month (median 81). The t-stats in the table are from our own numpy Newey-West (`lab.newey_west_t`); statsmodels HAC is the cross-check in (a) below. Newey-West: Bartlett kernel, **lag 4**, from `lab.nw_lag(T, h) = clamp(max(floor(4 (T/100)^(2/9)), h-1), 1, T//2)` (T=168 gives 4 for h=1 and h=3). Output saved by the script to `.spike_state/spike_report.txt`.

| Quantity | Mean | t naive | t Newey-West (lag 4) |
|---|---|---|---|
| 1-month rank IC | 0.0309 | 1.71 | 1.95 |
| 1-month top-minus-bottom quartile spread | 0.842 % / month | 1.65 | 1.85 |
| 3-month rank IC (overlapping) | 0.0418 | 2.58 | **1.78** |
| 3-month quartile spread (overlapping), per 3 months | 1.881 % | 2.37 | **1.60** |

The 3-month naive t-stat is inflated by about 45% against the Newey-West one (2.58 vs 1.78 for IC; 2.37 vs 1.60 for the spread): consecutive monthly
observations share two of their three months. Lag sensitivity of the 3-month IC t: L=2 1.87, L=3 1.80, L=4 1.78, L=6 1.74, L=8 1.69 (stable).
At 1 month the NW t is slightly larger than the naive one, consistent with a small negative autocorrelation in the IC series (not tested separately). Nothing here is significant
at the 5% level, but all point the same way: momentum was positive but modest in this sample, which is what the literature (price-behaviour.md, 3.1)
says about large caps.

**Cross-checks.**

- **(a) IC against a plain recomputation.** `scipy.stats.spearmanr` per date vs the vectorised rank-IC kernel: max abs difference **2.2e-16** over 168 dates (target 1e-9).
  alphalens-reloaded's `factor_information_coefficient` on the same data: also 2.2e-16, and its naive t equals ours (1.71), confirming that it has no overlap adjustment.
  The numpy Newey-West t equals the statsmodels HAC t to 10 decimals (1.9546565538).
  **ml4t-diagnostic `compute_ic_hac_stats`** on the same IC series with the same explicit lag (4): with `use_correction=False` the t-stat is **identical to ours** (1.954657 for the 1-month IC, 1.775681 for the 3-month IC; difference 0.0).
  With its default `use_correction=True` it is 1.948830 and 1.770389, i.e. exactly ours times sqrt((n-1)/n) = 0.99702 (n = 168): a small-sample factor n/(n-1) on the variance (statsmodels `cov_hac`'s correction with one parameter). It matters about 0.3% at T = 168 and about 2% at T = 24, so the kernel should take it as an option (our lab default: on, the conservative choice; the headline numbers here use it off because that is statsmodels `.fit` default and what the table's lag-4 numbers were computed with).
  Lag choice: its automatic lag with `label_horizon` is `max(h-1, floor(4 (n/100)^(2/9)))` capped at n//2 and floored at 1, which gives 4 for h = 1 and h = 3 here: the same as our `nw_lag`, which now also takes its [1, n//2] clamp. Its `analyze_signal` `ic_t_stat` is the naive 1.71, like alphalens. (`label_horizon` is ignored when `maxlags` is given.)
- **(b) Ken French, Big High minus Big Low (6 portfolios on size and prior 12-2), return months 1995-02..2009-01 (n = 168; our formation month t earns the return of month t+1).**

| | Ours (quartile, equal-weight) | French (value-weight, big stocks) |
|---|---|---|
| Mean per month | +0.842 % | +0.724 % |
| Sign | + | + |
| t Newey-West (lag 4) | 1.85 | 1.92 |
| Correlation of the monthly series | 0.859 | |
| Means 1995-99 / 2000-02 / 2003-07 / 2008-09 | 1.85 / 0.29 / 0.28 / 0.40 % | 1.05 / 0.58 / 0.15 / 2.28 % |

Expected: a positive spread in both. Met, with a correlation of 0.86 and similar means and t-stats. The differences are in the sub-periods: French's 2008-09 spread is much larger than ours (2.28 vs 0.40 %) and ours is larger in 1995-99 (1.85 vs 1.05 %).
I did not investigate why; plausible causes are equal vs value weighting and our small, survivor-only universe (~20 names per leg).

**Survivorship bias.** The universe is today's large caps, so stocks that died, were acquired at a loss or fell out of the index are missing. **Net direction: the spread is understated.** Selecting
current members keeps stocks that survived, which lifts both legs, but it lifts the loser leg more: past losers that stayed large enough to be members today
are the ones that recovered, and the ones that kept falling and died are missing. A too-good loser leg shrinks top-minus-bottom. (The reverse, that today's large
caps include stocks that grew into large caps and so were over-represented among past winners, would inflate the spread; that is speculative and nothing in the
spike supports or measures it.) The close agreement with French (survivorship-free, mean 0.72 vs our 0.84 %/month) does not contradict the direction
but cannot confirm it either: our universe is equal-weighted and small, and the sub-periods differ by a point or more. Every report must say it (design/finance/evaluation.md, Evaluation).

### Performance

Is our own pandas/numpy lab fast enough? `spikes/m9-signal-lab/bench.py` (README has the commands) runs a **synthetic** panel (random-walk total-return index, 30 years of daily bars,
staggered listings and delistings, 11 sectors) through the whole lab: 5 signals (12-1 and 6-1 momentum, 1-month reversal, 63-day volatility, price vs 200-bar mean) x 4 horizons (1, 3, 6, 12 months),
each signal ranked market-wide and within sector (peer percentile), with rank IC, Newey-West t of IC and spread, quartile spreads and top-quartile turnover. Our own code (`lab.py` functions; signals in the vectorised form of the kernels' windows).
Measured on this machine (Apple laptop, one process per config; peak = max RSS of the benchmark process, which loads the pre-built panel from disk, so the generator's temporaries are not in it; the figure includes the loaded panel itself, about 180 MB at 3,000 tickers):

| Panel | Formation dates | Wall time | Peak memory | Dominant stage |
|---|---|---|---|---|
| 500 tickers | monthly (336) | 6.1 s | 403 MB | quartile spreads 89% (5.6 s) |
| 3,000 tickers | monthly (336) | 12.8 s | 1.6 GB | quartile spreads 60% (7.7 s), rank IC 32% (4.2 s) |
| 500 tickers | daily (7,055) | 126.9 s | 945 MB | quartile spreads 91% (115 s) |
| 3,000 tickers | daily (7,055) | 280.8 s | 3.1 GB | quartile spreads 58% (162 s), rank IC 38% (106 s) |

Stage detail for the 3,000-ticker monthly case: total return + signals 0.6 s, forward returns 0.01 s, per-date ranks (market + sector) 0.4 s, rank IC 4.2 s, Newey-West 0.00 s, quartile spreads 7.7 s, turnover 0.01 s.
Newey-West and turnover are negligible. **The dominant stage is the quartile spread**: `lab.quartile_spread` loops over dates and calls `pd.qcut` per date (40 spread series), which is Python-loop overhead, not numpy work.

**ML4T Diagnostic on the same data** (3,000 and 500 tickers, monthly formation; market-wide only, because `analyze_signal` has no sector option; same 5 signals and 4 horizons, plus `compute_ic_hac_stats` per horizon):
**23.5 s / 2.1 GB** at 3,000 tickers and 14.3 s / 0.7 GB at 500, against our 12.8 s / 1.6 GB and 6.1 s / 0.4 GB for twice the ranking work (market and sector). So it is no faster than the plain pandas version, and it also builds long-format frames first.

**Verdict.** The obvious version is fast enough for the planned design: formation at month-end (a full-market evaluation of 5 signals x 4 horizons x 2 ranking modes takes 13 s at 3,000 tickers).
Daily formation dates are not planned, and cost 22x more (281 s, 3.1 GB); that is still usable for an occasional run, so nothing was optimised. If it were too slow, in order of effort:
(1) **a different numpy formulation**: derive the quartile spread from the percentile ranks already computed (`top = pct >= 0.75`, `bottom = pct <= 0.25`, `nanmean` of the masked forward-return matrix along the dates axis), which removes the per-date Python loop and the `qcut` calls; expected to cut the dominant stage to about the cost of rank IC (not measured);
(2) **monthly instead of daily formation dates** (already the design; 21x fewer dates); (3) numba or (4) polars only if (1) and (2) are not enough: both add a dependency and neither is needed at this scale.
The stage that remains after (1) is the per-date rank (pandas `rank(axis=1)`), which scales with tickers x dates and is the same in any library.

**Proposed speed budget** (M9.2 can turn it into a test): on a synthetic 3,000-ticker, 30-year daily panel with monthly formation, evaluating 5 signals x 4 horizons x (market + sector ranking) completes in **under 30 s** and **under 3 GB** peak memory (measured 12.8 s and 1.6 GB, i.e. about 2.3x headroom on time and 1.9x on memory for slower CI machines); the 500-ticker case under 15 s. A daily-formation run is not budgeted. Each stage must also be reported separately by the runner so a regression is attributable. The benchmark is synthetic, so real data with missing values and short histories will differ; the budget should be re-checked on the first UK/European panel (M9 demo gate).

**Findings from running the spike on the real store (for M9).**

1. **The store cannot serve data before 2006-12-08.** `alpha_nodes.markets._calendar` uses `exchange_calendars`' default 20-year window, so
   `sessions()` raises `DateOutOfBounds` for 1993. The spike patches the calendar inside `fetch.py` only. M9 needs a `start=` on the calendars.
2. **A ticker with no bars in the requested range fails its batch.** Five such errors in a row trip the provider circuit breaker as a `GlobalFailure`,
   which aborts `ensure`. Late-listed and renamed tickers (8 + BK, WBA here) are normal in a universe, so the panel fetch must go ticker by ticker or tolerate "no bars".
3. **Renamed or relisted tickers lose their history** under the new ticker (BK: BNY Mellon; GM: relisted 2010). Backtests over old periods lose these names silently. This adds to the
   survivorship limitation in design/finance/providers.md (Known data limitations) and should be stated in every lab report.
4. Total-return and `skip_return` worked unchanged on the stored frames (`total_return(slice.frame)` needs no adapter).

Commands: `spikes/m9-signal-lab/README.md`.

## 6. Recommendation

**Choice per component.** Own code for R1-R4 and R6-R10; **own numpy Newey-West kernel for R5**, verified against statsmodels in tests.
statsmodels is a test oracle in the workspace `dev` group and is never imported by the app. alphalens-reloaded, ml4t-diagnostic and linearmodels stay spike-only (`uv run --with`), not in the workspace.

**Package placement.** No new workspace package and no new runtime dependency. Reason: the only things worth reusing in M10/M12 are small numpy kernels, and those
belong where the other kernels are. A separate package would force `alpha_nodes` lens code to import it, which is exactly the dependency we want to avoid.

| Piece | Where | Reused by |
|---|---|---|
| `peer_rank`, `rank_ic`, `quantile_spread`, `newey_west_t`, `forward_returns` kernels (1-D/2-D numpy, hand-computed tests; oracles in tests) | `alpha_nodes/kernels/cross_section.py` and `alpha_nodes/kernels/inference.py` | M10 (peer ranking in lenses), M12 (lens backtests) |
| Frame adapters and the panel loader (source store -> wide total-return panel) | `alpha_nodes/series.py` (adapters), `alpha_nodes/evaluation/panel.py` | M12 as-of panel runs |
| Lab runner, pydantic result models, CLI text report (`alpha-nodes lab ...`) | `alpha_nodes/evaluation/` (a separate subpackage the lens path never imports, D20) | M11, M12 |
| statsmodels as the Newey-West oracle | the workspace `dev` dependency group (~120 MB over bare pandas); alphalens-reloaded stays spike-only and is not added | tests only |

The oracle tests always run (no skip-when-absent). Only statsmodels goes into `dev`; alphalens-reloaded (~220 MB over bare pandas) is not worth it: the spike
already showed it agrees with our IC, and the permanent IC oracle is `scipy.stats.spearmanr`.

**Why not ml4t-diagnostic as the base?** It is the better-maintained successor of alphalens (section 4) and its Python 3.13 / pandas 3 support is real, but: 520 MB and 36 packages (polars and pyarrow are mandatory) against 0;
a polars/long-format model against our wide pandas frames and pandera schemas, in a code path (peer rank) that M10 puts into the lens path; naive IC t-stat and a pooled spread test in `analyze_signal`, no sector option;
one maintainer and a statistics layer still being corrected. Its useful parts (the HAC lag rule, the `use_correction` option) are copied into our kernel (section 5, check a). It is no faster than our pandas code (section 5, Performance).
It would change the choice if it offered a pandas-only core install, a sector-peer analysis and an overlap-robust spread test.

**Why not alphalens-reloaded as the base?** It is in maintenance mode (its README: bug, security and compatibility fixes only; new development is ML4T Diagnostic). It works on Python 3.13 and pandas 3, but: 42 packages / ~220 MB over bare pandas for matplotlib and IPython we do not need;
no overlap-robust inference (the one place the lab's numbers would be wrong by 45%); its frame contract (tz-aware, calendar-inferred periods) fights our month-end
panel. What it does well (per-date Spearman, group-neutral IC) is a few lines.

## 7. Risks and what would change the choice

- **We write a statistical kernel and get it wrong.** Mitigated: spike agreement with scipy (2e-16), alphalens (2e-16) and statsmodels (10 decimals); keep those as permanent oracle tests.
- **Newey-West lag choice** drives the significance of overlapping horizons. The lab should fix a rule (floor(4 (T/100)^(2/9)), at least h-1) and print the lag; a block bootstrap is a later robustness option.
- **Maintainer risk in alphalens-reloaded** (one person) does not matter to us as a spike-only cross-check. If the lab later needs full tear sheets with plots, reconsider it as an optional research-only extra.
- **Daily-frequency signals** (M12 lens backtests may sample weekly or daily) make the loop in `quantile_spread` slow; vectorise by ranking whole frames when needed.
- **Survivorship and ticker history** (section 5): a point-in-time constituent source would change what the lab can claim, not the library choice.
- **For M12 (lens backtests), evaluate backtesters then.** Two candidates are out of scope for M9 because they are not signal evaluators: **ml4t-backtest** (PyPI `ml4t-backtest` 0.2.2, MIT, Python `>=3.12`, event-driven, polars; first release about Aug 2026, effectively single-author, 0.x) from the same suite as ml4t-diagnostic, and **vectorbt** (1.2.2, 2026-11-28; Apache-2.0 with the Commons Clause, so not OSI open source; Python `>=3.11,<3.15`; numba is a hard dependency; pandas `>=3.0.3`).
  vectorbt is a numba-compiled vectorised backtester; several features sit in the paid PRO edition (its README lists parallelisation, limit orders, leverage, portfolio optimisation, pattern recognition and 100+ more; PRO is $25/month, $225/year or $500 lifetime; the open-source repo is active again after a revival, 35 commits in the month to 2026-11-28). Neither was installed here.
  Speed matters more for M12's backtests and parameter sweeps (many runs over daily bars, with costs and positions) than for the M9 IC lab, where the whole evaluation takes seconds (section 5, Performance); that is the point to compare numba-compiled vectorised engines with our own loop.
- **Would change the choice:** a need for factor-neutralisation regressions (Fama-MacBeth with controls): then linearmodels (195 MB) would have to be added to `dev` or kept spike-only; or a future pandas/Python upgrade breaking the oracle tests.

## 8. Proposed task list for the rest of M9 (up to the demo gate)

The recommendation is approved (2026-12-08); these are to be detailed by M9.2 (TASK-127). Order follows dependencies; each is one reviewable diff.

| # | Title | Files | Scope |
|---|---|---|---|
| 1 | M9.2a Evaluation contracts | `alpha_nodes/evaluation/models.py`, `tests/evaluation/conftest.py` | Pydantic models (`LabSpec`, `IcResult`, `SpreadResult`, `LabReport`), pandera schema for the panel frame, toy fixtures |
| 2 | M9.2b Calendar and history window | `alpha_nodes/markets.py`, tests | Calendars start early enough for the lab (e.g. 1990); `sessions()` bounds handled; the finding in section 5 |
| 3 | M9.3 Cross-section kernels | `alpha_nodes/kernels/cross_section.py`, tests | `forward_returns`, `peer_rank` (per date, per group), `rank_ic`, `quantile_spread` (vectorised from percentile ranks, no per-date loop, since the loop was the benchmark's dominant stage); hand-computed tests, scipy oracle |
| 4 | M9.4 Inference kernels | `alpha_nodes/kernels/inference.py`, tests, `pyproject.toml` (statsmodels in `dev`) | `newey_west_t(x, lags, small_sample=True)`, the lag rule `clamp(max(rule, h-1), 1, n//2)`, naive t; statsmodels oracle test on AR(1) (also covering the small-sample factor sqrt((n-1)/n)) |
| 5 | M9.5 Panel loader | `alpha_nodes/evaluation/panel.py`, tests | Source store -> wide total-return panel per market; tolerant of tickers with no bars and renamed lines (reported, not silent); offline tests with a fake provider |
| 6 | M9.6 Metrics assembly | `alpha_nodes/evaluation/metrics.py`, tests | Decay over horizons, period and market splits, turnover with assumed cost, survivorship note |
| 7 | M9.7 Lab runner and CLI report | `alpha_nodes/evaluation/run.py`, `alpha_nodes/cli.py`, tests | `alpha-nodes lab` command: text and JSON report with per-stage timings; run on 12-1 momentum; a speed-budget test (synthetic 3,000 tickers x 30 years, monthly formation, 5 signals x 4 horizons x market + sector: under 30 s and 3 GB; 500 tickers under 15 s) |
| 8 | M9.8 Demo gate | `documentation/research/`, `runs/` | UK/European run of the price_behaviour signal, results reviewed by the user |

## 9. Sources

All checked 2026-12-08.

- PyPI JSON API for each package: `https://pypi.org/pypi/<package>/json` (alphalens-reloaded, pyfolio-reloaded, empyrical-reloaded, statsmodels, linearmodels, pyqlib, and the dropped candidates).
- GitHub: `stefan-jansen/alphalens-reloaded` (issue #73), `stefan-jansen/pyfolio-reloaded` (#105, #109), `stefan-jansen/empyrical-reloaded` (#67), `statsmodels/statsmodels`, `bashtage/linearmodels`, `microsoft/qlib` (commits, issues, `pyproject.toml`).
- statsmodels 0.15 release notes and `statsmodels/stats/sandwich_covariance.py`, `statsmodels/base/covtype.py`; linearmodels 7.0 changes page and `linearmodels/panel/{model,covariance}.py`;
  alphalens-reloaded `alphalens/{performance,plotting,utils}.py` (read from the installed packages, line numbers above).
- ml4t-diagnostic: `https://pypi.org/project/ml4t-diagnostic/`, `https://github.com/ml4t/diagnostic`, docs `https://www.ml4trading.io/docs/diagnostic/methods/hac-ic/` and `.../user-guide/migration/` (the source read is the installed 0.2.1 package: `metrics/ic_inference.py`, `metrics/ic.py`, `signal/{core,quantile,turnover,signal_ic,_utils}.py`).
  alphalens-reloaded README (`https://github.com/stefan-jansen/alphalens-reloaded`): maintenance-mode statement. ml4t-backtest: `https://pypi.org/project/ml4t-backtest/`, `https://github.com/ml4t/backtest`. vectorbt: `https://pypi.org/project/vectorbt/`, `https://github.com/polakowo/vectorbt`, `https://vectorbt.pro/`.
- Newey, W. and West, K. (1987). A simple, positive semi-definite, heteroskedasticity and autocorrelation consistent covariance matrix. *Econometrica* 55(3).
- Ken R. French Data Library, "6 Portfolios Formed on Size and Momentum (2 x 3)": `https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html`.
- documentation/research/price-behaviour.md (3.1, 3.4, 5, 7); documentation/design/finance/evaluation.md (Evaluation, Prices and point-in-time, Known data limitations); overview.md D9, D20, D24.
