---
id: TASK-218
title: >-
  Test suite speed: shared fixtures, module-level e2e marks, duration and LLM
  guards
status: Done
assignee: []
created_date: '2026-12-13T01:09:36Z'
updated_date: '2026-12-13T03:02:41Z'
labels:
  - core
  - finance
dependencies: []
ordinal: 211000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The quick run (`uv run pytest`, `-n 4`) takes ~44s warm and 135s cold, and the full run ~70s (2750 tests, measured 2026-12-13 on a 10-core Mac). There is no network or LLM traffic. The time goes to campaign replays and fixtures rebuilt per test, `*_e2e.py` modules that are only partly marked `e2e`, one sampling-heavy test module, notebook runs and subprocess import tests. This task makes the suite follow the new testing rules in doc-1 "Global Constraints" (Tests bullet) and adds code guards so the rules hold. Coverage must not drop: tests move between the quick and full runs, but none are deleted unless they duplicate a merged one.

## Measured offenders (seconds summed over tests; cold quick run unless noted)
- `packages/alpha_nodes/tests/test_probe_leakage.py`: ~19s. `test_hit_rate_and_interval` (line 128) 17s (4.2s serial, 150-sample `draw_samples`), `test_draw_is_seeded` 8s, `test_inputs_built_blinded` 3.9s setup. The `samples`/`panel`/`lens` fixtures are probably function-scoped (not yet checked).
- `packages/lensgraph/tests/test_campaign_loop.py`: 22.5s over ~25 tests, each running a full toy campaign on its own DuckDB store (1.5 to 3.6s each).
- `*_e2e.py` modules: ~42s summed in the full run (`test_m7_e2e.py` 21.9s, `test_m6_e2e.py` 9.7s, `test_m5_e2e.py` 6.4s, `test_m4_e2e.py` 4.2s), and much of it runs in the quick run because `@pytest.mark.e2e` is on single tests, not modules. Heavy setups: `test_m6_e2e.py::test_every_candidate_gets_three_verdicts` 9.7s, `test_cli.py::test_alpha_nodes_campaign_writes_logs` 6.0s, `test_m7_e2e.py::test_m7_shortfall_honest` 5.8s and `test_m7_campaign_replayed` 5.2s (function-scoped `campaign_env`, line 49), `web/test_finance_company.py::test_accepted_company_all_sections_ok` 5.1s. `test_m7_e2e.py` already has a module-scoped `default_campaign` (line 57): that is the pattern to copy.
- Notebooks: `evaluation/test_portfolio_guide_notebook.py` runs the notebook twice (5.5s + 5.1s); `evaluation/test_guide_notebook.py` 1.9s. Neither is e2e.
- Subprocess import-boundary tests: `evaluation/test_report.py::test_cli_import_does_not_load_evaluation` 3.6s, `evaluation/test_boundary.py::test_lens_path_never_imports_evaluation` 3.3s, `lensgraph/tests/test_hashing.py::test_model_and_memo_hashes_stable_across_processes_with_set_fields` 3.2s.
- Others: `test_universe.py::test_replay_gb_large_caps_have_realistic_usd_magnitude` 3.0s, `test_peer_distribution.py::test_renormalised_prices_are_not_a_same_day_memo_hit` 2.7s, `test_fundamental_peers.py::test_fundamentals_and_prices_ensured_in_chunks` 2.4 to 4.0s, `lensgraph/tests/test_campaign_cli.py` 4.0s total.
- `ALLOW_MODEL_REQUESTS=False` is applied only per module (`forbid_real_model_requests`, `alpha_nodes/tests/conftest.py:221`, used by `test_quality_value_lens.py:30`, `test_momentum_context_lens.py:16`, autouse in `test_m7_e2e.py:36`).
- `-n auto` (67s) was slower than `-n 4` (44s) in a single measurement: keep `-n 4`.

