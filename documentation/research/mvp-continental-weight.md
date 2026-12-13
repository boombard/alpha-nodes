# MVP portfolio: why the continental weight is thin (TASK-227)

**Date:** 2026-12-13. **Question:** in the 30/30/40 MVP portfolio (`portfolio a652c8d2a3d03978`, `campaign-97efddc675fa`, research/mvp-demo.md section 8) the Western Europe bucket reaches its 30% cap, but DRW3.DE (10.0), BAMNB.AS (7.5), STR.VI (5.0) and GFT.DE (4.0) take most of it, while ASML.AS and CRBN.AS have target weight 0.0 and DB1.DE has 0.9. HAVAS.AS was dropped for gaps in its returns. 12 of 12 Western Europe quota names were accepted. Is the cause thin supply, a skew in `mu`, or a side effect of the constraints? **Scope:** diagnosis only. No library code, shipped config or design doc changed, and no LLM call was made. **Use case:** the long-only GBP 50,000 account of `runs/mvp.yaml`.

**Verdict.** Supply is not thin: 11 Western Europe names reached the optimiser and the bucket needs only three at the 10% cap. The three near-zero names are the marginal names of a nearly linear optimisation. At the optimum the objective is already flat across them: ASML.AS is 1.1 bp per month and CRBN.AS 0.2 bp per month below the weight-setting names, and a 1 bp gap is about half a percentage point of weight. What decides who gets weight is mostly the ranking of `mu` inside the bucket, then the Industrials sector cap, which pays three continental Industrials (15.1% of the 30%) a premium and leaves 4.9% for everyone else. Whole-share rounding explains the missing orders (GWW, DB1.DE), not the zero targets. HAVAS.AS was dropped by a loader rule that is stricter than its stated minimum, not by bad data. Recommendation and follow-up titles: sections 5 and 6.

## 1. Method and sources

- **Store:** the worktree's own `.lensgraph` clone, read-only except the portfolio JSON files that `alpha-nodes portfolio` writes there (git-ignored). The main checkout's store was not touched. Every run is portfolio-only on the stored campaign: no campaign, no fetch (`--offline`), no LLM.
- **Where numbers come from.**
  - *Stored portfolio JSON* (`portfolios/campaign-97efddc675fa/a652c8d2a3d03978.json`): `mu`, composite, per-signal contributions, target weights, binding constraints, orders and skip reasons, notes.
  - *The campaign's stored `signal_scores` output* (the draw run, via `build._load_campaign`): percentiles, the per-market coefficients actually used (`weights_used`, pool 0.5), sectors, markets.
  - *Rebuilt offline with the build's own functions* (`_dispersion`, `_covariance`, `_quotes`): monthly Ledoit-Wolf covariance, from which volatility is `sqrt(12 x variance)` and the correlations are taken, and the GBP prices. Rebuilding reproduces the stored weights to 0.0 (max absolute difference), so these are the numbers the optimiser saw.
  - *Unpooled coefficients and the `pool_markets` variants:* the CLI cannot vary pooling, because the portfolio step reads the stored `signal_scores`. They come from `SignalScoresNode._coefficients` with `pool_markets` set to 0 or 1, applied to the stored percentiles. At 0.5 this reproduces the stored composites exactly (max difference 0.0).
- **Harness.** A scratch script under the session's scratchpad (not committed: the task's Files list holds the note and two index lines). It calls the build functions above and `policy_for` / `trade_list`, and records weights, region and sector splits, binding constraints, volatility and trade cost per variant.
- **Cross-check with the CLI.** Variants (a), (c), (d 0.07), (e) and (f) were also run through `uv run alpha-nodes portfolio <variant config> --campaign campaign-97efddc675fa --store .lensgraph --offline`; volatility, trade cost and skipped orders match the harness. Variant configs are copies of `runs/mvp.yaml` with one line changed (below) and are not committed.
- **One formation date, one covariance estimate.** Nothing here says whether an even or an uneven book earns more. That is for the M13 backtest.

## 2. Per-name table (AC 1)

