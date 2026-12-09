---
id: TASK-106
title: M8.13 Remove lensgraph-ui, lensgraph.view and report writing
status: Done
assignee: []
created_date: '2026-12-05T14:30:25Z'
updated_date: '2026-12-07T01:56:06Z'
labels:
  - core
milestone: m-8
dependencies:
  - TASK-101
  - TASK-105
references:
  - documentation/design/frontend.md
  - documentation/design/core/artifact-store.md
type: feature
ordinal: 102000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Remove the old viewer (F16): `packages/lensgraph-ui`, `lensgraph.view`, report writing in `lensgraph run` / `lensgraph campaign`, `lensgraph report`, `ReportOptions`, the view tests and the Playwright toy e2e. Repoint the M5/M6 end-to-end report assertions at `alpha_nodes.web.views`, and update the docs. Runs only after the new app shows a run at parity (TASK-102) and the glossary and company pages are in (TASK-104, TASK-105). Spec: `documentation/design/frontend.md`, Removal from lensgraph; milestone M8.

**Design rules:**
- Nothing that moved is lost: the M5/M6 e2e assertions on chart and metric cites (`test_report_has_chart_and_metric_cites`, `test_report_resolves_ai_cites`) keep their checks, built with `alpha_nodes.web.views.build_run_view` over the index.
- `lensgraph.citations`, `lineage` (`resolve_citation`), `charts`, `units` and `glossary` stay: they are core.
- `lensgraph run` keeps its stdout (run id, store, node lines) without the `report:` line; `lensgraph campaign` keeps its text report and `campaign.json`. `--no-report` and the `report:` config key are removed (a config that still has `report:` fails with the usual unknown-key error; no shipped config has one).
- `lensgraph` must not mention the UI or reports afterwards (grep check in the test).

## Files
- Delete: `packages/lensgraph-ui/` (whole package), `packages/lensgraph/src/lensgraph/view/` (incl. `app/`), `packages/lensgraph/tests/test_view.py`, `test_view_app.py`, `test_view_schema.py`, `packages/lensgraph/tests/toy/toy_view.py` (if only the view tests use it)
- Modify:
  - `packages/lensgraph/src/lensgraph/cli.py` (no report writing, no `report` command, no `--no-report`; `execute_run` / `execute_campaign` lose `write_report`), `packages/lensgraph/src/lensgraph/config.py` (no `ReportOptions`, no `report` field), `packages/lensgraph/src/lensgraph/__init__.py` (exports)
  - `packages/lensgraph/tests/test_cli.py`, `test_campaign_cli.py`, `test_config.py` (report tests removed or changed to assert their absence)
  - `packages/alpha_nodes/src/alpha_nodes/cli.py` (no `write_report=False` argument)
  - `packages/alpha_nodes/tests/test_m5_e2e.py`, `test_m6_e2e.py` (the report assertions via `alpha_nodes.web.views`)
  - root `pyproject.toml` (workspace exclude: drop `packages/lensgraph-ui`)
  - `documentation/design/core/artifact-store.md` ("Reporting: run view" replaced by a short pointer to frontend.md; CLI usage), `documentation/design/overview.md` (D10 superseded by D26), `documentation/design/frontend.md` (Status: built), `documentation/README.md`, `CLAUDE.md` (UI command line -> `packages/alpha-nodes-ui`; add `uv run alpha-nodes serve`), `backlog/docs/doc-1 - Implementation-plan.md` (Global Constraints UI line) — the coordinator applies the doc-1 change if the worker may not edit `backlog/`; the worker puts the exact text in its report
- Test: `packages/lensgraph/tests/test_no_frontend.py`

## Interfaces
Consumes: `alpha_nodes.web.views.build_run_view` (TASK-97); `execute_run`, `execute_campaign` (TASK-101).

Produces: nothing new. Removed: `lensgraph.view`, `ReportOptions`, `lensgraph report`, `--no-report`.

