# Signal-lab panel loads: Postgres against DuckDB (TASK-245)

Date 2026-12-14. Question: with the source store on Postgres (milestone m-14), is
`alpha_nodes.evaluation.panel.load_panel` (one `store.query("prices", symbol, ...)` and one
`query("profile", symbol)` per symbol) slow enough to need a batched read, or DuckDB kept as an
in-process query engine? Code only read, none changed. Bench: `scripts/bench_panel_load.py` (removed with the DuckDB backend in TASK-246; recover it from git at commit 4da7b67).

## Recommendation

**(a) Nothing to do.** On a quiet machine Postgres is 1.4 to 1.8 times slower than DuckDB, which is 2 to
5 seconds on the lab's markets (about 15 s on all 1,645 stored symbols at once), against a lab run that
is minutes of evaluation. A batched read does not close the gap (it was slower in the prototype) and the
server is not where the time goes. No follow-up task is needed for a `SourceStore.query_many` or a
DuckDB engine (Parquet export or ATTACH). One optional, low-priority idea is at the end.

## Method

- **Data.** `cp -Rc` (APFS clone) of main's `.lensgraph`, migrated with `scripts/migrate_duckdb_to_postgres.py`
  into scratch databases `lensgraph_bench` (sources) and `lensgraph_bench_index` on a private Homebrew Postgres 17.12
  (port 54329, `fsync=off`, default `shared_buffers=128MB`, `work_mem=4MB`; never the shared database), then
  `VACUUM ANALYZE`. The migration copied 9,178,060 price rows (all rows read equal rows written; 6 min 49 s).
  The DuckDB side is `DuckDBSourceStore` on the clone's `sources.duckdb` (458 MB), offline. `facts_prices` is 2.9 GB
  on Postgres (2.0 GB heap plus indexes), 1,645 symbols, 47,282 listings, 4,618 profiles.
- **Universes** (offline, `load_panel(..., offline=True)`): the m9 lab's GB (338 symbols loaded), US (97, pinned) and DE (200)
  from `runs/m9_lab.yaml`, and **ALL**, a pinned market of every symbol with stored prices (1,645; the broadest the lab could be asked for).
  Panels are 8,042 to 8,693 daily bars wide. The Postgres panel is identical to the DuckDB one in the batched check below.
- **Cold**: a fresh Python process with a freshly opened store; for Postgres the server is restarted first (empties
  `shared_buffers`). The OS page cache is not dropped (needs root), so this is not cold disk. **Warm**: median of 5 loads in one process after one discarded load.
  Medians of 5 throughout.
- **Machine**: Apple M4, 17 GB, macOS 27.2.1, Python 3.13.11, pandas 3.1.1, SQLAlchemy 2.1.10, psycopg 3, DuckDB 2.0.1.
  The machine is shared with other agents. The first full run (load average about 4) is noisy: Postgres warm GB ranged
  14.9 to 35.4 s within five repeats, and warm DE (26 s) was slower than cold DE (7 s). GB, DE and US warm were re-run on a quieter
  machine (load about 2.5) and repeat to within 2 %; those are the warm figures below. **ALL was not re-run** (about 40 minutes), so its
  figures carry the noise: treat ALL as "roughly 50 to 90 s on both backends".

## Q1: load times

Seconds; cold medians come from the noisy first run, warm medians from the quiet re-run (ALL: first run, range in brackets).

| Universe | Symbols | DuckDB cold | Postgres cold | DuckDB warm | Postgres warm | Postgres / DuckDB (warm) |
|---|---|---|---|---|---|---|
| US (pinned) | 97 | 2.9 | 6.5 | 2.5 | 4.5 | 1.8 |
| DE | 200 | 7.3 | 7.0 | 4.6 | 6.6 | 1.5 |
| GB | 338 | 11.3 | 16.5 | 8.7 | 13.2 | 1.5 |
| ALL | 1,645 | 45.8 | 64.9 | 58.8 [46.6-81.7] | 74.5 [61.3-89.9] | 1.3 (noisy) |

Cold runs of Postgres are slow mainly from the noise (GB repeats 13.2 to 25.9 s); the quiet warm runs are the better comparison.
The gap is stable in direction across all four universes and both runs, from +2 s (US, DE) to +4.5 s (GB) and about +15 s (ALL).

## Q2: where the time goes

Per-symbol reads dominate on both backends: `query("prices")` is 80 to 95 % of `load_panel`; the rest (universe snapshot,
`total_return`, wide frame, schema validation) is about 1 to 1.5 s for GB. DuckDB spends about 16 ms per `prices` query (GB, 340 queries).

Postgres, GB warm (quiet run, 13.2 s; 2,777 statements, about 8 per symbol: a `has_facts` check and a read per dataset, plus `fx` and `listings`):

