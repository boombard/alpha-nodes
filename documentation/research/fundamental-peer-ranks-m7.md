# M15 demo gate: fundamental peer ranks on the M7 screen (TASK-185)

Measurements from the M15 demo run of 2026-12-11. No design rules here; the rules are in
`documentation/design/finance/lenses.md` (Fundamental peer ranking, M15).

## Commands, store, run ids

- Store: the main checkout's `.lensgraph` (workflow.md: large fetches go to main's store; DuckDB store, M14 not landed).
- `uv run alpha-nodes campaign runs/m8_demo.yaml --store <main checkout>/.lensgraph` (online). The fundamentals fetch ran inside the
  first batch's `fundamental_peer_distribution` node; no separate prefetch command was needed, so `operations.md` has no new recipe.
- Campaign `campaign-b1951223d8ab`, snapshot `94ca0e9c6f48`, 8 batches from run `20261211T031702-7711f4`. Stop reason `budget_evaluated`
  (40 evaluated, 9 accepted; the $0.10 budget cap and the 40-candidate cap were reached together), LLM cost $0.10, wall time 8 min 16 s.
- Screen: GB, DE, NL, AT, `ig_uk_share_dealing`, mcap >= 3e8 USD, ADV >= 1e6 USD (the M7 screen, the same as M10). Effective date 2026-12-11.

## Fetch and node timings (AC1)

| Step | Result |
|---|---|
| `fundamental_peer_distribution` node (fetch fundamentals, fetch prices, 552 calc passes) | 331.5 s (`duration_s`, run `20261211T031702-7711f4`) |
| Fundamentals requests | 424 (422 ok, 2 errors), 03:17:08 to 03:22:22, about 0.8 s per request; the other screen members had fundamentals stored inside the 7-day TTL |
| Rate-limit backoff | none seen: no `429` or retry attempt in the attempts log |
| Fetch errors | 1 symbol, `1AST.DE` (`all three yearly statements are empty`), tried twice, excluded |
| Later batches | the node's memo is reused (`cache_hit` true in batch 8's run) |

## Members kept and excluded

