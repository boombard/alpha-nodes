---
id: TASK-139
title: >-
  Clean stale holiday filler bars from the shared store; merge DE back into
  m9_lab.yaml
status: Done
assignee: []
created_date: '2026-12-08T12:25:13Z'
updated_date: '2026-12-09T01:28:15Z'
labels:
  - lensgraph
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-136
type: feature
ordinal: 135000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The shared store `/Users/guy/projects/alpha-nodes/.lensgraph` still holds yfinance price rows fetched before TASK-138 that are holiday filler bars: XETR 182 rows in 47 symbols, XWBO 72 in 6, XPAR 1 in 1. GB and US are clean. `renormalise` only appends versions for keys the normaliser still produces, so it can't drop them (design/finance/providers.md, Data quality: holiday filler row). That is why the M9 DE leg ran on its own store (`runs/m9_lab_de.yaml`, `.lensgraph-m9-de`). Source: documentation/research/signal-lab-momentum.md sections 1 and 7 (TASK-136).

**Decision (user, 2026-12-08):** `renormalise` gets an opt-in **retract** mode. It deletes every version of a fact key that no stored raw response produces under the current normaliser. Nothing is re-downloaded, and the change is generic lensgraph code. The user approved running it on the shared store as part of this task, after a backup.

**Design rules:**
- lensgraph only. No finance concepts. `lensgraph` never imports `alpha_nodes`.
- Retract scope matches renormalise: per (dataset, provider), grouped by (entity, params). A key is retracted when it is in the facts table for that group, and the current normaliser does not produce it from any of that group's raw responses (after the settled-only cut). All of its versions are deleted.
- A group with no stored raw responses is left alone (nothing to compare against). So is a raw response whose blob is missing: the whole run raises before deleting anything.
- One transaction: appends, deletions and the log row commit together.
- Logged: the `renormalisations` row gains `rows_retracted` (a new column; old rows read 0). `RenormalisationRecord` gains `rows_retracted: int = 0`.
- Coverage is not changed. The retracted keys are dates the provider says are not data, so the requested ranges stay covered.
- Read-only stores raise as `renormalise` does now.
- design/core/source-store.md, Source store: the "Facts are append-only" bullet names this as the one exception, why it exists, and that it is opt-in and logged.
- design/finance/providers.md, Data quality: the holiday filler row says to run `sources renormalise prices yfinance --retract` on an older store, instead of "delete those rows or rebuild the store".

