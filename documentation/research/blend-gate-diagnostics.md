# Blend diagnostics: does the `quality_value` gate or the evidence floor undo the value-momentum blend? (TASK-287)

**Date:** 2026-12-20. **Question:** `signal_scores` blends `mom_12_1`, `roic_pretax_mean`, `earnings_yield` (plus `season_1y` in GB) by IC weight, a soft blend that suits anti-correlated signals. Two later steps could turn it into an AND filter: the `quality_value` gate (`reject_at_or_below: 1`, `runs/mvp_live.yaml`) and the averaging `evidence_floor` (`min_direction` 0.3, `min_evidence_share` 0.45) over the `momentum_context` and `quality_value` stances. A third question: the live blend uses `weighting: ic`, which treats the signals as nearly uncorrelated; how correlated are our own ranks on the live cross-section? **Scope:** measurement only, read from stored campaigns. No code, config or design doc changed, no LLM call, no network. **Use case:** the long-only account of `runs/mvp_live.yaml`. Code paths: `lensgraph/campaign/policies.py` (`LensGate`, `EvidenceFloor`), `lensgraph/aggregate.py` (`ShrunkMeanAggregator`), `alpha_nodes/nodes/signal_scores.py`, `kernels/portfolio.py` (`blend_coefficients`, `ridge_coefficients`). Design: design/finance/portfolio.md (Signal scores), design/core/verdicts.md (Aggregation), design/finance/universe.md.

## 1. Verdict

1. **The gate does not select against expensive momentum.** Among the 532 candidates that reached stage 2 of `campaign-63cadca9b6cd`, names in the top momentum quintile with an earnings-yield rank below 0.4 passed the gate 9 of 59 times (15 %) against 56 of 381 (15 %) for the rest (odds ratio 1.04, Fisher p 0.85). The 12-14 repeat run gives 10 of 49 against 53 of 370 (odds ratio 1.53, p 0.29, the wrong way for the worry). The pass rate is 7 to 20 % in every earnings-yield quintile and 12 to 16 % in every momentum quintile except the lowest (2 %, n = 49).
2. **What the gate does select on is profitability and data.** Pass rate by `roic_pretax_mean` rank quintile runs 0 %, 0 %, 5 %, 17 %, 39 % (Q1 to Q5); the stance correlates 0.63 with the ROIC rank, 0.13 with the momentum rank, 0.17 with the earnings-yield rank. Names with no earnings-yield rank (88, 17 %) pass 2 times in 88, mostly because `quality_value` abstains (62 of them; 65 are not in the fundamentals distribution at all). The gate passers' mean ROIC rank is 0.84 against 0.57 for the drawn set, while their mean momentum rank (0.62 against 0.61) and earnings-yield rank (0.55 against 0.52) are unchanged. So the gate leaves the momentum and value tilts as the draw left them and adds a hard profitability cut on top of the blend's soft ROIC leg.
3. **The floor does nothing once the gate has run.** It rejected 1 of 68 gate passers (`AMC.L`, evidence share 0.34 because `momentum_context` returned no stance; direction was fine) and 0 of 65 in the repeat. Every gate passer has `quality_value` at +2, which keeps the panel direction at 0.75 or above even when `momentum_context` says -1 (19 of the 68), against a floor of 0.3. The floor is an AND filter on opposite-signed lenses (section 4), but the gate already removed every case where it would bite: with the gate off, the floor alone would reject 60 of the 62 names with momentum positive and `quality_value` negative, and the 32 names with momentum negative and `quality_value` +1 (section 4.2).
4. **Our own ranks are nearly uncorrelated, so `weighting: ic` fits.** Spearman correlations between signal ranks per market are between -0.28 and +0.38 (section 5); the TASK-272 factor-level -0.6 does not show up in sector-relative stock ranks, and ROIC against earnings yield is slightly positive (0.06 to 0.27). A correlation-aware (ridge) blend with the same evidence moves at most 3 of the top 20 per market (section 5.3). The blend is dominated by momentum, not undone: the composite's rank correlation with the momentum rank is 0.70 to 0.91 per market, with the earnings-yield rank -0.04 to 0.46 (AT -0.04, DE 0.10, US 0.19, GB 0.23, NL 0.46).

Proposed follow-ups are in section 6.

## 2. Method and sources

