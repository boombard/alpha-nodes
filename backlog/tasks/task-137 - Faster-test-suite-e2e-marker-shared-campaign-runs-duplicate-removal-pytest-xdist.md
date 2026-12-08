---
id: TASK-137
title: >-
  Faster test suite: e2e marker, shared campaign runs, duplicate removal,
  pytest-xdist
status: Done
assignee: []
created_date: '2026-12-08T07:18:43Z'
updated_date: '2026-12-08T08:20:59Z'
labels:
  - tooling
dependencies: []
priority: medium
ordinal: 133000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`uv run pytest` takes about 104s on a quiet machine (2050 tests, 10 cores) and 2 to 3x that while other worktrees run pytest. A profile and a slow-test audit (2026-12-08, pytest-profile worker) found: no single hotspot; the full-pipeline e2e tests (m4 to m7, a CLI campaign test, web tests built on the finance campaign) are about a third of the time; about 20s is removable by sharing campaign runs and dropping duplicates; nothing is provably obsolete; pytest-xdist is the largest lever. Postgres would not help (DuckDB is in-process per tmp_path; the store is not the bottleneck). Goal: a quick default run of about 20 to 25s and a full run of about 35s, without losing coverage.

**Design rules:**
- A registered `e2e` marker. Default `addopts` adds `-m "not e2e"`, so plain `uv run pytest` is the quick run; `uv run pytest -m e2e` runs only e2e; `uv run pytest -m ""` runs everything.
- The full run stays mandatory before a worker reports and on landing; the quick run is for the inner loop. Pipeline/store/hashing/campaign changes always need the full run.
- `e2e` = tests that run a real finance campaign/pipeline: the arun tests in `test_m4_e2e.py`, `test_m5_e2e.py`, `test_m6_e2e.py`, `test_m7_e2e.py`, `test_cli.py::test_alpha_nodes_campaign_writes_logs`, and the web tests using the finance campaign store (`test_server.py`, `test_finance_company.py`, `test_server_live.py` where they build it). Not marked: config-only tests in those files, and lensgraph's toy-campaign tests (`test_campaign_loop`, `test_campaign_cli`, `test_sources_e2e`: fast, core behaviour).
- pytest-xdist in the root `dev` group, `-n auto` in addopts (or `-n 4` if auto oversubscribes), only after any parallel-unsafe test is fixed or marked to run serially (`xdist_group`). Suspects: DuckDB subprocess lock tests (`access.py` LOCK_RETRY_WAIT_S, `duckdb_index._connect_waiting`), the cross-process hashing test, module-level caches (`markets._calendar` @cache is per-process, fine), anything writing outside `tmp_path`.
- No coverage loss: a test is deleted only when the named covering test exists; replacement unit tests are written before the e2e test they replace is removed.

**Audit verdicts to apply** (quiet times):
- MERGE (share one module- or session-scoped run, ~16s):
  - `test_m7_e2e.py`: `review_rejection_recorded` (its probe run), `campaign_replayed`, `roic_pre_gate_rejects_before_the_ai_lenses`, and the first run of `rerun_reuses_cache` share the default scripted campaign.
  - `test_m7_shortfall_honest` and `test_cli::test_alpha_nodes_campaign_writes_logs` run the same quota=50 CLI campaign over the m7 replay: share it (keep both sets of assertions).
  - `test_m6_e2e.py`: one module-scoped pair of runs (default rubric, then buffett_persona) over SYMBOLS feeds `variant_change_reruns_only_quality_value_and_dossier`, `compare_variants_on_two_runs`, `every_candidate_gets_three_verdicts`, `uk_european_coverage_lower_than_us`, `report_resolves_ai_cites`, `bank_runs_without_operating_items`, `unknown_ticker_abstains_without_llm_calls` (needs a per-candidate LLM-call assertion).
  - `test_m5_e2e.py`: `every_candidate_gets_a_price_behaviour_verdict` uses the shared default run.
  - `test_m4_e2e.py`: the arun tests that use the same default run share it.
  - `web/test_server.py` module fixture (line ~104) rebuilds the M7 finance campaign with an EventSink observer: build the session `finance_campaign_store` in `web/conftest.py` with the EventSink and share it (check no test needs it observer-free).
  - lensgraph: `test_campaign_loop` `metric_stage_rejects_without_running_later_lenses` + `node_stage_nodes_are_computed_once_and_reused_by_later_stages` (same `_with_metric_stage(_config(total_min=9, batch_size=11))` run); `test_campaign_cli` `toy_end_to_end` + `writes_no_run_reports` (same toy CLI campaign, read bodies first).
