# M10 demo gate: peer ranking on the shared store (TASK-172)

Measurements from the M10 demo run of 2026-12-10. No design rules here; the rules are in
`documentation/design/finance/lenses.md` (Peer ranking, M10). Survivorship caveat at the end.

## Commands, store, run ids

- Store: the main checkout's `/Users/guy/projects/alpha-nodes/.lensgraph` (workflow.md: large fetches go to main's store).
- Prices extended to 2026-12-10: `uv run alpha-nodes lab runs/m9_lab.yaml --store <main>/.lensgraph` (online, 7 min 18 s), then
  `uv run alpha-nodes campaign runs/m8_demo.yaml --store <main>/.lensgraph` (online).
- Campaign `campaign-ae2b67cb3567`, snapshot `94ca0e9c6f48`, 30 runs, from `20261210T095356-281e78` (first batch; its
  `peer_distribution` ran the fetch, 48.3 s) onward. Stop reason `quotas_met`, 40 evaluated, 11 accepted, LLM cost $0.05, wall time 3 min 7 s.
- Two offline attempts and an aborted online one came first and are not the demo: see "Problems met on the way".

## Peer sets (effective date 2026-12-10, screen GB, DE, NL, AT, ig_uk_share_dealing, mcap >= 3e8 USD, ADV >= 1e6 USD)

| Group | Symbols in group | Peers with `mom_12_1` (candidate excluded) |
|---|---|---|
| GB | 343 | 339 |
| DE | 191 | 182 |
| NL | 53 | 51 |
| AT | 19 | 18 (below `min_peers` 30: pool fallback) |
| pool | 606 | 593 |

607 screen members, 2 excluded (`no prices`), no fetch errors. The 40 evaluated candidates' `momentum_rank`:
26 GB, 6 DE, 4 NL, 3 pool fallbacks (all AT, `AT has 18 peers, below 30`), 1 unranked (`I1V.DE`, `no value: short history`).
Quartiles: Q1 5, Q2 12, Q3 12, Q4 10.

## The dossier claim

`HFG.L` (Hilton Food Group, GB): `price_behaviour` claim `12-1 momentum: 93rd percentile (Q4) of 339 GB peers`, citing
`momentum_rank.quartile`, `.percentile`, `.peer_count`, `.peer_set`, `momentum.total_return` and `price_chart`. Stance +1, conviction low.
The company page shows the same numbers on the Price tab (screenshots below): momentum percentile 92.6%, quartile 4, count 339, set GB,
fallback False, and the risk profile: volatility percentile 29.5%, drawdown percentile 77.6%, level `high`, peer count 339, peer set GB.

## Hand checks (AC2)

Recomputed from the stored `peer_distribution` output  of the first run, as `(count of peers with a lower value) / (peers with a value, candidate excluded)`:

| Candidate | Group | 12-1 value | Lower than it | Peers | By hand | Stored `momentum_rank` |
|---|---|---|---|---|---|---|
| HFG.L | GB | +61.14% | 314 | 339 | 0.92625 | 0.92625 (Q4) |
| EUZ.DE | DE | -7.84% | 56 | 182 | 0.30769 | 0.30769 (Q2) |
| RBI.VI | pool (AT fallback, 18 AT peers) | +77.32% | 564 | 593 | 0.95110 | 0.95110 (Q4) |

All three match to the last digit. The script (not committed) was:

```python
g = dist.groups[key]; i = g.symbols.index(sym); v = g.values["mom_12_1"][i]
others = [x for s, x in zip(g.symbols, g.values["mom_12_1"]) if s != sym and x is not None]
print(sum(x < v for x in others) / len(others))
```

## Comparison with the lab (AC3)

The lab (`runs/m9_lab.yaml`, offline, GB market) loads 344 symbols; 340 have a 12-1 value at 2026-11-30, the latest month-end. The demo's GB
group has 343 symbols, 340 with a value. The overlap is 340 of 340 both ways: the screen and the lab universe are the same names
(the lab screens GB with the same venue filter, floors and broker as the demo).

- The lab's own formation grid stops at 2026-10-30 (its last month-end with a forward return), so the lab's grid was extended to
  2026-11-30 for this check (same `compute_signal`, same panel).
- Demo (as-of 2026-12-10, last bar 2026-12-09) against lab (2026-11-30), 340 names: median absolute percentile difference 0.038, mean 0.057,
  max 0.398, Spearman 0.956. The difference is the ten-day shift of the date, not the universe. Examples (demo / lab): HFG.L 0.926 / 0.873,
  NFG.L 0.431 / 0.534, HWDN.L 0.348 / 0.263, RICA.L 0.268 / 0.298, ITRK.L 0.773 / 0.711, CCC.L 0.920 / 0.926, SBRE.L 0.906 / 0.856.
- Same date: the lens-path rule (`field_value` on the stored prices cut at 2026-11-30, then `peer_percentile`) against the lab at 2026-11-30 gives
  a maximum absolute difference of 0.0 over the 340 names.
- Against the lab's last grid date (2026-10-30) the difference is larger (median 0.086, Spearman 0.787), as expected for six weeks.

## Company page check (AC1, browser)

Headless Chromium against `alpha-nodes serve --store <main>/.lensgraph` (read-only), Price tab and the Verdicts tab. Screenshots in
`documentation/research/m10-demo-screenshots/`: `HFG.L-price.png`, `HFG.L-verdicts.png` (the claim), `EUZ.DE-price.png`, `RBI.VI-price.png` (pool fallback).
The momentum rank and risk profile facts show on the Price tab with the glossary underline on each label.

## Problems met on the way (fixed in TASK-172)

1. The first `--offline` run memoised a `peer_distribution` with every peer excluded (prices were stored only up to an earlier date, so the 2026-12-10 window was a gap)
   and a later online run reused it silently. Fixed: the memo salt carries the store's `offline` state. The two bad memo rows were deleted from the store by hand before the fix.
2. The online run aborted every time with `yfinance: 5 entities in a row ended in error` on delisted DE symbols (`$AMV0.DE`, `0QF.DE`, ...): a known symbol with no bars in a range
   with sessions was `error`, never stored, so each run hit the same streak. Fixed: that case is `empty`, cached for the prices `empty_ttl` (a week).

## Delisted-symbol streaks (empty breaker)

After the fix, delisted symbols answer `empty` and the yfinance empty breaker is 20 distinct symbols in a row. On the shared store after the demo: 24 of
the 607 screen members hold a prices `empty`, 14 of the 191 DE members. In the sorted symbol order the longest consecutive run of empties is 3 overall
and 2 within DE (`1ANT.DE`, `1AST.DE`, `1SXP.DE`, `AMV0.DE`, `BW9.DE`, `IOS.DE`, ... are separated by live names), so the demo is far from the breaker. Fetch
completion order is not exactly sorted order (concurrency 4), so this is an estimate. A 20+ streak would abort the run with nothing cached
(design/finance/providers.md).

## Survivorship caveat

The peer screen lists today's securities only. Delisted peers are absent, so the distribution is survivors-only, and a candidate's momentum
percentile is measured against peers that survived (research/signal-lab-survivorship.md). The dossier claim does not say so.