## Decisions (user, 2026-12-13)
- Rules live in doc-1 "Global Constraints" (Tests bullet), the backlog Definition of Done and a pointer in CLAUDE.md (already committed with this task). This task applies them to the existing suite and adds two guards in code.
- e2e = replays a full campaign, runs a notebook, or spawns a subprocess. Marked per module with `pytestmark = pytest.mark.e2e`; split a module when only some of its tests qualify (e.g. move the subprocess test out of `test_hashing.py` into an e2e module).
- Duration guard: a quick-run test (not e2e) whose setup+call exceeds a budget fails, with an opt-out marker `@pytest.mark.slow_ok(reason="...")` for justified exceptions. Budget 2s by default, configurable through a pytest ini option, measured serially; under xdist contention it only warns unless `--strict-durations` is given (avoids flaky failures on a loaded machine). Decide the exact mechanics in step 2 and record them in the doc-1 Tests bullet.
- LLM guard: an autouse session fixture sets `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False` for every test in both packages (lensgraph's conftest and alpha_nodes' conftest, keeping lensgraph free of finance imports). Remove the per-module copies.

## Files
- Create: `conftest.py` at repo root only if the duration hook cannot live in the package conftests (it must cover both packages); `packages/*/tests/test_suite_guards.py` (guard tests, using `pytester`).
- Modify: `pyproject.toml` (`slow_ok` marker, budget ini option), `packages/lensgraph/tests/conftest.py`, `packages/alpha_nodes/tests/conftest.py`, `packages/alpha_nodes/tests/evaluation/conftest.py`, `packages/alpha_nodes/tests/web/conftest.py`, `packages/alpha_nodes/tests/test_probe_leakage.py`, `packages/lensgraph/tests/test_campaign_loop.py`, `packages/lensgraph/tests/test_hashing.py`, `packages/lensgraph/tests/test_campaign_cli.py`, `packages/alpha_nodes/tests/test_m4_e2e.py` to `test_m7_e2e.py`, `packages/alpha_nodes/tests/test_cli.py`, `packages/alpha_nodes/tests/web/test_finance_company.py`, `web/test_finance_table.py`, `web/test_server.py`, `evaluation/test_portfolio_guide_notebook.py`, `evaluation/test_guide_notebook.py`, `evaluation/test_report.py`, `evaluation/test_boundary.py`, `test_quality_value_lens.py`, `test_momentum_context_lens.py`, plus any module the duration guard flags in step 6; `backlog/docs/doc-1 - Implementation-plan.md` (Tests bullet: guard mechanics); `documentation/research/` (a short before/after timing note).

## Steps
1. Baseline: `uv run pytest --durations=40 --durations-min=0.5` twice (cold and warm), `uv run pytest -m "" --durations=40`, and `-n0`; record wall clock and test counts.
2. Guards, test first (`pytester`): `test_quick_test_over_budget_fails`, `test_slow_ok_marker_exempts`, `test_e2e_tests_not_budgeted`, `test_model_requests_forbidden_everywhere` (a plain test module with no fixtures asks for a real model and gets the pydantic-ai "not allowed" error). Implement the duration hook and the autouse LLM fixtures; delete the per-module `forbid_real_model_requests` usages.
3. e2e marking: module-level `pytestmark` in `test_m4..m7_e2e.py`, the campaign tests of `test_cli.py`, the notebook tests and the subprocess boundary tests; split modules where only part qualifies. Check that `uv run pytest -m e2e --collect-only -q` lists every campaign/notebook/subprocess test, and nothing else.
4. Shared fixtures: move read-only assertions in `test_campaign_loop.py`, `test_cli.py`, `web/test_finance_*.py` and the `*_e2e.py` modules onto module- or session-scoped campaign fixtures (copy `default_campaign`); keep function-scoped stores only for tests that mutate or resume. Use `tmp_path_factory` for shared dirs. Make sure shared state is safe under xdist (one copy per worker is fine).
5. `test_probe_leakage.py`: module-scope `samples`/`panel`/`lens`; lower `n=150` to the smallest n that still makes the hit-rate/interval property meaningful (state why in the test); notebooks: run each once in a module fixture and assert both properties on the result.
6. Run the quick run with the duration guard on; fix or `slow_ok`-justify each remaining offender (e.g. `test_universe`, `test_peer_distribution`, `test_fundamental_peers`, `test_ai_lens.py::test_no_real_model_requests_allowed`, whose 5s cold cost is a first pydantic-ai import in the worker: consider a session-scoped warm import).
7. Cold start: time `uv run --no-sync pytest` against `uv run pytest` on a fresh checkout and after `find . -name __pycache__ -prune -exec rm -rf {} +` to explain the 135s vs 44s gap; record the finding (no fix required if it is `.pyc` compilation).
8. Re-measure as in step 1, write the before/after note under `documentation/research/`, update the doc-1 Tests bullet with the guard mechanics, then `uv run pytest -m ""`, ruff, pyright.