- DUPLICATE (delete once the covering test is confirmed, ~2s):
  - m4 `test_second_run_makes_no_yfinance_calls` (covered by `test_m7_rerun_reuses_cache` replay.calls == [] and lensgraph `test_sources_e2e::test_two_runs_fetch_only_once`).
  - m4 `test_gbp_minor_unit_normalised_in_run_output` (covered by `test_yf_history::test_gbp_minor_unit_repaired`), but keep a store round trip of the repairs somewhere cheap first.
  - m4 `test_suspect_rows_surface` (covered by `test_yf_history::test_x100_jump_marked_suspect` and lensgraph `test_cli::test_cli_sources_status_lists_attempts_and_suspect`).
  - m6 `test_m6_plan_fetches_no_news`: fold its extra "recent_news" name check into `test_shipped_m6_config_is_valid`, then delete.
  - m6 `test_bank_runs_without_operating_items`: delete only if `test_quality_value_lens` covers a bank not failing; else keep it in the shared run.
- DEMOTE (cheaper fixture or unit test, ~2s):
  - m5 `test_ten_year_symbols_have_full_windows`: add a unit test in `test_price_calcs` for drawdown.bars == 3*252 on a synthetic 10-year series first, then remove.
  - m4 `test_ten_year_history_with_only_its_newest_bar_repaired_is_stored[SAP.DE, MC.PA]`: normaliser + `store.put` on the 10-year fixture, without `arun`.
  - `test_cli::test_campaign_restart_truncates_log`: use the session toy campaign store from `web/conftest.py`.
  - the two `test_cli` `test_open_when_listening` tests: inject a tiny polling interval.
- KEEP? (read first, then decide; leave as is if unsure):
  - m5 `test_threshold_change_recomputes_only_lens_and_aggregator`: demote if lensgraph `test_e2e_toy`/`test_panel_e2e` cover "param change reruns only lens and aggregator".
  - m4 `test_offline_rerun_serves_from_the_store`: keep unless something exercises offline with the yfinance catalog.
  - lensgraph `test_campaign_loop::test_same_seed_same_draws`: demote if `test_campaign_allocate` covers seeded draws.
  - `test_review_never_promotes` / `test_review_flag_rejects_accepted_only`: merge only if configs can be shared.

## Files
- Modify:
  - root `pyproject.toml` (pytest `markers`, `addopts`, `pytest-xdist` in `dev`), `uv.lock`
  - `packages/alpha_nodes/tests/test_m4_e2e.py`, `test_m5_e2e.py`, `test_m6_e2e.py`, `test_m7_e2e.py`, `test_cli.py`, `test_price_calcs.py`, `test_yf_history.py` (cheap store round-trip / 10-year normaliser tests, if that is where they fit)
  - `packages/alpha_nodes/tests/conftest.py` and `packages/alpha_nodes/tests/web/conftest.py`, `web/test_server.py`, `web/test_finance_company.py`, `web/test_server_live.py`
  - `packages/lensgraph/tests/test_campaign_loop.py`, `test_campaign_cli.py` (and any parallel-unsafe lensgraph test found)
  - `.claude/backlog-ops.toml`: `checks` runs the full suite (`uv run pytest -m ""`)
  - `CLAUDE.md` (Commands: quick vs full run), `documentation/workflow.md` (full run before worker_done and on landing)

