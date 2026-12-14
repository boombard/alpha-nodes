# Artifact store, run index and reporting

Where run outputs live (blob store, run index, memo cache lookup), where each checkout's stores are (`StoreLocation`, the Postgres server, settings, test databases), how a citation resolves to a stored output, and what core keeps for the run view (`LineChart`).

## Artifact store and run index

Everything a report or a future frontend needs:

- **Blob store**: content-addressed outputs (Parquet for frames, JSON for models), keyed by hash.
- **Run index** (Postgres, one database per checkout; Run index on Postgres, below):
  - `runs` (id, config, started/finished, status, totals)
  - `memo` (memo_key, output hash): the memo cache lookup
  - `node_results` (run_id, candidate, node, memo_key, output_hash, status, error,
    duration, cache_hit, `seq`: the row's position within its run, assigned on insert)
  - `verdicts` (flattened LensVerdict per run/candidate/lens)
  - `dossiers`
  - `llm_calls` (tokens, cost, attempts, `rejections_json`: the JSON list of retry reasons, `seq`): one row per model call made this run (cache hits
    record none); cost from the bundled genai-prices snapshot, NULL for unknown models
  - `plan_nodes`, `plan_edges` (each with `seq`): the plan graph (node kind and scope; edge kwarg and optionality),
    written at run start so reports and live views can draw the DAG
  - Campaign tables (ordering is an explicit `seq` column):
    `campaigns` (id, config, snapshot hash, status `running|ok|aborted|failed`, result hash),
    `campaign_runs` (the per-candidate-set runs, with batch and stage), `campaign_draws` (batch,
    stratum, candidate), `campaign_decisions` (candidate, stratum, batch, stage, outcome, rule,
    reason, run id). The `CampaignResult` is a blob; `campaigns.result_hash` points to it. The
    methods are the `CampaignIndex` protocol; restarting a campaign id discards that campaign's
    rows, in one transaction (domain tables with a foreign key to `campaigns` cascade with them).
  - **Reads.** The index also has `list_runs()` and `list_campaigns()` and implements the
    `RunReader` protocol (`run_info`, `run_config`, `plan_graph`, `node_results`, `llm_calls`) and
    the `CampaignReader` protocol (`campaign_record`, `campaign_draws`, `campaign_decisions`,
    `campaign_runs`), every ordered read in `seq` order.
- Any citable id resolves to a stored output: `(run_id, candidate, node[, field/item])` → blob.
  That is the drill-down path for "show me the prices behind this claim". Implemented in
  `lineage.resolve_citation`: it needs no table, because a verdict's provenance `input_hashes`
  name the blob behind each cite (`n`, `n.field`, `n[id]`); unresolvable cites raise
  `UnresolvedCitation`.
- Interfaces `BlobStore` and `RunIndex`. The blob store is a single fsspec-backed
  implementation (`FsspecBlobStore`) selected by URL: `file://` locally (`FileBlobStore`),
  `memory://` in tests (`InMemoryBlobStore`), `s3://` with `s3fs` installed. Encoding is
  the same everywhere (Parquet, JSON envelopes, no pickle). The run index is `PostgresRunIndex`.
  The memo cache *is* the blob store plus an index lookup by memo_key.

## Run index on Postgres

Status: designed in TASK-235 with the user (2026-12-14, overview D30), built by M14 (TASK-236 to
TASK-246). Until the switch-over (TASK-241) the code runs on `DuckDBRunIndex`, whose read-only open
(`open_read_only`), lock wait (`lock_wait_s`) and `StoreLocked` go with M14.

- **One implementation.** `PostgresRunIndex` (`lensgraph.store.pg_index`, SQLAlchemy Core, psycopg 3,
  no ORM) implements `RunIndex`, `CampaignIndex`, `RunReader` and `CampaignReader`.
  `PostgresRunIndex.open(dsn)` checks the server major and upgrades the schema.
- **One database per checkout.** `lensgraph_index` (`Settings.index_db`) on main, `wt_<name>` in a
  worktree, on the same server as the shared source store. A worktree's index starts as a copy of
  main's (`lensgraph db clone-index`: `pg_dump | pg_restore`, online, so main may be running a
  campaign) and its run-output blobs and events logs as an APFS clone of main's store root, so memo
  hits and old campaigns carry over. Nothing is written back. Run-output blobs and events logs stay
  on the filesystem under the checkout's store root.
