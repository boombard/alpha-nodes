# Finance lenses, glossary and calculation layers

The v1 lenses (`price_behaviour`, `quality_value`, `price_vs_fundamentals`, the post-panel reviewer, optional `investability`), the glossary policy, the three calculation layers (kernels, adapters, calc nodes) and the TA-Lib policy. Pinned fundamentals conventions are in fundamentals.md; the lab's own conventions in evaluation.md.

## v1 lenses

All three share calc nodes where they overlap. No lens reads another lens's verdict.

### 1. `price_behaviour` (deterministic)

Components (each a calc node output, scored and weighted; weights and thresholds are params). Trimmed to the M9 signal-lab findings (TASK-165; research/signal-lab-momentum.md sections 3-5, signal-lab-gb-costs.md Verdict): **the stance comes from 12-1 momentum only**.

| Component | Calc | Weight | Direction |
|---|---|---|---|
| momentum | 12-1 month total return (12m excluding most recent month); `LinearScorer(lo=-0.20, hi=0.40)` | 1.0 | higher is better |
| volatility | realised volatility (1y daily, annualised) | 0.0 (evidence only) | lower is better |
| drawdown | max drawdown over the window | 0.0 (evidence only) | shallower is better |

Volatility and drawdown still produce cited claims but do not move the score; they wait for the M10 risk profile (M10.5, M10.7), since volatility is a risk input, not a return signal (evaluation.md, Evaluation). With momentum unavailable the lens abstains ("momentum unavailable"), even when volatility or drawdown are present: zero-weight evidence never gives a stance. Trend (`trend`, `trend_slope`) left the lens; the `Trend` calc node stays, but no campaign stage runs it now, so the company page's price section is `not_fetched` for campaign candidates until the page runs Trend itself (TASK-177). The shipped campaigns (`runs/m7_universe.yaml`, `runs/m8_demo.yaml`) have no stage-0 gate on this lens: the lab gives no support for rejecting on momentum.

Claims are templated per component and cite calc fields. This is the lens used for as-of backtests first. Its evidence review ([research/price-behaviour.md](../../research/price-behaviour.md), 2026-12-08) found the definitions standard but the scoring uncalibrated; M10 plans to replace it with a ranked momentum lens (evaluation.md, Evaluation).

Default thresholds and weights are left to the builder. They are absolute (no cross-candidate ranking in v1) and exposed as params. The backtest is how they get calibrated.