## Steps
- [ ] Write the failing tests:
  - `test_no_frontend.py::test_lensgraph_has_no_view_module` (`importlib.util.find_spec("lensgraph.view") is None`)
  - `test_no_frontend.py::test_lensgraph_sources_mention_no_report_or_ui` (no `lensgraph-ui`, `install_app`, `write_run_view`, `ReportOptions` in `packages/lensgraph/src`)
  - `test_cli.py::test_report_command_gone` and `test_no_report_option_gone`
  - `test_config.py::test_report_key_rejected`
- [ ] Run those tests. Expected: FAIL.
- [ ] Delete and modify as listed; move the e2e report assertions.
- [ ] Run `uv run pytest -q`, ruff, pyright, `pnpm -C packages/alpha-nodes-ui test`. Expected: PASS. `git grep -n "lensgraph-ui\|lensgraph.view\|lensgraph report"` finds only history in backlog task files and this milestone's docs.
- [ ] Commit: `refactor: remove lensgraph-ui, lensgraph.view and report writing (TASK-<n>)`.

Out of scope: any new feature; editing other backlog tasks' text.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 packages/lensgraph-ui, lensgraph.view, the view tests and the toy Playwright e2e are gone
- [x] #2 lensgraph run and campaign write no reports; lensgraph report, --no-report and ReportOptions are gone
- [x] #3 The M5 and M6 e2e report assertions pass via alpha_nodes.web.views
- [x] #4 design/core/artifact-store.md, overview.md, README, CLAUDE.md and the plan doc point at the finance app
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
Worker: dispatch ctx_bb90914a6b2f, worktree task-106

round 1 sent: 6 findings (head 862e9af)

round 2 (0ed1776): 6 fixed, no findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-106 review summary

Worker summary: deleted packages/lensgraph-ui, lensgraph.view (models, schema, build, app bundle), the view tests and toy_view.py. Report writing is gone from the lensgraph CLI, config and campaign CLI, and from alpha_nodes cli.py. The M5/M6 e2e report tests now use alpha_nodes.web.views.build_run_view. Design docs are updated: design/core/artifact-store.md, overview.md (D10 superseded by D26), frontend.md (Status: built), README, workflow.md and CLAUDE.md. New guard tests are in test_no_frontend.py. Checks: pytest 1959 passed, ruff and pyright clean, and the alpha-nodes-ui tests pass (164).

Rounds: 2.
- Round 1 (862e9af): the reviewer accepted the edits outside Files (alpha_nodes web/views docstrings, two web tests that imported the deleted module, test_m7_e2e --no-report, the runs/*.yaml comments, the lensgraph/run.py docstring). It sent 6 findings about stale lensgraph-ui references. The important one: scripts/orca-setup.sh still installed packages/lensgraph-ui, which would have broken setup for new worktrees. The other five were .vscode/settings.json, .gitignore, the alpha-nodes-ui README and RunCandidate comment, the charts.py and campaign/report.py docstrings, and frontend.md:90.
- Round 2 (0ed1776): all 6 fixed. The coordinator read the small delta directly. The lensgraph-ui references that remain are design history in frontend.md and overview.md D26, plus "former/removed" notes. The test_no_frontend.py FORBIDDEN list is deliberate.

Verdict: approve.

Open points:
- The coordinator must apply this edit on landing (it is in backlog/, which the worker doesn't touch): doc-1 Global Constraints line 46 becomes "UI tasks (`packages/alpha-nodes-ui`, pnpm) also pass `pnpm -C packages/alpha-nodes-ui test` and `typecheck`. The built bundle is committed into `alpha_nodes/web/app`; Python tests check it is up to date, so Python-only work never needs Node."
- In round 2 the worker ran only the lensgraph pytest suite (the delta was docstring, comment and config edits only). Run the full pytest on landing.

Landed c348b8d..c348b8d on main
<!-- SECTION:FINAL_SUMMARY:END -->