- **A worktree's database goes when the worktree goes, however it is removed** (Orca, `finish`,
  converge, `git worktree remove`, or deleting the folder). No single hook sees every removal, so
  cleanup is a reconciliation, not an event:
  - `lensgraph db clone-index` records the owning worktree's absolute path on the database
    (`COMMENT ON DATABASE`).
  - A `wt_` database is **orphaned** when its recorded folder no longer exists, or the folder exists
    in this repository but `git worktree list` no longer lists it. An owner folder that belongs to a
    different repository (`git rev-parse --git-common-dir` differs) is **foreign**: this checkout
    cannot tell whether it is live, so it is skipped. `lensgraph db prune [--dry-run]` drops every
    orphan (ending its connections first) and prints each one. It never drops the shared databases,
    a name without the `wt_` prefix, a foreign database, or one with no recorded owner;
    `lensgraph db status` lists those and the orphans.
  - The sweep runs whenever a worktree is set up (`scripts/orca-setup.sh`), and from every removal
    path that offers a hook (`finish`, converge), which only makes it sooner. So a database left by
    an unhooked removal lasts at most until the next worktree is created or `db prune` runs.
  - Setup claims `wt_<name>` with `lensgraph db clone-index --claim`: it keeps the database its own
    worktree owns (a re-run), replaces one left by a gone worktree or with no owner, and refuses one
    owned by another existing worktree. The name is the folder name when that is exact in
    `[a-z0-9_]` and short enough, else it carries a short hash of the folder's path.
- **Schema.** The fixed tables are an Alembic set (`index`, version table `alembic_version_index`).
  The index upgrades itself on open: it is private to its checkout, so nothing else depends on its
  old layout. Times are `TIMESTAMPTZ`, read back as aware UTC; JSON payloads are `JSONB` except
  where a value is compared as text.
- **Ordering.** Every ordered read orders by an explicit `seq` (never a row id or scan order). Per-run
  and per-campaign `seq` is `MAX(seq)+1` inside the inserting transaction, under a transaction
  advisory lock on the run or campaign id, so concurrent writers never collide. `save_memo` is an
  `ON CONFLICT (memo_key)` upsert. Replacing a run or campaign (delete, then insert) is one
  transaction.
- **Concurrent access.** Any process reads while another writes (MVCC): the web server reads a
  running campaign's rows live, and the campaign loop never waits for a viewer. There is no read-only
  open, no lock wait and no `StoreLocked`.
- **Domain tables.** A domain adds its own Alembic set (`lensgraph.db.migrate.MigrationSet`: name,
  script location, version table) applied to the same database with `upgrade_set`, with foreign keys
  into the core tables; lensgraph never names it. Finance's set (`alembic_version_finance`: accounts,
  portfolios, order tickets, notices) is in design/finance/portfolio.md, Accounts and storage.

## Store location, settings and test databases

- **`StoreLocation`** (`lensgraph.store.location`, frozen) is the one value every entry point
  (`arun`, `acampaign`, `build_source_store`, the CLIs, the web server) takes instead of a store root:
  `root` (run-output blobs at `root / "blobs"`, events logs, sidecars), `index_dsn`, `sources_dsn`,
  `raw_blobs` and `sources_divergence`. `StoreLocation.from_settings(settings, root)` builds it;
  `--store` still names the root directory.
- **Settings** (`lensgraph.config.Settings`, env prefix `LENSGRAPH_`): `pg_url` (the server),
  `sources_db`, `index_db`, `raw_blobs` (None: `root / "raw"`) and `sources_divergence`
  (`fail` | `local_copy`, default `fail`). `load_env` reads `.env` (shared by every checkout through a
  symlink; holds the server URL and API keys), then the gitignored `.env.local` (per worktree, written
  by `scripts/orca-setup.sh`: `INDEX_DB`, `RAW_BLOBS`, `SOURCES_DIVERGENCE=local_copy`), never
  overriding a variable already set.
- **Tests** never touch the Compose server. pytest-postgresql in process mode (Homebrew
  `postgresql@17`, `fsync` and synchronous commit off) starts one server per xdist worker, which must
  report `POSTGRES_MAJOR`; a template database per worker is migrated with every migration set once,
  and each test gets a fresh database from it (`CREATE DATABASE ... TEMPLATE`). In tests the index
  and sources DSNs point at the same database, which is why each Alembic set has its own version
  table.

## Reporting: run view

`lensgraph` writes no report and ships no viewer. The run view (`RunView`), its builder over the
run index and blobs, and the app that shows it live in the finance app: see
[../frontend.md](../frontend.md) (Views, App). Core keeps what the view builds on: `resolve_citation`
(`lensgraph.lineage`), `lensgraph.citations`, `lensgraph.units` (`format_value`) and
`lensgraph.glossary` (`Glossary.export`).

- **`LineChart`** (`lensgraph.charts`) is a core value type (title, shared `x` dates, named
  `series` of floats or null, optional `y_label`) that a node may output and a claim may cite.
  Optional `notes` maps a series name to one free-text note per `x` point (`None` = no note), e.g.
  why a point is missing; every key must be a series and every list as long as `x`. A chart stored
  without `notes` still loads. Viewers draw a cited `LineChart` as a chart and show a point's note
  in its tooltip and as a list under the chart; domains only output `LineChart`s and need no app code.
