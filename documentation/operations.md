# Operations runbook

Operator steps for running alpha-nodes: refreshing stale stored data, one-off recipes, and the run commands. Design files point here instead of repeating the warnings.

## Stale stored data

Nothing renormalises automatically. The store stamps `normaliser_version` on write and never compares it on read, and profiles have a 90-day TTL, so a normaliser change (for example `quality_value` abstention on financial industries, the fund classification, the v3 listings `exchange` field) does not reach stored rows until you renormalise.

- **See what is stale:** `lensgraph sources status --config YAML` shows rows per version against each provider's current one and flags the stale (`STALE n rows`). `YAML` is any file with a `sources:` section that wires the finance catalog: a run config or a lab config. Use `runs/sources_listings.yaml` for listings (no credentials needed) and `runs/m9_lab.yaml` for prices and profiles.
- **Renormalise** (offline, from the stored raw responses): `lensgraph sources renormalise <dataset> yfinance --config YAML`, for example `... renormalise listings yfinance --config runs/sources_listings.yaml` or `... renormalise profile yfinance --config YAML`.
- **When a renormalise rejects the stored rows** (for example `unknown_exchange:missing`, because stored v2 listings payloads lack `exchange` and every no-suffix US row is rejected under v3): such rows must be fetched again. Expire the snapshot so the next fetch is live, then run the fetch and renormalise: `lensgraph sources expire listings yfinance AT --config runs/sources_listings.yaml`. Expire keeps the old raw responses and versions. The re-fetch is a live call, so it is the operator's step. Suffix symbols (e.g. `.VI`) go through `SUFFIX_MIC` and are not affected.
- **Retract** rows a newer normaliser no longer produces: `lensgraph sources renormalise prices yfinance --retract --config runs/m9_lab.yaml`. Plain `renormalise` and later fetches only append versions for keys still produced, and settled date-axis coverage is never re-fetched, so this is the way to remove rows (design/core/source-store.md, Source store).
- **Shared peer memos follow renormalise and expire.** `peer_distribution` and `fundamental_peer_distribution` key their memo on the store's `revision` of the datasets they read, so after a `renormalise` (also `--retract`) or `expire` the next run recomputes them the same day; no `--invalidate` is needed (design/core/nodes.md, Memoization).
- **Fetch-time steps are not reached by renormalise.** The primary-listing lookup runs at fetch time. Payloads stored before it carry no `primary`, so they must be re-fetched (see the recipe below).
- **Schema changes** (a dataset gains a column): after the change lands on main, run `lensgraph sources upgrade --config YAML` there (`--dry-run` first lists what would change). It runs the Alembic upgrade, creates missing facts tables and adds the new columns (NULL on old rows until a `renormalise` rewrites them), updating the stored schema hashes in one transaction; a non-additive change (a dropped or retyped column, changed keys) aborts with nothing changed. Until it runs, main fails on open with `SourceSchemaMismatch` for that dataset. A worktree on the new schema with `LENSGRAPH_SOURCES_DIVERGENCE=local_copy` meanwhile serves that dataset from a copy in its own database (made once on first open, lost with the worktree) and leaves the shared one untouched; every other dataset stays shared (design/core/source-store.md, Schema hash and divergence).

## Recipes

### Listings to v4

Done 2026-12-06 for the `AT` snapshot: `lensgraph sources renormalise listings yfinance --config runs/sources_listings.yaml` wrote 0 rows (v4 normalises it to the same values); `status` reports stale 0.

### Refetching sector-less profiles

Stored profiles with no sector (the `0XXX.L` International Order Book lines, `LIN.DE`) need the primary-listing lookup, which runs at fetch time. Profiles are refetched on their own after the 90-day TTL; to do it sooner, list the sector-less entities and expire them (`profile` is a snapshot dataset), then run the fetch again:

```python
from pathlib import Path
from lensgraph.config import RunConfig
from lensgraph.config import Settings
from lensgraph.sources.catalog import build_source_store
from lensgraph.store.location import StoreLocation

cfg = RunConfig.from_yaml(Path("RUN.yaml"))
store = build_source_store(cfg.sources, StoreLocation.from_settings(Settings()), offline=True)
ids = [e for e in entities  # e.g. the symbols of the candidate listings
       if (f := store.query("profile", e).frame).empty or f["sector"].isna().all()]
Path("expire.txt").write_text("\n".join(ids))
store.close()
```

