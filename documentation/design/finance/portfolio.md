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
| Region cap / IC pooling | off (`region_cap` None, `pool_markets` 0); opt-in switches | user, 2026-12-13 (TASK-226) |
| Scale | R1 dispersion | user, 2026-12-12 |
| Risk aversion | 1.0, fixed config (R5; the spike's `common.py`) | user, 2026-12-12 |
| Covariance | weekly returns, 104 weeks, Ledoit-Wolf (Europe and US close at different times, which biases daily cross-market correlations down) | user, 2026-12-12 |
| Minimum trade | 500 (base currency) | assumption |
| Blend | `ic` weighting, `shrink_to_equal` 0.25, `max_prior_weight` 0.4 | user, 2026-12-12 |

Policies sit behind one protocol, `PortfolioPolicy.target_weights(PolicyInputs) -> TargetWeights`: `mean_variance` (default) and `top_n_equal` (proves the swap). `TargetWeights.weights` plus `cash` sum to one; `ex_ante_vol` is annualised. Costs are per listing country (`CostModel`; GB buy includes stamp duty) with a flat fee in the base currency.

## Trade list

`trade_list(target, holdings, quotes, spec) -> TradeList` (`alpha_nodes.portfolio.trades`) sizes the monthly hand-placed orders (decisions, user, 2026-12-12).

- Target value per name = weight x `PortfolioSpec.account_value`; current value from `holdings` (optional, none for a fresh account) and `Quote` (price in major units; GBp is converted by the caller with `units.py`).
- **Sells first, then buys.** In a whole-share country buys round down to whole shares; sells are whole shares, never above the shares held (a fractional remainder stays); a symbol held but absent from the target (or weight 0) is a full exit and sells every whole share. A fractional country is different (next bullet).
- **Fractional countries** (TASK-217). `CostModel.fractional` maps a listing country to whether orders there may be fractional; absent means whole-share, so an empty map keeps the behaviour above everywhere. In a fractional country buys are sized by value, sells may be fractional, and a full exit sells the whole holding, fraction included (no stub). Shares round down to `FRACTION_DP` = 4 places (`trades.py`; an assumption, IG publishes no precision), and `Trade.shares` is a float (integral for whole-share countries). `one share exceeds target` never applies there; `min_trade_value`, the flat fee, the funding order and the cut-to-fit rule are unchanged, the cut working in fractions. The mechanism stays for a broker that allows fractions, but IG UK share dealing does not (user, 2026-12-14, TASK-221 demo), so the MVP config (TASK-214) sets every country false and all MVP orders are whole shares. Earlier evidence (IG ticket tests, 2026-12-13): the "Value GBP" quantity mode converts an amount to shares; it is not a fractional-share order, and the order ticket always uses a share quantity.
- **Buys are funded from cash**: uninvested cash plus sell proceeds net of their costs. Buys are walked in a fixed order, top-ups of held names first, then new names in target order; the first that does not fit is cut to what fits, and a buy that cash cuts to zero or under the minimum is skipped with reason `insufficient cash` (a buy already under the minimum before any cut is `below minimum trade`). Weights summing to 1 therefore never overspend.
- `min_trade_value` (base currency) applies to buys and partial sells only, reason `below minimum trade`; a full exit bypasses it so a dropped name is never left as a stub. In a whole-share country a buy whose target cannot afford one share is skipped, reason `one share exceeds target`; a symbol with no quote is skipped, reason `missing quote`, which also covers held names the target drops.
- Cost per trade = `flat_fee[country]` + value x `buy_bps|sell_bps[country]` / 1e4 (GB buy includes stamp duty, GB sell does not) + value x `fx_bps` / 1e4, on buys and sells alike, when the quote currency differs from the base currency. This is how the IG cost note's per-listing FX figure is read. A listing country missing from the cost model raises `MissingCostEntry` (a `PortfolioError`) naming the country and symbol.
- Turnover = sum of |trade value| / (2 x account value). `cash_left(...)` reports the base-currency cash after the trades and their costs. A held symbol with no quote counts as zero value, which understates holdings (and so overstates cash), not cash itself.
- `load_holdings(path)` reads a YAML list of `{symbol, shares}`. With M14 it is only the reader for `alpha-nodes holdings load`; holdings are account snapshots (Accounts and storage).

## Orders

`order_ticket(trades, quotes, bars, spec, execution, as_of) -> OrderTicket` (`alpha_nodes.portfolio.orders`) turns the trade list into the orders the user types into the IG UK share dealing ticket (decisions, user, 2026-12-13). `Order` sits on top of a `Trade` and never replaces it: `Trade.price` stays the close the trade was sized at. Quantity is always shares (`Trade.shares`, fractional for fractional countries); value mode is not used.

- **One order type: a marketable limit, expiry Day.** A buy limit sits a little above the last close, a sell limit a little below. It fills like a market order in a normal session but protects against an opening gap or a bad quote, and an unfilled order lapses at the end of the day. No stops (a stop-loss is a trading rule, not execution) and no resting limits, IOC or GTC.
- **Offset** = clip(`range_mult` x mean daily range, `min_offset_bps`, `max_offset_bps`), the daily range being (high - low) / close over the last `range_window` sessions before the sizing date (`ExecutionSpec` defaults 20, 0.5, 20, 200; kernels in `kernels/execution.py`). Volatility is a normal input here. A name with fewer than `range_window // 2` usable bars (missing or `suspect`, which the caller sets to NaN) gets `max_offset_bps` and the flag `no range`.
- **Level**: buy = close x (1 + offset) rounded up, sell = close x (1 - offset) rounded down, to 2 decimals of the display unit. Float noise is absorbed as in `trades._floor`. No exchange tick-size tables.
- **Display unit**: a currency with a minor unit (`units.MINOR_UNITS`) is entered in it, so a GBP listing shows its level in pence (`GBp`, level x 100) and others in major units. This is an assumption, checked in TASK-221's demo. `Order.level` is always in major units for the cash maths.
- **Worst-case cash**: `worst_case_cash_base` is the base-currency cash left if every sell fills at its limit and every buy at its limit, costs included (same cost function as the trade list). When negative the ticket carries a note naming the shortfall; there is no automatic trimming in v1.
- **Placement order**: orders are sorted sells first, then buys in trade-list order, and a note says to wait for the sell fills before placing the buys.
- **Backtest (M13) fill assumption**: with marketable limits the backtest assumes the fill is at the execution-day close plus cost, with no non-fill model.
- **The orders step (`build_orders`, `alpha-nodes orders`, TASK-221).** On the trading day the stored `PortfolioResult`'s target weights are never recomputed: `trade_list` (the one sizing path) re-sizes them against the user's current holdings with quotes as of `as_of` (default today), then `order_ticket` adds the limit orders. Walk-forward rule: execution-day prices may size orders, never build the portfolio; `as_of` before the portfolio's formation date raises `PortfolioError`. The portfolio is `--portfolio ID` or the campaign's latest. `--account-value` replaces `spec.account_value` for this ticket only (the account has moved since formation) and is recorded on it.
- **Quotes and bars.** `build._quotes` takes an explicit `as_of` and the symbol -> listing country map (from the campaign's stored `signal_scores`), so the build (as_of = formation date) and the orders step share it. One price query per symbol yields the quote (last close within 14 days before `as_of`) and, for orders, the last `range_window` sessions of high, low and close in major units with `suspect` bars NaN.
- **Config.** The execution rule is an account setting (`AccountSettings.execution`; Accounts and storage), no longer a `portfolio:` sub-block. It stays out of the stored spec, so it never changes `portfolio_id`.
- **Storage.** `<store>/portfolios/<campaign_id>/orders/<ticket_id>.json`; `ticket_id` is the first 16 hex characters of the content hash of (portfolio id, holdings, account value, as_of, execution spec), so the same inputs rewrite the same file. `OrderTicket` carries `ticket_id`, `campaign_id`, `portfolio_id` and `account_value`; the store has `save_ticket` and `latest_ticket` (latest `as_of`, then latest write). With M14 a ticket is an `order_tickets` row (same `ticket_id`) linked to its portfolio, holdings snapshot and account, and `latest_ticket` orders by `created_at` (Accounts and storage).
- **Printout.** The placement note, one row per order in placement order (side, symbol, shares up to 4 decimals with trailing zeros trimmed, order type, limit level in the display unit with the unit, expiry, flags), skipped trades with reasons, cash left, worst-case cash with any shortfall note, other notes (e.g. missing quotes), the JSON path last. Exit 2 on `PortfolioError` or `PortfolioConfigError`.
- **IG expiry rule and demo evidence.** Orders use expiry "Day" (good to end of the trading day; partial fills are booked and the remainder cancelled), never "Day (All Sessions)": the limit comes from regular-session closes and ranges, and extended-hours liquidity is thinner. IG demo, 2026-12-14: GB limits are entered in pence and US limits in USD, both to 2 decimals; whole shares only; FX fee 0.7%; an after-hours US Day order is accepted at preview, its behaviour until the next session unconfirmed.
- **Deferred**: the evidence pass on limit versus market cost (TASK-223).

A short explainer with a worked example is [notebooks/execution_guide.py](../../../notebooks/execution_guide.py) (`uv run --group notebooks marimo edit notebooks/execution_guide.py`); a change to the rules above updates it.

## Holdings import (TASK-224)

`alpha-nodes holdings import IMAGE... --config CONFIG --campaign ID --out PATH [--profile dev] [--store PATH] [--offline] [--yes]` (code: `portfolio/holdings_import.py`) fills the holdings YAML from screenshots of the IG positions screen (IG UK share dealing has no export). Decisions (user, 2026-12-13):

- **The model only transcribes.** One `dev`-profile call (`lensgraph.ai.call_structured` with `images`) returns `ScreenshotPositions`: per row `name_shown`, `quantity`, `value`, `currency` and `row_text` (the row as printed, the call's citation), plus `cash`, `account_value`, `cash_currency`. The validator rejects (retry naming the field) a quantity <= 0, a duplicate `name_shown`, and an empty `row_text` or one not containing the quantity as written; exhausted retries fail the import with the last rejection, no fallback. The prompt (`portfolio/prompts/holdings_screenshot.md`) names no investor or source. These numbers size trades but never scores, and the user confirms every row, so the AI-numbers rule holds.
- **Matching is deterministic.** In order: the alias file `holdings_aliases.yaml` (`name_shown: symbol`, beside the holdings file; with M14 the account's aliases), then an exact match after normalising (casefold, punctuation removed, a trailing currency tag like `(USD)`, trailing legal suffixes and `class A/B` dropped) against the names of the campaign snapshot's members (`name` attr) and the symbols of the previous holdings file. Zero or several candidates is `unmatched`; nothing is guessed. A manual mapping the user types is appended to the alias file once the import is confirmed.
- **Cross-check.** For a matched row with a printed value: quantity x latest close (the build's `_quotes`, `as_of` today) compared with the value in its currency (the quote's, or the base currency via `fx_to_base`). A gap over `--value-tolerance` (default 5 %, IG values are live and closes are not) is `value_mismatch`; a matched row with no quote (or a value in an uncomparable currency) is `no_quote`.
- **Confirmation.** The draft is shown as a table; unmatched rows prompt for a symbol or `skip`, then a final y/N. Nothing is written without a yes. `--yes` is refused (exit 2) while any row is not `ok`.
- **Quantity corrections (TASK-233).** The user may correct a misread quantity instead of skipping the row (a skip drops the position, so the ticket would buy it again): `apply_edits` and `confirm` take `quantities` (`name_shown` -> new quantity), replace the row's quantity and note "quantity corrected from <old>", and refuse (`HoldingsImportError`) a name the draft does not have or a skipped row. The value check is not re-run. `DraftRow.value_at_close` records the quantity x close each printed value was compared with (the row's currency and unit, pence for a `GBp` row), so the review can show it.
- **Saved.** With M14 the import saves an `import` holdings snapshot of the account (`--account` replaces `--config` and `--out`), with the provenance attached and new aliases recorded; when the confirm also builds a ticket, all of it is one transaction (Accounts and storage). Before M14: the holdings YAML (the `load_holdings` format) goes to `--out` (required; the app writes `holdings/<account>.yaml` beside the config); rows of one symbol are summed. Provenance `<store>/holdings/<UTC time>.json` holds the checked draft, the edits, the quantity corrections, the confirmed rows, the image SHA-256s (not the images), and the call's model, tokens and rejections. The printed `account_value` (else cash + holdings at the closes) is echoed for `alpha-nodes orders --account-value`; when the screen's cash currency is set and is not the base currency, or a close is missing, no number is given, only a note.

## Deferred to M13

The backtest loop, the regression blend (`R b = IC`), the own-volatility scaling arm, parametric and score-tilt policies, and the market-state overlay. No Black-Litterman, CVaR or robust risk (portfolio-optimisation-methods.md 2).

## Survivorship

Free data has survivorship bias, so every `PortfolioResult.notes` carries a survivorship note and one line per prior used.

## Returns (TASK-207)

`alpha_nodes.portfolio.returns` loads base-currency returns from the source store, read-only (`ensure` unless `offline`, `rejected` rows never served), for the covariance (accepted names, weekly) and the dispersion scale (whole screen, daily levels via `load_levels`).

- **Currency.** Local total-return index from `series.total_return`, times the base-currency value of one listing-currency unit (`usd_per_unit(ccy) / usd_per_unit(base)`, last rate within 7 days; a bar with no rate keeps a NaN value, so its returns are NaN), combined with `to_base_returns`. The listing currency is the bars' own `currency`, normalised to its major code (GBp = GBP). A listing already in the base currency needs no rate; a missing rate excludes the symbol (`no fx rate for X`).
- **Frequency.** Weekly (last bar of each W-FRI week per symbol, returns between its consecutive week-ends) for the covariance: markets close at different hours, and daily close-to-close returns understate cross-market correlation (non-synchronous trading); weekly shrinks that to a few hours of overlap. The final partial week is labelled with `end`. Daily uses each symbol's own consecutive sessions on the union calendar.
- **Masking.** A return whose start or end bar is `suspect` is NaN (so one suspect bar masks two returns) and counted in `suspect_masked`; this replaces the spike's blunt [-80%, +100%] guard. In `load_levels` a suspect bar's level is NaN.
- **Holiday rule.** `ReturnsMatrix.complete()` returns the columns with no NaN after one fill: a NaN return becomes 0 only where the symbol had no bar inside its own history on a period other symbols traded (a closed market; `gaps`) and the run of such periods is at most 1 long for weekly (5 for daily) and bounded by valid returns on both sides. The move over the closure sits in the first return after it. A longer run (outage, suspension, a stretch with no bars) stays NaN, so `complete()` drops the column rather than understating its variance. Masked and rate-missing NaN are never filled; nothing is interpolated. A short genuine data gap is indistinguishable from a closure and is treated the same.
- **Exclusions.** A symbol with fewer than `min_obs` valid returns in the window, or with no bars or no fx rate, is left out and named in `excluded` with the reason; the caller decides what to do.

## Signal scores

`signal_scores` (`alpha_nodes.nodes.signal_scores.SignalScoresNode`, TASK-208) is a shared, memoized node that turns the two peer distributions into `SignalScores`. Inputs: `peer_distribution` (price fields) and `fundamental_peer_distribution`. Params: `signals`, `evidence`, `blend` (set in the run config; signal ids unique, evidence rows one per signal and market and naming a known signal).

- **Why distributions.** It reads `PeerDistribution` values, never a lens output or a `PeerRankResult` (expected-returns.md 5.1), so the score and the lenses rely on the same deterministic nodes without reading each other's verdicts.
- **Members.** `symbols` is the sorted union of both distributions' members. A member's **market** is its listing country (its country group in the price distribution); a member only in the fundamentals distribution has market `unknown`, which no evidence matches. Its **sector** is the sector of its fundamentals group key (None when absent).
- **Peer sets** are the rank nodes' rules (lenses.md, Peer ranking and Fundamental peer ranking). Price fields: the member's listing country, else the pool when the country has fewer than `min_peers` *other* members with a value. Fundamentals fields: `sector@region`, else `sector@screen`, else no rank; a member with no region group gets no rank. A member with no value gets no rank. A signal with `markets` ranks only members of those markets. `groups[signal_id]` records the group used per member.
- **Percentile basis.** `kernels.cross_section.peer_percentile` over all present values of the chosen group, the member included (a cross-section). The rank nodes remove the candidate and add it back through `percentile_among`; both are `(r - 1) / (n - 1)` with tie-averaged ranks, so a member's percentile equals its rank node's for the same stored value (tested). The group-size rule is kept identical on purpose: `min_peers` others, not `min_peers` in all.
- **Evidence keys.** `SignalEvidence` is matched on `(signal_id, market)`. Per market, a signal is admitted when its evidence is `measured` or `prior`, its IC is positive and the market is within its `markets`; `kernels.portfolio.blend_coefficients` then gives `weights_used[market]`, which lists every signal (weight 0 for those not admitted: missing or `unmeasured` evidence, or outside `markets`). The expected-returns step turns a zero weight with no admitted evidence into the `ic_unmeasured` flag.
- **IC pooling (TASK-226, opt-in).** Each market's own IC is noisy (momentum: US 0.007, GB 0.025), and `mu = D x composite` makes a market with small coefficients unattractive to the optimiser whatever its names' merits. `BlendSpec.pool_markets = p` in [0, 1] (default 0 = off) shrinks each signal's IC towards its cross-market mean before the blend: `ic_used[m] = (1 - p) ic[m] + p mean(ic over pooled markets)`. The pooled markets of a signal are those with an admitted evidence row (`measured` or `prior`, `ic > 0`, market within the signal's `markets`), equal weight per market. Pooling never admits a signal (a market with no admitted row stays at weight 0) and never flips a sign; `prior` status stays per market, so `max_prior_weight` applies as before. It runs in `SignalScoresNode._coefficients` through `kernels.portfolio.pool_ic`, ahead of `blend_coefficients` (whose shrink-to-equal and prior cap are unchanged). The evidence rows themselves and the expected-returns formula are untouched. Adding the field changes the node's memo salt (the `blend` JSON gains `pool_markets`), so cached `signal_scores` outputs are recomputed once even at `p = 0`. Likewise `PortfolioSpec.region_cap` (None) enters the spec dump that `portfolio_id` hashes (`build._portfolio_id`), so existing specs get a new `portfolio_id`: rebuilding writes a new file instead of overwriting the old one.
- **Composite.** `kernels.portfolio.composite` of the unit scores (`sign` applied; a missing rank scores 0) with the member's market coefficients. A member with no ranked signal has composite None (drawn last); one ranked only on zero-weight signals has 0.0.
- **Effective date.** The later of the two distributions' effective dates.
- **Memoization.** Memoized; the distributions' content (and so their dates) is in the key through the input hashes, the params in the salt.

## Kernels

`alpha_nodes.kernels.portfolio` (TASK-206): numpy only, tested against hand values and, for Ledoit-Wolf, an oracle.

| Kernel | Rule |
|---|---|
| `unit_score(pct, sign)` | `z = (pct - 0.5) * sqrt(12)` (unit variance for uniform percentiles); `sign=-1` uses `1 - pct`. NaN percentile gives `z = 0` (neutral, never model-filled). |
| `blend_coefficients` | Admits only signals flagged `admitted` (status `measured` or `prior`) with `ic > 0` (NaN IC is excluded); signs are fixed in advance, never flipped by an estimate. Base `b_k = ic_k` (`weighting="ic"`, signals treated as close to uncorrelated; the regression blend is M13) or `1` (`"equal"`). Shrink `b = (1 - delta) b + delta mean(b)` over admitted signals. Prior cap: if `sum(b[prior]) > cap * sum(b)` the prior coefficients are scaled so their share equals the cap (`cap = 0` drops them; with no non-prior signal the share cannot change, so they are left alone). Non-admitted entries are 0. |
| `pool_ic(ic, admitted, pool)` | One signal's `(M,)` ICs across markets: `ic' = (1 - pool) ic + pool mean(ic[k])` over `k` = admitted markets with `ic > 0`; those entries change, every other entry is returned as given (never admitted, never sign-flipped). No such market returns `ic` unchanged; `pool` outside [0, 1] raises `ValueError`. |
| `composite(z, b)` | `(N, K) @ (K,)`; NaN scores count as 0, but a row with every score NaN gives NaN ("no signal", distinct from neutral 0). |
| `return_dispersion(levels, window, n_windows)` | `D` = mean over `n_windows` non-overlapping trailing windows of the cross-sectional sample (ddof 1) standard deviation of window simple returns, using only names with a bar at both window ends. Windows with fewer than 2 such names, or beyond the history, are skipped; none usable gives NaN. Expected-return scale `mu = D * s`, so `mu` scales linearly with `D`. |
| `ledoit_wolf(returns)` | `(T, N)` returns, no NaN (raises `ValueError` on NaN/inf or `T < 2`). Mean-centred, constant-variance target `mu I`, `mu = trace(S)/N`; returns the shrunk covariance and the shrinkage (0 for a single asset, as scikit-learn). Matches scikit-learn `LedoitWolf` to 1e-12 (scikit-learn is a dev-group dependency, oracle only). |
| `to_base_returns(local, fx)` | `(1 + r_local)(1 + r_fx) - 1`, `r_fx` being the return of the base-currency value of one unit of the listing currency. |

## Optimiser

`alpha_nodes.portfolio.optimise.optimise_mean_variance` (TASK-209) is a thin cvxpy model of the one problem, our own code (library-evaluation-portfolio.md 6); skfolio and scipy SLSQP are test oracles only. M13's backtest calls the same function each month.

Problem: maximise `mu'w - risk_aversion * w'Sigma w - c_buy'(w - w0)^+ - c_sell'(w0 - w)^+` subject to `sum(w) = 1`, `0 <= w <= max_weight`, `sum(w[sector]) <= sector_cap` per sector when set, and `sum(w[region]) <= region_cap` per region when set. `mu` and `Sigma` share one period (monthly); `w0` is the current weights (zeros for a fresh account, and it may sum to less than one); costs are fractions per name by listing country. The flat fee is not in the QP: the trade list applies it as a minimum trade. A sector (or region) of None is its own group `"unknown"` for the cap. Sector and region caps are one helper applied to two label vectors (`optimise._group_constraints`, `_check_group_room`, `_group_binding`); `regions` and `region_cap` are optional arguments of `optimise_mean_variance` and `check_feasible`, and `region_cap` needs `regions`. `ex_ante_vol_annual = sqrt(12 w'Sigma w)`.

- **Risk term.** `sum_squares(L'w)` with `L` from `numpy.linalg.cholesky(Sigma)`, never `scipy.linalg.cholesky(lower=True)` (scipy#26388 returns a non-triangular factor on some builds). If `Sigma` is not positive definite a ridge starting at 1e-10 of the mean variance, growing tenfold, is added until it factors.
- **Name limit.** Two-pass heuristic, not optimal cardinality: solve over every name; if more than `max_names` weights are non-zero, keep the largest `max_names` and re-solve on that set (the Cholesky factor is recomputed for the subset). Names dropped in pass 2 are sold in full; that cost does not depend on the weights, so pass 2 leaves it out. `binding` then includes `max_names`. True cardinality (MIP) is out of scope.
- **Feasibility** is checked before solving and a cap is never relaxed silently. `check_feasible` raises `InfeasibleConstraints` when `max_weight * n < 1`, or, with a sector (region) cap, when `sum over groups of min(cap, max_weight * n_group) < 1`; the message names the binding limit and every sector (and region) with its name count. Each cap is checked alone; a pair that is only jointly infeasible surfaces as `OptimiserFailed` from the solver, never as a relaxed cap. `max_names * max_weight < 1` also raises, naming `max_names`; pass 2 re-checks the caps on the kept names.
- **Failure.** Any solver status other than `optimal` (including `optimal_inaccurate`) raises `OptimiserFailed(status)`; there is no fallback.
- **Clean-up.** Weights below 1e-6 are zeroed and the rest renormalised, so a cap can be exceeded by that order. `binding` lists `max_weight:<index>`, `sector_cap:<sector>`, `region_cap:<region>` and `max_names`.
- **Dependency.** `cvxpy` (pinned) is in the `portfolio` dependency group, part of the default sync, and imported lazily inside the solve: the web app and the lenses never load it (tested in a subprocess).
- **Tooling.** `spikes/` is excluded from pyright (`pyproject.toml`) because the spikes are throwaway experiments and, once cvxpy is installed, pyright checks their optional-package imports and reports errors there. Costs must be non-negative (a negative cost makes the objective non-convex); `ValueError` otherwise.

## Build and storage (TASK-211)

`alpha_nodes.portfolio.build.build_portfolio(campaign_id, spec, *, store_root, sources, holdings, offline)` is one formation date of M13's backtest loop: it takes the date and inputs explicitly and reads nothing dated after it.

- **Scores.** The campaign's own `signal_scores` output, read from its `"draw"` `CampaignRunLink` run through the run index and blob store; the formation date is its `effective_date`. No re-scoring, so the weights match what drove the draw. A campaign without a draw run, an unknown one or an unfinished one raises `PortfolioError` (the message names `draw: {node: signal_scores}`). Accepted names come from the stored `CampaignResult`.
- **Expected returns.** `expected_returns(scores, symbols, D)`: `mu_i = D * composite_i`; `D` is `return_dispersion` over the whole screen's daily base-currency levels (`dispersion_windows` x `dispersion_window_sessions`). Accepted names with no composite, or dropped by the returns loader (no bars, no fx, short history, gaps), leave the optimisation with one note each.
- **Covariance.** `load_returns` (`cov_frequency`, `cov_window`, `min_obs` = ceil 80% of the window), `.complete()`, `ledoit_wolf`, scaled to a month (weekly x 52/12, daily x 21).
- **Guard.** Any `SignalEvidence.window_end >= formation_date` raises `EvidenceAfterFormation`. Prices are queried up to the formation date only.
- **Quotes.** Latest close on or before the formation date (within 14 days), converted to major units (`units.to_major`) and to the base currency with the `fx` dataset; a name without a quote or rate is skipped by the trade list (`missing quote`) and noted.
- **Policies** (`alpha_nodes.portfolio.policies`, chosen by `PortfolioSpec.policy` through `policy_for(spec, listings)`). `PolicyInputs` carries no listing data, so the build step passes `listings` (symbol -> `Listing(country, currency)`) to `policy_for`; the mean-variance costs are the cost model's bps for the listing country, plus `fx_bps` when the listing currency is not the base. `MeanVariancePolicy` wraps the optimiser. `TopNEqualPolicy` takes `k = min(max_names, names)` names in descending composite order at weight `min(1/k, max_weight)`, skipping a name whose sector would pass `sector_cap` or whose region would pass `region_cap`; a cap is never relaxed, so fewer than `k` names may be held and the rest is cash.
- **Regions (TASK-226).** `PortfolioSpec.region_cap` (default None, positive when set) caps each region's total weight, in both policies. A name's region is the UN M49 region (`geography.countries()[country].un_region`) of its listing country, its `SignalScores.markets` entry; an unknown country or a None region is region `"unknown"`. `build` fills `PolicyInputs.regions` (aligned with `expected.symbols`) and, when the cap is set, adds a `Region cap: ...` note to the result. With it a Europe + US run can hold both regions even when one market's composites are much larger (the MVP demo held 13 GB names only: research/mvp-demo.md, sections 5 and 6). **Level and per-region caps.** `PortfolioSpec.region_level` (`un_region` default, or `un_subregion`) picks which UN M49 level labels the regions: at `un_subregion` GB is "Northern Europe", DE/NL/AT "Western Europe" and US "Northern America", so a UK / continental Europe / Americas split is expressible. `PortfolioSpec.region_caps` (label -> cap, each in (0, 1], default None) overrides `region_cap` for the listed regions; a region in neither is uncapped (`PortfolioSpec.region_cap_for`). The optimiser's group-cap helper takes a cap per group, and feasibility room uses each region's own cap, so caps summing to exactly 1 over the present regions force that split (tested at 0.3/0.3/0.4 to 1e-6); `binding` stays `region_cap:<region>` and `TopNEqualPolicy` uses the same per-region cap. `region_level` and `region_caps` are part of the spec dump, so like `region_cap` they enter `portfolio_id` (new id for existing specs). **Key check.** A `region_caps` key must be "unknown" or a label of `region_level` in `geography.countries()`; any other key (a typo, or "Europe" at `un_subregion`) raises `PortfolioError` naming the key and the level, never a silently dropped cap. A known label with no names in the portfolio is allowed and adds a note. **Joint feasibility.** The region caps and the sector cap are checked one at a time, so caps summing to 1 can be jointly infeasible with `sector_cap` (e.g. a 30% region spanning fewer than two sectors at 0.25); that case surfaces as `OptimiserFailed`, not `InfeasibleConstraints`.
- **Storage.** `<store>/portfolios/<campaign_id>/<portfolio_id>.json` (JSON only); `portfolio_id` is the first 16 hex characters of the content hash of (campaign id, spec, evidence, holdings, formation date), so the same inputs rewrite the same file (`created_at` is not hashed). `save_portfolio`, `list_portfolios` (oldest first) and `latest_portfolio` (newest `created_at`) are in `alpha_nodes.portfolio.store`. With M14 a portfolio is a `portfolios` row (same `portfolio_id`) and these methods move to `PortfolioStore` (Accounts and storage).
- **Config.** The campaign YAML gains a top-level `portfolio:` block, held by `alpha_nodes.portfolio.config.PortfolioBlock`: `account: <name or id>` plus the optimiser fields of `PortfolioSpec` (policy, caps, covariance and dispersion windows). Currency, costs, minimum trade and execution belong to the account, and the holdings come from `alpha-nodes portfolio --holdings` until they live in the database (Accounts and storage); a block with one of those keys is a `PortfolioConfigError` naming `alpha-nodes account create --from-config`. `compose_spec(block, account)` builds the full `PortfolioSpec` (`account_value` at the spec default), and `resolve_spec(block, location)` looks the account up in the run-index database (a missing one is a `PortfolioConfigError` naming `alpha-nodes account create`). `lensgraph`'s campaign config forbids unknown keys, so `alpha-nodes campaign` hands lensgraph a copy of the file without the block; `lensgraph campaign` is unchanged and rejects a file with one.
- **CLI.** `alpha-nodes portfolio` and the auto-build in `alpha-nodes campaign` share one helper (`build_and_save` then `render_summary`). With a `portfolio:` block the campaign command builds once the campaign finishes (`--no-portfolio` skips it) and prints the summary and JSON path after the campaign's output. A config with a `portfolio:` block but no `campaign.draw: {node: signal_scores}` is rejected on load (exit 2) before any fetch or LLM call. A `PortfolioError` in the auto-build keeps the stored campaign, prints the error and the exact `alpha-nodes portfolio ...` rebuild command, and exits 2. Shares print with up to 4 decimals, trailing zeros trimmed.

## Accounts and storage (M14)

Status: designed in TASK-235 with the user (2026-12-14, TASK-154 step 9; overview D30), built by TASK-248 to
TASK-253. It replaces the JSON and YAML files above (portfolios, tickets, holdings, aliases, provenance, notices)
and the broker-side fields of the run YAML's `portfolio:` block.

TASK-249 (accounts in configs and the CLI) is built too; TASK-248 added the contracts: `alpha_nodes.portfolio.accounts` (models), `alpha_nodes.portfolio.pg_store.PortfolioStore` and the finance migration; the build, orders and holdings import still use the files until the later tasks.

- **Where.** Finance tables in each checkout's **run-index database** (design/core/artifact-store.md, Run index on
  Postgres), as an Alembic set owned by `alpha_nodes` (`FINANCE_MIGRATIONS`, version table
  `alembic_version_finance`), with foreign keys to `campaigns`. lensgraph applies it through its generic
  `upgrade_set` and never names a finance table. Main's index database is the real account record; a worktree works
  on its copy, and nothing is written back.
- **Tables.** `accounts` (id, unique name, broker, settings), `account_aliases` (account, name shown, symbol),
  `holdings_snapshots` (account, `as_of`, `created_at`, the account value the user entered, source `import` |
  `manual` | `migrated`, the import provenance) and `holdings_rows` (snapshot, symbol, shares), `portfolios`
  (campaign, account, formation date, the campaign's stored config, the `PortfolioResult`), `order_tickets`
  (portfolio, holdings snapshot, account, `as_of`, `created_at`, account value, the `OrderTicket`) and `notices`
  (campaign, kind, time, fields, ordered by `seq`). Restarting a campaign id discards its portfolios, tickets and
  notices with its other rows (cascade from `campaigns`). `order_tickets` cascade from `portfolios` (ON DELETE CASCADE), so a ticket goes with its portfolio.
- **Accounts hold the broker-side settings** (`AccountSettings`): base currency, the cost model (with its fractional
  rules), minimum trade value and the execution rule; the aliases belong to the account too. The run YAML's
  `portfolio:` block keeps the optimiser fields and names `account: <name>`; a YAML that still has a broker-side field
  is a `PortfolioConfigError` naming `alpha-nodes account create --from-config`, the upgrade path. `alpha-nodes
  account create|show|list|set|alias` manages accounts (`create NAME --broker B` takes the settings from `--from-config <old-style YAML>` and/or `--cost-file`; `set` changes `--base-currency`, `--min-trade-value`, `--cost-file`, `--execution-file`; `alias NAME NAME_SHOWN SYMBOL` records a symbol mapping; all take `--store`); the app has an account picker and an edit view
  (design/frontend.md, Write actions).
- **Lineage.** A portfolio stores its account id and a copy of the settings it was built with: its `PortfolioSpec`
  is the YAML's optimiser fields plus the account's settings (`compose_spec`), so `portfolio_id` still hashes the
  full spec and a later edit to the account never changes a stored portfolio. A ticket links its portfolio, the
  holdings snapshot it was sized against and the account. `portfolio_id` and `ticket_id` stay content hashes, and a
  save with the same id is an idempotent upsert.
- **Holdings are account snapshots.** Each snapshot records the account value the user entered (None when none
  was), which the orders step uses unless `--account-value` is given; there is never a fallback to the portfolio's
  own value. The orders step and the build read the account's latest snapshot (by `as_of`, then `created_at`).
  `alpha-nodes holdings import ... --account NAME` saves an `import` snapshot; `alpha-nodes holdings load PATH
  --account NAME` records a `manual` one from a holdings YAML. `--holdings PATH` goes.
- **Transactions.** `latest_ticket` orders by `created_at`. The import confirm (snapshot, new aliases, ticket and
  a `ticket_saved` notice) is one transaction (`PortfolioStore.confirm_import`), so a failure leaves nothing written.
- **Migration.** `scripts/migrate_portfolio_files.py` moves the existing files into these tables after the DuckDB
  migration, ids unchanged (TASK-253).