Kept in the distribution: 552. Excluded: 56 (the node's `excluded`). Screen members: 608 (kept plus excluded).

| Reason | Count |
|---|---|
| financial industry: Banks | 24 |
| financial industry: Insurance | 19 |
| no annual periods known | 5 |
| latest period older than 18 months (2024-12-31 four times; 2025-05-31, 2024-07-31, 2024-09-30 once each) | 7 |
| fetch error | 1 |
| no sector, no fundamentals, calc error | 0 |

## Peer counts and values per `<sector>@Europe` group

Members in the group, and members holding a value, per field. The screen is one UN region, so no `@screen` groups exist.
Peers for a candidate are these counts minus the candidate itself (the minimum is 30 peers holding a value).

| Group | Members | `roic_pretax_mean`, `roe_mean`, `debt_to_equity` | `earnings_yield` | `owner_earnings_yield` | `fcf_conversion` | `op_margin_mean/min`, `capex_to_revenue_mean`, `revenue_cagr_3y` |
|---|---|---|---|---|---|---|
| Communication Services | 34 | 34, 34, 34 | 33 | 33 | 30 | 12, 12, 12, 12 |
| Consumer Discretionary | 80 | 78, 77, 73 | 78 | 75 | 63 | 10 |
| Consumer Staples | 33 | 33, 33, 33 | 32 | 32 | 30 | 17, 17, 17, 16 |
| Energy | 18 | 17, 18, 17 | 16 | 15 | 15 | 11 |
| Financials (non-bank, non-insurer) | 65 | 29, 65, 57 | 64 | 40 | 38 | 8, 8, 10, 13 |
| Health Care | 39 | 39, 39, 39 | 39 | 38 | 28 | 11 |
| Industrials | 117 | 115, 117, 117 | 117 | 116 | 101 | 10 |
| Information Technology | 73 | 68, 72, 70 | 72 | 72 | 61 | 8, 8, 8, 7 |
| Materials | 49 | 49, 49, 49 | 46 | 45 | 40 | 8 |
| Real Estate | 30 | 27, 30, 29 | 30 | 22 | 14 | 13, 13, 13, 12 |
| Utilities | 14 | 12, 14, 12 | 14 | 13 | 12 | 0 |

## Defect found: revenue is missing for most Europe-listed members (provider data, not an M15 node)

`op_margin_mean`, `op_margin_min`, `capex_to_revenue_mean` and `revenue_cagr_3y` rest on `revenue`, and the stored `revenue` column
has a value for only 120 of the 552 kept members (22 %); `operating_income` is present for 515 and `capex` for 522. Cause, checked on `BA.L`:
yfinance's income statement has no `Total Revenue` row for it, only `Operating Revenue` (2.83e10 GBP for 2025), and the yfinance
fundamentals adapter maps `revenue` to `("Total Revenue",)` only (`providers/yfinance/fundamentals.py`). So four of the ten ranked fields
are None for about four in five members, and every group sits under the 30-peer minimum for them. The M15
nodes behave as designed (None stays None, the chain never lowers the bar). Fixing it is an adapter and normaliser change (a fallback
label and a normaliser version bump, then an offline renormalise). It is TASK-187 (M15.6, runs before TASK-180).

### Fix (TASK-187): `Operating Revenue` fallback, coverage before and after

Row labels in the stored raw yfinance payloads (590 distinct symbols among the 596 stored responses; a few symbols have more than one): `Operating Revenue` is in 589, `Total Revenue` in 147 (all 147 also have `Operating Revenue`), neither in 1. So `Operating Revenue` is the only revenue-like income row besides cost-of-revenue rows. Where both exist the first period's values differ by more than 1% for 5 of 147 (more than 10% for 2: 0QF.DE 72%, NOVO-B.CO 136%), so `Total Revenue` stays preferred.

The adapter now reads `Total Revenue`, else `Operating Revenue` per period (`FUNDAMENTALS_NORMALISER_VERSION` 2); a name mixes the two across periods only when `Total Revenue` is NaN for some periods. A renormalise from the stored payloads (`lensgraph sources renormalise fundamentals yfinance --config runs/m8_demo.yaml`, offline, no re-fetch, 596 raw responses read, 1751 rows written) gave, over the 585 yfinance symbols with a non-rejected period (latest period of each; this is the screen's stored fundamentals, not exactly the 552 kept members, which the node only builds online):

| Latest period holds | Before | After |
|---|---|---|
| `revenue` | 146 | 584 |
| `revenue` and `operating_income` (`op_margin_*`) | 124 | 536 |
| `revenue` and `capex` (`capex_to_revenue_mean`) | 133 | 551 |
| 4+ revenue periods spanning 1000+ days (`revenue_cagr_3y` basis) | 132 | 538 |

The one remaining symbol has neither row. Renormalised in the worktree's clone of the store, not the shared main store (a coordinator step; the same command). The LLM demo and the rank node itself were not rerun, so the per-group peer counts above are not refreshed; with about 540 of 585 symbols holding the inputs the four ranks should have candidates.

## No-rank share per field (the 35 candidates that reached `quality_value`)

Of the 40 evaluated candidates, 35 reached `quality_value` (5 were rejected by an earlier stage).
Of the 35, 4 are banks (excluded from every group; `quality_value` abstains: DBK.DE, ABN.AS, CBG.L, RBI.VI) and 1 more abstained (CHRY.L).

| Field | Ranked | No rank | Why (counts in the no-rank column) |
|---|---|---|---|
| `roe_mean` | 30 | 5 | 4 bank, 1 no value |
| `earnings_yield` | 30 | 5 | 4 bank, 1 no value |
| `owner_earnings_yield` | 26 | 9 | 4 bank, 5 no value |
| `debt_to_equity` | 26 | 9 | 4 bank, 5 no value |
| `roic_pretax_mean` | 22 | 13 | 4 bank, 7 no value, 2 below 30 peers (Financials@Europe, 28) |
| `fcf_conversion` | 15 | 20 | 4 bank, 7 no value (2 of them a non-positive summed net income), 9 under 30 peers (Communication Services and Consumer Staples, 29 each) |
| `op_margin_mean` | 0 | 35 | 4 bank, 16 no value (no revenue), 15 under 30 peers |
| `op_margin_min` | 0 | 35 | the same as `op_margin_mean` |
| `capex_to_revenue_mean` | 0 | 35 | 14 no value, 4 bank, 17 under 30 peers |
| `revenue_cagr_3y` | 0 | 35 | 13 no value, 4 bank, 18 under 30 peers |

The four revenue fields rank no candidate at all (the defect above). Of the six that rank, the no-rank cases are banks, a missing
value, or a group that falls one or two short of 30 (Communication Services and Consumer Staples hold 30 `fcf_conversion` values;
the candidate is not its own peer, so 29 remain).

Utilities (14 members) and Energy (18) have fewer than 30 peers for every field, so they get no rank (the design accepts this). This
run drew no Utilities or Energy candidate (quotas target 0 for both), so no dossier shows it; the group sizes above are the evidence.
Real Estate (30 members) has under 30 holders for most fields.

## `period_age_days`

Over the 552 kept members, effective date 2026-12-11: median 345 days, 90th percentile 345 (most are 31 December fiscal years, so
the age is the same for most), minimum 102, maximum 498 (about 16 months, under the 18-month limit). Buckets of 90 days: 0-89: 0;
90-179: 37; 180-269: 82; 270-359: 390; 360-449: 41; 450-539: 2.

## Dossiers

Rank-citing claims in 8 candidates' dossiers (HWDN.L, ITRK.L, BT-A.L, SYNC.L, AAF.L, FNTN.DE, FRES.L, BAS.DE; some were run twice) of the 35 (rank claims appear only for `roe_mean`, `roic_pretax_mean`,
`debt_to_equity` and `fcf_conversion`). Model: Haiku 5.5, low effort, one attempt each.

### Ranked field: `FRES.L` (Fresnillo, Materials, run `20261211T032419-1ed299`)

Stance +1. Claims, citing `roic_pretax_mean_rank.percentile` and `fcf_conversion_rank.percentile`:

- "Pre-tax return on invested capital averaged 26% across the window and ranks near the top of its Materials@Europe peers, though the worst year fell to 3.69%."
- "Free cash flow conversion of 1.32 and a rank in the top quartile of sector peers show earnings are backed by cash, with no loss years in the window."

Evidence behind them: `roic_pretax_mean_rank` percentile 0.896 (Q4), 48 peers, set `Materials@Europe`; `fcf_conversion_rank` percentile 0.821 (Q4),
39 peers, set `Materials@Europe`. In the form the task asks for: pre-tax ROIC mean 26 %, 90th percentile (Q4) of 48 Materials@Europe peers.
Another: `HWDN.L` "ROE averaged 28.4% ... top decile of Consumer Discretionary peers in Europe" (`roe_mean_rank`, 76 peers, percentile 0.908).
The prompt gets the rank as position; the model reads "near the top" and "top quartile" from it and states no computed number.

### No rank, screen-wide case: `NFG.L` (Communication Services, run `20261211T031702-7711f4`)

`op_margin_mean_rank` and `fcf_conversion_rank` have no rank ("Communication Services@Europe has 11 peers, below 30", "... has 29 peers, below 30");
`roe_mean_rank` (percentile 0.273, Q2, 33 peers) and `debt_to_equity_rank` (0.788, Q4, 33 peers) rank. The lens stated in `data_notes`:
"Sector peer ranks are mostly unavailable (fallback, too few peers) ... neither was relied on", stance -1. Since this screen is one region, there is
no screen-wide fallback group; the chain ends at "no rank, with a note".

### Excluded financial: `DBK.DE` (Banks, run `20261211T032419-1ed299`)

Every rank note reads "financial industry Banks: not ranked"; `quality_value` abstained before any model call ("not applicable to industry 'Banks'").

## Other findings

- `SY1.DE` and `KPN.AS` `quality_value` runs failed with `UsageLimitExceeded: total_tokens_limit of 50000 (51845 and 50131)` (`lensgraph/llm.py`:
  `tokens=50_000` in the `dev` profile, `request_limit` = retries + 2). Whether the ten rank sections cause this is **not established**.
  What the existing runs show (28 `quality_value` dossiers with `ok` status, provenance `input_tokens`, `attempts`, `rejections`):
  - A one-attempt call costs 12.9k to 13.7k input tokens and 1.2k to 1.8k output (13 dossiers). A call with one rejection and a retry costs
    27.6k to 32.1k input and 2.2k to 3.6k output (15 dossiers), because the whole prompt is resent. So a run that fails the cap has used
    three or more calls (3 x about 14k = 42k, plus 3 x 2k output); the failed runs recorded no provenance, so their prompt sizes and attempts
    are not stored and cannot be compared directly.
  - 15 of 28 successful dossiers needed a retry (54 %). The recorded rejection reasons: 8 x `data_notes: List should have at most 3 items`
    (and one with 5 items), 5 x `Claim states a number you computed` (valuation and FCF multiples), 1 x `Unknown citation ids:
    ['profitability.op_margin_min']`. Only the data-notes rejections plausibly relate to the ranks (the lens writes a note about unavailable
    ranks, as in `NFG.L`); none rejected a rank citation.
  - The rank sections' own token size was not measured separately: no stored prompt exists for these runs (the stored prompts under
    `.lensgraph/prompts/` are from earlier demos), and re-rendering it needs no LLM call but was not done.
  - **The pre-M15 comparison was not run.** No M7 `quality_value` dossiers from before TASK-184 with the same candidates were compared, so
    whether the retry rate or the per-call size rose with the ranks is unknown. Follow-up: render the `quality_value` user prompt for one
    candidate with and without the ten rank inputs and compare token counts, and compare the retry rate against pre-M15 runs of the same names
    (no new live run is needed for the first).
