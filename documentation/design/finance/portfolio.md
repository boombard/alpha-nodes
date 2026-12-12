# Portfolio (MVP, m-16)

From a ranked universe to target weights and a trade list. Contracts live in `alpha_nodes.portfolio.models` (TASK-203); later tasks add the kernels (`alpha_nodes.kernels`), nodes, policies, loader and trade sizing, and fill their own sections here. Method evidence and open rulings: [research/expected-returns.md](../../research/expected-returns.md) (2.1, 2.3, 9), [research/library-evaluation-portfolio.md](../../research/library-evaluation-portfolio.md) (section 6), [research/portfolio-optimisation-methods.md](../../research/portfolio-optimisation-methods.md) (section 2).

## Purpose

The MVP live portfolio is **one formation date of M13's backtest loop**. The models here are the interfaces both share, so the backtest reuses them unchanged. Code lives in `alpha_nodes.portfolio` (models, policies) and `alpha_nodes.kernels` (maths); cvxpy arrives later in its own dependency group.

## Pipeline

`signal_scores` (peer percentiles of the chosen signals, blended) -> ranked draw (lensgraph `DrawScores`, via `SignalScores.score`) -> lenses accept or reject -> expected returns (`ExpectedReturns`) -> covariance -> policy (`PortfolioPolicy`) -> `TargetWeights` -> trade list (`TradeList`). `PortfolioResult` stores one run with its spec, evidence and notes.

## Formulas (expected-returns.md 2.1)

For each name `i` and signal `k`:

1. **Score** `z_k,i = (pct_k,i - 0.5) * sqrt(12)`, with `pct` the peer percentile (listing-country peers for price signals, sector within region for fundamental ones). A missing rank scores 0 (neutral) and is flagged `no_rank:<signal_id>`; a model never fills it.
2. **Blend** `s_i = sum_k b_k z_k,i`. `b_k` is the signal's effective IC (`SignalEvidence.ic_mean`) for `weighting="ic"`, equal for `"equal"`, then shrunk towards equal weights by `BlendSpec.shrink_to_equal`. Signals with `prior` evidence together hold at most `BlendSpec.max_prior_weight` of the blend weight. `unmeasured` signals get no weight (flag `ic_unmeasured:<signal_id>`). Signs are fixed in `SignalSpec.sign`. The coefficients used are stored per market in `SignalScores.weights_used`.
3. **Scale** `mu_i = D_t * s_i`, with `D_t` one cross-sectional dispersion of raw 1-month returns (the mean over `dispersion_windows` non-overlapping windows of `dispersion_window_sessions` sessions). Named R1 in the research note.
4. **Optimise** long-only mean-variance with a Ledoit-Wolf covariance, position cap, name limit, sector cap and trading costs; `risk_aversion` is a fixed config value, not tuned against mu.

## Evidence (decisions, user, 2026-12-12)

- MVP signals: `mom_12_1` (measured, listing-country peers), `season_1y` (measured, GB only), `roic_pretax_mean` and `earnings_yield` (fundamental sector ranks, **prior** IC).
- Prior IC = half of momentum's measured IC in the same market. Prior signals together are capped at 40% of the blend weight.
- Evidence is **dated**: a `SignalEvidence.window_end` on or after the formation date raises `EvidenceAfterFormation` (walk-forward guard; the check is pinned in the build task). `measured` and `prior` evidence needs a non-empty `source` (`lab:<report>` or `prior:<ruling>`), so every number traces to a note.

## Boundary

- AI output never enters any model here (hard rule; expected-returns.md 5.1). `SignalSpec.source` is restricted by type to the two deterministic peer-distribution nodes; a lens or AI node id does not validate. `SignalSpec.field` must belong to that source's field list (`PEER_FIELDS` or `FUNDAMENTAL_PEER_FIELDS`).
- Lenses never depend on each other's verdicts; the portfolio step reads the distributions the lenses also read, never their outputs.
- `lensgraph` imports nothing from here. `SignalScores.score(candidate_id) -> float | None` satisfies lensgraph's `DrawScores` structurally.