Order is Western Europe first, then Northern Europe (GB), then Northern America (US), by target weight. `mom / season / roic / EY` are the signals' contributions to `mu` in bp per month (`D x b x z`, summing to `mu`; `D` = 0.1131, the return dispersion). `Composite` is pooled (0.5, as shipped) / unpooled (0). `Max corr` is the highest correlation with a name that holds more than 0.5%. Price is in GBP per share (EUR and USD converted at the formation-date rate; GB prices are in pounds).

| Name | Mkt | Region | Sector | Composite (pool 0.5 / 0) | mom | season | roic | EY | mu | Vol | Max corr with held | Target | Order | Price GBP |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DRW3.DE | DE | WE | Health Care | 0.043 / 0.047 | 40 | 0 | -2 | 11 | 49 | 38% | ANDR.VI 0.28 | 10.00% | 48 sh, GBP 4980 | 103.8 |
| BAMNB.AS | NL | WE | Industrials | 0.054 / 0.059 | 39 | 0 | 12 | 10 | 61 | 37% | STR.VI 0.39 | 7.47% | 320 sh, GBP 3734 | 11.7 |
| STR.VI | AT | WE | Industrials | 0.056 / 0.061 | 28 | 0 | 21 | 15 | 63 | 42% | BAMNB.AS 0.39 | 4.97% | 26 sh, GBP 2459 | 94.6 |
| GFT.DE | DE | WE | Information Technology | 0.044 / 0.048 | 38 | 0 | 1 | 11 | 50 | 42% | MOON.L 0.21 | 3.99% | 96 sh, GBP 1977 | 20.6 |
| ANDR.VI | AT | WE | Industrials | 0.047 / 0.052 | 26 | 0 | 19 | 8 | 54 | 30% | STR.VI 0.38 | 2.65% | 19 sh, GBP 1298 | 68.3 |
| DB1.DE | DE | WE | Financials | 0.026 / 0.029 | 37 | 0 | 4 | -10 | 30 | 24% | GFT.DE 0.17 | 0.92% | none: below minimum trade | 257.6 |
| CRBN.AS | NL | WE | Materials | 0.034 / 0.037 | 41 | 0 | -9 | 7 | 39 | 29% | ANDR.VI 0.24 | 0.01% | none: one share exceeds target | 21.4 |
| ASML.AS | NL | WE | Information Technology | 0.041 / 0.044 | 33 | 0 | 20 | -8 | 46 | 36% | ANDR.VI 0.29 | 0.00% | none: one share exceeds target | 1014.8 |
| HAVAS.AS | NL | WE | Communication Services | 0.027 / 0.029 | n/a | n/a | n/a | n/a | 30 if kept | n/a | n/a | dropped | dropped (gaps in returns) | n/a |
| PAY.L | GB | NE | Information Technology | 0.095 / 0.099 | 39 | 28 | 18 | 24 | 108 | 36% | COST.L 0.21 | 10.00% | 895.26 sh, GBP 5000 | 5.6 |
| MPE.L | GB | NE | Consumer Staples | 0.074 / 0.077 | 31 | 13 | 18 | 22 | 84 | 34% | COST.L 0.20 | 10.00% | 272.63 sh, GBP 5000 | 18.3 |
| COST.L | GB | NE | Industrials | 0.079 / 0.082 | 37 | 24 | 21 | 7 | 90 | 36% | BAMNB.AS 0.23 | 8.20% | 1586.54 sh, GBP 4101 | 2.6 |
| MOON.L | GB | NE | Consumer Discretionary | 0.061 / 0.064 | 30 | 9 | 24 | 6 | 69 | 32% | GFT.DE 0.21 | 1.80% | 414.94 sh, GBP 899 | 2.2 |
| MO | US | NA | Consumer Staples | 0.026 / 0.012 | 17 | 0 | 9 | 4 | 29 | 28% | EBAY 0.20 | 10.00% | 85 sh, GBP 4962 | 58.4 |
| EQNR | US | NA | Energy | 0.031 / 0.015 | 25 | 0 | 9 | 2 | 35 | 38% | MO 0.20 | 10.00% | 176 sh, GBP 4999 | 28.4 |
| GMAB | US | NA | Health Care | 0.033 / 0.016 | 23 | 0 | 5 | 9 | 37 | 42% | MRK 0.28 | 7.33% | 84 sh, GBP 3625 | 43.1 |
| NTAP | US | NA | Information Technology | 0.031 / 0.015 | 22 | 0 | 8 | 5 | 35 | 43% | BAMNB.AS 0.21 | 5.18% | 20 sh, GBP 2541 | 127.1 |
| MRK | US | NA | Health Care | 0.028 / 0.013 | 22 | 0 | 4 | 6 | 32 | 33% | GMAB 0.28 | 3.38% | 15 sh, GBP 1616 | 107.7 |
| EBAY | US | NA | Consumer Discretionary | 0.022 / 0.010 | 21 | 0 | -1 | 5 | 24 | 33% | MO 0.20 | 2.40% | 14 sh, GBP 1145 | 81.8 |
| GWW | US | NA | Industrials | 0.023 / 0.011 | 21 | 0 | 8 | -3 | 26 | 28% | ANDR.VI 0.22 | 1.71% | none: one share exceeds target | 1103.4 |

