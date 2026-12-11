# Finance lenses, glossary and calculation layers

The v1 lenses (`price_behaviour`, `quality_value`, `price_vs_fundamentals`, `momentum_context`, the post-panel reviewer, optional `investability`), the glossary policy, the three calculation layers (kernels, adapters, calc nodes) and the TA-Lib policy. Pinned fundamentals conventions are in fundamentals.md; the lab's own conventions in evaluation.md.

## v1 lenses

All three share calc nodes where they overlap. No lens reads another lens's verdict.

### 1. `price_behaviour` (deterministic)

Ranked momentum lens (TASK-170; research/signal-lab-momentum.md sections 3-5, signal-lab-gb-costs.md Verdict). **The stance comes from the candidate's 12-1 momentum quartile among its peers** (`momentum_rank`, Peer ranking (M10) below), not from an absolute return band. The lens keeps its name so stored runs, the web app and configs keep working.

| Component | Source | Weight | Scorer |
|---|---|---|---|
| momentum | `momentum_rank.quartile` | 1.0 | `LinearScorer(lo=1, hi=4)`: Q1 -1, Q2 -1/3, Q3 +1/3, Q4 +1 |

Default `thresholds = (-1.5, -0.5, 0.5, 1.5)` give stance Q1 -1, Q2 0, Q3 0, Q4 +1, never +-2 (the lab supports only an exploratory long-only top-quartile reading). Default `conviction_margins = (1.0, 2.0)` exceed every quartile score's distance from a threshold, so conviction is always `low`. Both stay params. `momentum` (the raw return, for the claim's evidence), `price_chart` and `risk_profile` are evidence inputs with weight 0; volatility and drawdown are no longer lens inputs (the risk profile carries them; M10.7 shows it on the company page). The claim reads `12-1 momentum: 81st percentile (Q4) of 212 GB peers` (plus `, pool fallback` when the pool was used) and cites the rank's percentile, quartile, peer count and set, `momentum.total_return` and `price_chart` when present. With no percentile the lens abstains with the rank's `note`. A `data_quality` warn flag is kept when `momentum` had suspect bars. Every config that runs the lens sets `nodes.peer_distribution.screen`; campaign configs share it with `campaign.population.params` through a YAML anchor so the two cannot drift. Trend left the lens (the `Trend` calc node stays; the company page runs it itself, TASK-177). The shipped campaigns have no stage-0 gate on this lens: the lab gives no support for rejecting on momentum.

Claims are templated and cite result fields. The evidence review ([research/price-behaviour.md](../../research/price-behaviour.md), 2026-12-08) found the old absolute scoring uncalibrated; calibrating the quartile map with backtests is M12.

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
- **Stance rule**: quality (returns, consistency, cash conversion, balance-sheet resilience) sets the stance. Valuation does not move it (user ruling 2026-12-10, after research/sector-relative-quality.md): `price_to_value` compares the price with our no-growth value band, which nothing validates and which reads whole growth sectors as expensive, so the lens describes it as context only. The earlier one-step adjustment (below 0.7 up, above 2 down) is gone until the band, or a sector-relative valuation reading, is validated (M15 ranks the yields among sector peers as context only; see Fundamental peer ranking). Leverage is judged against interest cover and the business's stability, not "little or no debt".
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

### `momentum_context` (AI, M11.3)

**Status:** registered; not in any shipped campaign or acceptance yet; not backtested (M12); leakage probe verdict **not backtest-valid** (M11.5, see **Leakage probe** below). `price_behaviour` stays the deterministic baseline.

