# Portfolio library evaluation and spike: optimiser, risk model, backtest (M13.1, TASK-199)

> **Correction 2026-12-12.** Two statements below rest on a rule that was a misunderstanding: requirement R2 ("volatility is a risk input here, never a return signal (user ruling 2026-12-08)") and section 5.1, where "cross-sectional volatility" is read as dispersion "which keeps volatility out of the return side (user ruling)". The user has clarified that the restriction only applies to the `price_behaviour` lens's stance; elsewhere volatility is an ordinary input judged on evidence. **What the spike ran and its figures are unchanged**: the tilt used one cross-sectional dispersion `D`, and the own-volatility reading was not run here. The reading of "cross-sectional volatility" as dispersion is now a choice made on other grounds, not a requirement, and the own-volatility alternative has been run since; see `expected-returns.md` (Correction 2026-12-12, 3.2b): at matched portfolio volatility the two earn the same on this panel. R2 also does not mean volatility cannot be an expected-return input: low-risk signals are candidate lab signals (`expected-returns.md` 5.4).

## 1. Header

- **Date:** 2026-12-11. Library facts were checked on this date (PyPI JSON, GitHub API, installs, source read in the installed packages).
- **Question:** which portfolio-optimisation, risk-model and portfolio-backtest tooling, if any, should M13 use, against writing our own on numpy/cvxpy? A spike runs four long-only GB portfolios on the lab panel and cross-checks the leading option.
- **Scope:** long-only monthly portfolio construction and backtest on the lab's GB price panel (current listings, survivorship-biased). Out of scope: as-of runs and lens backtests (M12), AI outputs as optimiser inputs, Black-Litterman beyond a note, tax, other markets, paid data, any change in `packages/`, `pyproject.toml` or `uv.lock`. Reproduce with `spikes/m13-portfolio/README.md`.
- **Data store used:** the worktree's clone of the shared store (`<worktree>/.lensgraph`, cloned from the shared store on 2026-12-11), opened writable with `offline=True` so nothing is fetched; the shared store was not touched. Reason: see finding F3 below.
- **Status:** the recommendation is **proposed, awaiting the user's approval** (design/finance/evaluation.md, Evaluation: "Libraries before code").
- **Recommendation in one line:** write M13's core ourselves (numpy kernels for covariance shrinkage and the alpha tilt, a thin cvxpy model for the optimiser, a plain numpy rebalance loop), with `cvxpy` as the only new runtime dependency, in `alpha_nodes` behind a `portfolio` dependency group; scikit-learn, skfolio and bt stay test oracles or spike-only (section 6).
- **Findings that matter beyond the choice** (details in the sections named):
  - **F1 (section 5.3):** `scipy.linalg.cholesky(lower=True)` is wrong on this machine (scipy 1.18.0 and 1.18.1 with Apple Accelerate, upstream issue scipy/scipy#26388, open). skfolio calls it and silently solves a slightly different problem.
  - **F2 (section 5.1):** the lab panel needs a data-quality guard before it is used for portfolio returns (extreme one-day moves from unit changes and demergers, and non-session index rows).
  - **F3 (section 4):** `load_panel` with a population screen cannot run on a read-only store, because `DuckDBSourceStore.get` calls `ensure`, which requires write access.
  - **F4 (section 3):** skfolio's `max_turnover` is a per-asset cap, not a portfolio turnover limit.

## 2. Requirements

From design/finance/evaluation.md (Evaluation), milestone m-13 and the manual-monthly-trading constraints (memory: the user trades by hand in monthly batches):

| # | Component | Requirement |
|---|---|---|
| R1 | Returns matrix | Trailing daily returns of the eligible names from the lab's `PricePanel` (`tr`, point in time) |
| R2 | Covariance | From trailing returns with shrinkage (Ledoit-Wolf); volatility is a risk input here, never a return signal (user ruling 2026-12-08) |
| R3 | Expected returns | Deterministic ranked score x measured IC; never AI output (hard rule) |
| R4 | Optimiser | Mean-variance (Black-Litterman optional), long-only, position cap, sector caps optional, 15 to 30 names, turnover limit or penalty, minimum trade size |
| R5 | Rebalance loop | Monthly, a few sessions of execution delay, drift between trades, benchmark |
| R6 | Costs | `buy_bps` / `sell_bps` per leg (GB: 60 / 10, stamp duty on buys inside the 60), plus a flat fee per trade on an account of known size |
| R7 | Trade list | The output is a list a person executes: sides, sizes, minimum trade size, a turnover budget |
| R8 | Metrics | Return, volatility, Sharpe, drawdown, turnover, cost drag, names held, tracking against the benchmark |
| R9 | Report | Text and JSON like the signal lab's |
| C | Constraints | `lensgraph` knows no finance; numpy kernels then pandas adapters then calc nodes (design/finance/lenses.md, Calculation layers); pydantic-first, no pickle, deterministic; tests offline; research dependencies stay out of the app (design/finance/evaluation.md) |

## 3. Candidates

Checked 2026-12-11. "12m" = commits since 2025-12-11 and distinct authors (bots included; counts are all commits on the default branch). "Tried" = a fresh Python 3.13.11 venv, `uv pip install "pandas>=3" <pkg>==<version>`, then `import <pkg>`; every import below ran against **pandas 3.1.2 and numpy 2.5.5** unless stated. Install weight = `site-packages` size and package count (`uv pip list`) of that venv; a bare pandas 3 venv is **70 MB**, so subtract that. Open issues include open pull requests (GitHub's count). Python support is from PyPI `requires_python`.

### 3.1 Optimisers and risk models

| Library | Latest release (date) | 12m activity | Open issues | Licence | Py 3.13 / pandas 3 / numpy 2 (tried) | Install weight | Correctness (code read) | Constraint support for our needs | Fit with our conventions |
|---|---|---|---|---|---|---|---|---|---|
| **skfolio** 1.15.13 | 2026-12-11 (GitHub tag 1.15.14 same day) | 414 commits, 49 authors (top: HugoDelatte 130, semantic-release bot 120, tschm 33) | 41 | BSD-3 | import ok; pandas>=2.1 | 233 MB, 19 pkgs (cvxpy-base, clarabel, scikit-learn, plotly) | LW wraps scikit-learn's `LedoitWolf` then a nearest-PD projection; variance is a second-order cone on `safe_cholesky` of the covariance; solver status checked (raises unless optimal, optional fallbacks); **breaks silently on scipy#26388** (5.3); `max_turnover` is per-asset (F4) | long-only, caps (`max_weights`), L1 `transaction_costs` penalty with `previous_weights`, groups and linear constraints, `add_constraints` callable, cardinality (needs a mixed-integer solver, not tried), Black-Litterman and many risk measures | sklearn-style estimators (not pydantic); results deterministic; no pickle needed |
| **Riskfolio-Lib** 7.4.1 | 2026-11-04 | 84 commits, 10 authors (dcajasn 69) | 23 | BSD-3 | import ok | **606 MB, 94 pkgs** (pulls vectorbt, matplotlib, astropy, arch, statsmodels, networkx) | `ledoit` uses scikit-learn; utility problem solved with cvxpy; **no status check**: it returns whatever `w.value` holds, prints "doesn't have a solution" and returns `None` otherwise; long-only weights are renormalised after the solve (`abs(w)/sum`) | caps (`upperlng`), `card`, turnover (`allowTO`, documented, not exercised), `ainequality`, Black-Litterman | heavy, prints to stdout |
| **PyPortfolioOpt** 1.6.0 | 2026-02-26 | 17 commits, 8 authors (fkiraly 7, dependabot 4) | 125 | MIT | **import fails** without `packaging` (`packaging`, needed by scikit-base, is not installed with it); ok after adding it. pandas<4 | 203 MB, 24 pkgs | LW constant-variance target equals scikit-learn's to 0.0; accepts `optimal_inaccurate` as success; OSQP default tolerance left weights **2.6e-4** off the reference at one of three dates (5.4) | `add_constraint` lambdas, sector constraints, L1 transaction-cost objective; no cardinality | simple API, pandas in and out, slow release cadence |
| **cvxpy** 1.9.4 (used directly) | 2026-11-28 | 390 commits, 81 authors | 184 | Apache-2.0 | import ok; python>=3.11, numpy>=2 | 166 MB, 19 pkgs (osqp, clarabel, scs, highspy) | the standard modelling layer; we write and check the status ourselves | anything convex: caps, L1 turnover (hard or penalty), sector caps, min weight via a heuristic, cardinality only with a MIP solver | one 40-line model; numpy in, numpy out; fits the kernel convention |
| **scikit-learn** 1.10.0 (`LedoitWolf`, `OAS`) | 2026-12-09 | 1,045 commits, 204 authors | 2,189 | BSD-3 | import ok; python>=3.12 | 178 MB, 10 pkgs | the reference LW (Ledoit-Wolf 2004 constant-variance target, checked against our numpy version to 2.8e-17) | covariance only | already in `uv.lock` (1.9.1) |
| **scipy.optimize** | with scipy 1.18.1 (lock) | n/a | n/a | BSD-3 | in the workspace | 0 extra | SLSQP agreed with the Clarabel solutions to 4e-8..2e-6 on 19 to 25 names; too slow and fragile for 300 names with an L1 term | smooth constraints only | an independent check, not the optimiser |
| **optimalportfolios** 10.0.4 | 2026-11-18 | 390 commits by ArturSepp, 33 tschm | 0 | MIT | import ok | 423 MB, 42 pkgs (pulls `qis`) | not read in depth: a multi-asset rolling-optimisation framework | rolling backtests, constraints, covariance estimators | single author, large; dropped |
| **cvxportfolio** 1.5.1 | 2025-07-06 | 183 commits, 1 author | 33 | **GPL-3.0** | import ok | 231 MB, 30 pkgs | not run on the spike (policy objects and its own data download) | costs, turnover, leverage, backtester | GPL, single maintainer, own data model; dropped |

Searched and dropped (one line each): `portopt` 0.1.0 (a wrapper on skfolio, 2026-02, early); `mlfinlab` (commercial); `vectorbtpro` (paid, closed); `Fortitudo.tech` (GPL-3.0, CVaR and entropy pooling, not our scope); `quantstats` 0.0.86, `empyrical-reloaded` 0.7.3 and `pyfolio-reloaded` 0.10.3 (tear-sheet and metric libraries: our metrics are four formulas on a NAV series that the `kernels.risk` module already covers; quantstats pulls yfinance); `ffn` 1.4.1 (bt's metrics dependency). A web search for further comparisons (2026-12-11) found no credible long-only optimiser beyond these.

### 3.2 Backtesters

| Library | Latest release (date) | 12m activity | Open issues | Licence | Py 3.13 / pandas 3 (tried) | Install weight | Correctness / fit |
|---|---|---|---|---|---|---|---|
| **bt** 1.4.1 | 2026-10-10 | 545 commits, 28 authors (timkpaine 330, JohnDReynolds 115) | 16 | MIT | import ok | 238 MB, 24 pkgs | **reproduced portfolio (b)'s gross daily NAV to 1.4e-14** with `RunOnDate` + `SelectAll` + `WeighTarget` + `Rebalance` (3.7 s vs 0.1 s for our loop). Costs are a `commissions(q, p)` callable (flat plus bps is expressible; asymmetric buy and sell by the sign of `q`; not exercised) |
| **vectorbt** 1.2.2 | 2026-11-28 | 234 commits, 27 authors | 139 | Apache-2.0 **with Commons Clause** (no selling of a product whose value derives from the software) | import ok; needs pandas>=3.0.3, numpy>=2.4.6 | **482 MB, 68 pkgs** (numba, plotly, ipywidgets) | **could not reproduce (b)**: `Portfolio.from_orders(..., size_type="targetpercent")` raised `val_price_now must be finite and greater than 0` on the cleaned panel, also after dropping the one name whose level reaches 3e-17 and after rescaling `init_cash`; cause not isolated (time-box). `fees` is one percentage for both sides plus `fixed_fees`; stamp duty on buys only needs per-order arrays |
| **ml4t-backtest** 0.2.2 | 2026-11-27 | 236 commits, mostly one author (209) | 0 | MIT | import ok (python>=3.12, pandas>=3.0.5) | 225 MB, 14 pkgs (polars, ml4t-specs) | **not run on the spike** (event-driven engine and config objects; repository created 2025-11-15, 56 stars) |
| **zipline-reloaded** 3.2.1 | 2026-10-25 | 204 commits, 11 authors (stefan-jansen 171) | 2 | Apache-2.0 | **cannot be installed with pandas 3**: it requires `pandas<3.0` (resolver error) | n/a | dropped on this ground alone |
| **PyBroker** 2.0.3 (`lib-pybroker`) | 2026-11-15 | 462 commits, 9 authors (edtechre 376) | 3 | Apache-2.0 with Commons Clause (PyPI) | import ok | 279 MB, 48 pkgs | a strategy-and-ML framework with its own data sources; not our shape; not run |
| **backtesting.py** 0.6.6 | 2026-07-22 | 31 commits, 9 authors | 120 | **AGPL-3.0** | import ok | 119 MB, 14 pkgs | single-instrument design; dropped |
| **backtrader** 1.9.78 | 2023-04-19 | 0 commits in 12m | 64 | GPL-3.0 | not tried | n/a | unmaintained; dropped |
| **QSTrader** 0.3.0 | 2024-06-24 | not checked | not checked | no licence in the PyPI metadata | not tried | n/a | event-driven, stale release; dropped |
| **Our own loop** | n/a | n/a | n/a | n/a | in the spike (`common.run_backtest`, about 60 lines of numpy) | 0 | benchmark returns equal plain pandas to 4.4e-16 over 243 months (5.3); handles asymmetric bps, a flat fee in GBP on a known account, a minimum trade size and drift without library surprises |

## 4. Component verdicts

| Component | Verdict | Evidence | Is it expected to be ours? |
|---|---|---|---|
| Returns matrix from the panel | **Ours** (numpy slice of `PricePanel.tr`, after a data-quality guard) | The panel is already ours; the guard is new work (F2) | yes, and the evidence agrees |
| Covariance with shrinkage | **Ours**, a numpy `ledoit_wolf` kernel; scikit-learn's `LedoitWolf` as the test oracle | A numpy LW written from the 2004 paper equals scikit-learn's to 2.8e-17 and skfolio's wrapper to 2.8e-17 on three windows (5.3); about 12 lines | yes |
| Expected returns (score x IC x dispersion) | **Ours** (numpy kernel next to `kernels.cross_section`) | `peer_percentile` and `expected_returns` took 6 lines; no library has this input | yes |
| Optimiser with constraints | **Wrap cvxpy** (our model, our status checks); skfolio and scipy as test oracles | Our direct cvxpy model and skfolio agree to 2e-7 only after working around scipy#26388, scipy SLSQP agrees to 2e-6; skfolio's wrapper adds a class hierarchy and a hidden platform dependency for what is one QP; every constraint we need is a cvxpy line (cap, budget, L1 penalty, total L1 limit) | **partly a surprise**: the task listed libraries as starting points; the evidence says a library saves little code and adds risk. Cardinality (at most 25 names) is the one real gap, see below |
| Cardinality (at most N names) | **Ours**: the two-pass select-then-resolve heuristic | Held 23.3 names on average with at most 25 enforced; a true MIP (skfolio `cardinality`, SCIP) was not tried | yes, with a caveat |
| Rebalance loop with execution delay | **Ours** (numpy loop) | Identical to bt to 1.4e-14 and to plain pandas to 4.4e-16; a library would not simplify delay, drift, flat fees or minimum trades | yes |
| Costs (bps per leg plus flat fee, stamp duty on buys) | **Ours** | Two lines in the loop; vectorbt cannot express asymmetric legs without per-order arrays; bt can via the callable | yes |
| Minimum trade size and the trade list | **Ours** | No library produces a person-executable list (shares, sides, a turnover budget); the spike only had a weight threshold of 1e-4 | yes |
| Performance metrics | **Ours**, from `kernels.risk` (`realised_volatility`, `max_drawdown`) plus four formulas | Return, volatility, Sharpe, drawdown, turnover, cost drag, names held and tracking error are a few lines each | yes |
| Report output | **Ours**, in the signal lab's style (pydantic report, text and JSON) | The lab already has this machinery | yes |
| Black-Litterman | **Not needed in M13**; skfolio (`BlackLitterman` prior) and Riskfolio-Lib and PyPortfolioOpt all support it, in that order of fit | note only (out of scope) | n/a |

Finding **F3** (for M13 planning): `load_panel(spec, market, store, offline=True)` with a **population screen** (GB uses one) cannot run on a store opened `read_only=True`. The population snapshot calls `store.get("listings", ...)` (`universe.py`), `DuckDBSourceStore.get` calls `ensure` first, and `ensure` starts with `_require_writable()`, so it raises `RuntimeError: read-only source store` even though `offline=True` would never fetch. Pinned-symbol markets (US in `runs/m9_lab.yaml`) do not hit it. M13 either opens a writable offline store, or `get` gets an offline short-circuit that serves stored data without `ensure`.

## 5. Spike results and cross-checks

### 5.1 Setup

- **Panel:** GB from `runs/m9_lab.yaml` unchanged (XLON, IG UK share dealing, market cap >= 300m USD, ADV >= 1m USD): 342 members, 340 with prices, bars from 1993-06-01 to 2026-12-10. Loaded offline from the worktree's store clone (header).
- **Window:** "the longest window with at least 200 names" = every month-end from **2006-08-31 to 2026-10-30, 243 formation dates**; eligible names per date min 200, median 269, max 336 (a name is eligible when its first bar is at least 253 rows old). NAV runs from 2006-09-05 (first execution, 3 sessions after the first formation) to the last bar, 2026-12-09.
- **Data guard (F2), stated because it changes numbers:** the panel's index is the union of all names' bar dates, so some rows are non-session days with a handful of bars; **102 rows with under half the usual number of bars were dropped** (otherwise "252 rows = one year" breaks, and eligibility collapsed to 2 names at every month-end from 2011-05 to 2012-03). The total-return build also leaves unit changes and demergers as one-day moves (for example +5,377 % BGEO.L 2012-02-28, +4,223 % FRAS.L 2007-02-27, -99 % CAML.L 2011-12-14): **93 daily returns outside [-80 %, +100 %] over the panel's history were set to zero.** Real moves of that size in a 300m USD name are very rare; but this is a blunt rule, and M13 needs a proper suspect-bar mask (task list, section 8).
- **Signal and tilt:** 12-1 momentum `level[t-21] / level[t-252] - 1` (equals `kernels.returns.skip_return` on 40 names at three dates, max difference 0). Percentile `pct` = `peer_percentile` over the eligible names. **Expected return (monthly) `mu_i = IC x D x (pct_i - 0.5) x sqrt(12)`**, with IC = **0.03956** (GB, `mom_12_1`, market ranking, 1-month horizon, whole sample; `m9_lab-20261209T084832Z.json`, EWC t 4.71) and `D` = the cross-sectional dispersion: the mean over the last 12 non-overlapping 21-session windows of the cross-sectional standard deviation of window returns. `(pct - 0.5) x sqrt(12)` is a unit-variance score, so `mu` is Grinold's `IC x dispersion x score`. "Cross-sectional volatility" in the task is read as this dispersion, one number per date, which keeps volatility out of the return side (user ruling). The alternative reading, each stock's own volatility, was not run.
- **Risk:** Ledoit-Wolf (constant-variance target) on the trailing 252 daily returns, scaled by sqrt(21) so moments are monthly (LW is scale-invariant, checked: 2.7e-15).
- **Optimiser (c):** maximise `mu'w - lambda w'Sigma w`, `lambda = 1`, long-only, budget 1, cap 10 %, solved with skfolio `MeanRisk(VARIANCE, MAXIMIZE_UTILITY)` and Clarabel. `lambda = 1` was fixed by looking at the number of names (not returns) on three dates: 0.25 held 16, 1 held 20 to 25, 4 held 25 (the 15 to 30 target). **At most 25 names** by a two-pass heuristic: solve over every eligible name, keep the 25 largest weights above 1e-4, re-solve over just those (a true cardinality constraint needs a MIP solver; not tried).
- **(d):** (c) with skfolio's `transaction_costs = 35 bps` per unit of `|w - w_previous|` (the mean of the 60 and 10 bps legs: each unit bought is later sold) against the drifted pre-trade weights. **(e), an extra:** (c) with a hard total L1 limit of 0.25 (12.5 % one way) as a custom `add_constraints` constraint.
- **Loop:** formation at the month-end close, trade at the close 3 sessions later, holdings drift with their own returns until the next trade. Costs at each trade: `buys x 60 bps + sells x 10 bps` of NAV plus **an assumed flat fee of GBP 5 per trade on an assumed GBP 50,000 account** (so one trade costs 1 bp of NAV; neither figure is IG's tariff). A trade is a weight change above 1e-4. The first build-up from cash is included in cost and NAV and excluded from mean turnover. (a) is an index: bps costs only, no flat fee (a flat fee on about 270 monthly trades would cost 27 bps a month and make a benchmark meaningless).
- **Metrics:** annualised return is geometric over calendar years; volatility is the daily standard deviation x sqrt(252); Sharpe = mean daily return x 252 / volatility with a **risk-free rate of 0**; max drawdown from the daily NAV (`kernels.risk.max_drawdown`); turnover is the mean one-way (buys + sells)/2 per rebalance; cost drag = gross minus net annualised return; names = mean positions.

### 5.2 Results

Net of costs unless noted. Window 2006-09-05 to 2026-12-09 (20.3 years). Cost drag is the annualised gross return minus the net return; "s" is wall time of the whole process run (panel load, backtest net and gross, weights computed once) and "peak MB" is the process's maximum resident set size, on an Apple-silicon Mac.

| Portfolio | Ann. return | Volatility | Sharpe | Max drawdown | Turnover / month (one way) | Cost drag / yr | Gross return | Names held | s | Peak MB |
|---|---|---|---|---|---|---|---|---|---|---|
| (a) equal-weight universe | 11.85 % | 15.23 % | 0.81 | -53.0 % | 3.3 % | 0.31 % | 12.16 % | 272.2 | 0.2 | 469 |
| (b) equal-weight top 20 by 12-1 | 20.76 % | 18.65 % | 1.10 | -45.7 % | 31.3 % | 4.51 % | 25.27 % | 20.0 | 0.1 | 471 |
| (c) mean-variance, LW, cap 10 %, at most 25 | 18.35 % | 13.74 % | 1.29 | -39.2 % | 32.0 % | 4.57 % | 22.93 % | 23.3 | 53.0 | 600 |
| (d) (c) + turnover penalty 35 bps | 17.49 % | 14.07 % | 1.21 | -50.1 % | 5.4 % | 0.88 % | 18.37 % | 24.1 | 53.1 | 610 |
| (e) (c) + total turnover limit 0.25 (extra) | 19.49 % | 14.14 % | 1.33 | -39.7 % | 16.0 % | 2.34 % | 21.83 % | 22.9 | 62.4 | 613 |

Tracking against (a), daily active return, annualised (arithmetic): (b) +8.23 % with tracking error 12.85 % (IR 0.64, beta 0.89); (c) +5.43 %, TE 11.27 % (IR 0.48, beta 0.63); (d) +4.74 %, TE 11.29 % (IR 0.42, beta 0.65); (e) +6.44 %, TE 11.26 % (IR 0.57, beta 0.66).

Sensitivity to `lambda` (the tilt strength: scaling `mu` by k is the same as `lambda / k`, so the post-2009 IC of 0.025 would sit near `lambda = 1.6`):

| Run | Ann. return | Volatility | Sharpe | Max drawdown | Turnover / month | Cost drag / yr | Names |
|---|---|---|---|---|---|---|---|
| (c) `lambda` 0.25 | 22.16 % | 16.91 % | 1.27 | -42.5 % | 33.4 % | 4.38 % | 16.3 |
| (c) `lambda` 1 | 18.35 % | 13.74 % | 1.29 | -39.2 % | 32.0 % | 4.57 % | 23.3 |
| (c) `lambda` 4 | 14.84 % | 11.05 % | 1.30 | -35.1 % | 30.5 % | 4.52 % | 24.9 |
| (d) `lambda` 0.25 | 19.80 % | 16.05 % | 1.20 | -44.5 % | 5.4 % | 0.81 % | 22.0 |
| (d) `lambda` 1 | 17.49 % | 14.07 % | 1.21 | -50.1 % | 5.4 % | 0.88 % | 24.1 |
| (d) `lambda` 4 | 16.80 % | 11.37 % | 1.42 | -40.8 % | 5.6 % | 0.94 % | 24.9 |
| (c) `lambda` 1, skfolio without the scipy workaround | 18.27 % | 13.75 % | 1.29 | -39.3 % | 32.0 % | 4.58 % | 23.3 |
| (d) `lambda` 1, without the workaround | 17.41 % | 14.03 % | 1.21 | -50.1 % | 5.3 % | 0.87 % | 24.1 |

Readings, kept to what the runs show:

- **The optimiser's gain is risk, not return.** Against (b), (c) gives up 2.4 points of net return and cuts volatility from 18.7 % to 13.7 % and the worst drawdown from -45.7 % to -39.2 %; its Sharpe is 1.29 against 1.10. With one sample, one IC and a survivorship-biased universe, this is a spike result and not evidence that the optimiser beats a top-20 portfolio.
- **Costs are the same size as the edge in (b) and (c):** 4.5 to 4.6 points a year at 32 % one-way monthly turnover (about 0.32 % of NAV per rebalance: roughly 0.22 % in bps and the rest the GBP 5 fees). The penalty in (d) cuts turnover to 5 % and the drag to 0.9 points but gives up 5 points of gross return and the drawdown rises to -50.1 %: with a 35 bps penalty against monthly tilts of well under 1 % the portfolio rarely moves. The hard limit in (e) is the middle: 16 % turnover, 2.3 points of drag, the best Sharpe in the main table. These are single runs on one path; no conclusion about the best turnover setting is claimed.
- **Names:** (c) holds 16 to 25 names depending on `lambda`, inside the user's 15 to 30.
- **First build-up cost** is 0.80 % of NAV for every portfolio but (a).

### 5.3 Cross-checks

All from `uv run --with skfolio==1.15.13 python spikes/m13-portfolio/crosscheck.py` (about 7 s). Three formation dates: 2007-06-29 (209 names), 2016-08-31 (269), 2025-10-31 (331).

**(a) Covariance, target 1e-8: met.** skfolio `LedoitWolf` against scikit-learn's `LedoitWolf` on the same window: max absolute difference **0.0, 0.0, 0.0**. Against a plain numpy Ledoit-Wolf written from the paper: **0.0, 2.8e-17, 0.0**. Shrinkage intensity 0.1027, 0.1366, 0.1695 (identical in all three). Scale invariance (21 x covariance of raw returns against covariance of sqrt(21)-scaled returns): 2.7e-15, 9.7e-16, 6.9e-17.

**(b) Optimiser weights, target 1e-4: met, after fixing F1.** The same problem solved directly in cvxpy (Clarabel, tolerances 1e-12; at that tolerance cvxpy warns "solution may be inaccurate" yet matches scipy SLSQP to 1.75e-7) with scikit-learn's covariance. Objective: `mu'w - lambda w'Sigma w` minus, for (d), `0.0035 |w - w_prev|_1`.

| Date | Pass-1 (c): max abs weight difference | Pass-1 (d) | Full two-pass (c) | Full two-pass (d) | scipy SLSQP on the final names, (c) |
|---|---|---|---|---|---|
| 2007-06-29 | 7.9e-08 | 2.0e-08 | 2.9e-05 | 3.8e-13 | 4.3e-08 (19 names) |
| 2016-08-31 | 1.8e-07 | 6.7e-13 | 7.6e-08 | 1.2e-11 | 2.0e-06 (25 names) |
| 2025-10-31 | 6.5e-08 | 9.5e-12 | 8.6e-09 | 1.9e-11 | 6.3e-07 (25 names) |

Objective values agree to the printed 10 digits (for example 0.0040716710 for both on 2007-06-29, pass 1, (c)). The two-pass 2.9e-5 on 2007-06-29 comes from one name near the 1e-4 cut-off entering pass 2.

**F1: why "after fixing".** Without the workaround the same check fails: pass-1 (c) differences are **7.0e-05, 6.2e-03 and 4.4e-03**, the objective is lower than the direct solution (0.0047364940 against 0.0047368227 on 2016-08-31), and skfolio reports a variance 0.34 % below `w'Sigma w` of its own covariance. The cause was found in `skfolio.utils.stats.safe_cholesky`, which calls `scipy.linalg.cholesky(cov, lower=True)`: on scipy 1.18.1 (the workspace lock requires `scipy>=1.18.1`) with Apple Accelerate on macOS 27.2 arm64, the strict upper triangle of the "lower" factor is not zeroed for matrices of 33 or more rows, so `L` is not triangular and the risk cone is built from a wrong matrix. Reproduced without skfolio (n = 50: upper-triangle junk up to 29; scipy 1.16.3 and 1.17.1 give 0.0). It is a known upstream defect: scipy/scipy#26388, "linalg.cholesky(lower=True) returns a non-lower-triangular matrix with Apple Accelerate (regression in 1.18.0)", open on 2026-12-11; `lower=False` and `numpy.linalg.cholesky` are correct. skfolio gives no warning, and its status check cannot see it. The spike's `portfolios.patch_scipy_cholesky` zeroes the other triangle. Effect on the backtest: small, because the 25-name second pass has fewer than 33 rows and is unaffected (c: 18.27 % unpatched against 18.35 % patched), but an error that is silent and platform-dependent is a good reason to own the optimiser model. Our own packages do not call `scipy.linalg.cholesky`; M13 code should use `numpy.linalg.cholesky` or cvxpy's `psd_wrap`, and a test should check that a factor is lower triangular.

Other libraries on the same pass-1 problem (`other_optimisers.py`): **PyPortfolioOpt** `max_quadratic_utility` (its utility is `mu'w - (delta/2) w'Sigma w`, so `delta = 2 lambda`): 6.5e-11, **2.6e-04**, 1.6e-09 (OSQP default tolerance; the middle date misses 1e-4), 0.03 to 0.16 s; its `ledoit_wolf` equals scikit-learn's to 0.0. **Riskfolio-Lib** `optimization(obj="Utility", l=lambda)`: 2.7e-07, 1.8e-07, 4.3e-06 (with `l = 2 lambda` it solves a different problem, 2.7e-2 to 7.4e-2 away), 0.4 to 0.9 s for three solves.

**(c) Benchmark recomputed in plain pandas:** monthly returns of (a), gross, 243 months: the loop against `(level[e1] / level[e0])[eligible].mean() - 1` differ by at most **4.4e-16**.

**(d) Momentum:** the vectorised formula against `kernels.returns.skip_return` on 40 names at each of the three dates: max difference 0.

**Backtester cross-check:** portfolio (b) gross reproduced in **bt** 1.4.1 to a maximum relative NAV difference of **1.4e-14** (final NAV 96.023514 in both; bt 3.7 s, our loop about 0.1 s). **vectorbt** 1.2.2 raised an error and was not reproduced (3.2). ml4t-backtest was not run.

**Time and memory:** (a) and (b): 0.1 to 0.2 s, 470 MB peak (pandas, the parquet panel and imports dominate); (c) and (d): 53 s each for 243 dates x 2 solves (about 0.1 s per solve with 200 to 336 names), 600 to 610 MB; the sensitivity runs 58 to 62 s. The unit of work is cheap; the cost is the number of solves, which the cache halves.

### 5.4 Survivorship bias (current listings only)

The universe is today's IG UK-dealable XLON listings above 300m USD market cap and 1m USD ADV **as of the store's snapshot**, so names that were delisted, taken over or fell below the screen before today are absent, and names that grew into the screen are present. The panel has no delisted names (every name's last bar is within a few weeks of the end). signal-lab-survivorship.md gives no measured size for GB portfolios and finds the sign of the bias on a momentum *spread* indeterminate (delisted losers help it; survivor selection hurts it); the sign for long-only levels is clearer. By reasoning (not measured here):

- **All four absolute returns are overstated**, including the benchmark (a). No index series was compared.
- **(b) is probably overstated most**: the names in the top-20 momentum sets that went on to collapse and delist are missing, and the size screen is applied today, a look-ahead on size.
- **(c) and (d) are probably overstated less**: the cap, the shrinkage and the covariance push weight to lower-risk names, which are less likely to delist. So the gap between (c) and (b) in Sharpe (1.29 against 1.10) would likely shrink after correction, and the ordering could flip.
- **The IC is in sample**: 0.0396 is the whole-sample figure (1995 to 2026) and the backtest window lies inside it; the post-2009 IC is 0.025 (`signal-lab-momentum.md`), equivalent to `lambda` of about 1.6, between the `lambda` 1 and 4 rows.

### 5.5 Reproduce

```
uv run python spikes/m13-portfolio/load_panel.py
zsh spikes/m13-portfolio/run_all.sh
uv run --with skfolio==1.15.13 python spikes/m13-portfolio/crosscheck.py [--no-patch]
uv run --with skfolio==1.15.13 --with pyportfolioopt==1.6.0 --with packaging --with riskfolio-lib==7.4.1 python spikes/m13-portfolio/other_optimisers.py
uv run --with skfolio==1.15.13 --with bt==1.4.1 python spikes/m13-portfolio/backtester_check.py bt
```

## 6. Recommendation

| Component | Choice |
|---|---|
| Covariance | numpy `ledoit_wolf` kernel in `alpha_nodes.kernels` (constant-variance target, mean-centred); scikit-learn `LedoitWolf` as a test oracle in `dev` (scikit-learn 1.9.1 is in `uv.lock`; which group requires it was not checked) |
| Expected returns | numpy kernel `IC x dispersion x (pct - 0.5) x sqrt(12)` beside `kernels.cross_section`, with the IC and the dispersion estimate as explicit inputs (the IC is read from a lab report, never from AI output) |
| Optimiser | a thin cvxpy model of the one problem (utility, long-only, budget, cap, optional L1 penalty or total L1 limit, optional sector caps), `numpy.linalg.cholesky` for the risk factor, status checked (reject anything but `optimal`), plus the two-pass cardinality heuristic. skfolio and scipy SLSQP are test oracles only (not workspace dependencies) |
| Backtest loop, costs, trade list, metrics, report | ours, numpy plus pydantic, as in the spike (about 60 lines for the loop) |
| Backtester libraries | none. bt is a verified oracle for the loop (1.4e-14) but 238 MB for nothing we need; vectorbt (Commons Clause, 482 MB) failed; zipline-reloaded cannot install with pandas 3 |

**Package placement:** inside `alpha_nodes` as a `portfolio` subpackage (kernels in `alpha_nodes.kernels`, models, optimiser, loop and report in `alpha_nodes.portfolio`), with `cvxpy` in a new **`portfolio` dependency group** that the default sync includes (as `notebooks` does today), imported lazily so `alpha-nodes serve` and the lenses never import it. Reasons: the only new runtime dependency is cvxpy (166 MB venv minus 70 MB for pandas, so about 100 MB with clarabel, osqp, scs and highspy); a new workspace package buys nothing, since M13 consumes `PricePanel` and `kernels` from `alpha_nodes` and would depend on it anyway; an optional group keeps the app lean while tests still cover it in the plain `uv run pytest`. This needs the user's approval (adding cvxpy to the lock is the point where `pyproject.toml` and `uv.lock` change, in a later task).

**What M12 can reuse:** the rebalance loop takes a weight schedule (formation row to target weights) and returns NAV and per-rebalance turnover and cost, so an as-of lens backtest only supplies the schedule; the metrics and report code carries over. No backtest library is needed; M12's earmarked candidates are answered: ml4t-backtest not needed (not run), vectorbt rejected (failed, licence, weight), bt verified but unnecessary. The data-quality guard (F2) and the `load_panel` offline finding (F3) apply to M12 too.

## 7. Risks and what would change the choice

- **Our own optimiser is more code to own.** It is one QP, but it must be tested: the spike's oracles (scikit-learn covariance, scipy SLSQP, skfolio) carry straight into the test suite. If M13 later needs Black-Litterman, worst-case risk, CVaR or cross-validated model selection, skfolio becomes the better choice for the optimiser (it has all of them) once scipy#26388 is fixed or worked around; the cvxpy model would then be retired. That decision is cheap to postpone because the interface is "weights from a risk matrix, tilt and constraints".
- **True cardinality.** The two-pass heuristic held at most 25 names but is not optimal. If a proven bound matters, a MIP solver (SCIP through skfolio or cvxpy) is the alternative; not tried.
- **scipy#26388.** The workspace pins `scipy>=1.18.1`. Any library that uses `cholesky(lower=True)` is affected on this machine class until upstream is fixed. Check the issue before relying on a scipy-based path.
- **The data panel.** The spike's guard is blunt (returns outside [-80 %, +100 %] become zero; sparse rows dropped). A real suspect-bar mask in the panel loader (the store already flags `suspect` bars and the loader counts them) is a prerequisite for trusted portfolio numbers; with unfiltered returns, the covariance of a name with a 53x jump is meaningless.
- **Survivorship and the in-sample IC** (5.4) mean the headline numbers say nothing about future returns; they test machinery. The demo gate's "monthly as-of universes" is in M12's territory, not M13's, since M13 now waits only for M10.
- **Costs assumptions** (GBP 5 fee, GBP 50,000 account, 35 bps penalty) are stated assumptions; the drag is sensitive to them. The user's real fee schedule and account size should replace them.
- **What would change the choice:** a fix or a robust workaround for #26388 plus a wish for CVaR or Black-Litterman moves the optimiser to skfolio; a finding that the 3-session delay and drift semantics need event-level simulation (partial fills, limit orders) would move the loop to a backtester, but the user trades once a month by hand, so it does not.

## 8. Proposed task list for the rest of M13 (up to the demo gate)

M13 waits only for M10 (backtest on the lab panel, not as-of runs). Task numbers are assigned by the coordinator.

| # | Title | Files | One-line scope |
|---|---|---|---|
| M13.2 | Portfolio contracts | `alpha_nodes/portfolio/models.py`, `tests/portfolio/conftest.py` | Pydantic models: `PortfolioSpec` (cap, max names, `lambda`, penalty or limit, cost model with bps and flat fee, account size, delay), `RebalanceRecord`, `BacktestReport`, `TradeList`; toy panel fixtures |
| M13.3 | Panel data-quality guard | `alpha_nodes/evaluation/panel.py` or `alpha_nodes/portfolio/data.py`, tests | Drop sparse index rows and mask suspect bars (the spike's [-80 %, +100 %] rule replaced by the store's suspect flags); count what was removed; plus the offline-without-write path for `get` (F3) |
| M13.4 | Risk and tilt kernels | `alpha_nodes/kernels/portfolio.py`, tests | numpy `ledoit_wolf` and `alpha_tilt` (IC x dispersion x score) with scikit-learn as oracle (1e-12) and a lower-triangular-factor regression test (F1) |
| M13.5 | Constrained optimiser | `alpha_nodes/portfolio/optimise.py`, `pyproject.toml` (the `portfolio` group), `uv.lock`, tests | cvxpy mean-variance with cap, budget, L1 penalty or total limit, two-pass cardinality, status checks; oracles skfolio-free: scipy SLSQP and a tight direct solve (1e-4) |
| M13.6 | Backtest engine and metrics | `alpha_nodes/portfolio/backtest.py`, `alpha_nodes/portfolio/metrics.py`, tests | The rebalance loop with delay, drift, bps plus flat fee, minimum trade size; metrics via `kernels.risk`; benchmark and tracking; pandas recomputation and bt as oracles (1e-12) |
| M13.7 | Trade list | `alpha_nodes/portfolio/trades.py`, tests | From target weights, current holdings and account size: sides, whole-share sizes, minimum trade size, turnover budget, expected cost per trade |
| M13.8 | CLI and report | `alpha_nodes/cli.py`, `alpha_nodes/portfolio/report.py`, `documentation/operations.md`, tests | `alpha-nodes portfolio` run from a YAML config on the lab panel; text and JSON report; design doc `design/finance/portfolio.md` |
| M13.9 | Demo run and research note | `runs/m13_portfolio.yaml`, `documentation/research/portfolio-gb-demo.md` | GB demo (four portfolios, sensitivities, costs vs the real fee schedule), the survivorship caveats stated, user sign-off at the gate |

## 9. Sources

Checked 2026-12-11. Package facts: PyPI JSON for each package named in section 3; GitHub API (`repos/<owner>/<repo>`, `commits?since=2025-12-11`, `releases/latest`, issues) for skfolio/skfolio, dcajasn/Riskfolio-Lib, PyPortfolio/PyPortfolioOpt, cvxpy/cvxpy, pmorissette/bt, polakowo/vectorbt, ml4t/backtest, stefan-jansen/zipline-reloaded, cvxgrp/cvxportfolio, kernc/backtesting.py, edtechre/pybroker, mementum/backtrader, scikit-learn/scikit-learn, ArturSepp/OptimalPortfolios.

- scipy issue 26388: https://github.com/scipy/scipy/issues/26388 (cholesky lower=True on Apple Accelerate)
- vectorbt licence (Apache 2.0 with Commons Clause): https://raw.githubusercontent.com/polakowo/vectorbt/master/LICENSE.md
- skfolio: https://skfolio.org/ ; PyPI https://pypi.org/project/skfolio/
- Riskfolio-Lib: https://riskfolio-lib.readthedocs.io/ ; PyPortfolioOpt: https://github.com/PyPortfolio/PyPortfolioOpt ; PyPI https://pypi.org/project/optimalportfolios/
- Ledoit and Wolf (2004), "A well-conditioned estimator for large-dimensional covariance matrices", Journal of Multivariate Analysis 88(2); scikit-learn `ledoit_wolf`: https://scikit-learn.org/stable/modules/generated/sklearn.covariance.ledoit_wolf.html
- Mosek Portfolio Cookbook, estimation error: https://docs.mosek.com/portfolio-cookbook/estimationerror.html
- Internal: design/finance/evaluation.md; research/library-evaluation-signal-lab.md (format); research/signal-lab-momentum.md (IC); research/signal-lab-gb-costs.md; research/signal-lab-survivorship.md; `runs/m9_lab.yaml`; `.lensgraph/lab/m9_lab-20261209T084832Z.json`.
- The user's manual-monthly-trading and no-paid-data constraints are from the project's own notes, summarised in section 2.
