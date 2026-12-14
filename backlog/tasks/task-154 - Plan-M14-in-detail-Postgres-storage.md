---
id: TASK-154
title: 'Plan M14 in detail: Postgres storage'
status: Done
assignee: []
created_date: '2026-12-09T01:56:52Z'
updated_date: '2026-12-14T09:33:25Z'
labels:
  - plan
  - sketch
  - core
milestone: m-14
dependencies: []
references:
  - documentation/design/core/source-store.md
  - documentation/design/frontend.md
  - documentation/design/overview.md
  - documentation/workflow.md
  - scripts/orca-setup.sh
type: task
ordinal: 150000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Plan M14 (Postgres storage) in detail. Scope, the direction agreed on 2026-12-09 and the demo gate are in the milestone file. Sequencing: do this once the milestone in flight has finished. It has no dependency edge because nothing in the domain plan depends on it.

Design refs: design/core/source-store.md (Source store, Run index, CLI store root), frontend.md (F19, F22 and the DuckDB lock notes), overview.md (D16), workflow.md (Worktree setup).

## Expected task shape (adjust after reading the code)
1. **Design and decisions.** Rewrite the storage sections of design/core/source-store.md and design/core/artifact-store.md, supersede D16 and F19, record the decisions listed in the milestone. Human approves before code.
2. **Infrastructure (contracts).** `compose.yaml` and its template init script, the connection setting (DSN env var beside `LENSGRAPH_STORE_ROOT`), pytest-postgresql fixtures in conftest (process mode, template per xdist worker, version check against the Compose image), and the engine plus an Alembic baseline for the fixed tables.
3. **Run index on Postgres.** Port `duckdb_index.py` and its `CampaignIndex` behaviour; it must pass the existing index tests. The remaining `ORDER BY rowid` uses become `seq`.
4. **Source store on Postgres.** Port `duckdb_store.py`: facts tables built from frame_schema with a schema-hash check, the versioned "latest" and `as_of` queries, COPY or staging-table writes in place of `.register`, and `ON CONFLICT` in place of `INSERT OR REPLACE`. This is the largest and riskiest task; split it if needed.
5. **Panel-load measurement.** Signal-lab panel loads on real data, Postgres against DuckDB. Decide whether DuckDB is needed as a query engine (via ATTACH or Parquet export).
6. **Remove the lock machinery.** `StoreLocked`, `lock_wait_s`, the read-only open modes and their CLI messages. The web server reads live state from the database (revisits F19 and the events-log-only rule).
7. **Data migration.** A script that copies `sources.duckdb` and `index.duckdb` into Postgres (DuckDB ATTACH ... TYPE postgres) and preserves memo hits and old campaigns (see the M8 notes on pilots 1 to 7).
8. **Shared source store, per-worktree run index.** See the milestone's amended direction. Settings for the two connections (source store shared, run index per worktree) and the shared raw-payload blob directory. Safe concurrent blob writes (write to a temp file, then atomic rename). The schema-hash guard: a branch with a changed dataset schema never writes the shared tables, and the design task decides what it does instead. orca-setup.sh creates `wt_<name>` (run index) from the template, and backlog-flow `finish` (in the skills repo: print the instructions for the user, don't edit it) drops it. Retire the `.lensgraph` DuckDB clone added on 2026-12-09 and the "big fetches go to main's store" rule in workflow.md. Settle this split in task 1, because it shapes tasks 2 to 4.
9. **Accounts and portfolio lineage** (user, 2026-12-14). The portfolio side (portfolios, order tickets, holdings, aliases, import provenance, ticket notices) is JSON/YAML files in the store root, linked only by ids in paths. That forced workarounds in m-17: `serve --config` because the store records no config path (TASK-225), `latest_ticket` ordered by as_of then file mtime (TASK-221), a `notices.jsonl` sidecar with an in-process lock (TASK-225), and a non-atomic confirm (holdings YAML, aliases, provenance, then ticket) that can leave holdings without a ticket (TASK-225). Move this into Postgres as linked tables with foreign keys:
   - **account**: broker, base currency, `fractional` rules and the cost model (today in each run YAML's `portfolio:` block), plus aliases. Several accounts can exist; the user picks one in the app and the CLI (`--account`), and can update it.
   - **holdings_snapshot**: belongs to an account, with a date, rows, source (import provenance with image hashes, or manual) and the account value the user entered (IG never shows cash beside positions, so it is always entered).
   - **portfolio**: belongs to a campaign and records the config/spec it was built with (replaces `serve --config` and the config-path lookups).
   - **order_ticket**: references the portfolio, the holdings snapshot and the account, with as_of, account value and execution spec; "latest" becomes an ordered query on a created timestamp.
   - **notice**: a row per ticket event (replaces `notices.jsonl`).
   The import confirm writes snapshot + aliases + ticket in one transaction. Keep the store functions as the seam (`save_ticket`, `latest_ticket`, `get_portfolio`, `latest_portfolio`, `save_import`, `read_holdings`): callers don't change, and the file layout becomes a migration source (extend step 7 to copy existing portfolio/ticket JSON and holdings YAML). Decide whether `--holdings PATH` and `--config` stay as overrides or go. The app gains an account picker and an account edit view (a UI task).

## How to do this task (coordinator/Opus, not a worker)
1. Re-read the milestone file, the design sections listed, and the store code as it now stands (`lensgraph/sources/duckdb_store.py`, `lensgraph/store/duckdb_index.py`, `campaign/loop.py`, `cli.py`, `alpha_nodes/web/server/access.py`, and every `duckdb.connect` call site).
2. Create this milestone's tasks with `backlog task create` in the format of task-1 to task-9:
   - Description sections: Files, Interfaces (Consumes/Produces with exact signatures), Steps (TDD, with test names and assertions), Out of scope.
   - Single-line ACs, `--dep` edges, the milestone, and labels.
   - The first code task is a `contracts` task (infrastructure, fixtures, engine).
   - Tasks that run concurrently touch disjoint files.
3. Add M14 to the plan doc (doc-1) milestone table and graph.
4. Get the human's approval of the new tasks before starting any of them.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Planned 2026-12-14: decisions with the user recorded in the m-14 milestone file; tasks TASK-235..TASK-247 created; doc-1 table and graph updated. Awaiting human approval of the tasks before any starts (TASK-235 design first).

Rebased onto boom/task-233 (2026-12-14): step 9 (accounts and portfolio lineage) planned as TASK-248..253 after three user decisions (tables in the run-index DB; broker-side settings on the account; serve --config and --holdings dropped). Amended TASK-235/236/241/243/246/247 for the portfolio write routes, MigrationSet and the new call sites.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Landed 0a1b6c4^..573f860 on boom/task-154-postgres-storage
<!-- SECTION:FINAL_SUMMARY:END -->