**Running it on the shared store (after the code and tests pass):**
1. `ask` the coordinator for the store turn. Other workers may be running the lab on the same DuckDB file, and DuckDB allows one writer and no readers alongside it. Wait for the reply.
2. Copy `/Users/guy/projects/alpha-nodes/.lensgraph/sources.duckdb` to `sources.duckdb.bak-task139` in the same folder (local backup; it isn't committed).
3. `uv run lensgraph sources renormalise prices yfinance --retract --config runs/m9_lab.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph`. Expect about 255 rows retracted (182 + 72 + 1). If the count is far off (say outside 200 to 300) or touches GB or US entities, stop and `ask` before going further. The backup is the undo.
4. Re-run TASK-136's filler check: for each filler day that `filler_bar_days` finds in the stored raw payloads, no `facts_prices` row remains, in every venue. A short throwaway script is fine; record only the result table.
5. Fold `runs/m9_lab_de.yaml` into `runs/m9_lab.yaml` (DE market added, same settings, header comments updated) and delete `runs/m9_lab_de.yaml`.
6. `uv run alpha-nodes lab runs/m9_lab.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph`. This fetches the DE names the shared store lacks, which takes tens of minutes. Then rerun with `--offline`.
7. Compare DE rows with the TASK-136 DE report (`/Users/guy/projects/alpha-nodes/.lensgraph-m9-de/lab/m9_lab_de-20261208T110811Z.json`) and GB and US rows with `/Users/guy/projects/alpha-nodes/.lensgraph/lab/m9_lab-20261208T110237Z.json`. GB and US should be identical. Report DE differences larger than 0.003 in IC or 0.1 % in spread, with their cause if known (e.g. later bars, a different fetch date).
8. Tell the coordinator the store is free again. Don't delete `.lensgraph-m9-de`; the user decides.

## Interfaces
- `SourceStore.renormalise(self, dataset: str, provider: str, *, retract: bool = False) -> int` in `lensgraph/sources/base.py` (Protocol) and `DuckDBSourceStore`. It still returns the rows written; the retracted count is in the log record.
- `RenormalisationRecord.rows_retracted: int = 0` (`lensgraph/sources/duckdb_store.py`).
- CLI: `lensgraph sources renormalise DATASET PROVIDER [--retract] --config RUN.yaml [--store PATH]`. With `--retract` it also prints `rows retracted: <n>`.

## Files
- Modify:
  - `packages/lensgraph/src/lensgraph/sources/base.py`
  - `packages/lensgraph/src/lensgraph/sources/duckdb_store.py`
  - `packages/lensgraph/src/lensgraph/cli.py` (`sources renormalise --retract`)
  - `packages/lensgraph/tests/test_source_store.py`, `packages/lensgraph/tests/test_cli.py`, `packages/lensgraph/tests/test_source_store_read_only.py`
  - `packages/alpha_nodes/tests/evaluation/test_report.py`: replace `test_m9_lab_yaml_loads` with `test_lab_configs_load`, parametrized over every `runs/*lab*.yaml`, so later lab configs are covered without editing the test
  - `documentation/design/core/source-store.md` (Source store: append-only exception; CLI line for `sources renormalise`)
  - `documentation/design/finance/providers.md` (Data quality holiday filler row; Signal lab "Running it": one config on the shared store)
  - `runs/m9_lab.yaml` (add DE)
  - `documentation/research/signal-lab-momentum.md` (section 1: the cleanup, the new filler-check table, and DE now on the shared store; section 7 item 1 marked done with a pointer to TASK-139; a short DE comparison)
- Delete: `runs/m9_lab_de.yaml`

## Steps
- [ ] Write the failing tests (toy provider whose normaliser version changes and stops producing some keys): `test_renormalise_retract_deletes_unproduced_keys` (all versions gone; other keys and entities untouched); `test_renormalise_without_retract_keeps_unproduced_keys` (today's behaviour pinned); `test_renormalise_retract_logs_count`; `test_renormalise_retract_keeps_group_without_raw`; `test_renormalise_retract_is_atomic` (a normalise error deletes nothing); `test_renormalise_retract_respects_settled_cut`; read-only store raises; a CLI test for `--retract` output.
- [ ] Implement the retract mode, the log column (`ALTER TABLE ... ADD COLUMN`, plain SQL, no DuckDB-only syntax: Postgres comes later) and the CLI flag.
- [ ] Update design/core/source-store.md and design/finance/providers.md.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright` (full run: this touches stores).
- [ ] Commit the code: `feat(lensgraph): renormalise --retract drops facts the normaliser no longer produces (TASK-139)`.
- [ ] Do "Running it on the shared store" steps 1 to 8 above.
- [ ] Commit the config and notes: `chore(runs): DE back on the shared store, one M9 lab config (TASK-139)`.
- [ ] `worker_done` with the full-run test output, the retract count, the filler-check table and the DE comparison.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 sources renormalise --retract deletes every version of a key no stored raw response produces under the current normaliser; without --retract behaviour is unchanged
- [x] #2 Retract is atomic, logged (rows_retracted), leaves groups without raw responses alone and raises on a read-only store
- [x] #3 design/core/source-store.md states the append-only exception; design/finance/providers.md filler row points to --retract
- [x] #4 Shared store backed up, retracted, and the filler check shows no filler rows stored in any venue
- [x] #5 runs/m9_lab_de.yaml is folded into runs/m9_lab.yaml; the lab runs DE on the shared store and DE/GB/US results are compared with TASK-136
- [x] #6 test_lab_configs_load covers every runs/*lab*.yaml
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_c4e5dd972159, worktree task-139

store turn granted to TASK-139

store turn released by TASK-139

round 1 sent: 1 finding (head eb4274e)

round 3 sent (user ruling): sources commands read only the sources: section, so lab configs work

round 3 review sent: 3 findings (head e5bb466)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: `renormalise` has an opt-in `retract` mode (SourceStore Protocol, DuckDBSourceStore, CLI `sources renormalise --retract`). It deletes every version of a fact key that no stored raw response produces under the current normaliser.
- Appends, deletions and the log row commit in one transaction.
- `rows_retracted` counts deleted fact rows (versions), not keys.
- Groups with no raw responses, and keyless snapshot datasets, are left alone.
- A read-only store raises.
design/core/source-store.md states the append-only exception, and design/finance/providers.md's filler row points to --retract.

Shared store:
- Backed up to .lensgraph/sources.duckdb.bak-task139 (not committed).
- 255 rows retracted (DE 182, VI 72, PA 1); GB and US fact counts unchanged.
- Filler check: 0 filler rows stored in any venue.
- runs/m9_lab_de.yaml folded into runs/m9_lab.yaml and deleted.
Lab reruns (.lensgraph/lab/m9_lab-20261208T141133Z.json and T141152Z.json):
- GB and US: all 168 rows identical to TASK-136.
- DE: 50 IC rows differ by more than 0.003 and 81 spread rows by more than 0.1 % (max 0.032 IC, 1.9 % spread), with the same signs and story. The likely cause, not isolated, is that the screen now gives 203 members instead of 205, because the snapshots differ.
Commits: 4fb967e feat; c16a0b6 fix (a bug with unfetched results, found on the real store); eb4274e chore; a test commit (round 1).
Round 3 (user ruling): `lensgraph sources` commands (status, renormalise, expire) now load only the `sources:` section of --config, through config.load_sources_config, which still validates that section strictly. So lab configs work: `sources renormalise prices yfinance --retract --config runs/m9_lab.yaml`. RunConfig and CampaignConfig loading are unchanged, and 6 tests were added. Docs say "--config YAML". Round 4 fixed the wording.
Checks (worker): pytest -m "" 2157 passed; ruff and pyright clean.
Rounds: 4. Round 1 had 1 finding, a missing test for when the normaliser produces nothing; it was added. Round 2: no findings. Round 3: the lab-config change, plus 3 wording findings. Round 4: no findings.
Verdict: ready to land.
Open points:
- The retract on the shared store was run before round 3, with --config runs/m4_prices.yaml (same sources section). It was not rerun.
- The DE result differences are attributed to screen membership but not isolated.
- User approved: after landing, and once the full test run passes on main, the coordinator deletes `.lensgraph-m9-de` and `.lensgraph/sources.duckdb.bak-task139`.

Landed 138c6c1..138c6c1 on main
<!-- SECTION:FINAL_SUMMARY:END -->