## Steps
- [ ] Measure the baseline on a quiet machine: `uv run pytest -q --durations=40`, record wall time in the task notes.
- [ ] Register the `e2e` marker and `addopts = -m "not e2e"`; mark the e2e tests listed above (module-level `pytestmark` where a whole file qualifies, excluding its config-only tests). Check `uv run pytest -q` skips them and `uv run pytest -m e2e -q` runs only them.
- [ ] Update `.claude/backlog-ops.toml` checks, `CLAUDE.md` Commands and `documentation/workflow.md` so the full run (`-m ""`) is required before reporting and on landing.
- [ ] Apply MERGE: introduce module/session-scoped campaign fixtures and move each group's assertions onto them, one file at a time, running that file after each.
- [ ] Write the replacement unit tests (3*252 drawdown window, GBP repairs store round trip, 10-year normaliser + store) and confirm they pass; then apply DUPLICATE and DEMOTE removals, naming the covering test in the commit message for each deleted test.
- [ ] Read the KEEP? cases and apply the verdict; record each decision in the task notes.
- [ ] Add pytest-xdist; run `uv run pytest -m "" -n auto` several times; fix or `xdist_group` any test that fails or flakes only in parallel; then add `-n auto` (or a fixed count) to addopts. Confirm the DuckDB lock and cross-process hashing tests still pass.
- [ ] Measure after: quick run and full run wall time on a quiet machine; record in the notes and the commit message.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`. Expected: PASS, test count equal to the baseline minus the deleted tests plus the new ones.
- [ ] Commits: `test: e2e marker and full-run rule (TASK-<n>)`, `test: share campaign runs, drop duplicate e2e tests (TASK-<n>)`, `test: run the suite in parallel with pytest-xdist (TASK-<n>)`.

Out of scope: production speed-ups (batching `duckdb_index.record_node` writes, hashing recompute): a separate task if wanted. Postgres.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 uv run pytest skips tests marked e2e; uv run pytest -m e2e runs only them; uv run pytest -m "" runs the whole suite
- [x] #2 backlog-ops checks, CLAUDE.md and documentation/workflow.md require the full run before a worker reports and on landing
- [x] #3 Audit MERGE groups share one campaign run per group; DUPLICATE and DEMOTE tests are removed only with the covering or replacement test named in the commit
- [x] #4 The suite passes repeatedly under pytest-xdist, including the DuckDB lock and cross-process hashing tests
- [x] #5 Quiet-machine wall times before and after (quick and full run) are recorded in the task notes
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
Worker: dispatch ctx_a4c0129630df, worktree task-137 (reused pytest-profile workspace, terminal term_562210cd-031e-49d1-84f6-f7f28b98f56d)

Times: baseline 85.9s serial (2050 tests, 10 cores). After: full run 25s (-n 4), 60s serial (-n0); quick run 19s. 2050 -> 2046 tests.

round 1 sent: 4 findings. Accepted deviation: packages/alpha_nodes/tests/m7_replay.py (shared-run helpers) is outside the Files list.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-137 review summary

Worker: the reused pytest-profile Sonnet agent, in worktree task-137 (/Users/guy/orca/workspaces/alpha-nodes/pytest-profile, branch boom/pytest-profile). It has 4 commits: 27508d8, 2f1a358, 84ec6a1, 0c17437.

Result:
- `e2e` marker. Default addopts are `-m 'not e2e' -n 4`. The web finance-store tests get the marker from a collection hook in web/conftest.py.
- Shared campaign runs, one per MERGE group.
- Duplicate tests removed and demoted, each with a named covering or replacement test.
- pytest-xdist: 9 consecutive parallel runs passed, with no xdist_group needed.
- backlog-ops checks, CLAUDE.md and workflow.md require `uv run pytest -m ""`.
- Times: baseline 85.9s serial (2050 tests). After: full run 25s, quick run 19s, 60s serial (-n0). The worker's last full run was 2047 tests in 28.55s.

Review: 2 rounds.
- Round 1 had 4 findings: a duplicate e2e marker, dead `_CLI_SERVICES`, a toy fixture borrowed from web/conftest (now in tests/conftest.py), and lost ten-year price_behaviour coverage (restored with a `ten_year_run` fixture and an e2e test).
- Round 2 had no findings.

Verdict: approve.

Open points for the human:
- The KEEP? cases were all kept: the m5 threshold test, the m4 offline rerun, test_same_seed_same_draws and the review pair. The m4 GBP test and the m6 bank test were also kept, on the shared run, at almost no cost.
- `-n 4` rather than `-n auto`: the same wall time, with less CPU taken from other worktrees.
- Files outside the list: m7_replay.py (the shared-run helpers) and one-line import changes in the web tests. web/conftest.py re-exports the toy builders for make_ui_fixtures.py and make_e2e_store.py.
- The commits carry a Sonnet 5.5 Co-Authored-By trailer. Converge appends the configured trailer.
- The branch is behind main (bichir was finished); converge rebases it.

Landed a13699c..a13699c on main
<!-- SECTION:FINAL_SUMMARY:END -->
