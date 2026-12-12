---
id: TASK-101
title: 'M8.8 alpha-nodes CLI: run, campaign and serve'
status: Done
assignee: []
created_date: '2026-12-05T14:30:19Z'
updated_date: '2026-12-07T00:20:51Z'
labels:
  - finance
milestone: m-8
dependencies:
  - TASK-100
references:
  - documentation/design/frontend.md
type: feature
ordinal: 97000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The `alpha-nodes` command line (click): `run` and `campaign` do what the lensgraph commands do but with the events observer and a glossary snapshot per run and campaign, and `serve` starts the local app. Spec: `documentation/design/frontend.md`, How campaigns get run with events (F17, F18), Glossary (F12), Goals 7; milestone M8.

**Design rules:**
- One implementation of run and campaign: extract the bodies of `lensgraph run` and `lensgraph campaign` into public functions in `lensgraph.cli` that take an optional `Observer`; the lensgraph click commands call them with none (their output and exit codes do not change; the lensgraph CLI still has no observer option). `alpha-nodes` calls them with its observer.
- The `alpha-nodes` observer is an `EventSink` subclass that, on `run_started` and `campaign_started`, also writes a glossary snapshot (`write_glossary_snapshot` with the finance glossary export) for that run or campaign. Restarting a campaign id truncates its log (the sink already does) and rewrites its sidecar.
- `alpha-nodes run` and `campaign` take the same arguments and options as the lensgraph commands except `--no-report`; they write no static report (F5) and end with a line `view: alpha-nodes serve --store <root>`. Until the removal task, the lensgraph commands keep writing reports.
- `alpha-nodes serve [--store DIR] [--host 127.0.0.1] [--port 8765] [--no-open]`: `uvicorn.run(create_app(root), ...)`, opening the browser at the app URL unless `--no-open`. Store root default as lensgraph (`--store`, else `LENSGRAPH_STORE_ROOT`, else `.lensgraph`).

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/cli.py`: `main` (click group), `run`, `campaign`, `serve`, `FinanceObserver`
  - `packages/alpha_nodes/tests/test_cli.py`
- Modify:
  - `packages/lensgraph/src/lensgraph/cli.py`: `execute_run(...)`, `execute_campaign(...)` (public, `observer` keyword), the click commands call them
  - `packages/alpha_nodes/pyproject.toml`: `[project.scripts] alpha-nodes = "alpha_nodes.cli:main"`, click dependency; `uv.lock`
  - `documentation/design/frontend.md` (How campaigns get run with events: the command shapes as built), `documentation/design/finance/universe.md` (Universe campaign: run it with `alpha-nodes campaign` to watch it live)

## Interfaces
Consumes: `Observer` (TASK-94); `EventSink` (TASK-96); `create_app`, `write_glossary_snapshot` (TASK-100); `Glossary`, `FINANCE_GLOSSARY_DIR`; the lensgraph CLI helpers.

Produces:
```python
# lensgraph/cli.py
def execute_run(config: Path, *, store: Path | None, invalidate: Sequence[str] = (), no_cache: bool = False,
                profile: str | None = None, offline: bool = False, dump_prompts: Path | None = None,
                paths: Sequence[Path] = (), write_report: bool = True, observer: Observer | None = None) -> int   # exit code; prints as today
def execute_campaign(config: Path, *, store: Path | None, profile: str | None = None, offline: bool = False,
                     paths: Sequence[Path] = (), write_report: bool = True, observer: Observer | None = None) -> int
# alpha_nodes/cli.py
class FinanceObserver(EventSink):
    def __init__(self, store_root: Path, glossary: GlossaryExport) -> None
