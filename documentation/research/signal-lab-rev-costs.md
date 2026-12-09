# Rev-1m cost study: does a long-only reversal portfolio survive costs in GB and DE? (TASK-163)

Date: 2026-12-09. Task: TASK-163, following signal-lab-momentum.md section 5 (GB sector-ranked `rev_1m` is the one result that
survives the family-wise bar) and signal-lab-gb-costs.md (the same costing for momentum, TASK-142). Method: the signal lab's top-quartile
net excess and holding band (design/finance/evaluation.md, Evaluation, Signal lab, *Band*).

## Setup

- Config: `runs/lab_rev_costs.yaml`. GB and DE exactly as in `runs/m9_lab.yaml` (XLON / XETR screens, IG UK broker filter, mcap >= $300m,
  ADV >= $1m). GB: 345 members, 343 with prices (2 not stored offline), 225 late starts, costs 60 bps buy and 10 bps sell. DE: 203 members, 203 with prices,
  costs 15 bps buy and 15 bps sell. Signals `rev_1m_neg` (= -`rev_1m`, so its top quartile is the reversal portfolio, the bottom quartile of `rev_1m`) and `mom_12_1`
  as a reference; horizons 1 and 3 months; market and sector rankings; formation 1995-01 onward; periods `pre_2009` and `post_2009`.
- Commands (shared store, offline, about 16 s each):
  - `uv run alpha-nodes lab runs/lab_rev_costs.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph --offline` (no band)
  - `uv run alpha-nodes lab <scratch>/lab_rev_costs_band.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph --offline`, where the uncommitted scratch copy `lab_rev_costs_band.yaml` is `runs/lab_rev_costs.yaml` with the line `band: {exit_pct: 0.5}` added under `lab:`, beside `horizons` (same indentation).
- Reports (JSON): `.lensgraph/lab/lab_rev_costs-20261209T091421Z.json` (no band), `.lensgraph/lab/lab_rev_costs_band-20261209T091441Z.json` (exit 0.5).
  The top-quartile columns are identical in the two runs (checked row by row); the banded columns come from the second.
- **Family counts (both runs): N = 432 tests, D = 136 distinct hypotheses; 6 Holm discoveries of 432 and 19 BHY discoveries (FDR 5 %) of 136.**
  Tiers on the EWC t of the gross mean: `\*` = p < 0.0027, `\*\*` = Holm 5 % as well; unmarked = exploratory. Banded t is outside the family and never carries a tier.
- Tables are in percent per horizon over the cross-section mean (equal weight); `(t)` is the EWC t. *Top* = top quartile of the signal, rebuilt each month.
  Turnover is the share bought per rebalance; the plain top quartile is assumed to sell the same share (steady portfolio size). Net = gross minus the costs of that turnover; the lab's banded net uses the
  actual banded buys and sells. The report prints only banded buys; banded sells are implied from the banded net, `((banded gross - banded net) x 1e4 - buys x buy_bps) / sell_bps`,
  and are within 0.02 of banded buys in every row (0.00 to 0.023 across the 24 `rev_1m_neg` rows).
- Break-even (BE): *top RT* = round-trip cost (buy + sell, one level) that zeroes top net, `gross / turnover`, in bps. *Banded buy* = the buy cost that zeroes
  banded net, with the sell cost held at the market's assumed level and sells = buys. Assumed round trip: GB 70 bps (60 on buys), DE 30 bps (15 on buys).
  Negative values mean gross excess is negative, so no cost level helps.
- Reversal turnover is high: about 0.72 per month plain and 0.50 banded, against 0.21 to 0.36 for `mom_12_1`.

## Results: GB, `rev_1m_neg`

