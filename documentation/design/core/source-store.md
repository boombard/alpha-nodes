# Source store (layer 1 cache)

The point-in-time store for fetched data: datasets, providers, coverage, TTL, append-only facts, raw and canonical layers, repairs and checks. Shared across runs and keyed by data identity, never by code.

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
  and relabels are both kept. Facts live in one DuckDB table per dataset, built from
  `Dataset.frame_schema` with typed columns (never JSON rows); bookkeeping columns (`fetch_id`, `first_seen_at`,
  `normaliser_version`, `version_seq`) don't count as a change. The latest version of a key is the one with the greatest `version_seq`, drawn from a store-wide sequence.
  - Each `renormalise` run is logged; it keeps, per key, the row from the newest raw response, so restated keys add nothing when the normaliser is unchanged.
  - The one exception is `renormalise(..., retract=True)` (opt-in, never implied): it deletes every version of a fact key that no stored raw response produces under the current normaliser (after the settled-only cut), per (entity, params) group. It exists because a normaliser fix that stops emitting a key (a provider's fake bar, say) cannot otherwise remove the rows an older version stored, and nothing is re-downloaded. Groups without stored raw responses are left alone, coverage is unchanged, and the deletions, appends and a `renormalisations` log row (`rows_retracted`) are one transaction.
  - `query` serves the first provider in the chain that holds any fact for the request, then applies `as_of` and quality filters (never falling through to a fallback because of them).
- **Facts tables gain columns, never lose them.** Opening a store adds any schema column a dataset's
  existing facts table lacks (`ALTER TABLE ... ADD COLUMN`, plain SQL; NULL on old rows until
  `renormalise` rewrites them). Columns are never dropped or retyped.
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
  - **`revision(datasets)`** is the read that exposes these two logs to memo keys: a deterministic token of the latest `renormalisations` and `expirations` `seq` per dataset (any provider), the same across ordinary fetches and changed by any renormalise (with or without `retract`, even one writing 0 rows) or expire of that dataset only. It works on a read-only store and raises `ValueError` for an unknown dataset. Shared nodes put it in their memo salt (design/core/nodes.md, Memoization).
  - Freshness is checked *per requested interval*, not as a global "fetched recently" gate.
- **As-of queries**: `query(dataset, entity, range, as_of)` returns the latest version of
  each key with `known_at` before the end of the `as_of` day (UTC); `as_of=None` is latest. Datasets whose provider can't supply real publication
  times are marked `pit_reliable = false`. As-of runs warn, or refuse via config, when a
  deterministic lens depends on them.
- **Read-only open** (`DuckDBSourceStore(..., read_only=True)`, `build_source_store(..., read_only=True)`):
  for viewers such as the web app's company page, which read the profile with `query` and must never
  take the write lock (a read-write open could block a campaign starting). It opens the file with a
  DuckDB read-only connection and runs no schema statement. `FileNotFoundError` if the file is
  missing, `StoreLocked` if another process holds it (an expected state while a campaign runs), and
  `ensure`, `get`, `expire` and `renormalise` raise `RuntimeError("read-only source store")`. `query`
  and the log reads work as usual. The caller opens it for one call and closes it.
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

Operator commands for this store (`sources status|renormalise|expire`): [../../operations.md](../../operations.md), CLI reference.