HAVAS.AS never reached the optimiser, so it has no `mu`, volatility or price here. Its composite comes from the stored scores, and "30 if kept" is `D x composite`.

**Coefficients per market** (IC coefficient of each signal in the blend, pooled at 0.5 / unpooled; the stored `weights_used` and the node at `pool_markets` 0). NL and AT borrow DE's `mom_12_1` prior (0.027 before pooling and shrinkage):

| Market | mom_12_1 | season_1y | roic_pretax_mean | earnings_yield |
|---|---|---|---|---|
| GB | 0.0221 / 0.0232 | 0.0200 / 0.0202 | 0.0132 / 0.0138 | 0.0132 / 0.0138 |
| DE | 0.0227 / 0.0248 | 0 (GB only) | 0.0076 / 0.0083 | 0.0076 / 0.0083 |
| NL, AT | 0.0227 / 0.0248 | 0 (GB only) | 0.0134 / 0.0146 | 0.0134 / 0.0146 |
| US | 0.0136 / 0.0064 | 0 (GB only) | 0.0045 / 0.0021 | 0.0045 / 0.0021 |

**What the table says about `mu`.** Mean `mu` of the 11 optimised names per bucket is Northern Europe 76 bp per month, Western Europe 45 and Northern America 27. Of the 31 bp gap between Northern and Western Europe, 21 bp is `season_1y`, which has measured evidence for GB only; 14 bp is the fundamental signals (roic and earnings yield: NE 15.0 and 10.3 bp, WE 7.9 and 3.3); momentum goes the other way by 4 bp (WE 33 bp against NE 29). Inside Western Europe, `mu` runs from 29 bp (DWS.DE) to 63 bp (STR.VI): STR.VI 63, BAMNB.AS 61, ANDR.VI 54, GFT.DE 50, DRW3.DE 49, ASML.AS 46, CRBN.AS 39, SFQ.DE 38, IMCD.AS 32, DB1.DE 30, DWS.DE 29. ASML.AS is sixth of eleven and CRBN.AS seventh.

## 3. Variants (AC 2)

Portfolio-only on `campaign-97efddc675fa`. "Held" is the region split of the actual order values after whole-share rounding. The Western Europe column lists every Western Europe name with weight above 0.05% (HAVAS.AS is never in it). `max_weight x n` = number of names at the cap. Binding sector and region caps are as reported by the optimiser. Trade cost is in GBP for the whole trade list (worst-case IG costs). Config line changed in each variant is quoted.

