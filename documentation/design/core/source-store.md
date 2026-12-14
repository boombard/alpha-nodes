# Source store (layer 1 cache)

The point-in-time store for fetched data: datasets, providers, coverage, TTL, append-only facts, raw and canonical layers, repairs and checks, and how it is stored (Postgres, shared by every checkout). Shared across runs and keyed by data identity, never by code.

## Source store (layer 1 cache): generic mechanics

The core provides the mechanics. Domains define datasets and providers (finance: [../finance/providers.md](../finance/providers.md)).

- **Clock**: the store exposes its `Clock` as `SourceStore.clock`; callers take "today" (fx dates,
  population snapshots) from it, so replays with a fake clock stay deterministic.
- **Dataset**: a name + canonical schema + key columns + a *coverage axis* (a date, a
  period, or none for snapshot data) + a TTL policy.
- **Provider**: an adapter that fetches a dataset slice and maps it to the canonical
  schema. It classifies outcomes as `ok`, `empty`, `error` (transient → retry/backoff,
  never cached), or `GlobalFailure`.
  - **`empty` is entity-level**: the provider has nothing at all for this entity (unknown or
    delisted ticker). A known entity whose requested range simply has no rows (weekend,
    holiday, today before the close, a week without news) is `ok` with an empty frame and
    `settled_through`, so coverage records the range like any other. This is why coverage
    keeps one `empty_at` per (dataset, entity, provider, params), not per interval. While
    a cached `empty` is fresh the store fetches nothing for the entity but still serves any
    facts it already holds (a delisted ticker keeps its history).
  - Providers are swappable (e.g. a free feed now, a paid one later). The core knows a
    provider only through what it **declares**: entities per request (`max_batch`, 1 =
    no batching), a rate-limit policy (max concurrency, requests/s, burst, backoff
    schedule, give-up thresholds), per dataset whether it is `pit_reliable`, and optionally per
    dataset the most history items it can supply per entity (`max_history`; missing = unknown).
    The store exposes `history_limit(dataset)`: the largest value over the dataset's provider
    chain (any may serve it), or None when any provider in the chain declares none.
  - The core does the scheduling: gap-fill produces (entity, interval) work items, groups
    them up to `max_batch`, and runs them through one shared limiter per provider. On a
    rate-limit outcome the whole provider pauses (not just one request). After the
    declared number of consecutive rate-limit episodes or connection failures the
    provider raises `GlobalFailure`. Each work item is persisted as soon as it finishes,
    so a re-run after a stop resumes from the gaps.
  - **Circuit breakers** (both off by default, per provider, counted in completion order over
    *distinct entities*: an entity's retries count once). `RateLimitPolicy.max_consecutive_errors`
    raises `GlobalFailure` (naming provider, streak length and last message) after that many
    entities in a row whose final outcome is `error`, so a systemic failure isn't retried
    entity by entity across the universe. `max_consecutive_empty` does the same for `empty`
    (a provider incident or throttling disguised as "not found"); while an empty streak is open
    its outcomes are withheld from persistence, handed over when a non-empty outcome breaks the
    streak or the run ends below the threshold, and **not cached** when it trips (the
    attempts are still logged as `empty`, noting the breaker), so the next run asks again.
    The streak is provider-wide (shared by every dataset's `ensure` call), but each withheld
    `empty` is persisted, or logged on a trip, under the dataset of the call that fetched it.
    `ok` resets both streaks, `empty` the error streak, `error` the empty streak; rate limits
    and `unreachable` keep their own thresholds and leave these streaks alone.
  - **Normalise failures are entity errors.** If `normalise` (or the settled cut or version
    append) raises for an `ok` outcome, the store logs an `error` attempt starting
    `normalise:` (exception and payload hash), caches nothing for that item (no raw-response
    row, coverage or facts; the blob may stay) and does not retry it. Other entities are
    persisted as usual; once the provider level finishes, `SourceUnavailable` names the dataset,
    entity, provider and message.
  - **Settled data only.** For time-axis datasets the provider reports, per entity, the
    latest *settled* point (e.g. the last completed trading day in the exchange's
    timezone). Rows after it are not stored as facts and coverage stops there, so a live,
    still-changing bar never becomes an append-only version.
- **Facts are append-only, with one exception.** Each row carries `provider`, `fetch_id`, `first_seen_at`, and
  `known_at`: the provider-reported publication time (e.g. filing date) when available,
  else `first_seen_at`. A re-fetch or renormalise that changes a row's canonical values **or
  its labels** (`repairs`, `quality`, `quality_reasons`) adds a new version, so restatements
  and relabels are both kept. Facts live in one table per dataset (`facts_<dataset>`), built from
  `Dataset.frame_schema` with typed columns (never JSON rows); bookkeeping columns (`fetch_id`, `first_seen_at`,
  `normaliser_version`, `version_seq`) don't count as a change. The latest version of a key is the one with the greatest `version_seq`, drawn from a store-wide sequence (`fact_version_seq`).
  - Each `renormalise` run is logged; it keeps, per key, the row from the newest raw response, so restated keys add nothing when the normaliser is unchanged.
  - The one exception is `renormalise(..., retract=True)` (opt-in, never implied): it deletes every version of a fact key that no stored raw response produces under the current normaliser (after the settled-only cut), per (entity, params) group. It exists because a normaliser fix that stops emitting a key (a provider's fake bar, say) cannot otherwise remove the rows an older version stored, and nothing is re-downloaded. Groups without stored raw responses are left alone, coverage is unchanged, and the deletions, appends and a `renormalisations` log row (`rows_retracted`) are one transaction.
  - `query` serves the first provider in the chain that holds any fact for the request, then applies `as_of` and quality filters (never falling through to a fallback because of them).
- **Facts tables gain columns, never lose them.** A new schema column is added by
  `lensgraph sources upgrade` (`ALTER TABLE ... ADD COLUMN`; NULL on old rows until `renormalise`
  rewrites them), never by opening a store (Storage, Schema hash and divergence). Columns are never
  dropped or retyped.
- **Coverage = interval sets** per (entity, dataset, provider, params). It records the
  *requested* ranges that were successfully fetched, not the returned dates, so
  weekends/holidays are not "gaps". Gap-fill fetches only the missing intervals, including
  holes in the middle.
- **Fetch-attempt log**: every attempt with outcome and timestamp. `empty` outcomes are
  cached with their own (shorter) TTL, so a delisted entity isn't re-requested every run.
  Errors are not cached.
- **TTL semantics** (pure logic in `lensgraph.sources.coverage`):
  - Settled coverage on a date axis **never expires**. Settled history changes only when
    the provider reports `restated_before` (earlier facts changed; coverage before that day
    is dropped so it is refetched) or through `renormalise`.
  - `Dataset.ttl` (e.g. prices 1 day, profiles 90 days) governs the **unsettled tail**
    (requested days after the last settled day) and **snapshots** (axis "none").
  - `Dataset.empty_ttl` governs `empty` outcomes. `error`, `rate_limited` and `unreachable`
    change nothing and are never cached.
  - **`expire(dataset, provider, entities)`** is the operator's way to force a re-fetch of stored
    snapshots (axis "none") before their TTL runs out. It clears `snapshot_at` and `empty_at` in the
    entity's coverage (every `params` variant), so the next `get`/`ensure` sees the snapshot as due and
    fetches it. Nothing else changes: raw responses and fact versions are kept, the re-fetch appends
    versions as usual, and `as_of` reads before it still see the old ones. A cached `empty` outcome is
    cleared too, so an expired entity is never answered from the empty cache. Entities with no stored
    coverage are skipped and counted as unknown; it returns the number expired. Date-axis datasets raise
    `ValueError`: their settled coverage never expires by design. Each call is logged (an `expirations`
    row: dataset, provider, time, count, unknown entities), as `renormalise` runs are. Only the
    `provider` named is expired; a fallback provider's own coverage is untouched.
  - **`revision(datasets)`** is the read that exposes these two logs to memo keys: a deterministic token of the latest `renormalisations` and `expirations` `seq` per dataset (any provider), the same across ordinary fetches and changed by any renormalise (with or without `retract`, even one writing 0 rows) or expire of that dataset only. It raises `ValueError` for an unknown dataset. Shared nodes put it in their memo salt (design/core/nodes.md, Memoization).
  - Freshness is checked *per requested interval*, not as a global "fetched recently" gate.
- **As-of queries**: `query(dataset, entity, range, as_of)` returns the latest version of
  each key with `known_at` before the end of the `as_of` day (UTC); `as_of=None` is latest. Datasets whose provider can't supply real publication
  times are marked `pit_reliable = false`. As-of runs warn, or refuse via config, when a
  deterministic lens depends on them.
- **Offline mode**: no fetching at all. Serve from the store or fail. Used in tests and
  for reproducible reruns.
- **Raw layer, then canonical layer.** Every provider response is kept verbatim and
  immutable (`raw_responses`: provider, request, payload blob, fetched_at, library version).
  Canonical facts are *derived* from raw by the adapter's `normalise()`, stamped with a
  `normaliser_version`.
  - When a new quirk is discovered and the adapter is fixed, `renormalise(dataset,
    provider)` rebuilds canonical facts from stored raw responses. **No re-download.**
  - This is the answer to "the data had to be corrected later".
- **Repairs and checks** run inside normalisation, declared per dataset/provider:
  - **Repairs**: deterministic, known fixes (e.g. pence → pounds, percent → fraction).
    They are applied and recorded per row in a `repairs` column (e.g. `["gbp_minor_unit"]`).
  - **Checks**: invariants that can't be fixed with certainty (e.g. a balance sheet that
    doesn't balance, a 100× day-over-day jump). The value is kept, and the row gets a
    `quality` status (`ok`/`suspect`/`rejected`) with reasons. `rejected` rows are
    excluded from queries by default. `suspect` rows are served, with reasons.
  - Downstream, an input carrying suspect rows lowers that input's sufficiency (and so
    coverage, lens weight and dossier confidence). It also surfaces as a `data_quality`
    warn flag that cites the check. Nothing is silently "fixed" beyond the declared repairs.

## Storage (Postgres)

Status: designed in TASK-235 with the user (2026-12-14, overview D30), built by M14 (TASK-236 to
TASK-246). Until the switch-over (TASK-241) the code still runs on `DuckDBSourceStore`, which holds a
single-writer file lock and has a read-only open; both go with M14.

- **One implementation.** `PostgresSourceStore` (`lensgraph.sources.pg_store`) on SQLAlchemy Core
  and psycopg 3; no ORM, no second backend. DuckDB stays only in the `dev` group, for the one-off
  migration script and the panel-load comparison (TASK-245).
- **Where it lives.** One Postgres 17 server (Docker Compose locally; `lensgraph.db.engine.POSTGRES_MAJOR`
  is checked against the server on open and against the Compose image tag in a test). The source store
  is **one shared database** (`Settings.sources_db`, default `lensgraph_sources`) that every checkout
  and process reads and writes at once, so fetched data outlives the worktree that fetched it. Entry
  points get its DSN from `StoreLocation.sources_dsn` (design/core/artifact-store.md, Store location).
- **Raw payloads** go to one shared, content-addressed blob directory (`StoreLocation.raw_blobs`:
  main's `.lensgraph/raw`; `<root>/raw` when unset), apart from run-output blobs. `FileBlobStore`
  writes temp-then-rename, so two processes writing the same hash are safe.
- **Fixed tables are Alembic-owned** (migration set `sources`, version table
  `alembic_version_sources`): `raw_responses`, `attempts`, `coverage` (primary key dataset, entity,
  provider, params; `params` is canonical JSON text), `renormalisations`, `expirations`,
  `dataset_schemas`, and the sequences `fact_version_seq` and `log_seq`. Times are `TIMESTAMPTZ` and
  read back as aware UTC; list columns are `text[]`.
- **Facts tables are not in Alembic.** Each is built from `frame_schema` (`pg_schema.FactsSchema`):
  the canonical columns with SQL types, then the meta columns (entity, provider, params, fetch_id,
  first_seen_at, known_at, normaliser_version, `repairs`, quality, `quality_reasons`, `version_seq`)
  and an index on (entity, provider, params, keys, `version_seq` descending).
- **Writes.** One transaction per persisted outcome (raw-response row, attempts, coverage, facts), as
  before. Facts are COPYed into a temporary staging table, then one `INSERT ... SELECT` keeps the rows
  whose key is new or whose canonical values or labels are distinct from the latest version.
  `coverage` is an `ON CONFLICT` upsert.
- **Concurrency.** Readers never wait and never block a writer (MVCC); there is no lock file, no
  read-only open and no `StoreLocked`. A process sees another's facts as soon as that persist commits,
  without reopening. The persist transaction takes a transaction advisory lock on (dataset, entity,
  provider, params), so two processes fetching the same entity never add the same version twice;
  other entities proceed in parallel. `renormalise` takes the same lock per (entity, params) group and
  `expire` per coverage row it rewrites, so neither races a fetch. The coverage state is read under the lock.

### Schema hash and divergence

- **Schema hash per dataset.** `dataset_schemas` (dataset, `schema_hash`, `columns`, `updated_at`)
  records each facts table's layout. The hash is SHA-256 of the canonical JSON of the column names
  and SQL types, the key columns and the meta-column layout version (`FactsSchema.meta_version`);
  column order does not change it.
  `dataset_schemas.columns` holds the full `FactsSchema` JSON (dataset, column types, keys, meta version),
  so a later open can check that a difference is additive without reading the table.
- **Opening never alters the shared database.** On open, per dataset:
  - no row in the shared database: create the facts table and record the hash there (a new dataset is
    shared at once);
  - same hash: shared;
  - different hash: `sources_divergence` (`Settings`, `StoreLocation`) decides.
    - `fail` (the default; main): `SourceSchemaMismatch`, naming the dataset, both hashes and
      `lensgraph sources upgrade`.
    - `local_copy` (worktrees; set by their `.env.local`): that dataset is routed to the checkout's
      own database (the run-index database), which must be a different database from the shared one
      (checked only when a copy is needed). Its facts, coverage, raw-response rows, attempts,
      renormalisation and expiration logs are then all read and written there. On first open (no
      local `dataset_schemas` row) the store creates the local facts table with the branch's schema
      and copies the shared rows of that dataset only: facts (the columns both schemas have, new
      columns NULL), coverage, raw-response rows and attempts. The renormalisation and expiration
      logs are not copied. It then sets the local sequences past the copied maxima. A local row
      with another hash is a stale copy: the local table and that dataset's local rows are dropped
      and rebuilt from shared, so local-only fetches made on the old schema are lost. Later
      fetches stay local and are lost with the worktree; every other dataset stays shared.
      `routing()` reports per dataset. `attempts()`, `renormalisations()` and `expirations()` merge
      the shared and local rows by time.
  - A difference that is not additive (a dropped or retyped column, changed keys) raises
    `SchemaNotAdditive` in both modes.
- **Upgrade.** `lensgraph sources upgrade --config YAML [--dry-run]`, run on main after a schema
  change lands, is the only path that alters the shared database: the Alembic upgrade, then per
  dataset create a missing facts table or `ALTER TABLE ... ADD COLUMN` and update the stored hash, all
  in one transaction. A non-additive change aborts it with nothing changed. Until it runs, main fails
  on open for that dataset and worktrees on the new schema use local copies.

`sources status` reads the store through `facts_summary()` (rows, suspect and rejected counts per dataset, provider and normaliser version, with the dataset's routing) and `suspect_facts(dataset, provider, limit)`.

Operator commands for this store (`sources status|renormalise|expire|upgrade`): [../../operations.md](../../operations.md), CLI reference.