| Part | Seconds | Share |
|---|---|---|
| `query("prices")` total (340 calls) | 10.8 | 82 % |
| of which `_frame` (rows to DataFrame, dtype fix-ups) | 6.2 | 47 % |
| of which SQL round trips (all 2,777 statements: send, server work, fetch) | 2.8 | 21 % |
| of which the rest (row objects, list/tuple building, connection checkout) | about 2.8 | 21 % |
| `query("profile")` (798 calls) | 1.0 | 8 % |
| outside the store (snapshot, `total_return`, wide frame) | about 1.4 | 11 % |

DE and US split the same way (frame conversion 45 to 50 %, round trips 20 %). The server is cheap: `EXPLAIN (ANALYZE, BUFFERS)` for one entity
(`JEN.DE`, 7,137 bars, largest table `facts_prices`, 9.2 M rows, index `facts_prices_read`):

```
existence check (_has_facts):  Index Only Scan using facts_prices_read ... Heap Fetches: 0
                               Buffers: shared hit=5     Execution Time: 0.614 ms
version read (_read):          Sort (quicksort, 1587kB) <- Bitmap Heap Scan (rows=7137) <- Bitmap Index Scan on facts_prices_read
                               Buffers: shared hit=278   Execution Time: 3.140 ms
```

Everything is a shared-buffer hit and the plan is the intended one. About 3.7 ms of server time per symbol (about 1.3 s for 340 symbols) is about a tenth of the load.
So round trips are not the cost (2.8 s for 2,777 of them, about 1 ms each), and the version query (`DISTINCT ON` with the sort) takes 2 ms. The cost is
turning about 7,000 rows per symbol into a DataFrame in Python.

## Q3: does a batched read close the gap?

No. `fetch_batch` in the bench is one `DISTINCT ON (entity, date) ... WHERE entity = ANY(:entities) ORDER BY ..., version_seq DESC`
per dataset; `BatchedStore` serves `query` from it so `load_panel` runs unchanged (panels identical to the per-symbol ones: `tr` and `close` equal, all four universes).

| Universe | Postgres per-symbol warm | Batched prices | Batched prices + profile |
|---|---|---|---|
| DE | 6.6 | 7.5 | 7.2 |
| GB | 13.2 | 16.2 | 15.3 |
| US (noisy run) | 5.5 | 10.6 | 9.0 |
| ALL (noisy run) | 74.5 | 145.7 | 144.7 |

Batching is slower, not faster: it removes the 2,777 statements (at most the 2.8 s round-trip share) but still builds one row object per bar (it
reads each symbol's full history from `history_start`, where the per-symbol path cuts at the listing date), and the 9.2 M-row frame plus the `groupby`
costs more than 1,645 small frames. EXPLAIN of the batched query over all 1,645 symbols: `Index Scan using facts_prices_read`, 9,178,060 rows,
**6.4 s execution** (`shared read=353,105`, a cold-ish scan; the first pass reads the table from disk), against 138 s of fetch as measured in Python. The database is fast; getting rows into pandas is the cost.

## Q4: does it matter for the workflow?

No. The lab is run by hand a few times a day; a market loads in 5 to 15 s on Postgres warm (2 to 5 s more than DuckDB), and the 1,645-symbol worst
case in about a minute. `evaluate_panel` on a 500-symbol panel has a budget of 15 s and 3,000 symbols of 33 s (`scripts/lab_bench.py`), the same order as the load.
The extra seconds are paid once per market per run.

## Caveats

- ALL warm and every cold figure come from the noisy period; the direction of the gap is the same in both runs but ALL's size is uncertain (1.3x on medians, with overlapping ranges).
- Cold here is a cold process and a cold Postgres cache, not a cold disk. Postgres kept the default `shared_buffers` of 128 MB on a 2.9 GB table; the working set of one market (about 100 MB) fits.
- The DuckDB store is opened writable because a population's `get` needs it; offline it writes nothing.
- A batched read that trims each symbol to its start and builds frames from columns (not row tuples) was not tried.

## Optional follow-up (not needed)

If the lab's load ever matters, the lever is `PostgresSourceStore._frame` and the row materialisation in `_read` (about 70 % of the load), not batching: for example
reading the facts query through psycopg's binary/columnar path into arrays rather than `Row` tuples. No signature changes. Left unproposed as a task because the measured gap is seconds.

## Reproduce

```
export LENSGRAPH_PG_URL=postgresql+psycopg://lensgraph@127.0.0.1:54329 LENSGRAPH_SOURCES_DB=lensgraph_bench \
       LENSGRAPH_INDEX_DB=lensgraph_bench_index LENSGRAPH_STORE_ROOT=<clone of .lensgraph> LENSGRAPH_RAW_BLOBS=<clone>/raw
uv run python scripts/migrate_duckdb_to_postgres.py --config runs/m9_lab.yaml
uv run python scripts/bench_panel_load.py --reps 5 --cold-cache cold.json \
    --pg-restart-cmd "pg_ctl -D <pgdata> -o '-p 54329' -w restart" --out bench.json   # --markets GB,DE,US,ALL to select
```
