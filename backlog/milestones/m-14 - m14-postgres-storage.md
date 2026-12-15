---
id: m-14
title: "M14 Postgres storage"
---

## Description

**Outcome (2026-12-15):** the integration branch landed on `main` (fast-forward, edf9543..160eaa4), main's store was migrated, and the demo gate (TASK-247) passed on all four criteria: research/2026-12-15-m14-demo-gate.md. Open notes: the Compose databases collate `en_US.utf8`, so text-keyed query order differs from DuckDB's and some old memo hits can miss (user ruling: accepted, no guard); two small UI follow-ups in the holdings review.

**Integration branch (user, 2026-12-14; done):** M14 is built on `boom/task-154-postgres-storage` (the `rudd` workspace), not on `main`. Workers branch from it and converge into it, one squashed `(TASK-<n>)` commit each; `main` stays on DuckDB for runs and research. The branch is rebased onto `main` only when no M14 worker is active, and lands on `main` as a whole after the demo gate (TASK-247), whose migration of main's store runs after that landing.

Sketch (2026-12-09). Move the run index and the source store from DuckDB to Postgres, so a viewer, a background fetcher, concurrent runs and several campaigns can all read and write the store at once. Today a campaign or lab run holds sources.duckdb and blocks every other process (frontend.md F19), and the per-worktree store clone in orca-setup.sh only works around that for workers.

Direction agreed 2026-12-09:
- All-Postgres for the run index and the source store, facts included. Blobs stay on the filesystem. Not the Parquet-plus-DuckDB hybrid. DuckDB stays only as an optional in-process analysis engine, and only if panel loads measure slow.
- SQLAlchemy Core with psycopg 3 (COPY for bulk writes). No ORM, no SQLModel. Alembic owns the fixed tables; facts tables are built from frame_schema and checked against a stored schema hash.
- One implementation behind the SourceStore and CampaignIndex protocols. No DuckDB backend kept alongside.
- Dev server: Docker Compose (postgres:17 pinned, init script creates the template).
- Shared source store, per-worktree run index (amended 2026-12-09). Fetched market data must outlive the worktree that fetched it; with per-worktree clones it is lost when converge removes the worktree. So:
  - One shared source-store database (and one shared, content-addressed blob directory for its raw payloads, in the main checkout) that every worktree and process reads and writes concurrently. Facts are append-only and versioned, so concurrent writers are safe under MVCC.
  - A branch whose dataset schema differs from the shared one (detected by the stored schema hash) must not write the shared tables. It gets its own copy of that dataset (or its own source-store database) until it lands. The planning task decides which.
  - The run index (runs, memo, campaigns) is per worktree: CREATE DATABASE ... TEMPLATE, created by orca-setup.sh and dropped whenever the worktree is removed, by any means (a prune sweep against `git worktree list`; amended 2026-12-14). Run output blobs stay per worktree.
  - This retires the `.lensgraph` clone in orca-setup.sh and the interim rule that big fetches go to main's DuckDB store.
- Tests: pytest-postgresql in process mode (postgresql@17 binaries from Homebrew, fsync off), one private server per xdist worker, a fresh database per test from a template. Major versions match the Compose image.
- Not Cassandra, ClickHouse or QuestDB. TimescaleDB stays possible later because it is a Postgres extension.

Demo gate: a campaign runs while `alpha-nodes serve` shows it live from the database, and a lab run writes in parallel. Two worktrees run demos at once, each with its own run index; prices one of them fetches are visible to the other and survive removing its worktree. Pilot 7 and the signal-lab data migrated from DuckDB open unchanged, and the full suite passes on Postgres.

Planned 2026-12-14 in TASK-154 (decisions with the user):
- A changed dataset schema in a worktree (stored hash differs) routes only that dataset to the worktree's own database, copied from the shared one on first open; the shared tables are never altered on open. Main fails on a mismatch (`sources_divergence = "fail"`) until `lensgraph sources upgrade` applies the additive change after landing.
- A worktree's run index starts as a copy of main's (`pg_dump | pg_restore` into `wt_<name>`), with run-output blobs cloned, so memo hits and old campaigns carry over. Raw provider payloads live in one shared directory (main's `.lensgraph/raw`).
- The web server reads the index and source store live; events logs remain only as the change trigger and for index-less campaigns. `StoreLocked`, `StoreBusy` and the read-only opens go.
- Accounts and portfolio lineage (TASK-154 step 9, decided 2026-12-14): finance tables (accounts, aliases, holdings snapshots, portfolios, order tickets, notices) in the run-index DB with foreign keys to campaigns; broker-side settings move from the run YAML to the account (`account: <name>`); a portfolio keeps the account id and a copy of its settings; `serve --config` and `--holdings` go (`holdings load` records a manual snapshot); the app gets an account picker and edit view.
- Tasks: TASK-235 (design) → TASK-236 (contracts) → {TASK-237 run index, TASK-238 → TASK-239 → TASK-240 source store} → TASK-241 (switch-over) → {TASK-242 migration → TASK-245 panel-load research, TASK-243 web live reads, TASK-244 worktrees} ; TASK-241 → TASK-248 (portfolio contracts) → TASK-249 (accounts) → TASK-250 (build/orders/import on the store) → {TASK-251 web (after TASK-243) → TASK-252 UI, TASK-253 file migration (after TASK-242)}; {TASK-243, TASK-245, TASK-251} → TASK-246 (remove DuckDB); {TASK-246, TASK-244, TASK-252, TASK-253} → TASK-247 (demo gate).