| Variant | Names | Target NA / NE / WE | Held NA / NE / WE | Western Europe weights | Binding (besides regions) | Vol | Trade cost | Top sectors |
|---|---|---|---|---|---|---|---|---|
| **a** baseline, shipped (pool 0.5) | 17 | 40 / 30 / 30 | 37.8 / 30.0 / 28.9 | DRW3.DE 10.0, BAMNB.AS 7.5, STR.VI 5.0, GFT.DE 4.0, ANDR.VI 2.6, DB1.DE 0.9 | Industrials 25%; max_weight x5 | 13.5 | 456 | Industrials 25.0, Health Care 20.7, Consumer Staples 20.0 |
| **b0** `pool_markets: 0` | 19 | 40 / 30 / 30 | 37.6 / 30.0 / 29.8 | DRW3.DE 10.0, BAMNB.AS 8.2, STR.VI 5.0, GFT.DE 4.6, ANDR.VI 2.2 | Industrials 25%; max_names; max_weight x3 | 13.2 | 479 | Industrials 25.0, Consumer Staples 19.6, IT 18.4 |
| **b1** `pool_markets: 1` | 17 | 40 / 30 / 30 | 38.0 / 30.0 / 29.4 | DRW3.DE 9.7, BAMNB.AS 6.8, STR.VI 5.0, GFT.DE 3.6, ANDR.VI 3.1, DB1.DE 1.8 | Industrials 25%; max_weight x3 | 13.6 | 449 | Industrials 25.0, Health Care 21.8, IT 19.9 |
| **c** `region_caps: {Northern Europe: 0.4, Western Europe: 0.2, Northern America: 0.4}` | 19 | 40 / 40 / 20 | 38.9 / 39.9 / 19.5 | DRW3.DE 8.5, BAMNB.AS 5.0, STR.VI 4.7, GFT.DE 1.7, ANDR.VI 0.1 | Industrials 25%; max_weight x3 | 13.5 | 476 | Industrials 25.0, Consumer Staples 19.4, Health Care 19.3 |
| **d1** `max_weight: 0.08` | 20 | 40 / 30 / 30 | 37.5 / 28.7 / 28.6 | DRW3.DE 8.0, BAMNB.AS 6.6, STR.VI 5.0, GFT.DE 3.8, ANDR.VI 2.9, DB1.DE 2.7, CRBN.AS 0.9 | Industrials 25%; max_names; max_weight x6 | 13.2 | 450 | Industrials 25.0, Health Care 20.3, IT 17.5 |
| **d2** `max_weight: 0.07` | 20 | 40 / 30 / 30 | 39.2 / 30.0 / 29.1 | DRW3.DE 7.0, BAMNB.AS 6.3, STR.VI 5.0, GFT.DE 3.6, DB1.DE 3.6, ANDR.VI 3.1, CRBN.AS 1.4 | Industrials 25%; max_names; max_weight x6 | 13.1 | 489 | Industrials 25.0, Health Care 19.9, IT 16.4 |
| **d3** `max_weight: 0.05` | infeasible | | | | | | | `InfeasibleConstraints`: "sector_cap (...; with max_weight 5.0%) lets the sectors hold at most 95.0% < 100%". 20 names at 5% passes the `max_weight x n` check, but Industrials has 6 names, and 6 x 5% = 30% is clipped to 25% by the sector cap, so the sectors can hold only 95% |
| **e** `sector_cap: null` | 17 | 40 / 30 / 30 | 38.7 / 29.0 / 29.8 | DRW3.DE 9.1, BAMNB.AS 7.9, STR.VI 5.7, ANDR.VI 4.4, GFT.DE 2.9 | none; max_weight x2 | 13.6 | 462 | Industrials 33.5, Consumer Staples 18.7, Health Care 17.8 |
| **f** `policy: top_n_equal` | 20 | 40 / 30 / 30 | 38.9 / 30.0 / 28.9 | STR.VI, BAMNB.AS, ANDR.VI, GFT.DE, DRW3.DE, ASML.AS at 5.0 each | none (no optimiser) | 15.8 | 496 | IT 25.0, Industrials 25.0, Health Care 15.0 |

Extra runs for the attribution (same method):