- **Inputs** (nothing else): `momentum_rank` (12-1), `momentum_6_1_rank`, `reversal_1m_rank`, `season_1y_rank` (`PeerRankResult`, M10.5) and `market_state` (`MarketStateResult`, M11.2).
- **Blinding**: no profile, prices, chart, news or candidate id reach the model; every input model is date-free (M10.2). The prompt asks the model not to guess the company, market period or dates and to judge only from the numbers. Tests (`test_momentum_context_lens.py`) check the rendered user message for dates, years and candidate identity, and the system prompt for investor, author or source names and years (AI prompt neutrality: meanings live in glossary entries).
- **Principles** (neutral wording; evidence in research/price-behaviour.md, signal-lab-momentum.md, signal-lab-candidates-run.md): (1) 12-1 return has tended to persist for a few months, fading within about six, weaker in recent data and absent in some markets; (2) the 6-1 window measures the same tendency, agreement raises conviction, disagreement lowers it; (3) a very strong last month has tended to partly reverse; (4) lag-12 seasonality is a weak one-month tendency found in one market of three, shares information with 12-1, so it is not independent support; (5) after a prolonged market fall with high volatility, momentum has tended to fail sharply on a rebound; (6) percentiles against a small or pooled peer set are less reliable; (7) stance strength matches weak evidence.
- **Seasonal market filter** (user ruling, filter in code): `season_1y_rank` reaches the model only when its `peer_set` is in the lens param `season_markets` (default `{"GB"}`), implementing research/signal-lab-candidates-run.md section 4 ("no lens weight beyond GB": Holm passes in GB, nulls in DE and US_broad). Any other peer set, including the pooled fallback (market unknown) and `none`, replaces the rank with an `Absent` input before the model call, so the model cannot see or cite it; this is not an abstention. The prompt only says the seasonal rank is given where it has been found.
- **Stance rule**: +-2 only when the 12-1 and 6-1 signals agree and there are no crash conditions.
- **Flags** (closed list, triggers in the prompt): `crash_conditions` when `market_state.crash_conditions` is true; `signals_disagree` when the 12-1 and 6-1 quartiles differ by 2 or more; `thin_peers` when any rank has `fallback` true. `thin_history` is the framework's.
- **Abstention**: before any model call, with the 12-1 rank's note as the reason, when `momentum_rank.percentile` is None (`not_applicable`). A missing 6-1, reversal or seasonal rank, or an unknown market state, lowers conviction instead.
- **Leakage probe** (M11.4, `packages/alpha_nodes/scripts/probe_leakage.py`; backs the D9 amendment): for `n` sampled (symbol, month-end) pairs of a lab market's panel (formation dates from 2000), the probe renders the lens's own inputs (ranks against the panel members present that date by the production rank rule (`rank_in_chain`, floor `MIN_PEERS_DEFAULT`; a draw whose 12-1 rank is unranked is dropped, as the lens would abstain), market state from the panel's equal-weight index, the lens's units) and asks one structured question: the year from the candidate years, and the company from 10 names of members present that date (the true one once, shuffled by the seed). Hit rates (year exact, year within one, company) are reported against chance, each with a 95 % Wilson interval. **Validity rule:** if the within-one-year hit rate's lower bound exceeds its chance rate (the mean share of candidate years within one year of the truth), or the company hit rate's lower bound exceeds 1/10, M12 reports `momentum_context` as-of results as not backtest-valid; otherwise a blinded, price-only lens may be backtested. An answer outside the lists, or a failed call, counts as a miss. How to run it and its cost: operations.md. **Verdict (M11.5, 2026-12-11; GB, Haiku 5.5 `dev`): not backtest-valid.** M12 reports `momentum_context` as-of results as not backtest-valid; a changed model or prompt needs a new probe (research/m11-ai-momentum-demo.md).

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
- **Memoization and cost.** Unlike the other calc nodes the node is memoized (it reads hundreds of symbols). Its memo salt is the effective date (the store clock's today in a live run; the executor does not set `ctx.as_of` until M12) plus whether the source store is offline, the screen, `fields`, `grouping` and `with_index` as JSON, so a new day, a different screen or an online run after an offline one recomputes (an offline run excludes every peer whose prices are not stored, and that thinner distribution must not be served to an online run). Measured timings go in the task report, not here.
- **Effective date.** `ctx.as_of`, else the store clock's today. Values and indices use data up to that date only.
- **Stance map (M10.6).** Momentum quartile Q1 -1, Q2 0, Q3 0, Q4 +1; never +-2; conviction low.
- **Rank nodes (M10.5).** `alpha_nodes.nodes.peer_rank`: `momentum_rank`, `momentum_6_1_rank`, `reversal_1m_rank`, `season_1y_rank`, `volatility_rank`, `drawdown_rank` (candidate scope; inputs `total_return`, `peer_distribution`, `profile`). The value is the field on the total return truncated at the distribution's effective date; the group is the listing country (profile exchange MIC), then `POOL_KEY`. Group choice and fallback are one finance-neutral helper, `rank_in_chain(value, symbol, field, chain, peers)`, that takes the first group in an ordered chain of keys with at least `min_peers` peers holding a value (the candidate removed); a later fundamentals rank passes e.g. a sector within a region, then a wider region. A short history, a first key absent from the screen, or an exhausted chain gives a None percentile with a `note`, never a placeholder. `tests/evaluation/test_peer_parity.py` keeps the ranking equal to the lab's `peer_percentile`.
- **Risk profile.** `RiskProfileResult` holds volatility and drawdown peer percentiles and a low/mid/high level (tercile of the larger percentile). A `metric_gate` may use it; off in shipped configs until M13. Volatility stays a risk input, not a return signal (design/finance/evaluation.md).
- **Market state (M11).** The `market_state` node (`alpha_nodes.nodes.market_state`; inputs `peer_distribution`, `profile`; not memoized) reads the equal-weight total-return index of the candidate's peer group; no new dataset. The index is built from the screen's current members, so it holds survivors only and is not a published index (a delisted member never enters it; levels overstate history). Group choice is `peer_rank.choose_group`: the listing country, else `POOL_KEY` when the country has fewer than `min_peers` symbols; a candidate whose country is unknown or outside the screen gets all fields None and `peer_set="none"`. With `L` the group's `index_levels` (last = effective date): `market_return_12m = L[-1]/L[-253]-1`, `market_return_24m = L[-1]/L[-505]-1`, `market_vol_126`/`market_vol_756` = annualised (252) volatility of the log returns of the last 127/757 levels, `market_pct_above_ma = L[-1]/sma(L,200)[-1]-1`; each is None when the index is too short. `crash_conditions` is a 24-month return below zero with 126-return volatility above the 756-return one, None if any input is None. `constituents` is `PeerGroup.index_counts[-1]`, the members with a bar on the last index date (`index_counts` is built by `peer_distribution` beside the index).
- **Blinding.** `PeerRankResult`, `RiskProfileResult` and `MarketStateResult` carry no dates, names or tickers (tested), so a blinded AI lens can read them. Only `PeerDistribution` holds symbols and dates, and no lens sees it.
- Every citable field has a draft glossary entry with a prompt note.

## Fundamental peer ranking (M15)

Planned in TASK-179 (2026-12-10) from [research/sector-relative-quality.md](../../research/sector-relative-quality.md), Recommendation for TASK-179. Ranks a candidate's fundamentals ratios among its sector peers as **evidence for `quality_value`**. The ranks are not a stance map and set no flags. The M10 contracts and helpers are reused unchanged: `PeerDistribution`, `PeerGroup`, `PeerRankResult`, `rank_in_chain`, `percentile_among`, `quartile_of`, `MIN_PEERS_DEFAULT`.

- **Fields ranked** (`FUNDAMENTAL_PEER_FIELDS`, with the calc node each one comes from):
  - `profitability`: `op_margin_mean`, `roe_mean`
  - `capital_returns`: `op_margin_min`, `roic_pretax_mean`, `capex_to_revenue_mean`
  - `cash_generation`: `fcf_conversion`
  - `fundamental_trend`: `revenue_cagr_3y`
  - `balance_sheet`: `debt_to_equity`
  - `valuation`: `earnings_yield`, `owner_earnings_yield`
- **Kept absolute, not ranked:**
  - Solvency, dilution and losses: `interest_cover`, `share_count_cagr`, `loss_years`. Their evidence is market-wide and scale-free.
  - Stability: `net_income_cv`, every `*_std`, `roe_min`, `roic_pretax_min`. Own history is the right frame for these.
  - The 1y trend fields, which are dominated by sector-wide shocks that the 3y CAGR smooths.
  - `incremental_roic_pretax`, which is too often None to rank.
  - Currency levels (`owner_earnings`, `fcf`, `net_debt`). A rank of these would measure size and currency.
- **Direction.** A percentile is the position of the raw value, 0 = lowest. It is not a grade: a high `debt_to_equity` or `capex_to_revenue_mean` percentile is not "better". Keeping the level next to the rank keeps the sector's own level visible, which carries information of its own.
- **Peer set and chain.** Groups are keyed `<sector>@<area>` (`sector_group_key`), where the sector is the canonical one from `sectors.py`. The chain is:
  1. The sector within the UN M49 region of the candidate's listing country (`Industrials@Europe`). The listing country is the profile's exchange MIC through `mic_country`, the same as the screen snapshot's `un_region`.
  2. The sector across the whole screen (`Industrials@screen`). This group is built only when the screen's members span more than one UN region; otherwise it would repeat step 1.
  3. No rank, with a note.

  The screen's members are the `ListingScreen` of the campaign (the same screen as M10). The minimum is 30 peers holding a value (`MIN_PEERS_DEFAULT`): below that the chain widens the set, and the bar is never lowered. There is no cross-sector pool and no `POOL_KEY` group, since a rank across sectors is what this ranking exists to avoid. Industries are not used: Yahoo labels are not a standard taxonomy, and they would leave most groups under 10. The M7 screen (GB, DE, NL, AT) is all one UN region, so small sectors there (14 Utilities, 19 Energy) get no rank. That is accepted.
- **Financials.** Members whose canonical industry is in `FINANCIAL_INDUSTRIES` (banks, insurers, investment funds) are excluded from every group, with the reason recorded. A financial candidate gets no rank, with a note; `quality_value` abstains on it anyway.
- **Point in time.** Each peer uses its latest annual periods known at the effective date: `ctx.as_of`, else the store clock's today, the same `reference_day` the candidate's calc nodes use.
  - A peer whose latest known period ended more than `MAX_PEER_PERIOD_AGE_MONTHS` = 18 months before the effective date is excluded. A candidate in that position gets no rank, with a note. The test is `period_end + 18 months < effective date`, the same month arithmetic as `valuation_on`.
  - The valuation yields use each peer's price on the effective date. They are already None past 15 months (`MAX_PERIOD_AGE_MONTHS`).
  - Each peer's period age in days is carried as the non-ranked field `period_age_days`, so the spread can be reported.
- **Parity.** Peer values come from the same calc nodes the candidate runs (`AnnualFundamentals`, `Profitability`, `CapitalReturns`, `CashGeneration`, `FundamentalTrend`, `BalanceSheet`, `Valuation`), called with their default params on the same reference day. A test checks that a peer's stored value equals the candidate path's field for the same frames. A run that overrides a ranked field's calc params would rank a candidate computed one way among peers computed another, so ranked runs keep those params at their defaults.
- **Storage.** A shared-scope node, `fundamental_peer_distribution` (`alpha_nodes.nodes.fundamental_peers`), produces a `PeerDistribution` with `grouping = "sector_region"`, the fields above plus `period_age_days`, and no index.
  - It takes the `ListingScreen` as a required param and reads the shared `fx` node.
  - It reads profiles from the store to find the industry, and fetches fundamentals in chunks through the source store. The `fundamentals` TTL is 7 days, so a weekly refresh costs one fetch per screen member under the provider's rate limit.
  - Prices are read over a short window up to the effective date.
  - A symbol with no fundamentals, no known period, a stale latest period, a financial industry or a failed fetch goes to `excluded` with the reason. Like `peer_distribution`, it is memoized, with the effective date and its params as memo salt.
- **Rank nodes.** `alpha_nodes.nodes.fundamental_rank`: one `PeerRankResult` node per field, named `<field>_rank` (e.g. `op_margin_mean_rank`). Each is a candidate-scope calc node, not memoized, with these inputs:
  - the field's calc node
  - `fundamental_peer_distribution`
  - `profile`

  The value is the candidate's own calc output, so the level the lens cites and the ranked value are the same number. The group label in notes is `sector`. Ranks carry no dates, names or tickers.
- **Lens use.** `quality_value` takes the ten rank nodes as optional inputs with a small coverage weight, so a failed peer node never stops the lens. The prompt reads each level beside its sector rank.
  - The stance rule does not change: quality sets it.
  - No valuation step comes back: the yield ranks are context, like `price_to_value`. A sector-relative valuation step would need return evidence that a US-only, 12-15 year sample cannot give (research note, Evidence 6). TASK-180 checks only whether ranks predict next-year fundamentals.
  - No sector-percentile flag is added for `debt_to_equity` or `fcf_conversion`, since no source tests a relative cut. `low_cash_conversion` stays absolute, as ruled.
- **Non-US data.** Peer ranks outside the US are descriptive only. yfinance fundamentals are short and not point-in-time, so they may carry restatement look-ahead.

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