main: click.Group   # commands: run CONFIG, campaign CONFIG, serve
```

## Steps
- [ ] Write the failing tests:
  - `test_lensgraph_cli_unchanged` (existing `test_cli.py` / `test_campaign_cli.py` pass untouched)
  - `test_alpha_nodes_run_writes_log_and_glossary_sidecar` (toy run YAML with `--path` to lensgraph's tests: `runs/<id>/events.jsonl` and `glossary.json` exist; log readers equal the index; no `reports/` dir; the `view:` line)
  - `test_alpha_nodes_campaign_writes_logs` (the M7 replay through `CliRunner`, as `test_m7_e2e` does: campaign log, one log per linked run, campaign sidecar)
  - `test_campaign_restart_truncates_log` (same id twice: the log starts with `campaign_started` seq 0 once)
  - `test_serve_builds_app_and_respects_no_open` (monkeypatch `uvicorn.run` and `webbrowser.open`; default host 127.0.0.1)
  - `test_exit_codes_match_lensgraph` (config error 2; aborted run 3)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/test_cli.py -q`. Expected: FAIL.
- [ ] Implement. Update frontend.md and operations.md.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS. Check `uv run alpha-nodes --help`.
- [ ] Commit: `feat(alpha_nodes): alpha-nodes run, campaign and serve commands (TASK-<n>)`.

Out of scope: removing lensgraph report writing (TASK-106); any start/stop control from the app (non-goal).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 lensgraph run and campaign bodies are public execute_run and execute_campaign with an optional observer; lensgraph CLI behaviour is unchanged
- [x] #2 alpha-nodes run and campaign write events logs and glossary sidecars and no static report
- [x] #3 Restarting a campaign id restarts its log
- [x] #4 alpha-nodes serve starts the app on 127.0.0.1 by default and opens the browser unless --no-open
- [x] #5 Exit codes match the lensgraph commands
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
From TASK-100: StoreAccess.campaign() and StoreAccess.run() (alpha_nodes/web/server/access.py) are context managers, because index readers are valid only while the index is open. Use them in a with-block. Unknown ids raise UnknownId (a KeyError subclass). See the TASK-100 As built note in documentation/design/frontend.md.

Worker: dispatch ctx_f8290a3c18c7, worktree task-101

round 1 sent: 3 findings (head df6c513)

round 2 sent: 2 findings (head aeb1d72; racy serve browser tests)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-101 review summary

Worker summary: `alpha-nodes run`, `campaign` and `serve` commands. lensgraph.cli exposes execute_run/execute_campaign (observer=None) and a public store_root helper; the lensgraph click commands call them unchanged. alpha-nodes run/campaign reuse the lensgraph click params minus --no-report, write event logs + glossary sidecars, no static report, and end with a `view:` line. serve builds the web app, takes --host/--port/--no-open, falls back to the store root from settings, and opens the browser only once the port accepts connections (gives up after 15s or when uvicorn returns). frontend.md and operations.md updated.

Commits: df6c513 (feature), aeb1d72 (round 1 fixes), 22d4992 (round 2 test fixes). Checks: pytest 1985 passed, ruff clean, pyright 0 errors.

Rounds: 3.
- Round 1 (3 findings): frontend.md not updated; duplicated store-root default; browser opened before the server listened. All fixed.
- Round 2 (2 findings): browser-opening tests racy/vacuous. Fixed with deterministic Event-based test and direct _open_when_listening tests.
- Round 3: NO FINDINGS.

Verdict: approve.

Open points / rulings:
1. alpha-nodes run/campaign copy click params from the lensgraph commands minus no_report (keeps the CLIs in sync).
2. FinanceObserver builds its own FileBlobStore(root/blobs) (same dir the run uses); glossary loaded once per command.
3. The campaign restart test exercises FinanceObserver.campaign_started twice on a toy-store record rather than re-running a campaign by id via the CLI (the CLI generates the id). Weaker than an end-to-end restart, accepted.
4. operations.md notes `lensgraph campaign` still works, without live progress.
5. lensgraph.cli._store_root renamed to public store_root (all 8 call sites updated).
Uses the root workspace uv.lock (task listed packages/alpha_nodes/uv.lock).

Landed 8c77cb4..8c77cb4 on main
<!-- SECTION:FINAL_SUMMARY:END -->