| Variant | Names | Target NA / NE / WE | Western Europe weights | Vol | Trade cost | What it shows |
|---|---|---|---|---|---|---|
| **x** `region_caps` removed | 14 | 3.3 / 94.5 / 2.3 | DRW3.DE 1.7, STR.VI 0.5 | 17.5 | 393 | Without the region caps the optimiser holds almost only UK names: Western Europe is held because the cap forces it |
| **y** `region_caps` and `sector_cap` removed | 14 | as x | as x | 17.5 | 393 | The sector cap is not what keeps continental names out (identical to x) |
| **z** all caps and `max_weight` removed | 8 | 0 / 100 / 0 | none | 19.3 | 362 | Unconstrained mean-variance holds eight UK names |
| **g1, g2, g3** optimiser costs scaled by 0, 1/12, 1/3 (trade list keeps the real costs) | 17 | 40 / 30 / 30 | identical to a | 13.5 | 456 | The entry cost does not affect the weights here (section 4) |
| **h1** `risk_aversion: 5` | 20 | 40 / 30 / 30 | DB1.DE 10.0, DRW3.DE 7.7, BAMNB.AS 4.2, CRBN.AS 3.7, ANDR.VI 2.5, GFT.DE 1.9 | 11.3 | 498 | More risk aversion picks the lowest-volatility names (DB1.DE, 24%), not the highest-`mu` ones |
| **h2** `risk_aversion: 20` | 20 | 40 / 30 / 30 | DB1.DE 10.0, DRW3.DE 7.7, CRBN.AS 5.4, BAMNB.AS 3.6, GFT.DE 2.0, ANDR.VI 1.2 | 11.1 | 500 | As h1 |

The cost row of a is GBP 455.91, the figure in mvp-demo.md section 8. Region caps sum to 1 in every variant that has them, so every region sits exactly at its cap and the region split is the same by construction.

## 4. Marginal analysis: who is at the margin (baseline)

At the optimum every name that holds weight strictly between 0 and its caps has the same marginal value, `net = mu - entry cost - 2 x risk_aversion x (Sigma w)` (bp per month, risk_aversion 1), plus any multiplier from a cap it touches. A name at zero is left out when its `net` is below that level. The table is Western Europe, from the stored `mu` and the rebuilt covariance (Northern Europe and Northern America in the harness output, same method).

| Name | Sector | Weight | mu | Entry cost | Risk term | Net |
|---|---|---|---|---|---|---|
| BAMNB.AS | Industrials | 7.47 | 61.1 | 85 | 35.2 | -59.0 |
| ANDR.VI | Industrials | 2.65 | 53.6 | 85 | 27.7 | -59.0 |
| STR.VI | Industrials | 4.97 | 63.4 | 85 | 37.4 | -59.0 |
| DRW3.DE | Health Care | 10.00 | 49.1 | 85 | 28.1 | -64.0 |
| GFT.DE | Information Technology | 3.99 | 50.2 | 85 | 30.1 | -64.9 |
| DB1.DE | Financials | 0.92 | 29.8 | 85 | 9.7 | -64.9 |
| CRBN.AS | Materials | 0.01 | 38.8 | 85 | 18.9 | -65.1 |
| ASML.AS | Information Technology | 0.00 | 46.0 | 85 | 27.0 | -66.0 |
| SFQ.DE | Consumer Discretionary | 0.00 | 38.4 | 85 | 26.3 | -72.9 |
| IMCD.AS | Materials | 0.00 | 31.8 | 85 | 22.7 | -75.9 |
| DWS.DE | Financials | 0.00 | 29.2 | 85 | 25.8 | -81.6 |

Reading it:

- **The weight-setting level of the bucket is -64.9.** GFT.DE and DB1.DE sit on it (interior weights); DRW3.DE is above it only because it is held at the 10% `max_weight`. The three Industrials at -59.0 are above it because the 25% Industrials cap is binding: the cap is shared with COST.L (8.2) and GWW (1.7), so the continental Industrials fill 15.1 of the 25.
- **ASML.AS is 1.1 bp below the level, CRBN.AS 0.2 bp below, DB1.DE on it.** One percentage point of weight costs a name about 2 bp of risk term at 36% volatility (`2 x 0.36^2 / 12`), so these gaps are worth about half a point of weight or less. The optimiser is breaking near-ties. SFQ.DE, IMCD.AS and DWS.DE (8 to 17 bp below) are clearly out.
- **The arithmetic of the bucket.** 30% = DRW3.DE 10.0 + three Industrials 15.1 + GFT.DE 4.0 + DB1.DE 0.9. With DRW3.DE at its cap and the Industrials at theirs, 4.9% is left for the rest of the bucket. DB1.DE's 0.9 is simply what remains.
- **Entry cost is not a cause.** It is a constant within a region (85 bp for every continental name, 60 bp for GB, 80 bp for US) and the region caps sum to 1, so it cancels. Scaling it by 0, 1/12 or 1/3 (g1 to g3) gives the same weights. It would matter for a bucket the optimiser chose freely (compare x), because one-off entry costs of 60 to 85 bp are charged against a one-month `mu` of 24 to 108 bp.