Then `lensgraph sources expire profile yfinance --entities-file expire.txt --config YAML`. Entities never stored are reported as unknown. Run `lensgraph sources renormalise profile yfinance --config YAML` too, for the fund classification. A genuine no-match is stored and not retried before the 90-day TTL, so expire it as well to retry.

### Upgrading a store for `primary_listing`

Reopening a store file created before normaliser v8 adds the missing `primary_listing` column to `facts_profile` (NULL on old rows; design/core/source-store.md, Source store). Then `lensgraph sources renormalise profile yfinance --config YAML` fills it from the stored payloads. Payloads fetched before v7 carry no primary and need a re-fetch (previous recipe).

### Removing holiday filler bars

Stores that already hold filler bars from before normaliser v3 keep them until cleaned: `lensgraph sources renormalise prices yfinance --retract --config runs/m9_lab.yaml`. The shared store was cleaned this way (TASK-139).

### Migrating the DuckDB store to Postgres

One-off, for a checkout whose stores are still `index.duckdb` and `sources.duckdb` under the store root (default `.lensgraph`). It copies every row of both files into the Postgres databases and hard-links the raw payload blobs into the raw blob directory, so older campaigns, memo hits and the signal-lab data open unchanged. Run-output blobs and the DuckDB files stay where they are.

1. Stop every campaign, run and the web app (a running writer would leave rows behind).
2. Back up: `cp -R .lensgraph .lensgraph.bak`. Start Postgres (`docker compose up -d`) and set `LENSGRAPH_PG_URL`, `LENSGRAPH_STORE_ROOT` and `LENSGRAPH_RAW_BLOBS` as for normal use.
3. Check the plan: `uv run python scripts/migrate_duckdb_to_postgres.py --config runs/m9_lab.yaml --dry-run` (any YAML with a `sources:` section; it names the datasets). It prints rows to copy per table and touches nothing. `--duckdb-root DIR` names a store root other than the settings' one.
4. Run it without `--dry-run`. It refuses a target database that already holds rows; `--force` truncates the migrated tables first and copies again.
5. Read the report: per table, rows read equal rows written, and the script ends with no `WARNING` lines. It compares `revision` and one `query` per dataset against DuckDB, so a warning means the copy differs: do not switch over. The exit code is 1 when there are warnings.

`seq` of `llm_calls`, `plan_nodes` and `plan_edges` is numbered per run from DuckDB's row order; `fact_version_seq` and `log_seq` are set past the largest stored value. Naive DuckDB timestamps are read as UTC. Only datasets named in the config are migrated; other `facts_*` tables are reported as warnings.

`memo.created_at` was written in machine-local time (DuckDB `now()::TIMESTAMP`), so reading it as UTC leaves it off by the local offset; it is informational only. The index and the sources are copied in separate transactions and the blobs are linked afterwards, so if the run fails after the index commit, re-run with `--force`. `--force` also deletes any Postgres rows written since the switch, so use it only on a database that has not been in use.

### `quality_value` abstention needs renormalised profiles

`quality_value` abstains on `Banks`, `Insurance` and `Investment Funds` only when the profile carries the canonical industry (normaliser v7 and later). Without a renormalise, `quality_value` silently never abstains on older stored profiles.

## Database

The run index and the source store live in Postgres 17 (milestone m-14; design/core/artifact-store.md, Run index on Postgres, and design/core/source-store.md, Storage).

