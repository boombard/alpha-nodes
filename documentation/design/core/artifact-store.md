# Artifact store, run index and reporting

Where run outputs live (blob store, run index, memo cache lookup), how a citation resolves to a stored output, and what core keeps for the run view (`LineChart`).

## Artifact store and run index

Everything a report or a future frontend needs:

- **Blob store**: content-addressed outputs (Parquet for frames, JSON for models), keyed by hash.
- **Run index** (DuckDB):
  - `runs` (id, config, started/finished, status, totals)
  - `node_results` (run_id, candidate, node, memo_key, output_hash, status, error,
    duration, cache_hit, `seq`: the row's position within its run, assigned on insert, never a DuckDB
    rowid; older files get the column added on open)
  - `verdicts` (flattened LensVerdict per run/candidate/lens)
  - `dossiers`
  - `llm_calls` (tokens, cost, attempts, `rejections_json`: the JSON list of retry reasons): one row per model call made this run (cache hits
    record none); cost from the bundled genai-prices snapshot, NULL for unknown models
  - `plan_nodes`, `plan_edges`: the plan graph (node kind and scope; edge kwarg and optionality),
    written at run start so reports and live views can draw the DAG
  - Campaign tables (portable SQL; ordering is an explicit `seq` column, never a DuckDB rowid):
    `campaigns` (id, config, snapshot hash, status `running|ok|aborted|failed`, result hash),
    `campaign_runs` (the per-candidate-set runs, with batch and stage), `campaign_draws` (batch,
    stratum, candidate), `campaign_decisions` (candidate, stratum, batch, stage, outcome, rule,
    reason, run id). The `CampaignResult` is a blob; `campaigns.result_hash` points to it. The
    methods are the `CampaignIndex` protocol (`DuckDBRunIndex` implements it); restarting a
    campaign id discards that campaign's rows.
  - Older index files get new columns and tables added on open; none is ever dropped.
  - **Read-only access and reads.** `DuckDBRunIndex.open_read_only(path)` opens an existing file
    without running any schema statement (`FileNotFoundError` if missing; `StoreLocked` if another
    process holds it, an expected state for viewers). It adds `list_runs()` and `list_campaigns()`
    and implements the `RunReader` protocol (`run_info`, `run_config`, `plan_graph`, `node_results`,
    `llm_calls`) and the `CampaignReader` protocol (`campaign_record`, `campaign_draws`,
    `campaign_decisions`, `campaign_runs`, all in seq order). On an index file written before the
    campaign tables existed these return `[]`, or `KeyError` for `campaign_record`, never a schema
    error.
  - **Read-write opens wait out viewers.** A viewer's read-only open also blocks a writer, so
    `DuckDBRunIndex(path, lock_wait_s=10.0)` retries a lock conflict every 50 ms until
    `lock_wait_s` runs out, then raises `StoreLocked` (with DuckDB's message). This lets the
    campaign loop reopen the index between runs while the web server is reading it.
- Any citable id resolves to a stored output: `(run_id, candidate, node[, field/item])` → blob.
  That is the drill-down path for "show me the prices behind this claim". Implemented in
  `lineage.resolve_citation`: it needs no table, because a verdict's provenance `input_hashes`
  name the blob behind each cite (`n`, `n.field`, `n[id]`); unresolvable cites raise
  `UnresolvedCitation`.
- Interfaces `BlobStore` and `RunIndex`. The blob store is a single fsspec-backed
  implementation (`FsspecBlobStore`) selected by URL: `file://` locally (`FileBlobStore`),
  `memory://` in tests (`InMemoryBlobStore`), `s3://` with `s3fs` installed. Encoding is
  the same everywhere (Parquet, JSON envelopes, no pickle). The run index is DuckDB;
  Postgres is later. The memo cache *is* the blob store plus an index lookup by memo_key.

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