## 5. Attribution (AC 3)

**ASML.AS (target 0.00%).** Mid-table `mu` (46 bp, sixth of eleven; momentum 33 bp, roic 20, earnings yield -8) and no help from the covariance: its volatility (36%) is typical and its risk term (27 bp) is not low enough to offset a `mu` that is 4 bp below GFT.DE, the other IT name in the bucket. Net gap to the weight-setting level: 1.1 bp per month. **Cause: low `mu` relative to the five names above it, decided at the margin, with the binding Industrials cap and the 30% region cap deciding how much room there was.** Variants: still 0 at `pool_markets` 0 and 1, `max_weight` 0.08 and 0.07, `sector_cap` removed, and `risk_aversion` 5 and 20; held at 5.0 under `top_n_equal`, which ignores covariance and ranks on composite. **Whole-share rounding is a consequence, not the cause:** one share costs GBP 1,015 (2.03% of the account), so a target below that gives no order, and the target is 0.00% already. It would only bite if a variant gave ASML.AS a weight between 0 and 2%.

**CRBN.AS (0.01%).** `mu` 39 bp (seventh of eleven), momentum at the top of the bucket (41 bp) but a negative roic contribution (-9: percentile 0.33 on a positive coefficient). Net gap 0.2 bp. **Cause: low `mu`, at the margin.** It is the name that moves in the variants: 0.9% at `max_weight` 0.08 and 1.4% at 0.07, 3.7% and 5.4% at `risk_aversion` 5 and 20, because a lower cap or a stronger risk penalty makes its low volatility (29%) count. The order is skipped only because 0.01% of the account (GBP 5) is below one share (GBP 21).

**DB1.DE (0.92%).** The lowest `mu` of the held names (30 bp, composite 0.026, earnings-yield percentile 0.15) but the lowest volatility (24%) and a weak correlation with the rest (largest 0.17), so its net sits exactly on the bucket's level: it takes whatever remains of the 30% (section 4). **Cause: low `mu` offset by low risk, a residual weight.** Its target is GBP 461, under the GBP 500 minimum trade, so **whole-share and minimum-trade sizing removes the order**; the held Western Europe share is 28.9% instead of 30%. At `max_weight` 0.07 it gets 3.6%, enough to trade.

**HAVAS.AS (dropped).** **Cause: return gaps, as a loader boundary rule, not bad data.** Havas NV started trading on 2024-12-16 (a listing after a spin-off; 508 bars in the store). The 104-week covariance window starts on 2024-12-20, so its first weekly return needs a bar from the week ending 2024-12-13 that does not exist. That leaves 103 valid returns of 104 and one NaN at the very start. The loader's minimum is `ceil(0.8 x 104)` = 84, which HAVAS.AS clears, but `ReturnsMatrix.complete()` fills a NaN only when it is a closure bounded by valid returns on both sides (design/finance/portfolio.md, Returns, Holiday rule), so it drops the column and the build notes "gaps in its returns". Nothing was masked as suspect (0). If it had been kept its `mu` would be about 30 bp, the same as DB1.DE (composite 0.027), so it would have been a marginal name too, not a large position.

**Thin supply: ruled out.** 12 of 12 accepted, 11 optimised. At `max_weight` 0.10 the 30% bucket needs three names, and the five or six at the top of the `mu` ranking take it. More names of lower rank (the draw ranks by composite) would sit below SFQ.DE, IMCD.AS and DWS.DE, not above ASML.AS. The thin weight is a property of how a nearly linear objective fills a bucket, not of how many names there are.