## Defaults

| Setting | Default | Ruled by |
|---|---|---|
| Base currency | GBP | user, 2026-12-12 |
| Account value | GBP 50,000 | assumption until the IG cost task reports |
| Position cap / names / sector cap | 10% / 20 / 25% | user, 2026-12-12 |
| Scale | R1 dispersion | user, 2026-12-12 |
| Risk aversion | 1.0, fixed config (R5; the spike's `common.py`) | user, 2026-12-12 |
| Covariance | weekly returns, 104 weeks, Ledoit-Wolf (Europe and US close at different times, which biases daily cross-market correlations down) | user, 2026-12-12 |
| Minimum trade | 500 (base currency) | assumption |
| Blend | `ic` weighting, `shrink_to_equal` 0.25, `max_prior_weight` 0.4 | user, 2026-12-12 |

Policies sit behind one protocol, `PortfolioPolicy.target_weights(PolicyInputs) -> TargetWeights`: `mean_variance` (default) and `top_n_equal` (proves the swap). `TargetWeights.weights` plus `cash` sum to one; `ex_ante_vol` is annualised. Costs are per listing country (`CostModel`; GB buy includes stamp duty) with a flat fee in the base currency.

## Deferred to M13

The backtest loop, the regression blend (`R b = IC`), the own-volatility scaling arm, parametric and score-tilt policies, and the market-state overlay. No Black-Litterman, CVaR or robust risk (portfolio-optimisation-methods.md 2).

## Survivorship

Free data has survivorship bias, so every `PortfolioResult.notes` carries a survivorship note and one line per prior used.

## Kernels

`alpha_nodes.kernels.portfolio` (TASK-206): numpy only, tested against hand values and, for Ledoit-Wolf, an oracle.

| Kernel | Rule |
|---|---|
| `unit_score(pct, sign)` | `z = (pct - 0.5) * sqrt(12)` (unit variance for uniform percentiles); `sign=-1` uses `1 - pct`. NaN percentile gives `z = 0` (neutral, never model-filled). |
| `blend_coefficients` | Admits only signals flagged `admitted` (status `measured` or `prior`) with `ic > 0` (NaN IC is excluded); signs are fixed in advance, never flipped by an estimate. Base `b_k = ic_k` (`weighting="ic"`, signals treated as close to uncorrelated; the regression blend is M13) or `1` (`"equal"`). Shrink `b = (1 - delta) b + delta mean(b)` over admitted signals. Prior cap: if `sum(b[prior]) > cap * sum(b)` the prior coefficients are scaled so their share equals the cap (`cap = 0` drops them; with no non-prior signal the share cannot change, so they are left alone). Non-admitted entries are 0. |
| `composite(z, b)` | `(N, K) @ (K,)`; NaN scores count as 0, but a row with every score NaN gives NaN ("no signal", distinct from neutral 0). |
| `return_dispersion(levels, window, n_windows)` | `D` = mean over `n_windows` non-overlapping trailing windows of the cross-sectional sample (ddof 1) standard deviation of window simple returns, using only names with a bar at both window ends. Windows with fewer than 2 such names, or beyond the history, are skipped; none usable gives NaN. Expected-return scale `mu = D * s`, so `mu` scales linearly with `D`. |
| `ledoit_wolf(returns)` | `(T, N)` returns, no NaN (raises `ValueError` on NaN/inf or `T < 2`). Mean-centred, constant-variance target `mu I`, `mu = trace(S)/N`; returns the shrunk covariance and the shrinkage (0 for a single asset, as scikit-learn). Matches scikit-learn `LedoitWolf` to 1e-12 (scikit-learn is a dev-group dependency, oracle only). |
| `to_base_returns(local, fx)` | `(1 + r_local)(1 + r_fx) - 1`, `r_fx` being the return of the base-currency value of one unit of the listing currency. |