**Pinned conventions (Claude's call, M5 plan 2026-11-25).** The kernels named here are in `alpha_nodes.kernels` (see Calculation layers).

- **Windows count bars (sessions), not calendar days:** 1 month = 21, 12 months = 252, 3 years = 756. Annualisation uses 252 for every venue.
- **Total-return index** (`total_return_index`, glossary [`total-return-index`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/total-return-index.md)): $TR_0 = 1$, $TR_t = TR_{t-1} \times (\text{close}_t + \text{dividend}_t) / \text{close}_{t-1}$, the dividend on its ex-date row. `split_ratio` is **not** applied, because yfinance closes are already split-adjusted. Dividends are assumed to be on the same split basis as the closes (checked on the AAPL fixtures: no 4x artefact at the 2020 split, a plausible 0.2–1.5% yield; a payout straddling a split is not directly observed, so the assumption rests on yfinance adjusting both columns together).
- **Momentum:** [`momentum-12-1`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/momentum-12-1.md) (needs ≥ 253 bars, else None).
- **Trend** (calc node only; no longer a lens component): the average is on split-adjusted closes (price, not TR, by convention): [`moving-average`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/moving-average.md), [`pct-above-ma`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/pct-above-ma.md), [`ma-slope`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/ma-slope.md) (needs ≥ 219 bars, else None).
- **Realised volatility:** [`volatility`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/volatility.md). TA-Lib `STDDEV` is the population std (`ddof=0`), so its oracle test rescales by √(n/(n−1)). Needs ≥ 63 returns, else None.
- **Max drawdown:** [`max-drawdown`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/max-drawdown.md) and [`drawdown-dates`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/drawdown-dates.md). Needs ≥ 252 bars, else None; the number of bars actually used is reported ([`price-window`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/price-window.md)).
- **Data quality:** rows labelled `suspect` are used, and each metric reports how many were in its window (`suspect_bars`). Rows labelled `rejected` never reach calcs (the fetch node's default). The lens raises a `data_quality` warn flag when any window had suspect bars.
- Too little history means the field is None and its component is skipped. The lens's coverage does not drop yet; that is TASK-25 (critical inputs and minimum coverage).

### 2. `quality_value` (AI)

- **Calc inputs** (deterministic, citable fields):
  - ROE (level and consistency over ~5–10y)
  - operating margin level and stability
  - debt/equity and interest cover
  - owner earnings (net income + D&A − maintenance capex proxy)
  - FCF conversion
  - share-count trend
  - earnings consistency (no losses / volatility)
  - `capital_returns`: the measurable signatures of a durable advantage: pre-tax ROIC level and spread, incremental ROIC, the worst-year operating margin, and capex intensity. The lens still judges the advantage; there is no moat score. These are signs, not proof.
  - a valuation range: owner-earnings yield vs. a hurdle, plus a simple intrinsic-value band
- **Text inputs**: profile business summary. News is **parked** as a lens input (up to 10 items x 90 days was unselective and cost too many tokens for what it added; the redesign is TASK-71). The `news` dataset, `News` fetch node and `RecentNews` stay and stay tested; `quality_value` no longer takes `recent_news`. (A 10-K business section for US names waits for `filings_text`, deferred.)
- **Not applicable (abstain):** `quality_value` excludes the financial industries by default: it abstains before any model call when the profile's canonical industry is in its `not_applicable_industries` param (default `QUALITY_VALUE_EXCLUDED_INDUSTRIES`, built from `FINANCIAL_INDUSTRIES`: `Banks`, `Insurance`, `Investment Funds`). Their accounts have no meaningful ROIC, interest cover or owner earnings. The industry names come from the yfinance adapter (`classify_industry`, normaliser v7); other industries keep Yahoo's label. Without a profile, or with no industry, it does not abstain. Stored profiles from before v7 need a renormalise, or the lens silently never abstains (operations.md, Stale stored data).
- **Default prompt**: a rubric of seven principles stated neutrally and operationally, with no investor, company, letter, year or book names, so the model isn't primed to recall Buffett's holdings or views (several demo names are famous Berkshire holdings) and the comparison with the persona variant stays clean.
  - The principles: consistent earning power; good returns on equity with little or no debt; management in place; a simple, understandable business; a durable competitive advantage; owner earnings (proxy); a clear discount to a conservative value estimate.
  - Each principle's primary source (acquisition criteria, shareholder letters by year, Graham) is listed in the `QualityValue` class docstring, so it can be checked.
  - It sits at the start of the prompt for prompt caching.
- **Variant `buffett_persona`**: "assess as Warren Buffett would", plus instructions not to caricature and not to use knowledge of his actual holdings or comments about this company. It's there to compare against the rubric (stance agreement, citation patterns). It is not the default.
- The LLM judges moat/management/understandability from text and interprets the calc numbers. It never computes them.
- **Stance rule**: quality (returns, consistency, cash conversion, balance-sheet resilience) sets the stance. Valuation does not move it (user ruling 2026-12-10, after research/sector-relative-quality.md): `price_to_value` compares the price with our no-growth value band, which nothing validates and which reads whole growth sectors as expensive, so the lens describes it as context only. The earlier one-step adjustment (below 0.7 up, above 2 down) is gone until the band, or a sector-relative valuation reading (TASK-179), is validated. Leverage is judged against interest cover and the business's stability, not "little or no debt".
- **No computed numbers**: claims quote evidence values only. A narrow lens pattern list (`QualityValue.computed_number_patterns` = `COMPUTED_MULTIPLE_PATTERNS`: "about 3.4x", "roughly 4 times") rejects the obvious approximated multiples through the generic `AINode.computed_number_patterns` hook, whose retry message is "Claim states a number you computed; quote evidence values exactly or drop the claim." A hedged quote ("nearly 9.2x") is rejected too, deliberately. Broader detection would risk false positives on quoted values, so the prompt carries the rule.
- **Flag triggers** (in both templates; flag review, user ruling 2026-12-10, research/sector-relative-quality.md): `high_leverage` `interest_cover` below 3 (operating income over interest expense; close to the rating-agency bands, which are on EBITDA); `dilution` `share_count_cagr` above 3%/yr (about 10% over three years; direction evidenced, cut value not); `inconsistent_earnings` `loss_years` of 1 or more; `accounting_concern` figures that contradict each other across inputs; `low_cash_conversion` `fcf_conversion` below 0.5 with positive earnings (heavy reinvestment is a normal cause, and the prompt tells the lens to weigh it). `debt_to_equity` above 2, `net_income_cv` above 0.5 and `price_to_value` above 2 (`stretched_valuation`) were dropped: none has an external anchor, and each flags whole sectors (utilities and real estate for D/E, cyclicals for earnings variability, growth businesses for price/value). Those fields stay as context the lens weighs. `thin_history` is the framework's, not in the list.
- **Cites**: per-field headings (`### [valuation.price_to_value]`) are citable ids and the validator accepts them; `CITE_RULE` says so and still rejects a suffix on a heading that shows none. Limits such as stale or short data go in `data_notes`, never in claims (data-limit rule: providers.md, Known data limitations).

### 3. `price_vs_fundamentals` (AI, hybrid)

**Status:** removed from the shipped campaign (`runs/m7_universe.yaml`) by user ruling (2026-12-06, after pilot 7); the lens stays in the registry and is tested. Pilot evidence: research/m7-pilots.md. Description of the lens as it stands:

- Framed as a **divergence check**, so momentum isn't double-counted: does the price action agree with the fundamental trend?
- **Calc inputs**:
  - the momentum and trend calcs (shared with lens 1)
  - fundamental trend calcs: revenue growth, margin change, EPS growth, FCF trend over recent periods (shared with lens 2 where they overlap)
  - valuation change (e.g. P/E or EV/EBIT now vs. 1y ago). When the two P/Es rest on the same fiscal period, `pe_change` is None and is not a re-rating (fundamentals.md, Valuation change).
- **Output**: stance on whether fundamentals support the price. Flags such as `price_up_fundamentals_down` (warn) and `derating_despite_improvement` (info).
- **Stance rule** (user ruling after the TASK-108 review): the fundamental trend (revenue, operating margin, free cash flow, net income) sets the stance; price action and valuation change move it by at most one step, and only when they clearly agree or disagree with it. A price run never lowers the stance by itself, nor a weak price raise it.
- **Data limits and nulls**: data limits (short history, a single valuation period, stale fields) go in `data_notes`, never in claims. A null growth field (for example EPS growth from a loss) is not evidence. Momentum is a percentage, so the lens makes no currency claims about it; valuation results are already fx-converted.
- **Flag triggers** (severity is set by the framework): `price_up_fundamentals_down`: `momentum.total_return` above 20% with net income and operating margin both down; `price_down_fundamentals_up`: momentum below -20% with both up; `rerating_despite_deterioration`: `pe_change` above 25% (not null, so different periods) with net income down; `derating_despite_improvement`: `pe_change` below -25% with net income up.

### Post-panel reviewer (`finance_reviewer`)

- A `DossierReviewer` subclass (`alpha_nodes.review.FinanceReviewer`, prompt `prompts/reviewer.md.j2`) for candidates the campaign has already accepted. In M7 its flags can only reject; there is no refer.
- The prompt asks for a summary, `fit` points per brief priority and `gaps` for priorities the dossier cannot speak to, judged from the cited claims, flags and evidence values only. It never restates or re-scores the stances, and it names no investors or sources. `brief_conflict` is raised only when a cited claim or flag clearly contradicts a stated priority; `evidence_gap` marks a priority the dossier can't speak to. No finance-specific flag codes are added.
- **Evidence.** The reviewer also reads configured evidence nodes directly, cited as `<node>.<field>` (design/core/review.md, Assessment brief and post-panel review). `runs/m8_demo.yaml` (`campaign.review.evidence`) and `runs/debug_review.yaml` (`panel.reviewer_evidence`) list `cash_generation` (its `share_count_cagr` answers "avoid heavy dilution") and `balance_sheet` (leverage and cover for "balance-sheet resilience"). The prompt tells it to judge from cited claims, flags and evidence values, quoting values as shown, and carries the finance glossary's data dictionary for those fields. Evidence gaps are fixed by handing the reviewer data, not by forcing `quality_value` to restate numbers.
- The M7 campaign brief (`runs/debug_review.yaml` uses it): purpose "Screen listed equities for a long-only private portfolio", horizon 3-5 years, priorities capital preservation, balance-sheet resilience and avoid heavy dilution; out of scope short-term trading signals and tax considerations. `nodes.review.show_stances: false` keeps lens stances out of the review.

### Optional later lens: `investability` (deterministic)

Liquidity, market cap, listing age, data coverage. It is likely to be more useful as a campaign stage-0 gate than as a lens.

## Peer ranking (M10)

Rulings (user, 2026-12-10). Contracts are in `alpha_nodes.peers`; the nodes follow in M10.4, M10.5 and M11.2.

- **Peer set.** The candidate's listing country, filtered by a `ListingScreen` (the campaign's own floors: `min_mcap_usd`, `min_adv_usd`, broker). The rank is a percentile across the whole screened market, as the signal lab's market ranking does (design/finance/evaluation.md, Signal lab conventions).
- **Percentile rule.** Among the peers with a value plus the candidate, `(r - 1) / (n - 1)` for rank `r` of `n`; quartile is `bucket_of(percentile, 4) + 1`, 4 = top. Fields equal the lab's signal names: `mom_12_1`, `mom_6_1`, `rev_1m`, `season_1y` (return signals; M11 sees all four) and `vol_252`, `max_dd_756` (risk profile).
- **Minimum peers and fallback.** Fewer than 30 peers with a value (`MIN_PEERS_DEFAULT`): rank against the pool of every screen member (`peer_set = "pool"`, `fallback = True`). The pool also below 30, or the candidate's listing country not among the screen's countries: no rank (None) with a `note`. Never a placeholder.
- **Storage.** A shared-scope node `peer_distribution` holds a `PeerDistribution` (per-country groups plus the pool; values aligned with sorted symbols; an equal-weight total-return index per group), stored in the artifact store like any node output (design/core/nodes.md, shared scope).
- **Node (M10.4).** `PeerDistributionNode` (`alpha_nodes.nodes.peers`, shared scope) takes the `ListingScreen` as a required param and builds groups from its snapshot through a named grouping rule (`GROUPINGS`: name -> function(member attrs) -> group key; v1 has `listing_country`, so a later grouping is a new entry, not a rewrite). Every member is also in the `POOL_KEY` group; a group with no priced member is omitted. Prices are ensured in chunks of 50 over `lookback_days` (default 1500 calendar days, covering 756 bars) up to the effective date, a failing chunk is retried per symbol, and a symbol that fails or has no bars goes to `excluded` with the reason, never silently dropped. `rejected` rows never reach a calculation; `suspect` rows are used. Values are `field_value` per symbol, None without the full window (the symbol stays in `symbols`).
- **Equal-weight index.** Per group, on the union of the members' bar dates: the mean of the members' simple total-return returns over members with a bar on that date and the previous one, chained from 1.0 (`kernels.equal_weight_index`); a member joins from its second bar, a date with no contributing member is skipped. Survivors only.
- **Generality.** Fundamentals peer ranking (sector within a region, ratio fields, no index) reuses the contracts unchanged: `PeerGroup.values` and `PeerRankResult.field` are keyed by field name `str`, the index lists default to empty (empty = no index), `PeerGroup.key` is any group key, and `PeerDistribution` records the `fields` and the `grouping` rule it was built with. The node's params `fields` (default `PEER_FIELDS`), `grouping` and `with_index` select them; the node itself stays price-only, and a fundamentals node would read other data and produce the same `PeerDistribution`.
- **Memoization and cost.** Unlike the other calc nodes the node is memoized (it reads hundreds of symbols). Its memo salt is the effective date (the store clock's today in a live run; the executor does not set `ctx.as_of` until M12) plus the screen, `fields`, `grouping` and `with_index` as JSON, so a new day or a different screen recomputes. Measured timings go in the task report, not here.
- **Effective date.** `ctx.as_of`, else the store clock's today. Values and indices use data up to that date only.
- **Stance map (M10.6).** Momentum quartile Q1 -1, Q2 0, Q3 0, Q4 +1; never +-2; conviction low.
- **Rank nodes (M10.5).** `alpha_nodes.nodes.peer_rank`: `momentum_rank`, `momentum_6_1_rank`, `reversal_1m_rank`, `season_1y_rank`, `volatility_rank`, `drawdown_rank` (candidate scope; inputs `total_return`, `peer_distribution`, `profile`). The value is the field on the total return truncated at the distribution's effective date; the group is the listing country (profile exchange MIC), then `POOL_KEY`. Group choice and fallback are one finance-neutral helper, `rank_in_chain(value, symbol, field, chain, peers)`, that takes the first group in an ordered chain of keys with at least `min_peers` peers holding a value (the candidate removed); a later fundamentals rank passes e.g. a sector within a region, then a wider region. A short history, a first key absent from the screen, or an exhausted chain gives a None percentile with a `note`, never a placeholder. `tests/evaluation/test_peer_parity.py` keeps the ranking equal to the lab's `peer_percentile`.
- **Risk profile.** `RiskProfileResult` holds volatility and drawdown peer percentiles and a low/mid/high level (tercile of the larger percentile). A `metric_gate` may use it; off in shipped configs until M13. Volatility stays a risk input, not a return signal (design/finance/evaluation.md).
- **Market state (M11).** Computed from the equal-weight total-return index of the candidate's peer group; no new dataset. Survivors only, not a published index. `crash_conditions` is a 24-month return below zero with 126-return volatility above the 756-return one.
- **Blinding.** `PeerRankResult`, `RiskProfileResult` and `MarketStateResult` carry no dates, names or tickers (tested), so a blinded AI lens can read them. Only `PeerDistribution` holds symbols and dates, and no lens sees it.
- Every citable field has a draft glossary entry with a prompt note.

## Glossary

The finance glossary lives in `packages/alpha_nodes/src/alpha_nodes/glossary/` (package data; mechanism and format in design/core/glossary-units.md, Glossary). Every field that reaches an AI lens, and every citable field of the price and fundamentals result models, resolves to exactly one entry: tested (`tests/test_glossary_finance.py`) and checked at plan build. The AI lenses get their data dictionary from their inputs (`glossary = FINANCE_GLOSSARY_DIR`); they declare no term lists. Window fields share the [`price-window`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/price-window.md) and [`period-window`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/period-window.md) entries, the `annual_fundamentals` columns have one entry per line item plus [`statement-row`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/statement-row.md), and the `profile` frame is the single [`listing-profile`](../../../packages/alpha_nodes/src/alpha_nodes/glossary/listing-profile.md) entry. Per-term formulas live in the entries; the design files keep the policy and link them. Entries start as `draft` (written from model knowledge) and are upgraded to `verified` by research later. A new calc field, or a new column of a frame an AI lens reads, needs a glossary entry in the same change (a missing one fails the plan).

## Calculation layers (user, 2026-11-25)

Financial maths is written as **small, atomic numpy functions with their own tests**, and then applied to pandas frames. There are three layers, each depending only on the one below:

1. **Kernels** (`alpha_nodes.kernels`, modules by topic: `returns`, `rolling`, `risk`, …):
   - Pure functions on 1-D `float64` numpy arrays. Params are plain ints and floats.
   - No pandas, dates, I/O, quality labels or pydantic.
   - **NaN policy:** non-finite input raises `ValueError`; gaps are handled above, never silently inside a kernel. Rolling kernels return an array of the input's length with a leading-NaN warm-up (TA-Lib's lookback convention). Scalar kernels return `nan` when the input is shorter than they need.
   - Each kernel has its own unit tests: hand-computed values on tiny arrays, edge cases (too short, constant, a single bar, non-finite input), and a TA-Lib oracle test where an equivalent exists.
   - **Exception:** the cross-section kernels (`kernels.cross_section`) take 2-D `(dates, assets)` arrays in which NaN means absent from the cross-section (evaluation.md, Signal lab).
   - A kernel's docstring states its formula and conventions (ddof, window, annualisation).
2. **Frame adapters** (`alpha_nodes.series`; `alpha_nodes.price_fields` for the per-symbol price fields every peer-ranking path shares with the price calc nodes and matches the signal lab): thin pandas glue. They take canonical frames (e.g. `PriceSchema`), check date order and uniqueness, choose trailing windows in bars, call kernels on `.to_numpy()`, and return date-indexed Series, or scalars plus window facts (bars used, dates, suspect bars). They hold no maths of their own.
3. **Calc nodes** (`alpha_nodes.nodes`): `CalcNode`/`TransformNode` subclasses. They expose windows as params, call adapters, and return pydantic result models whose fields are what lenses cite. They declare the kernels and adapters they use in `code_deps` (design/core/nodes.md, Memoization), which only matters if caching is turned back on.

The bar-count conventions (`BARS_PER_MONTH`, `BARS_PER_YEAR`) live in `alpha_nodes.conventions`. Calc nodes are **not memoized** (`memoize = False`): they cost milliseconds and their outputs are stored for lineage anyway, so caching saves almost nothing, and it risks stale results from things outside the memo key (module constants, library upgrades) that would persist indefinitely in fixed as-of runs. Lenses, AI nodes and the reviewer stay memoized.

Lenses never call kernels or adapters directly. They read calc node outputs only.

## Technical analysis and TA-Lib (user, 2026-11-25)

The v1 price calcs are an MVP. Much more technical analysis is expected later. [TA-Lib](https://github.com/TA-Lib/ta-lib) (C library, BSD-3) and its Python wrapper [ta-lib-python](https://github.com/TA-Lib/ta-lib-python) are the reference implementations for named technical indicators. They're used in two ways:

1. **Test oracle.** Our calcs are our own code (numpy kernels, see Calculation layers), with conventions pinned in the design. Where a kernel has a TA-Lib equivalent, its tests also compare it against TA-Lib on the same series (e.g. `SMA`, `LINEARREG_SLOPE`, `STDDEV` with the ddof difference made explicit). TA-Lib is a **dev dependency** only, until a production calc needs it.
   - Calcs TA-Lib doesn't cover (12-1 total-return momentum, max drawdown, total-return adjustment, all fundamentals) are tested against hand-computed values only.
2. **Research reference.** A local snapshot of TA-Lib's per-function docs (formula, inputs, params, defaults, notes) lives in `documentation/reference/ta-lib/`, with an index. Agents read it when choosing or specifying indicators. It records which functions the pinned ta-lib-python version actually exposes, because the docs on TA-Lib's `main` can run ahead of the released wrapper.

When a production calc is a convention-heavy indicator (Wilder smoothing in RSI/ATR/ADX, MACD, stochastics, candlestick patterns), calling TA-Lib directly is an option. It goes behind a kernel in `alpha_nodes.kernels` (same signature and tests as any kernel), never in lenses, the same way providers sit behind adapters. Watch for TA-Lib's NaN behaviour: a gap can turn the rest of a smoothed output into NaN, so inputs need explicit gap handling.