| ranking | h | period | top gross (t) | top net | top turnover | BE top RT bps | banded gross (t) | banded net | banded buys | BE banded buy bps |
|---|---|---|---|---|---|---|---|---|---|---|
| market | 1m | all | 0.20 (1.47) | -0.31 | 0.72 | 28 | 0.22 (1.62) | -0.13 | 0.50 | 34 |
| market | 1m | pre_2009 | 0.06 (0.28) | -0.44 | 0.72 | 8 | 0.07 (0.30) | -0.28 | 0.50 | 4 |
| market | 1m | post_2009 | 0.30 (2.02) | -0.21 | 0.72 | 42 | 0.34 (2.05) | -0.01 | 0.50 | 58 |
| market | 3m | all | 0.21 (0.77) | -0.30 | 0.72 | 29 | 0.14 (0.62) | -0.21 | 0.50 | 18 |
| market | 3m | pre_2009 | -0.17 (-0.42) | -0.68 | 0.73 | -23 | -0.23 (-0.64) | -0.58 | 0.51 | -55 |
| market | 3m | post_2009 | 0.51 (1.23) | 0.00 | 0.72 | 71 | 0.43 (1.11) | 0.08 | 0.50 | 76 |
| sector | 1m | all | 0.44 (3.33) | -0.06 | 0.71 | 62 | 0.36 (3.01) | 0.01 | 0.50 | 62 |
| sector | 1m | pre_2009 | 0.55 (2.24) | 0.05 | 0.71 | 77 | 0.47 (2.12) | 0.12 | 0.50 | 84 |
| sector | 1m | post_2009 | 0.36 (2.59) | -0.15 | 0.72 | 50 | 0.26 (2.17) | -0.08 | 0.49 | 43 |
| sector | 3m | all | 0.63 (2.92) | 0.13 | 0.71 | 89 | 0.61 (3.39) | 0.27 | 0.49 | 114 |
| sector | 3m | pre_2009 | 0.60 (2.45) | 0.10 | 0.71 | 85 | 0.64 (2.07) | 0.30 | 0.49 | 121 |
| sector | 3m | post_2009 | 0.66 (1.82) | 0.16 | 0.71 | 93 | 0.59 (1.91) | 0.25 | 0.49 | 110 |

## Results: DE, `rev_1m_neg`

| ranking | h | period | top gross (t) | top net | top turnover | BE top RT bps | banded gross (t) | banded net | banded buys | BE banded buy bps |
|---|---|---|---|---|---|---|---|---|---|---|
| market | 1m | all | 0.15 (0.88) | -0.07 | 0.73 | 21 | 0.49 (1.46) | 0.34 | 0.50 | 83 |
| market | 1m | pre_2009 | 0.53 (1.58) | 0.31 | 0.72 | 74 | 0.56 (1.74) | 0.40 | 0.51 | 95 |
| market | 1m | post_2009 | -0.08 (-0.49) | -0.30 | 0.74 | -11 | 0.46 (1.01) | 0.31 | 0.50 | 77 |
| market | 3m | all | 0.07 (0.18) | -0.14 | 0.72 | 10 | 0.24 (0.44) | 0.09 | 0.50 | 33 |
| market | 3m | pre_2009 | -0.45 (-0.84) | -0.66 | 0.73 | -62 | -0.40 (-0.62) | -0.55 | 0.50 | -95 |
| market | 3m | post_2009 | 0.38 (0.65) | 0.16 | 0.72 | 53 | 0.62 (0.84) | 0.47 | 0.49 | 112 |
| sector | 1m | all | 0.31 (1.44) | 0.10 | 0.72 | 43 | 0.30 (1.62) | 0.15 | 0.49 | 46 |
| sector | 1m | pre_2009 | 1.12 (2.90) | 0.91 | 0.72 | 156 | 0.99 (3.50) | 0.84 | 0.50 | 183 |
| sector | 1m | post_2009 | -0.15 (-1.05) | -0.36 | 0.71 | -21 | -0.10 (-0.65) | -0.24 | 0.49 | -35 |
| sector | 3m | all | 0.03 (0.09) | -0.18 | 0.71 | 4 | 0.23 (0.99) | 0.09 | 0.49 | 32 |
| sector | 3m | pre_2009 | 0.86 (1.80) | 0.65 | 0.72 | 119 | 0.64 (1.39) | 0.50 | 0.50 | 113 |
| sector | 3m | post_2009 | -0.45 (-1.07) | -0.66 | 0.70 | -64 | -0.01 (-0.02) | -0.15 | 0.48 | -17 |

## Reference: `mom_12_1` (same runs)

### GB

