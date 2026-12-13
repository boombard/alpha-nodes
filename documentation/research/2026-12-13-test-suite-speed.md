# Test suite speed (TASK-218): before and after

Measured on a 10-core Mac, `-n 4` (unchanged). The machine was shared with other agents, so wall
clocks vary a lot between runs (load average 8 to 10 late in the session); the figures below are the
quiet-machine runs, and the interleaved A/B at the end is the fairest comparison.

## Before and after

| Run | Before (a239f0c) | After |
| --- | --- | --- |
| Quick run, warm | 47.4s, 2768 tests | ~30s, 2761 tests (best quiet runs 29.5s to 32s) |
| Quick run, cold (no `__pycache__`, first run) | 128s | not re-measured cold (see Cold start) |
| Full run (`-m ""`) | ~70s (task estimate), 2824 tests | 53.7s under load, 2831 tests |
| e2e tests | 55 | 69 (module-level marks, moved subprocess/notebook tests) |

Interleaved A/B under load (same machine state, base checked out beside the branch): real
61/71/74s before against 51/56/63s after; user CPU 171/195/203s against 152/164/177s. So the quick
run is 13 to 17% faster under load and ~36% faster on a quiet machine.

**AC #1 (at most half of ~44s) is not met.** The saving is about a third. What is left is a flat tail
(~900 tests under 0.3s, ~40s serial), ~5.6s of per-worker startup (collection plus imports, four
workers), and `test_campaign_loop.py` (~15s serial: ~25 campaigns of ~0.9s each, which is the
campaign runner's own cost: DuckDB index writes and node-source hashing; speeding that is out of
scope). Moving the campaign-running tests of `test_campaign_loop.py` to e2e would save ~3.5s wall
more and still not reach half, so it was not done; it stays a coordinator decision.

## What changed

* Guards (root `conftest.py`): LLM block as an autouse session fixture; duration budget (2s,
  `quick_test_budget`, `slow_ok(reason)`, `--strict-durations`). Mechanics in doc-1 "Global Constraints".
* e2e: `test_m4..m7_e2e.py`, the notebook runs, the import-boundary subprocess tests
  (`test_boundary.py`, now including the CLI and cvxpy checks) and `test_hashing_e2e.py` are marked per
  module. The cheap checks that lived in those modules moved to `test_shipped_run_configs.py` and
  `test_guide_notebooks_static.py`, so they still run in the quick run.
* Shared fixtures: `ranked_run` in `test_campaign_loop.py` (4 tests on one run; the resume test copies
  its store); one notebook run per module (the two evaluation guides ran each notebook twice).
* `test_probe_leakage.py`: its fixtures were already module-scoped. The cost was `n=150` in the hit-rate
  test (11 to 17s) and two extra draws in the seed test; the hit-rate test now reuses the module's
  40 samples (a hash-keyed guesser is at chance for any sample, and n=40 intervals bracket it), and the
  seed test draws 6. Module went from ~19s to ~2s.
* `test_fundamental_peers.py::test_fundamentals_and_prices_ensured_in_chunks`: patches `CHUNK_SIZE` to 5
  instead of building 120 symbols (2.8s to 0.1s).

## Cold start (step 7)

Deleting every `__pycache__` under `packages/` and running costs only ~3s extra (33.7s against
~30s). Deleting the `.venv` caches too cost ~10s on a loaded machine. Byte-compilation therefore does not
explain 128s against 44s. The first cold measurement coincided with the first run after `uv sync` in a
fresh worktree (macOS verifying freshly written binaries and loading ~200 native extension files from
disk) and a loaded machine; it did not reproduce. No fix needed.

## Still above 1s in the quick run (serial)

`test_probe_leakage.py::test_inputs_built_blinded` setup (1.1s, the module's one-time sample draw),
`test_campaign_loop.py` tests 1 to 1.5s each (a real toy campaign), `test_campaign_cli.py` 0.9s,
`test_ai_lens.py::test_no_real_model_requests_allowed` 0.7s (first pydantic-ai import in the worker).
All are under the 2s budget, so no `slow_ok` was needed.

## Subprocess tests that stay in the quick run (ruling)

The rule is "subprocess = e2e", with one exception: tests whose subprocess only holds a DuckDB store
open (a second process, to test lock handling) and that are measured well under the 2s budget. They
spawn `python -c` holders and stay quick so the lock paths are covered on every run. Measured serial
(call time): `lensgraph/tests/test_index_reads.py::test_writer_open_waits_out_a_brief_viewer` 0.65s,
`web/test_server.py::test_locked_index_serves_from_log` 0.63s,
`test_index_reads.py::test_writer_open_gives_up_with_store_locked` 0.33s,
`test_cli.py::test_cli_sources_expire_reports_a_held_lock` 0.09s,
`test_source_store_read_only.py::test_read_only_store_locked_raises_store_locked` 0.09s,
`test_index_reads.py::test_open_read_only_locked_raises_index_locked` 0.08s,
`web/test_finance_company.py::test_profile_unavailable_when_store_locked` 0.12s (setup + call).
Total about 2s serial. The import-boundary subprocess tests (each starts a full import, 1 to 2s) are e2e.

## Duration guard and shared fixtures

The guard charges a module- or session-scoped fixture's setup to the first test that uses it (setup
+ call). `test_probe_leakage.py::test_inputs_built_blinded` (1.1 to 2.2s) is the visible case; it is
under the budget. Expensive shared fixtures belong in e2e modules, or that first test needs `slow_ok`.