- **Start the server:** `docker compose up -d` from the repo root. It runs `postgres:17.x` on port 5432 with user and password `lensgraph`, a named volume `pgdata`, and creates `lensgraph_sources` and `lensgraph_index` the first time the volume is made. Stop it with `docker compose down` (add `-v` to delete the data).
- **Settings:** `LENSGRAPH_PG_URL` (default `postgresql+psycopg://lensgraph:lensgraph@localhost:5432`), `LENSGRAPH_SOURCES_DB`, `LENSGRAPH_INDEX_DB`, `LENSGRAPH_RAW_BLOBS`, `LENSGRAPH_SOURCES_DIVERGENCE`. `.env.local` (git-ignored, per machine) only fills variables not already set in the shell or in `.env`; it never overrides either.
- **Tests do not use the Compose server.** They start their own Postgres from Homebrew, so install it once: `brew install postgresql@17` (keg-only; do not start it as a service). The fixtures fail with this hint if `/opt/homebrew/opt/postgresql@17/bin/pg_ctl` is missing; they never skip. A different path goes in the `postgresql_exec` ini option.
- **Cost of a test database** (`pg_dsn`, measured 2026-12-14; fixtures in `packages/lensgraph/tests/pg_fixtures.py`): a fresh database is a `CREATE DATABASE ... TEMPLATE lg_template STRATEGY file_copy` copy. Serial (`-n0`): about 0.033 s to create. Under `-n4` (full run): about 0.04-0.05 s setup per test. The default `WAL_LOG` strategy is slower (serial 0.040 s; `-n4` about 0.08-0.10 s), so `file_copy` stays. Dropping is the slow part when a test left a connection open: `DROP ... WITH (FORCE)` then takes about 0.12 s (it polls for the backends to exit; without a connection it takes 0.011 s, with or without `FORCE`). So teardown terminates the database's backends and drops the *previous* test's database; teardown is now about 0.05 s serial and 0.02-0.03 s under `-n4`. With `file_copy` create plus drop is about 0.08 s serial and 0.06-0.08 s under `-n4`, inside the budget; the last database of a session is left for the throwaway server to discard.
- **Cost of a source-store write on the test server** (measured 2026-12-14, `-n0`): one persist is about 6 ms (11 statements and a COPY, roughly 0.5 ms each; the first one on a new engine about 25 ms), so a `get` of three ranges is about 40 ms. The throwaway server already runs with `fsync=off`, `synchronous_commit=off` and `full_page_writes=off`, so commits are not the cost. The first Postgres test on each worker pays about 0.7 s to start that server: a store factory must request `pg_dsn_factory` in fixture setup, not inside the test, or the duration guard (which exempts only server start in setup) charges it to the test's call.

## Running