| ranking | h | period | top gross (t) | top net | top turnover | BE top RT bps | banded gross (t) | banded net | banded buys | BE banded buy bps |
|---|---|---|---|---|---|---|---|---|---|---|
| market | 1m | all | 0.33 (3.07) | 0.18 | 0.21 | 157 | 0.18 (1.87) | 0.13 | 0.08 | 215 |
| market | 1m | pre_2009 | 0.39 (1.78) | 0.24 | 0.22 | 177 | 0.30 (1.49) | 0.24 | 0.08 | 365 |
| market | 1m | post_2009 | 0.28 (1.11) | 0.13 | 0.21 | 133 | 0.09 (0.40) | 0.03 | 0.09 | 90 |
| market | 3m | all | 0.94 (2.88) | 0.69 | 0.36 | 261 | 0.49 (1.44) | 0.36 | 0.20 | 235 |
| market | 3m | pre_2009 | 1.13 (1.99) | 0.88 | 0.36 | 314 | 0.64 (1.04) | 0.50 | 0.19 | 327 |
| market | 3m | post_2009 | 0.80 (1.01) | 0.54 | 0.36 | 222 | 0.38 (0.51) | 0.24 | 0.20 | 180 |
| sector | 1m | all | 0.33 (2.94) | 0.18 | 0.23 | 143 | 0.18 (1.88) | 0.12 | 0.09 | 190 |
| sector | 1m | pre_2009 | 0.45 (1.78) | 0.28 | 0.23 | 196 | 0.32 (1.53) | 0.25 | 0.10 | 310 |
| sector | 1m | post_2009 | 0.25 (1.04) | 0.09 | 0.22 | 114 | 0.08 (0.38) | 0.02 | 0.09 | 79 |
| sector | 3m | all | 1.03 (2.79) | 0.77 | 0.37 | 278 | 0.56 (1.77) | 0.42 | 0.21 | 257 |
| sector | 3m | pre_2009 | 1.51 (2.10) | 1.25 | 0.37 | 408 | 0.91 (1.56) | 0.77 | 0.21 | 423 |
| sector | 3m | post_2009 | 0.64 (0.92) | 0.38 | 0.37 | 173 | 0.29 (0.44) | 0.14 | 0.20 | 135 |

### DE

| ranking | h | period | top gross (t) | top net | top turnover | BE top RT bps | banded gross (t) | banded net | banded buys | BE banded buy bps |
|---|---|---|---|---|---|---|---|---|---|---|
| market | 1m | all | 0.37 (1.49) | 0.31 | 0.21 | 176 | 0.20 (0.90) | 0.17 | 0.08 | 235 |
| market | 1m | pre_2009 | 0.62 (1.86) | 0.55 | 0.23 | 270 | 0.44 (1.60) | 0.42 | 0.09 | 474 |
| market | 1m | post_2009 | 0.24 (0.69) | 0.18 | 0.20 | 120 | 0.06 (0.21) | 0.04 | 0.08 | 60 |
| market | 3m | all | 1.10 (1.63) | 0.99 | 0.37 | 297 | 0.56 (0.89) | 0.51 | 0.20 | 265 |
| market | 3m | pre_2009 | 1.91 (1.77) | 1.79 | 0.39 | 490 | 1.36 (1.42) | 1.30 | 0.22 | 603 |
| market | 3m | post_2009 | 0.66 (0.64) | 0.56 | 0.36 | 183 | 0.13 (0.14) | 0.07 | 0.19 | 53 |
| sector | 1m | all | 0.17 (0.72) | 0.10 | 0.22 | 77 | 0.07 (0.36) | 0.05 | 0.09 | 63 |
| sector | 1m | pre_2009 | 0.47 (1.80) | 0.40 | 0.24 | 196 | 0.34 (1.63) | 0.31 | 0.10 | 325 |
| sector | 1m | post_2009 | 0.02 (0.06) | -0.05 | 0.22 | 9 | -0.07 (-0.23) | -0.09 | 0.09 | -93 |
| sector | 3m | all | 0.63 (0.88) | 0.52 | 0.38 | 166 | 0.30 (0.47) | 0.23 | 0.21 | 128 |
| sector | 3m | pre_2009 | 1.42 (1.83) | 1.30 | 0.40 | 355 | 1.20 (1.97) | 1.14 | 0.22 | 530 |
| sector | 3m | post_2009 | 0.22 (0.21) | 0.11 | 0.37 | 59 | -0.18 (-0.20) | -0.24 | 0.20 | -105 |

## Verdict

- **Mostly no. The only rows that survive costs at a meaningful margin are sector-ranked.** Market-ranked reversal does not survive in either country: GB market
  1m top net is -0.31% (BE 28 bps round trip against 70 assumed) and DE market 1m top net is -0.07% (BE 21 bps against 30), with gross t of 1.47 and 0.88.
  Its gross IC is also weaker than the sector-ranked IC (GB 0.018 against 0.032), so the family-wise survivor does not translate into a market-wide trade.