## Out of scope
Changing `-n 4`; changing what the e2e tests assert; speeding up production code paths (campaign runner, stores) except where a test fixture misuses them.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Quick run warm wall clock at -n 4 is at most half the baseline (~44s), with before/after timings recorded in documentation/research/
- [x] #2 Every test that replays a full campaign, runs a notebook or spawns a subprocess is e2e via module-level pytestmark; no per-test e2e decorators remain
- [x] #3 A quick-run test over the duration budget fails (or warns under xdist) unless marked slow_ok with a reason; guard tests cover it
- [x] #4 ALLOW_MODEL_REQUESTS is False for every test in both packages via autouse fixtures; per-module copies removed
- [x] #5 Read-only campaign assertions share module- or session-scoped fixtures; test_probe_leakage fixtures are module-scoped with a justified smaller n
- [x] #6 Full run (-m "") passes with no loss of coverage (test count changes only from merged duplicate notebook runs)
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_96e9a373bd68, worktree task-218

round 1 sent: 5 findings (AC#1 2x not met, left for human)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-218 summary (coordinator)

Worker summary: the e2e modules (m4 to m7, notebook runs, test_boundary, the hashing subprocess test) now carry a module-level pytestmark, and cheap tests moved into new files (test_shipped_run_configs.py, evaluation/test_guide_notebooks_static.py, test_hashing_e2e.py). Web finance tests are marked by fixture name in web/conftest.py. The guards are in the root conftest.py: a duration budget (2s; only warns under xdist unless --strict-durations is given; opt out with slow_ok(reason=...)) and an autouse session fixture that blocks model requests. There is a shared ranked_run fixture, and probe leakage now reuses 40 samples instead of 150. Collected tests went from 2824 to 2831 (+7 guard tests); no test was dropped (the reviewer compared names before and after).

Rounds: 2. Round 1 had 5 findings (restore the multi-batch resume test, remove an alias, justify n=40 and check it with a second guesser, record the lock-holder ruling, document the fixture-setup charging); all fixed.
Verdict: good, with one acceptance criterion not met.

Open points for the human:
- AC#1 NOT MET: the warm quick run went from 47s to about 30s (-36%), not the 2x target; it is 13-17% faster under load. The remaining cost is about 5.6s of startup plus test_campaign_loop (about 25 campaigns at about 0.9s each). The numbers are in documentation/research/2026-12-13-test-suite-speed.md. Accept it, or ask for test_campaign_loop to go e2e (about 3.5s more saved).
- The lock-holder subprocess tests (0.08 to 0.65s each, about 2s total) stay in the quick run by ruling.
- Nit: the doc-1 Tests bullet says "0.03 to 0.65s"; the research note lists 0.08 to 0.65s.
- test_probe_leakage shows over-budget warnings under xdist (shared-fixture setup is charged to the first test); these are warnings only.
- The guards live in the root conftest.py (one for both packages).

Landed 386d6c2..386d6c2 on main
<!-- SECTION:FINAL_SUMMARY:END -->