- **Campaign:** `uv run alpha-nodes campaign runs/m7_universe.yaml --store .lensgraph` (`lensgraph campaign` runs it too, without live progress). Costs real LLM money on the dev profile; the shipped file holds pilot values.
- **M10 demo (peer ranking):** `uv run alpha-nodes campaign runs/m8_demo.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph`. The run config's `nodes.peer_distribution.screen` is the peer screen (`countries`, `broker`, `min_mcap_usd`, `min_adv_usd`); `campaign.population.params` aliases the same mapping (a YAML anchor) so the two cannot drift. The first run of a day reads prices for every screen member (607 symbols, under a minute once stored to the day before, longer after a gap; the lab run `runs/m9_lab.yaml` extends GB and DE prices). Run it online: an `--offline` run excludes every peer whose prices stop before today and ranks against what is left (its memo is kept apart from the online one). Delisted symbols answer `empty` and are skipped for a week, except that 20 or more distinct delisted symbols answering consecutively abort the run (`GlobalFailure`: "20 entities in a row answered empty") and cache nothing, so a rerun meets them again (design/finance/providers.md, Exceptions); none was seen on the shared store (longest run 3). Check the result on the company page (Price tab) and in `documentation/research/m10-peer-ranking-demo.md`.
- **Leakage probe (M11.4):** `uv run python packages/alpha_nodes/scripts/probe_leakage.py --config runs/m9_lab.yaml --market GB --n 100 [--profile dev] [--store PATH] [--offline] [--seed 7] [--out PATH] [--concurrency 4]`. Loads the market's lab panel from the store (names from stored profiles; `--offline` fetches nothing), asks the model one year-and-company multiple-choice question per sampled (symbol, month-end), prints the text report and writes JSON (default `<store>/probe/probe_leakage-<market>-<time>.json`). It is one short call per question on the `dev` profile (Haiku 5.5, low effort; roughly 1k input tokens each, well under a cent per call, the report prints the exact cost), so `--n 100` costs about the price of a small campaign stage; the report's calls and cost lines are the record. The validity rule is in design/finance/lenses.md, `momentum_context`. The M11.5 run is in research/m11-ai-momentum-demo.md (verdict: not backtest-valid); a `Model token limit (2500) exceeded` line is one failed call counted as a miss, and a report with failed calls cannot price the run (cost unknown), so take the per-call cost from a pilot.
- **M11 demo (AI and baseline momentum side by side):** `uv run lensgraph run runs/m11_demo.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph` (needs `ANTHROPIC_API_KEY`; 20 candidates, `price_behaviour` and `momentum_context` with `nodes.momentum_context.samples: 5`, `dev` profile; about $0.09). Run it online once per day so `peer_distribution` is current (same screen as `runs/m8_demo.yaml`). Read the verdicts on the run's candidate page: `uv run alpha-nodes serve --store <store>`, then `#/runs/<run id>/candidate/<symbol>`. Then run the probe (previous item) as a `--n 10` pilot and the `--n 100` run, and record both in the research note.
- **Portfolio:** `uv run alpha-nodes portfolio runs/<campaign>.yaml --campaign ID [--holdings PATH] [--store PATH] [--offline]` builds the portfolio of a finished campaign from the YAML's `portfolio:` block and prints names, weights, sectors, ex-ante volatility, priors used, trades, total cost and notes, with the JSON path (`<store>/portfolios/<campaign id>/<portfolio id>.json`) last. Exit 2 with the message on a portfolio error. The campaign must have run with `draw: {node: signal_scores}`. When the block is in the campaign YAML, `alpha-nodes campaign` builds it by itself once the campaign finishes (`--no-portfolio` skips it; a failure there leaves the campaign stored and prints the exact rebuild command). Use the manual command to rebuild with new holdings, policy or costs without re-running the campaign. The block's `holdings:` path is relative to the config file.
- **Orders:** `uv run alpha-nodes orders runs/<campaign>.yaml --campaign ID [--portfolio ID] [--holdings PATH] [--account-value X] [--as-of YYYY-MM-DD] [--store PATH] [--offline]` re-sizes the stored portfolio's fixed target weights from closes on or before the trading day (default today) against your current holdings, adds the marketable limit orders and prints the ticket: the placement note, one row per order (side, symbol, shares, limit level with its unit, Day, flags) sells first, skipped trades, cash left, worst-case cash, notes, and the JSON path (`<store>/portfolios/<campaign id>/orders/<ticket id>.json`) last. `--account-value` sizes this ticket only; for IG (whose screens never show cash) always pass `--account-value <total from IG>`. The offset rule comes from an optional `execution:` sub-block of `portfolio:` (defaults in design/finance/portfolio.md, Orders). Exit 2 with the message when no portfolio is stored or `--as-of` is before its formation date. **Monthly routine:** screenshot the IG positions screen (all screens of a long list), run `uv run alpha-nodes holdings import shot1.png shot2.png --config runs/<campaign>.yaml --campaign ID` (one `dev`-profile model call; needs `ANTHROPIC_API_KEY`; answer the symbol prompts for names it cannot match, check the table, confirm; `--out` defaults to the config's `holdings:`; it prints the account value), run `alpha-nodes orders --account-value X`, place the sells, wait for their fills, then place the buys. **In the app instead:** `uv run alpha-nodes serve --config runs/<campaign>.yaml`, open the campaign's Portfolio tab, drop the screenshots in Orders, click Read, fix the flagged rows (symbol, skip, quantity), enter the account value from IG, then Accept; the ticket replaces the shown one. Set the expiry to "Day", not "Day (All Sessions)": the limit is set from regular-session closes and ranges, and extended-hours liquidity is thinner. Place orders in market hours where possible; an out-of-hours Day order is accepted at preview and is expected to wait for the next session (unconfirmed until the first real order).
- **MVP workflow (ranked Europe + US run to portfolio weights):** `runs/mvp.yaml` configures it end to end (log: research/mvp-demo.md). 1) Warm the data with no LLM spend: `uv run lensgraph run runs/mvp_warmup.yaml --store <main checkout>/.lensgraph` (a one-candidate run of `signal_scores`, whose registry, sources and nodes copy `runs/mvp.yaml`; a test keeps them equal; the first fetch of about 1,050 members took 17 minutes and takes DuckDB's write lock, so run one such job at a time). 2) Run the campaign: `uv run alpha-nodes campaign runs/mvp.yaml --store <main checkout>/.lensgraph` (needs `ANTHROPIC_API_KEY`; the file holds a USD 0.20 pilot budget, set `max_llm_cost_usd: 10` for a full run); it builds the portfolio when it finishes. 3) Rebuild the portfolio with new costs or holdings: `uv run alpha-nodes portfolio runs/mvp.yaml --campaign ID --store <main checkout>/.lensgraph`. **Live variant:** `runs/mvp_live.yaml` is the hand-tuned live copy (a `quality_value` gate needing +2, `total_min: 80` split 24/24/32, `max_llm_cost_usd: 5`) with `account_value: 40000`, `holdings: holdings/ig.yaml` (gitignored; starts as `[]`, since a missing file stops the campaign before it starts and the import needs a finished campaign: run it, import the IG screenshots, then rebuild with step 3) and an explicit `execution:` block (defaults); a test keeps the shared setup (wiring, screen, strata, costs) equal to `runs/mvp.yaml`. 4) Review the Overview and Portfolio tabs in `uv run alpha-nodes serve --store <main checkout>/.lensgraph --config runs/mvp.yaml` (`--config` enables the Portfolio tab's import of IG positions screenshots and order ticket; needs `ANTHROPIC_API_KEY`, and a campaign or CLI run holding the store gives "store busy").
- **Serve (live progress UI):** `uv run alpha-nodes serve --store .lensgraph` (add `--config <campaign yaml>` for the Portfolio tab's write actions).
- **Signal lab:** `uv run alpha-nodes lab runs/m9_lab.yaml [--store PATH] [--out PATH] [--offline]`. The store is `--store`, else `LENSGRAPH_STORE_ROOT`, else `.lensgraph`. The shared store: `uv run alpha-nodes lab runs/m9_lab.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph`. `--offline` never calls a provider. `runs/lab_us_broad.yaml` runs the lab on the top 1000 US listings by market cap beside the pinned 99; `runs/lab_gb_costs.yaml` is the GB cost study.

## CLI reference (lensgraph)

Click CLI `lensgraph`. Design context: `documentation/design/core/run-config.md`, `source-store.md`, `campaigns.md`.

### Common behaviour

- Store root: `--store`, else `LENSGRAPH_STORE_ROOT`, else `.lensgraph`: the directory for run-output blobs and events logs. The run index and the source store are Postgres databases named by the settings (`LENSGRAPH_PG_URL`, `LENSGRAPH_INDEX_DB`, `LENSGRAPH_SOURCES_DB`), not by `--store` (design/core/artifact-store.md, Store location, settings and test databases).
- `.env`: both CLIs (`lensgraph`, `alpha-nodes`) load a `.env` in the working directory (python-dotenv) before the command, never overriding a variable already set, so `ANTHROPIC_API_KEY` can live there.
- `run` and `campaign` print `run id:`, `store:`, a `nodes:` line (counts by status, zero counts omitted, e.g. `nodes: 21 ok, 2 failed, 3 skipped`) and one `failed: <node>[<candidate>]: <first line of the error>` line per failed node (capped at 20, then `… and N more`; skipped nodes are counted, not listed). An aborted run prints the same status lines (from `RunAborted.result`).
- Exit codes: 0 ok (failed nodes are data), 2 config or params error (one line on stderr), 3 aborted run (what finished is stored and shown by the finance app).

### `lensgraph run`

`lensgraph run CONFIG.yaml [--store PATH] [--invalidate NODE]... [--no-cache] [--profile NAME] [--offline] [--dump-prompts DIR] [--path DIR]...`

- `--invalidate NODE`: that node and its descendants are recomputed. `--no-cache`: no memo hits.
- `--profile NAME`: forces a model profile on every AI node (sets `profile_override`).
- `--offline`: overrides `sources.offline` for the run (error when the config has no `sources`).
- `--dump-prompts DIR`: writes each AI call's prompt, schema and answer (design: `ai-nodes.md`, Prompt dump). A memo hit dumps nothing, so add `--invalidate NODE`.
- `--path DIR`: prepended to `sys.path` before `registry` and `services` are imported.
- Credentials are checked before any work (`ai-nodes.md`, Model profiles): a missing API key exits 2.

### `lensgraph sources`

All subcommands read only the `sources:` section of the `--config` file (`config.load_sources_config`: validated as strictly as in a run, other top-level blocks ignored), so a lab config such as `runs/m9_lab.yaml` works; a file without one exits 2 naming it.

- `lensgraph sources status --config YAML [--store PATH] [--dataset NAME] [--suspect]` reads the source database (`LENSGRAPH_PG_URL`, `LENSGRAPH_SOURCES_DB`) through `PostgresSourceStore.facts_summary()` and `suspect_facts()`, for the datasets the `sources:` section names, and prints, per dataset and provider: attempted entities (from the fetch-attempt log, so including ones whose fetches all failed), covered ranges per entity, attempts by kind, suspect and rejected row counts and rows per `normaliser_version` (all over every stored version). `--suspect` also lists each suspect row (entity, key columns, reasons). `--config` is required (it names the datasets and builds the providers, offline); the report shows the provider's current version and flags stale rows (`STALE n rows`); a dataset served from the checkout's own database after a schema divergence is marked `(local)`; a row a `renormalise` left unchanged keeps its old stamp, so staleness clears once a run at the current version is logged. Exit 0; exit 2 without `--config`, for an unknown `--dataset`, or when the database cannot be reached.
- `lensgraph sources renormalise DATASET PROVIDER [--retract] --config YAML [--store PATH]` calls the source store's `renormalise` offline and prints the normaliser version, raw responses read and rows written. `--retract` also deletes fact keys the current normaliser no longer produces and prints `rows retracted: <n>`. The store keeps no catalog config, so `--config` is required. Exit 2 for an unknown dataset or provider.
- `lensgraph sources expire DATASET PROVIDER [ENTITY ...] [--entities-file F] --config YAML [--store PATH]` calls the source store's `expire` (TTL semantics) and prints the count expired and the unknown entities. `--entities-file` takes one entity per line and adds to the arguments; with no entities at all it exits 2, so nothing expires by accident. Exit 2 too for a date-axis dataset, an unknown dataset or provider, or an unreachable source database.
- `lensgraph sources upgrade --config YAML [--dry-run]` upgrades the shared source database (the sources DSN from the settings: `LENSGRAPH_PG_URL`, `LENSGRAPH_SOURCES_DB`) to the datasets the `sources:` section names, and prints one line per dataset: `created`, `unchanged` or `added columns <names>` (`--dry-run`: `would create`, `unchanged`, `would add columns <names>`, changing nothing). Exit 2 when the change is not additive (nothing changed), the catalog or config is invalid, or the database is unreachable.

### `lensgraph glossary`

`lensgraph glossary DIR` lists entries as `status  id  fields`, drafts first, and exits non-zero on a validation error.

### `lensgraph campaign` and `campaign-report`

- `lensgraph campaign CONFIG [--store DIR] [--profile NAME] [--offline] [--path DIR]...` loads the `CampaignConfig` and registries (`campaign_registry`, else the default) and runs `acampaign`. `--profile` and `--offline` act as in `run`.
- After each batch it prints `progress_line`, e.g. `batch 3: drew 20 (Energy 4, ...) | accepted 17/50 | evaluated 60/400 | cost $1.20/$20.00`.
- At the end it prints the store, then `render_campaign_text` (`lensgraph.campaign.report`): a header (campaign id, snapshot hash, stop reason, evaluated, accepted, cost), a fixed-width per-stratum table (target, available, drawn, rejections per stage / acceptance / review, accepted, pass rate), a `Shortfall` section (stratum, accepted/target, reason) or `Quotas met`, and the review rejections with their reasons.
- It writes `<store>/campaigns/<campaign_id>/campaign.json` (the `CampaignResult`); it writes no run reports (the finance app shows the runs).
- Exit 0 for every stop reason, a shortfall included (a shortfall is a result); a `RunAborted` prints what finished and exits 3; a config, registry or params error is a one-line exit-2 error.
- `lensgraph campaign-report CAMPAIGN_ID [--store DIR]` re-renders the text from the stored result blob.
- The campaign page and live events are in the finance app (`documentation/design/frontend.md`).
