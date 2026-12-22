# Brokers, the universe campaign and the quality pre-gate

The broker venue lists, the finance instantiation of core campaigns (`listing_screen` population, snapshot steps, exclusions) and the deterministic quality pre-gate ruling. Pilot evidence: `documentation/research/m7-pilots.md`.

## Brokers (user, 2026-12-02)

`alpha_nodes.brokers` holds a fixed **list of exchanges per broker account** (`reference/brokers.yaml`, each with a `checked` date). `ListingScreen.broker` names one: a listing whose MIC, or whose operating MIC from the ISO 10383 table, is on the list passes (Nasdaq's segments XNGS, XNMS, XNCM count as XNAS); any other is excluded with the counted reason `exchange not offered by <broker>: <MIC>`. The check runs with the cheap filters, before profiles are fetched. Tradability is deliberately **not** tracked stock by stock: a listing on an allowed exchange counts as tradable. MICs in the file are validated against the MIC table at load; an unknown broker name raises at validation.

**A broker list must name every venue segment it wants fetched.** `listing_entities` requests exactly the listed MICs, one `listings` entity each; a list naming only XNYS fetches only `US:XNYS`, not its segment XASE. The operating-MIC match above is only the backstop on fetched rows, never a way to widen the fetch (it would add dozens of segment MICs that the provider mostly cannot screen). A selected country where the broker lists **no** MIC is not fetched at all: `listing_entities` returns `[]` and the snapshot notes `broker <name> offers no venue in <CC>`. Fetching such a country whole only cost time (every row was then excluded by the broker check) and failed outright on a large country. So only venues a campaign can draw from are fetched (whole-country `DE` is about 77k quotes and 10 minutes; `DE:XETR` is 2.4k and 7 s). `ig_uk_share_dealing` already names XNYS, XASE and XNAS explicitly.

**`ig_uk_share_dealing`** (IG UK share dealing; the IG public API does not support share dealing, "Stockbroking not supported for Public API users", so the list is the platform's share-dealing Exchanges filter; spot-checked 2026-12-02):

| IG filter label | MIC |
|---|---|
| London Stock Exchange | XLON |
| Xetra | XETR |
| Euronext Amsterdam | XAMS |
| Vienna Stock Exchange - Cash Market | XWBO |
| Australian Stock Exchange Ltd | XASX |
| NASDAQ OMX NASDAQ Basic NYSE | XNYS |
| NASDAQ OMX NASDAQ Basic Amex | XASE |
| NASDAQ OMX - NASDAQ BASIC | XNAS |

**Left out: "Euronext Access Brussels"** (MLXB), only the small-company segment of Euronext Brussels; AB InBev, on the main market, is not offered. Yahoo's `.BR` suffix cannot tell the segments apart, so Brussels is not allowed at all.

IG quirks, recorded and not modelled:
- **Per stock, not per exchange.** Some big names are not offered at all (LVMH, AB InBev).
- **Foreign companies' Xetra lines.** Some are offered in EUR (Novo Nordisk, Nestlé; exchange shown as "IBIS" = Xetra), not all. A foreign company's Xetra line that passes the filters may therefore not be buyable.
- **Exchanges missing from the filter** are sometimes offered anyway (Neste on Helsinki, "HEX").
- **IG's "Country Code" is the company's country**, not the exchange's.
- **Some lines show no prices** but can still be bought.

Check a shortlisted name on the platform before dealing.

## Universe campaign (finance instantiation of core campaigns)

Example (user's motivating case): equities listed in the UK and Europe, balanced across sectors, at least 50 accepted, with a cap on candidates evaluated.

```yaml
campaign:
  population:
    name: listing_screen
    params: {regions: [eu_uk], min_mcap_usd: 300e6, min_adv_usd: 1e6, exclude_sectors: [], broker: ig_uk_share_dealing, top_n_by_mcap: {}}
  strata: sector
  quotas: {total_min: 50, mode: proportional}    # per-sector min by sector size, leftovers to the largest remainders
  stages:                                       # cumulative lens sets (plus node stages); no stage 0
    - lenses: [price_behaviour]                 # stage 0: prices only; no gate (M9 lab: no support for rejecting on momentum)
    - nodes: [capital_returns]                  # deterministic pre-gate (see Deterministic quality pre-gate)
      gate: {name: metric_gate, params: {node: capital_returns, field: roic_pretax_mean, reject_below: 0.05}}
    - lenses: [quality_value]                   # price_vs_fundamentals out (user ruling after pilot 7)
  acceptance: {name: evidence_floor, params: {min_direction: 0.5, min_evidence_share: 0.5, reject_on_veto: true}}
  budget: {max_evaluated: 400, max_llm_cost_usd: 20}
  batch_size: 20
  seed: 7
```

The shipped config is `runs/m7_universe.yaml` (UK + Germany, Netherlands and Austria, the IG UK share-dealing broker list, a brief, `finance_reviewer` rejecting on `brief_conflict` only, yfinance for every dataset); `alpha_nodes.campaigns.build_campaign_registry` registers `listing_screen` next to the generic policies. The yaml above is the shape of the full demo gate; the shipped file holds pilot values (10 accepted, $0.10 LLM cost cap, 60 evaluated, batches of 5), with the full-run values in its header comment. Pilot `min_direction` is 0.3 (user ruling: 0 of 31 candidates passed at 0.5; 2 of 31 at 0.3). Commands: operations.md, Running.

**Structural evidence shares (TASK-189).** `evidence_share = Σ wᵢ / W_max` (design/core/verdicts.md, Aggregation), with `wᵢ = lens_weight × coverage × conviction_factor` (low/medium/high = 0.5/0.75/1.0) and every lens weighted 1, so `W_max` is the lens count. For the `live_full.yaml` panel (`momentum_context`, `quality_value`; `W_max = 2`) on yfinance. `price_behaviour` was dropped after pilot 3 (user ruling, 2026-12-11): `momentum_context` reads the same peer ranks, and the deterministic lens only added a fixed 0.5 weight that pulled `direction` toward its stance (mostly 0).

- Fixed: `quality_value` has coverage 0.933 (4 of 8 annual periods, as measured in pilot 1), so it contributes 0.933 × its conviction factor. `momentum_context` is assumed to have full price history (coverage 1.0).
- Varies: the two AI lenses' conviction. Share = (0.933 × f_qv + f_mc) / 2:

| quality_value \ momentum_context | low | medium | high |
|---|---|---|---|
| low | 0.483 | 0.608 | 0.733 |
| medium | 0.600 | 0.725 | 0.850 |
| high | 0.717 | 0.842 | 0.967 |

- The floor is 0.45 (user ruling after pilot 1, when the panel was `price_behaviour` + `quality_value` and the share took only the values 0.600 and 0.483). With both lenses delivering, the lowest share is 0.483, so the floor does not discriminate on conviction and `min_direction` decides; without `quality_value` the share is at most 1.0 / 2 = 0.5 (`momentum_context` high), and the stage-1 gate rejects a `quality_value` that abstained for missing data anyway (see the gate rule in force below). Pilots 2 and 3 ran with all three lenses (`W_max = 3`, lowest share 0.489).
- **Gate rule in force for the live configs** (`runs/mvp_live.yaml`, `runs/mvp.yaml`: `lens_gate` on `quality_value` with `reject_abstained: true`, `reject_not_applicable` unset). A name in an excluded industry (`quality_value` abstains `not_applicable`) passes the gate and is judged on the remaining lenses, and `quality_value` leaves the floor's `W_max`. A name without fundamentals (`missing_data`) is still rejected. `momentum_context`'s missing 12-1 rank is `missing_data` too (TASK-294), so it keeps counting in the evidence share. **The floor is not retuned** (user ruling, 2026-12-22); the measured effect of the abstention kinds on the last live campaign is in research/abstention-kinds-replay.md.
- The depth note no longer tells the model the 4-period depth is a shortfall (design/core/ai-nodes.md), so `quality_value`'s conviction should stop being lowered for it; whether it does is for the next pilot to show.

**Proportional quotas** (`mode: proportional`, user ruling after pilot 4): equal quotas asked small sectors (Real Estate 30 members, Utilities 14, Energy 19) for as many accepted as Industrials (118), and they fell short. The target is per-sector by sector size, leftovers to the largest remainders (`lensgraph.campaign.allocate.stratum_targets`). The sector balance, not the count, is the limit on a full run; an exhausted stratum is reported as an honest shortfall.

The population is `listing_screen` (`alpha_nodes.universe.ListingScreen`), provider-neutral: it reads the `listings`, `profile` and `fx` datasets through the source store, whichever provider the config wires to them. Filters live in the snapshot, not in stages; a gate only reads a partial dossier (design/core/campaigns.md, Campaigns), and an outcome is `pass` or `reject`, never `refer`.

Snapshot steps:
1. **Select and screen.** `regions` (names from `regions()`; unknown names raise) and `countries` (upper-case ISO codes; unknown raise) are unioned, resolved to countries, minus `exclude_countries`, sorted (`ListingScreen.selected_countries()`); at least one of `regions`/`countries` is required. The full listings of each selected country are read (paginated by the provider), not the top-N by volume. A country or venue the provider cannot screen is not an error: the snapshot carries the note `listings not covered: <entity>` (`CC` or `CC:MIC`; `PopulationSnapshot.notes`, part of the hash). A screen whose count drifted while it was fetched (within tolerance, providers.md, yfinance screen) adds `listings fetch note: <entity>: count drift <n>`; the population reads it from the provider's message on the latest `ok` fetch attempt, so this note depends on the attempt log (a non-empty `ok` message is a provider note any consumer may surface). A real fetch error still propagates. **Membership is by listing country:** a listing whose exchange country (`mic_country`) is not selected is excluded (`listing country <CC> not selected`), which removes foreign lines from a country's screen.
   - 1b. **Broker (optional).** With `broker` set, the entities read are the venues it offers, one `CC:MIC` per MIC in each selected country (`ListingScreen.listing_entities`; the whole country `CC` only without a broker); rules and the no-venue note in Brokers. The population still holds every listing that passes the filters, so it stays complete and reproducible; the exact exchange check stays as a backstop on fetched rows.
2. **USD filters.** Market cap and liquidity are converted with the latest stored `fx` rate on or before the snapshot date (one fx fetch per currency; pence quotes via `units.py`). When the store cannot serve the lookback (offline, stored rates ending before the date), the rate is the latest one already stored within the 10-day lookback; none stored means `no fx rate`, never a placeholder. `min_mcap_usd` filters market cap; `min_adv_usd` filters the 3-month average daily traded value, `avg_volume_3m x price` in USD, a value and not a share count.
3. **Profiles.** `profile` is fetched (batched, throttled, cached 90 days) only for listings that passed step 2, so profiles are fetched only for listings that can be drawn. The first snapshot of about 2,000 listings at yfinance's 2 requests/s takes about 15-20 minutes; later ones hit the cache. Sector is the canonical `SECTORS` name from the profile, known before any draw (alpha-capture's sector filter was a no-op because enrichment happened later). `exclude_sectors` is validated against `SECTORS`.
4. **Secondary lines.** A profile whose `primary_listing` names a different symbol is a secondary line of a company whose main listing is elsewhere (`0QYP.L`, main listing `MSFT`; `LIN.DE`, main listing `LIN`). It is excluded as `secondary_of <SYMBOL>`, checked before the sector checks, whether or not the main listing is in the screen: if it is, it represents the company; if not, the company is out of scope. There is no switch. The yfinance adapter fills `primary_listing` from the primary-listing lookup (providers.md, normaliser v8). A later task may keep a secondary line when its main listing cannot be bought (parked follow-up). Upgrading an older store: operations.md, Recipes.
5. **De-duplication (home-listing rule).** Runs on the survivors, for dual listings with no resolved primary (Shell, Unilever). Listings group when they share a valid ISIN from `profile` **or** a normalised name (casefold, punctuation removed, trailing legal suffixes plc, ag, sa, se, nv, ab, asa, spa, oyj, as removed), transitively (union-find over both keys). Both keys are needed: a secondary line often has no ISIN (APC.DE beside AAPL) and an ADR has its own ISIN, different from the home share (ASML beside ASML.AS). A wrong merge (two companies with the same normalised name) stays visible as a `duplicate_of` exclusion in the snapshot. In a group of 2+, the listing whose exchange country (`mic_country`, MIC -> ISO alpha-2) equals the company country (`profile.country`) is kept; with none or several such, the highest `adv_usd` among them (all, when none) wins, ties going to the lowest symbol. The ISIN only groups listings; it is never a join key for data.
6. **Per-country top-n (optional).** `top_n_by_mcap: {CC: n}` (default `{}`) runs last, on the de-duplicated survivors: each listed country keeps its n largest members by `mcap_usd` (ties by symbol); the rest are excluded as `below top <n> by market cap in <CC>`. Keys must be selected countries and n >= 1 (validated). Countries not listed are unchanged. The order matters: floors, broker, sectors, secondary lines and dedupe come first, so a cut name is never replaced by a filtered one. The MVP screen uses `{US: 500}` because the European floors leave thousands of US names and the fundamentals peer node fetches every member. Peer screens reuse the screen params, so the population and both peer distributions agree; `screen_label` (nodes/peers.py) names the cut (`top_n_by_mcap=US:500`), so peer memo salts change with it, and only when `top_n_by_mcap` is set: an empty dict is left out of the screen's dump (`ListingScreen` serializer), so existing peer memo keys stay valid. The lab's equivalent is `MarketSpec.top_n_by_mcap` (evaluation/models.py), which stays as it is.

Members are `CandidateRef(id=symbol, attrs={sector, listing_country, company_country, un_region, un_subregion, exchange, mcap_usd, adv_usd, name})`, sorted by id. Every listing left out is an `Exclusion` with one counted reason: `no market cap`, `below min_mcap_usd`, `below min_adv_usd`, `no fx rate for <ccy>`, `no profile`, `secondary_of <symbol>`, `no sector`, `duplicate_of <symbol>`, `excluded sector`, `listing country <CC> not selected`, `exchange not offered by <broker>: <MIC>`, `below top <n> by market cap in <CC>`. `company_country` (from the profile) may be null. A provider `GlobalFailure` propagates; delisted-symbol detection is out of scope (parked for M12, TASK-39).

Requirements carried over from alpha-capture's failures:
- The population is the **full screened set** (paginated), not the top-N by volume. Liquidity is a filter, not an accidental bias.
- Strata attributes come from `profile` through the source store (cached, TTL'd), and sector filtering happens *after* sector is known.
- Exhausting a stratum is reported, never papered over.

Gate expressions above are illustrative. Policies are registered Python callables with params. A string expression language is not required.

### Deterministic quality pre-gate (user ruling, 2026-12-06, TASK-112)

The quality floor (a `lens_gate` on `quality_value`, stance 0 or better) only rejects after `quality_value`'s LLM call has been paid. A stage of `capital_returns` alone, gated by the generic `metric_gate` (design/core/campaigns.md, Campaigns), rejects on a calc output first. The policy stays on calc outputs; no AI number is used.

**Decision: rule B**, `capital_returns.roic_pretax_mean < 0.05`. Offline measurement on two pilots' stage-2 candidates (table: research/m7-pilots.md, Pre-gate offline measurement): B had no false drop in either pilot and caught 13 of 22 and 9 of 20 of the quality rejects. A (`loss_years >= 2`) wrongly dropped one finally-accepted name for a gain of one catch, and D (A or B) inherits that, so neither was chosen. C (`roic_pretax_min < 0.03`) ties B in the data, so the user took B on Claude's recommendation: the mean over the window is a steadier statistic than a single worst year (one bad period moves the minimum, not the mean) and reads closer to the brief's "returns on capital well above the cost of capital". C is the first alternative to try if B proves too lax in a full run.

**A missing value passes**: a `None` ROIC (e.g. a non-positive invested capital in every period) is not evidence of low quality, so the AI lenses and the existing quality gate decide it. A candidate whose `capital_returns` fails is rejected `run_failed`.

**Effect and trade-off.** A pre-gated name skips the stage-three AI lenses, about 0.003 USD per name, and the 24 to 34 percent of stage-2 candidates it removes are ones the quality gate would have rejected anyway. Money is small; it matters for larger or pricier runs. `capital_returns` is not memoized (`memoize = False`, like the finance calc nodes), so a candidate that passes the pre-gate recomputes it in the AI stage; that is cheap and its inputs are cached. A pre-gated name gets a recorded `stage[1]` decision (rule `metric_gate`, reason `capital_returns.roic_pretax_mean <value> < 0.05`) but no AI commentary in its dossier, and the reviewer never runs on it, as for any rejected name. Stage labels shift: the quality gate is now `stage[2]`.

**Per-sector floor (TASK-188).** `metric_gate` takes `by_attr` and `overrides` (design/core/campaigns.md, Campaigns): `by_attr: sector, overrides: {"Real Estate": {reject_below: 0.03}}` gives Real Estate its own floor, and `{"Real Estate": {}}` exempts it. Why: a property company's pretax ROIC is about its rental yield (Real Estate median 3.6% against 9 to 18% elsewhere), so the global 0.05 rejected 24 of 30 Real Estate names in live pilot 1. The measurement (research/m7-pilots.md, Real Estate row of the pre-gate measurement) found no known false drop at any floor; the quality gate rejects 16 of the 18 Real Estate names with a stored verdict anyway. **Decided (user ruling, 2026-12-11): the Real Estate floor is 0.03** (the measurement's recommendation: 10 of 30 names drop, the 6 with a stored verdict all caught, 0 false). Whether to restore the pre-gate in a live run is a later decision: `runs/live_full.yaml` still runs without it and `runs/m7_universe.yaml` is unchanged, so no shipped config uses the override yet.

### Risk gate (off by default)

A node stage `{nodes: [risk_profile], gate: {name: metric_gate, params: {node: risk_profile, field: volatility_pct, reject_at_or_above: 0.9}}}` validates against the campaign registry (`tests/test_risk_gate.py`) and rejects names at or above the 90th volatility percentile among their peers; a missing percentile passes, as for every `metric_gate`. User ruling 2026-12-10 (TASK-171): the gate is built but off in every shipped config (`runs/m7_universe.yaml` carries it as a commented example) until M13's risk model sets thresholds. The company page shows the risk profile and momentum rank regardless.

`price_vs_fundamentals` was dropped from stage 2 by user ruling after pilot 7 (pilots: research/m7-pilots.md; lens status: lenses.md).