- **Campaigns.** The two stored live-config campaigns with the most evaluated candidates, both with the gate at `reject_at_or_below: 1`: `campaign-63cadca9b6cd` (2026-12-15, 532 candidates through stage 2, 68 gate passes, 67 accepted by the floor; the primary) and `campaign-9b692f76a07c` (2026-12-14, 501 through stage 2, 65 passes; the repeat). They share most names and the same lens prompts, so the repeat is a re-run, not an independent sample. Earlier campaigns used gates at -1 or 0 and at most 130 candidates.
- **Where numbers come from.** The run index (Postgres `lensgraph_index` on the main checkout's server, read-only): `campaign_runs`, `node_results`, `campaign_decisions`; blobs from the main checkout's `.lensgraph/blobs`. Stage-2 `dossier` outputs give both lens verdicts, the aggregator's `direction` and `evidence_share`; `campaign_decisions` gives the gate and floor outcomes as made; the draw run's `signal_scores` output gives the percentile ranks, composite, `weights_used` and evidence. The per-candidate ranks are the ones the draw saw (`signal_scores` percentiles: price signals within the listing country, fundamentals within sector in region, pool or screen as fallback).
- **Sample.** Candidates are drawn by quota in stratum order of composite score, so the 532 are not a random sample of the screen: their mean ranks are 0.61 (momentum), 0.52 (earnings yield), 0.57 (ROIC) rather than 0.5. Rank quintiles below are on the percentile value (Q1 is 0 to below 0.2, Q5 is 0.8 to 1; "none" = no rank; the script cuts with `pd.cut(..., right=False)` and the expensive-momentum test uses the same edges).
- **Correlations** use the whole cross-section of the draw run's `signal_scores` (1,050 symbols: 1,048 in the five listed markets, plus 2 in market `unknown`, names that are only in the fundamentals distribution and so have no listing country; they are left out of the tables), per market, Spearman on pairwise-complete percentile pairs (n in the tables). The top-20 overlap compares the 20 highest composites in a market with the 20 highest ranks of each signal (ties broken by symbol order).
- **Script:** section 8, run from the repo root as `LENSGRAPH_INDEX_DSN=<run-index DSN> BLOB_ROOT=<store>/blobs uv run --with tabulate python diag.py campaign-63cadca9b6cd campaign-9b692f76a07c`. It lives outside the repo.

## 3. The gate (AC 1)

Stage-2 stance of `quality_value` against the gate (`campaign-63cadca9b6cd`, 532 candidates):

| gate outcome | -2 | -1 | 0 | +1 | +2 | abstained |
|---|---|---|---|---|---|---|
| reject | 44 | 126 | 83 | 147 | 0 | 64 |
| pass | 0 | 0 | 0 | 0 | 68 | 0 |

The gate is "stance +2, not abstained". Pass rate by rank quintile (counts are candidates; "passed" is out of "n"):

| `mom_12_1` rank | n | passed | pass rate |
|---|---|---|---|
| Q1 | 49 | 1 | 2 % |
| Q2 | 79 | 13 | 16 % |
| Q3 | 118 | 17 | 14 % |
| Q4 | 120 | 15 | 12 % |
| Q5 | 161 | 21 | 13 % |
| none | 5 | 1 | 20 % |

| `earnings_yield` rank | n | passed | pass rate |
|---|---|---|---|
| Q1 (dearest) | 75 | 5 | 7 % |
| Q2 | 93 | 19 | 20 % |
| Q3 | 87 | 11 | 13 % |
| Q4 | 90 | 17 | 19 % |
| Q5 (cheapest) | 99 | 14 | 14 % |
| none | 88 | 2 | 2 % |

| `roic_pretax_mean` rank (context) | n | passed | pass rate |
|---|---|---|---|
| Q1 | 62 | 0 | 0 % |
| Q2 | 69 | 0 | 0 % |
| Q3 | 81 | 4 | 5 % |
| Q4 | 98 | 17 | 17 % |
| Q5 | 119 | 46 | 39 % |
| none | 103 | 1 | 1 % |

Momentum quintile by earnings-yield quintile, passed / n (empty cells are small):

| mom \ EY | Q1 | Q2 | Q3 | Q4 | Q5 | none |
|---|---|---|---|---|---|---|
| Q1 | 0/11 | 0/5 | 0/5 | 1/9 | 0/16 | 0/3 |
| Q2 | 0/7 | 3/16 | 3/13 | 2/18 | 5/22 | 0/3 |
| Q3 | 2/15 | 5/19 | 3/17 | 4/20 | 3/23 | 0/24 |
| Q4 | 1/16 | 4/19 | 4/21 | 3/16 | 2/17 | 1/31 |
| Q5 | 2/25 | 7/34 | 1/30 | 6/26 | 4/20 | 1/26 |

**Test.** "High momentum and expensive" (momentum rank at least 0.8 and earnings-yield rank below 0.4) against all other names with both ranks:

| | passed | rejected | rate |
|---|---|---|---|
| high momentum, expensive (n = 59) | 9 | 50 | 15 % |
| rest (n = 381) | 56 | 325 | 15 % |

Odds ratio 1.04, Fisher exact p = 0.85. With the stricter cut (earnings-yield rank below 0.2): 2 of 25 against 63 of 415, odds ratio 0.49, p = 0.56 (small n, no evidence either way). Repeat run `campaign-9b692f76a07c` (below 0.4): 10 of 49 against 53 of 370, odds ratio 1.53, p = 0.29; below 0.2: 4 of 21 against 59 of 398, p = 0.54. The repeat's quintile tables match the primary within a few names (momentum Q1 0 of 48, ROIC Q5 46 of 115, earnings-yield none 2 of 79).

Stance correlations (Spearman, ok stances, pairwise-complete): with the momentum rank 0.13 (n = 464), the earnings-yield rank 0.17 (n = 442), the ROIC rank 0.63 (n = 428); repeat 0.19, 0.16, 0.62. `quality_value` leans toward cheap and toward momentum slightly, not away from them.

Rejection reasons (532): 400 stance at or below +1, 64 abstained, 68 pass. By market, passes: US 30 of 184, GB 21 of 180, DE 12 of 113, NL 3 of 39, AT 2 of 15, `unknown` 0 of 1 (a candidate with no listing country in the price distribution), 532 in all.

## 4. The floor (AC 2)

The aggregator's `direction` is the weight-and-conviction-weighted mean of the ok stances (`ShrunkMeanAggregator`); the floor rejects below 0.3. In the primary run the weights read `momentum_context` 0.5 and `quality_value` 0.7 at the conviction shown for the first candidate (they move with conviction).

### 4.1 Gate passers (68)

By sign of the two stances (`quality_value` is +2 for every passer, so only the momentum sign varies), with how far apart the stances sit (absolute difference of the integer stances):

| pattern (momentum / `quality_value`) | n | floor rejects | mean stance gap |
|---|---|---|---|
| + / + | 36 | 0 | 0.89 |
| 0 / + | 12 | 0 | 2.00 |
| - / + | 19 | 0 | 3.00 |
| no momentum stance / + | 1 | 1 (evidence share 0.34 < 0.45) | n/a |

By gap: gap 0: 4 names, 1: 32, 2: 12, 3: 19; none rejected on direction. Direction for passers by momentum stance: momentum -1 gives 0.75 to 0.95, 0 gives 1.17 to 1.30, +1 gives 1.48 to 1.65, +2 gives 2.00; minimum 0.75, median 1.55. The repeat run: 39 / 12 / 14 names for + / 0 / -, no floor rejects.

### 4.2 What the floor would do without the gate (all 532 stage-2 names)

"Floor alone rejects" applies every `EvidenceFloor` condition to the stage-2 dossier: `direction` below 0.3, `evidence_share` below 0.45, no ok verdict, and any `veto` flag (`reject_on_veto` is on; the live config sets no `reject_on_codes`). No stage-2 dossier here carries a veto flag, so the flag condition changes no count.

| pattern (momentum / `quality_value`) | n | gate rejects | floor alone rejects | mean gap |
|---|---|---|---|---|
| + / + | 120 | 84 | 0 | 0.28 |
| + / 0 | 33 | 33 | 0 | 1.09 |
| + / - | 62 | 62 | 60 | 2.34 |
| + / abstained | 50 | 50 | 50 | n/a |
| 0 / + | 42 | 30 | 0 | 1.29 |
| 0 / 0 | 19 | 19 | 19 | 0.00 |
| 0 / - | 37 | 37 | 37 | 1.22 |
| - / + | 51 | 32 | 32 | 2.37 |
| - / 0 | 30 | 30 | 30 | 1.00 |
| - / - | 70 | 70 | 70 | 0.29 |
| other (momentum or `quality_value` without a stance) | 18 | 17 | 18 | n/a |

The `- / +` row is the one that matters: 19 of its 51 names have `quality_value` +2 (direction 0.75 or above, pass); the other 32 have +1 (direction about 0.17, reject), all of which the gate had already rejected. So the floor is the AND filter the task suspected, for opposite-signed lenses at low `quality_value` conviction, but it only acts where the gate already acts. The floor adds no rejection among the 532 beyond one evidence-share case. Funnel (primary): gate pass and floor pass 67, gate pass and floor reject 1, gate reject and floor pass 149, both reject 315. The 149 are what a loosened gate would let through: 114 with `quality_value` +1, 33 at 0, 2 at -1 (none with momentum -1, because that pattern fails the floor at `quality_value` +1). Repeat: 65 / 0 / 150 / 286.

## 5. Correlations and top-20 overlap (AC 3)

Draw-run `signal_scores` of `campaign-63cadca9b6cd` (the 2026-12-15 campaign). Spearman of signal ranks per market (pairwise-complete n in brackets). `season_1y` enters in GB only.

| market (symbols) | mom-ROIC | mom-EY | ROIC-EY | mom-season (GB) | season-ROIC | season-EY |
|---|---|---|---|---|---|---|
| GB (331) | -0.04 (254) | -0.19 (290) | 0.20 (249) | 0.31 (329) | -0.06 (254) | -0.08 (290) |
| DE (149) | -0.03 (131) | -0.24 (137) | 0.13 (134) | | | |
| US (500) | 0.07 (425) | -0.15 (407) | 0.27 (395) | | | |
| NL (49) | -0.02 (40) | 0.04 (42) | 0.06 (41) | | | |
| AT (19) | 0.38 (14) | -0.28 (14) | 0.06 (14) | | | |

The count of ranked names differs by signal (ROIC and earnings yield need fundamentals; the fundamentals ranks are sector-relative within region, the price ranks are within the listing country). The pairs of interest are small: momentum against earnings yield is -0.15 to -0.28 in GB, DE, US and AT, and +0.04 in NL; nothing is near the -0.6 of TASK-272's factor-level value-profitability and -0.2 to -0.6 value-momentum figures, which are correlations of long-short factor returns, not of stock ranks inside sector and country groups.

### 5.1 Blend weights in force (`weights_used`, pooled 0.5)

| market | `mom_12_1` | `season_1y` | `roic_pretax_mean` | `earnings_yield` |
|---|---|---|---|---|
| GB | 0.022 | 0.020 | 0.013 | 0.013 |
| DE | 0.023 | 0 | 0.008 | 0.008 |
| NL | 0.023 | 0 | 0.013 | 0.013 |
| AT | 0.023 | 0 | 0.013 | 0.013 |
| US | 0.014 | 0 | 0.005 | 0.005 |

Momentum carries 47 % of the coefficient mass in NL and AT, 59 % in DE, 58 % in US and 32 % in GB (where `season_1y` adds 29 %); ROIC and earnings yield each carry 19 to 27 %.

### 5.2 Blend against each single signal

Top-20 overlap (names in both top 20s; for a market under 20 names the top-k is the whole market) and rank correlation of the composite with each signal. Overlap expected by chance is 20 x 20 / n.

| market (n) | by chance | momentum | season | ROIC | earnings yield |
|---|---|---|---|---|---|
| GB (331) | 1.2 | 8 of 20 (rho 0.70) | 5 (0.69) | 3 (0.36) | 3 (0.23) |
| DE (149) | 2.7 | 9 (0.90) | | 2 (0.29) | 3 (0.10) |
| US (500) | 0.8 | 7 (0.91) | | 3 (0.40) | 4 (0.19) |
| NL (49) | 8.2 | 18 (0.84) | | 9 (0.38) | 9 (0.46) |
| AT (19) | 19.0 | 19 of 19 (0.84) | | 14 (0.66) | 14 (-0.04) |

The blend is momentum-led: 7 to 9 of its top 20 are also in the momentum top 20 in GB, DE and US. Its overlap with the ROIC and earnings-yield top 20s is 2 to 4 names in those markets (0.8 to 2.7 by chance), so it takes a few names from each of the other legs rather than their intersection.

### 5.3 Would a correlation-aware blend differ?

A sketch, not the backtest estimator: the ridge coefficients (`ridge_coefficients`, lambda 1) from each market's current cross-sectional Spearman matrix and the raw evidence IC rows (no pooling, shrink or prior cap), top-20 overlap with the live composite:

| market | ridge shares (mom / season / ROIC / EY) | live shares | top-20 overlap with live |
|---|---|---|---|
| GB | 0.35 / 0.27 / 0.18 / 0.21 | 0.32 / 0.29 / 0.19 / 0.19 | 19 of 20 |
| DE | 0.50 / n/a / 0.22 / 0.28 | 0.59 / n/a / 0.20 / 0.20 | 17 of 20 |
| US | 0.53 / n/a / 0.20 / 0.27 | 0.58 / n/a / 0.21 / 0.21 | 18 of 20 |
| NL | 0.51 / n/a / 0.25 / 0.24 | 0.47 / n/a / 0.27 / 0.27 | 19 of 20 |

AT (19 names) is left out. Ridge moves a few points of weight toward earnings yield in GB, DE and US (its negative correlation with momentum raises its regression weight) and changes 1 to 3 names of 20. With these correlations the difference between the IC blend and a regression blend is below the noise of the IC priors themselves (`roic_pretax_mean` and `earnings_yield` evidence is `prior`, and the earnings-yield prior is copied from ROIC's; value-signals.md). Live `signal_scores` rejects `weighting: ridge` (no score history to estimate `R` from), and this sketch used a single cross-section.

## 6. Does the gate or the floor undo the blend? Proposed follow-ups

**No for the question as asked.** The gate does not drop expensive momentum names more than the rest, and the floor is inactive behind it. What does affect the blend, and was not asked:

1. **The gate is a profitability filter on top of a blend that already has a profitability leg.** It passes 13 % of the drawn names and those have a mean ROIC rank of 0.84. The blend's ROIC share of about 19 to 27 % is applied again as a hard cut. Whether that double use is wanted is a policy question for the user; the audit (quality-value-claims-audit.md, Gate distillation) shows the gate is close to a rule (`roic_pretax_min` >= 15 % and `roe_min` >= 12 %, kappa 0.70).
2. **The gate removes names the blend cannot rank, but not all for the same reason.** 88 of 532 drawn names (17 %) have no earnings-yield rank and 2 pass; most are not in the fundamentals distribution (no sector), which the draw treats as a neutral 0 on the ROIC and earnings-yield legs and the gate then drops. That is the guard-rail working, not a bug, but it means the live book is limited to names with fundamentals.
3. **If the gate is ever loosened to +1 or above, the floor becomes the binding AND filter** for opposite-signed lenses (momentum -1 with `quality_value` +1 gives direction 0.17). Any such change should decide the floor at the same time (a lower `min_direction`, or evidence that mixed-signal names are worse).

Candidate tasks for the user to approve (none created here):

| # | Title | Why | Files |
|---|---|---|---|
| A | Backtest arm: IC blend with the ROIC leg dropped or halved, against the live blend, with a deterministic ROIC-and-ROE rule standing in for the gate | tests whether the ROIC weight in the draw is redundant behind the gate (follow-up 1 above) | `backtest` arms, `runs/` config; design/finance/portfolio.md |
| B | Decide whether a deterministic ROIC-and-ROE rule can replace or pre-screen the `quality_value` gate | kappa 0.70 in the audit; this note shows the gate's pass rate is explained by the ROIC rank (0 % to 39 %) | `quality_value`, `lens_gate`, `NodePolicy` stage; design/finance/universe.md |
| C | Repeat this measurement after the next two live campaigns and after any change to the gate or the evidence priors | the two campaigns here are near repeats; the floor result is conditional on the gate at +1 | this note's script |
| D | Correlation-aware live blend: not now | the ridge sketch changes at most 3 names of 20 and the earnings-yield and ROIC ICs are priors; revisit once measured ICs exist (value-signals.md M18 tasks) | `SignalScoresNode`, `ridge_coefficients` |

## 7. Limits

- Two near-identical campaigns on one date pair; the p-values are for a sample drawn by composite rank, not random names.
- The gate effect is measured on stance (LLM judgement, run-to-run kappa 0.91 on pass/fail in the audit), so a repeat run would move individual names, not the quintile rates.
- `earnings_yield` and `roic_pretax_mean` ranks are within sector and region; the "expensive" cut is expensive within the sector, not against the market. A sector-neutral value view will under-reject expensive sectors.
- Ties in the top-20 comparison are broken by symbol order; ranks tie on groups of equal values.
- The ridge sketch is one cross-section, in sample, with raw prior IC.

## 8. Script

```python
"""TASK-287 blend diagnostics: gate, floor and signal-rank correlations from stored campaigns (read-only).

Usage: LENSGRAPH_INDEX_DSN=postgresql://USER:PASS@HOST:PORT/lensgraph_index BLOB_ROOT=<store>/blobs
       uv run --with tabulate python diag.py CAMPAIGN_ID [CAMPAIGN_ID ...]   (the first id also gets the correlations)
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg
from scipy.stats import fisher_exact, spearmanr

from alpha_nodes.kernels.portfolio import blend_coefficients, ridge_coefficients, unit_score, composite
from lensgraph.store.files import FileBlobStore

BLOBS = Path(os.environ["BLOB_ROOT"])  # the store root's blobs directory, e.g. <store>/blobs
DSN = os.environ["LENSGRAPH_INDEX_DSN"]  # libpq DSN of the run-index database
MIN_DIR, MIN_SHARE = 0.3, 0.45
bs = FileBlobStore(BLOBS)
conn = psycopg.connect(DSN)
pd.set_option("display.width", 200)


def md(df: pd.DataFrame, index=True) -> str:
    return df.to_markdown(index=index, floatfmt=".2f")


def load(cid: str):
    rows = conn.execute(
        "select r.stage, n.node, n.candidate, n.output_hash from campaign_runs r join node_results n using(run_id)"
        " where r.campaign_id=%s and n.node in ('dossier','signal_scores') and n.status='ok'", (cid,)).fetchall()
    ss = bs.get(next(r[3] for r in rows if r[1] == "signal_scores"))
    dec = pd.DataFrame(conn.execute(
        "select candidate, stage, outcome, reason from campaign_decisions where campaign_id=%s", (cid,)).fetchall(),
        columns=["candidate", "stage", "outcome", "reason"])
    doss = {r[2]: bs.get(r[3]) for r in rows if r[0] == "stage[1]" and r[1] == "dossier"}
    return ss, dec, doss


def quintile(p: pd.Series) -> pd.Series:
    q = pd.cut(p, [0.0, 0.2, 0.4, 0.6, 0.8, 1.0001], right=False, labels=["Q1", "Q2", "Q3", "Q4", "Q5"])
    return q.astype(object).where(p.notna(), "none")


def frame(cid: str) -> pd.DataFrame:
    ss, dec, doss = load(cid)
    pct = pd.DataFrame(ss.percentiles, index=ss.symbols)
    pct["market"] = ss.markets
    rows = []
    g = dec[dec.stage == "stage[1]"].set_index("candidate")
    acc = dec[dec.stage == "acceptance"].set_index("candidate")
    for sym, d in doss.items():
        v = {x.lens: x for x in d.verdicts}
        m, q = v["momentum_context"], v["quality_value"]
        row = dict(symbol=sym, mom_pct=pct["mom_12_1"].get(sym), ey_pct=pct["earnings_yield"].get(sym),
                   roic_pct=pct["roic_pretax_mean"].get(sym), market=pct["market"].get(sym),
                   m_status=m.status, q_status=q.status, m_stance=m.stance, q_stance=q.stance,
                   direction=d.direction, share=d.evidence_share,
                   veto=any(f.severity == "veto" for f in d.flags),
                   gate_reject=g.loc[sym, "outcome"] == "reject", gate_reason=g.loc[sym, "reason"],
                   floor=acc.loc[sym, "outcome"] if sym in acc.index else None,
                   floor_reason=acc.loc[sym, "reason"] if sym in acc.index else None)
        rows.append(row)
    return pd.DataFrame(rows)


def gate_tables(df: pd.DataFrame):
    out = {}
    for col, name in [("mom_pct", "mom_12_1"), ("ey_pct", "earnings_yield"), ("roic_pct", "roic_pretax_mean")]:
        t = df.assign(bin=quintile(df[col])).groupby("bin").agg(n=("symbol", "size"), rejected=("gate_reject", "sum"))
        t["passed"] = t.n - t.rejected
        t["pass_rate"] = t.passed / t.n
        out[name] = t
    cross = df.assign(mb=quintile(df.mom_pct), eb=quintile(df.ey_pct))
    c_n = cross.pivot_table(index="mb", columns="eb", values="symbol", aggfunc="size", fill_value=0)
    c_p = cross.pivot_table(index="mb", columns="eb", values="gate_reject", aggfunc=lambda s: (~s).sum(), fill_value=0)
    return out, c_n, c_p


def exp_test(df, mom_min=0.8, ey_max=0.4):
    a = (df.mom_pct >= mom_min) & (df.ey_pct < ey_max)
    rest = df.ey_pct.notna() & df.mom_pct.notna() & ~a
    t = [[(~df.gate_reject[a]).sum(), df.gate_reject[a].sum()], [(~df.gate_reject[rest]).sum(), df.gate_reject[rest].sum()]]
    odds, p = fisher_exact(t)
    return a.sum(), t, odds, p


def stance_gate(df):
    return pd.crosstab(df.q_stance.fillna(-9).astype(int).astype(str) + np.where(df.q_status != "ok", df.q_status, ""),
                       df.gate_reject.map({True: "reject", False: "pass"}))


def sign(x):
    return "n/a" if pd.isna(x) else ("+" if x > 0 else "-" if x < 0 else "0")


def floor_tables(df):
    d = df.assign(pattern=[f"mom {sign(a)} / qv {sign(b)}" for a, b in zip(df.m_stance, df.q_stance)])
    d["floor_alone"] = ~((d.direction >= MIN_DIR) & (d.share >= MIN_SHARE)) | d.veto  # no ok verdict also rejects
    d["gap"] = (d.m_stance - d.q_stance).abs()
    passed = d[~d.gate_reject]
    t_pass = passed.groupby("pattern").agg(n=("symbol", "size"), floor_rejects=("floor", lambda s: (s == "reject").sum()),
                                           mean_gap=("gap", "mean"))
    t_all = d.groupby("pattern").agg(n=("symbol", "size"), gate_rejects=("gate_reject", "sum"),
                                     floor_alone_rejects=("floor_alone", "sum"), mean_gap=("gap", "mean"))
    gap = passed.groupby("gap").agg(n=("symbol", "size"), floor_rejects=("floor", lambda s: (s == "reject").sum()))
    return t_pass, t_all, gap, passed, d


def corr_tables(ss):
    pct = pd.DataFrame(ss.percentiles, index=ss.symbols)
    pct["market"] = ss.markets
    pct["composite"] = ss.composite
    sigs = [s.signal_id for s in ss.signals]
    ev = {(e.signal_id, e.market): e for e in ss.evidence}
    res = {}
    for mk, g in pct.groupby("market"):
        cols = [c for c in sigs if g[c].notna().sum() >= 10]
        n = len(g)
        R = pd.DataFrame(index=cols, columns=cols, dtype=float)
        N = pd.DataFrame(index=cols, columns=cols, dtype=float)
        for a in cols:
            for b in cols:
                ok = g[a].notna() & g[b].notna()
                N.loc[a, b] = ok.sum()
                R.loc[a, b] = spearmanr(g.loc[ok, a], g.loc[ok, b])[0] if ok.sum() >= 10 else np.nan
        top = {}
        comp = g.composite.dropna().sort_values(ascending=False)
        k = min(20, len(comp))
        ctop = set(comp.index[:k])
        for c in cols:
            s = g[c].dropna().sort_values(ascending=False, kind="stable")
            top[c] = len(ctop & set(s.index[:k]))
        cs = {c: spearmanr(g.loc[g[c].notna() & g.composite.notna(), c], g.loc[g[c].notna() & g.composite.notna(), "composite"])[0] for c in cols}
        res[mk] = dict(cs=cs, n=n, R=R, N=N, top=top, k=k, w=ss.weights_used.get(mk, {}))
    return pct, sigs, ev, res


def ridge_sketch(ss, pct, sigs, ev, res, lam=1.0):
    out = {}
    for mk, r in res.items():
        cols = list(r["R"].columns)
        if len(cols) < 2:
            continue
        ic = np.array([ev[(c, mk)].ic_mean if (c, mk) in ev else np.nan for c in cols])
        adm = np.array([(c, mk) in ev for c in cols])
        R = r["R"].to_numpy()
        b = ridge_coefficients(ic, R, lam, adm)
        g = pct[pct.market == mk]
        z = np.column_stack([unit_score(g[c].to_numpy(dtype=float)) for c in cols])
        comp_r = pd.Series(composite(z, b), index=g.index).dropna().sort_values(ascending=False)
        live = g.composite.dropna().sort_values(ascending=False)
        k = min(20, len(comp_r), len(live))
        out[mk] = dict(cols=cols, ic=ic, b=b, overlap=len(set(comp_r.index[:k]) & set(live.index[:k])), k=k)
    return out


if __name__ == "__main__":
    for cid in sys.argv[1:]:
        print(f"\n######## {cid}")
        df = frame(cid)
        ss, _, _ = load(cid)
        print("n candidates stage 2:", len(df), "gate passes:", int((~df.gate_reject).sum()))
        print(md(stance_gate(df).T))
        gt, c_n, c_p = gate_tables(df)
        for k, t in gt.items():
            print("\n", k); print(md(t))
        print("\ncross n"); print(md(c_n)); print("cross passed"); print(md(c_p))
        print("expensive-momentum test (mom pct>=0.8, ey pct<0.4):", exp_test(df))
        print("expensive-momentum test (mom pct>=0.8, ey pct<0.2):", exp_test(df, 0.8, 0.2))
        ok = df.dropna(subset=["mom_pct", "ey_pct"])
        ok = ok[ok.q_status == "ok"]
        okq = df[df.q_status == "ok"]
        for c in ("mom_pct", "ey_pct", "roic_pct"):
            o = okq.dropna(subset=[c])
            print("spearman qv stance vs", c, round(spearmanr(o.q_stance, o[c])[0], 3), "n", len(o))
        print("mean pct drawn vs passed:"); print(md(pd.DataFrame({"drawn": df[["mom_pct", "ey_pct", "roic_pct"]].mean(), "gate_passed": df[~df.gate_reject][["mom_pct", "ey_pct", "roic_pct"]].mean(), "gate_rejected": df[df.gate_reject][["mom_pct", "ey_pct", "roic_pct"]].mean()})))
        fa = ~((df.direction >= MIN_DIR) & (df.share >= MIN_SHARE)) | df.veto
        print("funnel: gate pass & floor-alone pass", int((~df.gate_reject & ~fa).sum()), "| gate pass & floor-alone reject", int((~df.gate_reject & fa).sum()),
              "| gate reject & floor-alone pass", int((df.gate_reject & ~fa).sum()), "| both reject", int((df.gate_reject & fa).sum()))
        print("gate-reject&floor-pass by qv stance:", df[df.gate_reject & ~fa].q_stance.value_counts().to_dict(), "by mom stance", df[df.gate_reject & ~fa].m_stance.value_counts().to_dict())
        print("market x gate"); print(md(df.groupby("market").agg(n=("symbol", "size"), passed=("gate_reject", lambda s: (~s).sum()))))
        tp, ta, gap, passed, d = floor_tables(df)
        print("\nFLOOR passers by pattern"); print(md(tp)); print(md(gap))
        print("floor reasons:", passed[passed.floor == "reject"][["symbol", "m_stance", "q_stance", "direction", "share", "floor_reason"]].to_string())
        print("\nALL by pattern"); print(md(ta))
        print("passers direction describe:\n", passed.direction.describe())
        print("passers mom stance x direction"); print(md(passed.groupby("m_stance").agg(n=("symbol", "size"), dmin=("direction", "min"), dmax=("direction", "max"))))
        print("all candidates: mom stance x qv stance"); print(md(pd.crosstab(d.m_stance, d.q_stance)))
        print("momentum stance by mom pct quintile"); print(md(pd.crosstab(quintile(d.mom_pct), d.m_stance)))
        if cid == sys.argv[1]:
            pct, sigs, ev, res = corr_tables(ss)
            rs = ridge_sketch(ss, pct, sigs, ev, res)
            for mk, r in res.items():
                print(f"\nMARKET {mk} (n={r['n']}, top-{r['k']})")
                print(md(r["R"])); print(md(r["N"])); print("spearman composite vs signal", {k: round(v, 2) for k, v in r["cs"].items()}); print("top overlap", r["top"], "weights", {k: round(v, 3) for k, v in r["w"].items()})
                if mk in rs:
                    print("ridge sketch", rs[mk]["cols"], rs[mk]["ic"], (rs[mk]["b"] / rs[mk]["b"].sum()).round(3), "overlap", rs[mk]["overlap"], "of", rs[mk]["k"])
```