- Counting: the "35 reached `quality_value`" are the candidates with a `quality_value` node in their run, whatever its status: 28 `ok`, 5
  `abstained` (4 banks and `CHRY.L`) and the 2 failed (`SY1.DE`, `KPN.AS`). The failed pair is inside the 35. The ranked and no-rank
  figures (30, 26, 22, 15 and the rest) were counted from each candidate's rank nodes, not from the dossiers, so they include the
  two failed and the five abstained candidates and do not depend on what the lens cited.
- The model wrote the group key into prose twice ("Materials@Europe" in `FRES.L`, `BAS.DE` without it); harmless, since the claim cites the rank node.
- Claims about ranks cite `<field>_rank.percentile` or `.quartile` or the bare node id; the validator accepted all three forms.

## Questions for the human sign-off

- Utilities (14) and Energy (18) have no rank on any field with 30 peers: a different area, or accepted as the design says?
- Decided: the revenue fallback (`Operating Revenue`) in the yfinance adapter comes before TASK-180 (four of ten fields are blind in Europe without it). TASK-180 now depends on TASK-187.

## Rank table in the quality_value prompt: before/after live check (TASK-190, 2026-12-11)

Change: the ten sector ranks, previously nine-plus blocks each sorted alphabetically away from their levels, render as one
`### Sector ranks` table after the level blocks (`QualityValue.render_inputs`). Check: `dev` profile (Claude Haiku 5.5), the same 10 names
from pilot 1 (campaign-0610b8f7bf94: AAF.L, BA.L, BAS.DE, FRES.L, HWDN.L, ITRK.L, NFG.L, SYNC.L, FNTN.DE, 0QF.DE), panel `[quality_value]`,
live_full's sources and fundamental peer screen, `--invalidate quality_value --dump-prompts`. "Before" ran from the base commit d15fe5b
(a `git archive` copy), "after" from this branch; one sample per name, so the claim shares are small-number evidence, not a test.

| | before | after |
|---|---|---|
| mean user-message chars (10 prompts) | 10,883 | 8,536 (-21.6 %) |
| mean input tokens per call (retries included) | 18,224 | 13,695 (-24.9 %) |
| model attempts (10 calls) | 13 | 11 |
| input tokens per attempt (sum / attempts) | about 14.0k | about 12.4k (-11 %) |
| failed calls | 0 | 0 |
| claims (ok verdicts) | 48 | 50 |
| claims citing a `*_rank` id | 0 | 15 (30 %) |
| claims whose text mentions rank, peer, sector, percentile or quartile | 1 (2 %) | 12 (24 %) |
| cost of the 10 calls | $0.0273 | $0.0227 |

The share of claims using ranks rose (0 to 30 % by cite; 2 to 24 % by wording). The token saving is real but partly retry luck (13 vs 11
attempts); per attempt it is about 11 %. Ranks still do not set the stance: the prompt rule is unchanged. Prompts and answers are
not kept in the repo (scratch dumps).