**Secondary effects worth stating.**
- **The bucket is held because the cap says so.** Without region caps (x) Western Europe gets 2.3%: its mean `mu` is 45 bp against 76 for Northern Europe, 21 bp of that gap being `season_1y`, which has GB evidence only. So the Western Europe weights are the best fill of a mandated 30%, not a view that these names beat the UK ones. The ranking inside the bucket, which is what this task asks about, is not affected by that scale difference.
- **Pooling and the covariance do not decide it.** `pool_markets` 0 and 1 move Western Europe weights by under 1.5 points per name (b0, b1), and the correlations with held names are low (mean 0.05 to 0.14, largest 0.39 between STR.VI and BAMNB.AS), so diversification cannot separate the names.
- **Risk aversion (config, `risk_aversion: 1.0`) is what makes the optimum this concentrated.** At 1 a name's `mu` lead of 20 bp is worth about 10 points of weight; at 5 and 20 the choice flips to the lowest-volatility names (h1, h2), which is also a concentrated book, in other names.
- **Whole-share rounding** costs the held split: Western Europe 28.9 against 30 and Northern America 37.8 against 40 (GWW at GBP 1,103 a share against a GBP 856 target is the second case). Cash after trades is 3.3%.

## 6. Recommendation (AC 4)

1. **No change to `runs/mvp.yaml`.** The 30/30/40 split holds, the caps are feasible, and the uneven Western Europe weights are what a mean-variance optimiser does with a flat objective at the margin. Nothing here suggests the optimiser is broken, and nothing shows the uneven book is worse.
2. **If the user wants a more even continental book, the cheapest lever is `max_weight: 0.07` (variant d2).** It gives 7 Western Europe names (DB1.DE rises to 3.6, CRBN.AS enters at 1.4), lowers volatility to 13.1% and costs GBP 33 more in trade cost; it is held to 20 names by `max_names`. `top_n_equal` (f) is the other option and holds six Western Europe names at 5% with ASML.AS included, but volatility rises to 15.8% and the Industrials, IT and Health Care caps shape the rest. Both are the user's decision. `max_weight: 0.05` is infeasible: Industrials has 6 names, 6 x 5% = 30% is clipped to 25% by the sector cap, so the sectors hold at most 95% (d3).
3. **A wider campaign would not help and is not proposed.** More Western Europe names would rank below the existing ones; the estimated LLM cost is not worth spending. For reference: USD 0.0037 per newly evaluated candidate (mvp-demo.md section 2), so 30 to 40 extra Western Europe evaluations would be about USD 0.10 to 0.15.
4. **Code changes** (proposed, not built): the HAVAS.AS rule and whole-share sizing, below.

**Proposed follow-up tasks (titles only):**
- Keep a name whose covariance window has only a leading gap: use the common history instead of dropping it (`portfolio/returns.py`, `complete()`; HAVAS.AS has 103 of 104 weekly returns).
- Size positions in whole shares inside the optimisation, or re-solve after rounding: GWW, DB1.DE, ASML.AS and CRBN.AS leave 1 to 3 points in cash or under the minimum trade.
- Lab runs of `season_1y` and the other signals for DE, NL and AT (with the existing NL/AT momentum follow-up), so continental composites carry the same four signals as GB.
- Backtest even and uneven continental books in M13 (`max_weight` 0.10 against 0.07, `top_n_equal`) before changing any default.
- Charge one-off entry costs against the holding horizon, not one month, in the optimiser objective (no effect here with caps summing to 1; it matters when a bucket is not forced, compare x).
- Report the marginal value of each name and the cap multipliers (the section 4 table) in the portfolio summary, so a zero weight explains itself.

## 7. Reproduce

Variant configs are `runs/mvp.yaml` with exactly one line changed:

| Variant | Line changed under `portfolio:` |
|---|---|
| c | `region_caps: {Northern Europe: 0.4, Western Europe: 0.2, Northern America: 0.4}` |
| d1, d2, d3 | `max_weight: 0.08`, `0.07`, `0.05` |
| e | `sector_cap: null` |
| f | `policy: top_n_equal` |
| x | `region_caps` removed (the key set to null) |
| h1, h2 | `risk_aversion: 5`, `20` |

```
uv run alpha-nodes portfolio <variant>.yaml --campaign campaign-97efddc675fa --store .lensgraph --offline
```

Variants b (`pool_markets`) and g (optimiser cost scale) cannot be set from the config: b changes the stored scores and g changes only what the optimiser sees. They were run in the harness (section 1).