- **GB, sector ranking, 3 months, plain or banded, is the best case and it survives on the point estimate.** Top net is 0.13% per 3 months (gross 0.63%, t 2.92, BE 89 bps round trip
  against 70) and banded net 0.27% (gross 0.61%, banded t 3.39, BE 114 bps on the buy against 60), in both periods (banded net 0.30 pre-2009, 0.25 post-2009). The gross t is **exploratory, not at tier** (the `\*` bar is an EWC t of about 3.4 to 4.09 here),
  and the margin over costs is thin: about 19 bps of extra round-trip cost for the plain portfolio (break-even 89 against 70), or 54 bps of extra buy cost for the banded one (114 against 60), or a smaller edge, removes it. This is a 0.1 to 0.3% per quarter edge over the universe mean.
- **GB, sector ranking, 1 month (the tiered signal): breaks even after the band, not before.** Whole-window top gross is 0.44% (t 3.33, unmarked), net -0.06%; banded net is 0.01% (BE 62 bps on the buy against 60). Post-2009 it is negative either way (top -0.15%, banded -0.08%), pre-2009 it is
  positive (top 0.05%, banded 0.12%). The family-wise survivor is the IC (0.032, `\*\*`) and the spread (0.78%, `\*`), which a long-only buyer of the top quartile only partly captures: top excess is 0.44% against a long-short spread of 0.78%.
- **DE: nothing survives where it can be trusted.** The one large net figure is sector-ranked 1m pre-2009 (top net 0.91%, t 2.90, BE 156 bps), but post-2009 the same row is -0.36% net with negative gross, so the
  whole-window figure is 0.10% (top) and 0.15% (banded), with t 1.44 and 1.62. DE market-ranked banded rows are positive in the whole window (0.34% at 1m, banded t 1.46) with banded gross 0.49% against plain top gross 0.15% (t 0.88); neither is distinguishable from zero.
- **The band helps reversal here, unlike momentum (signal-lab-gb-costs.md).** It cuts buys from about 0.72 to 0.50 and, in the cheaper-cost DE market, mostly leaves gross intact or higher; in GB sector 1m it lifts net from -0.06% to 0.01%, and at 3m from 0.13% to 0.27%. It does not turn a market-ranked row positive in GB.
- **Horizon:** 1m carries the tiered IC but loses it to costs in GB post-2009; 3m is better net because turnover per unit of edge is lower, but the gross t is still exploratory.
- **By period:** the better rows are not uniform. GB sector 3m is positive in both periods; GB sector 1m and DE sector 1m flip sign (pre-2009 positive, post-2009 negative in DE, post-2009 negative net in GB).
- Against `mom_12_1` the reversal turnover is about 2 to 3.4 times higher (0.72 against 0.21 to 0.37) and its net edge is smaller (reference top net 0.1 to 1.0% per horizon in the whole-window rows, at gross t 0.2 to 3.1 across rows; the pre-2009 rows reach 1.25% (GB sector 3m) and 1.79% (DE market 3m), on turnover 0.21 to 0.37). A long-only reversal portfolio is the weaker costed candidate in both countries.
- **Answer:** a long-only sector-ranked reversal portfolio in GB, 3-month horizon, with the 0.5 band, survives costs on the point estimate (net 0.27% per quarter, gross t exploratory); it does not survive at the 1-month horizon after 2009, in market ranking, or in DE after 2009.

## Limits

- Survivorship bias (current listings only; research/signal-lab-survivorship.md). Direction for a reversal signal is not known from this study: dropped losers sit in the bottom quartile of `rev_1m`, the names this portfolio buys, so the bias can go either way.
- **Bid-ask bounce (open question).** The signal and the forward return use close prices. A close at the bid after a sell-off and at the ask after a rally inflates one-month reversal and the 1m forward return alike, and a portfolio paying the spread does not earn it.
  How much of the 1m figures is bounce is not measured here, and no number is guessed. A test would rerun the lab on a one-day-skipped signal (formation on the close one day after the signal date) or on mid prices where a provider has them.
- The excess is against the equal-weight universe, which is treated as free to hold (see signal-lab-gb-costs.md, Limits). A real alternative is a tradable index fund.
- Banded sells are implied from the banded net and are within 0.02 of buys in every row, so using sells = buys for the banded break-even changes it by at most 1 bps (the lab's banded net itself uses the actual sells). One constant spread is used for every name. Small, low-ADV names cost more, and reversal names (recent losers) are likely to have wider spreads than average.
- AIM names are exempt from stamp duty but the lab cannot tell them apart (signal-lab-gb-costs.md, AIM caveat), so GB buy costs may be overstated.
- Net t-statistics are not separate; the tiers are for the gross mean, and banded t is outside the family.
