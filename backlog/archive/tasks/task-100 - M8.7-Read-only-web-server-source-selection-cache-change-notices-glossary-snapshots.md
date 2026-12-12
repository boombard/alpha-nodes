---
id: TASK-100
title: >-
  M8.7 Read-only web server: source selection, cache, change notices, glossary
  snapshots
status: Done
assignee: []
created_date: '2026-12-05T14:30:18Z'
updated_date: '2026-12-06T13:39:19Z'
labels:
  - finance
milestone: m-8
dependencies:
  - TASK-96
  - TASK-97
  - TASK-99
references:
  - documentation/design/frontend.md
type: feature
ordinal: 96000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The local read-only server: FastAPI app with generic and finance routers over the route table, the "which source wins" rule (index or events log, F15/F20), a cache of finished views, server-sent change notices for running campaigns and runs, glossary routes with per-campaign snapshots (F12), and the static bundle at `/`. Spec: `documentation/design/frontend.md`, Server; Events log (which source wins, live updates); Views (Glossary); milestone M8.

**Design rules:**
- **Source selection** (`StoreAccess`): open the index with `DuckDBRunIndex.open_read_only` per request and close it in `finally`; on `StoreLocked` retry twice after 50 ms, then treat it as locked. Index readable and the campaign (run) not `running` -> index (`origin="index"`). Index says `running`, or locked -> the log if present (`origin="log"`, `live=True`); running with no log -> index with `note="running, no live data"`; locked with no log -> `StoreBusy`. A campaign read from its log reads its runs from their logs; from the index, from the index.
- `stalled` = live and `now - last_activity > STALL_AFTER` (log: `last_activity`; index-only running: the latest of its runs' finish times, else its start).
- **Cache:** views of finished campaigns and runs are kept in memory, keyed by (view kind, id, `finished_at`). A restarted id has a new finish time, so the key changes.
- `StoreBusy` -> HTTP 503 with `Retry-After: 2` and `{"detail": "store busy"}`; unknown id -> 404.
- **Lists:** campaigns = index rows (if readable) plus any `<store>/campaigns/<id>/events.jsonl` not in the index, newest first. Runs = index rows plus run logs, each with its `campaign_id` (from campaign links) so home can list campaign-less runs.
- **SSE:** a running campaign's (run's) events route polls its log every 0.5 s and sends a `ChangeNotice` when the last `seq` grows (for a campaign, also when any of its runs' logs grows); it ends after the finish event. Use `StreamingResponse` with `text/event-stream` (no extra dependency).
- **Glossary (F12):** current = `Glossary.load(FINANCE_GLOSSARY_DIR).export()`. A snapshot is the export stored as a blob, with a sidecar `<store>/{campaigns|runs}/<id>/glossary.json` (`GlossarySidecar`: `content_hash`, `blob_hash`). `CAMPAIGN_GLOSSARY` returns the snapshot with header `X-Glossary-Origin: snapshot`, else the current one with `X-Glossary-Origin: current`. `GLOSSARY_SNAPSHOT` finds a snapshot by `content_hash` among sidecars; 404 if none.
- **Static:** `/` serves `alpha_nodes/web/app/index.html` (the committed bundle, TASK-102); if it is missing, 503 "app bundle not built (run pnpm -C packages/alpha-nodes-ui bundle)". Binds are the caller's choice (TASK-101 defaults to 127.0.0.1).
- Generic modules (`web/server/access.py`, `web/server/generic.py`, `web/server/sse.py`, `web/server/glossary.py`) import no finance; `web/finance/routes.py` holds the finance router; `web/server/app.py` assembles both (the one module allowed to import both).

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/web/server/__init__.py`
  - `packages/alpha_nodes/src/alpha_nodes/web/server/access.py`: `StoreAccess`, `StoreBusy`
  - `packages/alpha_nodes/src/alpha_nodes/web/server/generic.py`: `generic_router`
  - `packages/alpha_nodes/src/alpha_nodes/web/server/sse.py`: `change_notices`
  - `packages/alpha_nodes/src/alpha_nodes/web/server/glossary.py`: `GlossarySidecar`, `write_glossary_snapshot`, `read_glossary_snapshot`
  - `packages/alpha_nodes/src/alpha_nodes/web/server/app.py`: `create_app`
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/routes.py`: `finance_router`
  - `packages/alpha_nodes/tests/web/test_server.py`, `packages/alpha_nodes/tests/web/test_server_live.py`
- Modify:
  - `packages/alpha_nodes/pyproject.toml` (fastapi, uvicorn), root `pyproject.toml` (dev group: httpx for `TestClient`), `uv.lock`
  - `packages/alpha_nodes/tests/web/test_web_boundaries.py` (the generic list gains `web/server/*` except `app.py`)

## Interfaces
Consumes: `EventLogRunReader`, `EventLogCampaignReader`, `last_activity`, `EventSink`, `run_log_path`, `campaign_log_path` (TASK-96); `build_run_view`, `build_campaign_view`, `campaign_list_item`, `run_list_item`, `field_terms` (TASK-97); `build_campaign_table` (TASK-98); `build_company_view` (TASK-99); routes, `ChangeNotice`, `SourceNote`, `STALL_AFTER`, toy store builders (TASK-95); `DuckDBRunIndex.open_read_only`, `StoreLocked` (TASK-94); `build_registry`, `FINANCE_GLOSSARY_DIR`.

Produces:
```python
# web/server/access.py
class StoreBusy(Exception): ...
class StoreAccess:
    def __init__(self, store_root: Path, *, clock: Callable[[], datetime] = <utc now>) -> None
    def campaign(self, campaign_id: str) -> tuple[CampaignReader, RunReader, SourceNote, CampaignRecord]   # KeyError / StoreBusy
    def run(self, run_id: str) -> tuple[RunReader, SourceNote, RunInfo]
    def campaign_ids(self) -> list[str]; def run_ids(self) -> list[tuple[str, str | None]]   # (run_id, campaign_id)
    def cached[V](self, kind: str, id: str, finished_at: datetime | None, build: Callable[[], V]) -> V   # caches only when finished_at is set
# web/server/glossary.py
class GlossarySidecar(BaseModel): content_hash: str; blob_hash: str
def write_glossary_snapshot(store_root: Path, kind: Literal["campaigns", "runs"], id: str, export: GlossaryExport, blobs: BlobStore) -> GlossarySidecar
def read_glossary_snapshot(store_root: Path, kind: Literal["campaigns", "runs"], id: str, blobs: BlobStore) -> GlossaryExport | None
# web/server/sse.py
async def change_notices(log: Literal["campaign", "run"], id: str, paths: Callable[[], list[Path]], *, poll_s: float = 0.5) -> AsyncIterator[str]   # "data: <ChangeNotice JSON>\n\n"
# routers / app
def generic_router(access: StoreAccess, glossary: Callable[[], GlossaryExport]) -> APIRouter
def finance_router(access: StoreAccess, registry: NodeRegistry, glossary: Callable[[], GlossaryExport]) -> APIRouter
def create_app(store_root: Path) -> FastAPI
```

## Steps
- [ ] Write the failing tests (`fastapi.testclient.TestClient`; stores built with the TASK-95 builders and `observer=EventSink(root)`, the finance store from TASK-98):
  - `test_campaigns_and_runs_lists` (toy store: one campaign; runs carry campaign ids; the toy run has none)
  - `test_campaign_view_route_from_index` (`source.origin == "index"`, equal to `build_campaign_view` over the index)
  - `test_views_from_log_equal_views_from_index` (observed toy campaign and run: campaign, run and (finance store) table and company views built via the log readers equal those via the index, apart from `source`)
  - `test_locked_index_serves_from_log` (a subprocess holds `index.duckdb`: campaign route 200 with `origin "log"`; a campaign with no log: 503 with Retry-After)
  - `test_running_campaign_without_log_note` (index row "running", no log: note "running, no live data")
  - `test_stalled_flag` (fake clock past `STALL_AFTER` after the last event: `stalled` true)
  - `test_finished_views_cached` (a second request does not rebuild: builder call count)
  - `test_table_and_company_routes` (finance store: 200, models validate; unknown candidate 404)
  - `test_glossary_routes` (current; campaign snapshot via a written sidecar with `X-Glossary-Origin: snapshot`; no sidecar -> current; by hash)
  - `test_root_serves_bundle_or_503`
  - `test_live.py::test_sse_sends_notice_on_new_event_and_ends_on_finish` (append events to a log while streaming)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/web/test_server.py packages/alpha_nodes/tests/web/test_server_live.py -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): read-only web server over index and events logs (TASK-<n>)`.

Out of scope: the CLI and writing sidecars at run/campaign start (TASK-101), the UI (TASK-102+), authentication, any write route.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Routes serve campaign and run lists, CampaignView, CampaignTable, CompanyView, RunView and glossaries with generic and finance routers
- [x] #2 A readable, finished index is authoritative; a running or locked index falls back to the log; locked with no log is 503 with Retry-After
- [x] #3 Views built from logs equal views built from the index apart from source
- [x] #4 Finished views are cached by id and finish time; stalled is set after STALL_AFTER without activity
- [x] #5 SSE routes send a ChangeNotice when a log grows and end after the finish event
- [x] #6 Glossary snapshots are blob plus sidecar; a campaign without one gets the current glossary marked as such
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
Worker: dispatch ctx_684b82cf764a, worktree task-100

round 1 sent: 4 findings (head d05a78a)

round 2 sent: 2 findings (head 3c59417)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-100 review summary (M8.7 Read-only web server)

Worker: built the FastAPI read-only server under alpha_nodes/web/server (access, generic routes, SSE change notices, glossary snapshots, app) plus the finance routes. It reads from the DuckDB index, or from the event logs when the index is locked. Finished views are cached, stalled campaigns are flagged, and the response is 503 when nothing can be served. All 6 ACs are covered by tests. Commits: d05a78a (implementation), 3c59417 (round 1 fixes) and f433bed (round 2 test fixes). Head f433bed.

Rounds: 3.
- Round 1, 4 findings, all fixed: Literal typing on event_stream and _note. Path traversal on the events routes: an id of ".." reached <store>/events.jsonl. Now a shared public check_id guards both events routes and the glossary sidecar paths. The conftest finance builder ignored its observer argument; fixed in conftest and tests/m7_replay.py (allowed outside Files), and the copied setup was removed.
- Round 2, 2 findings, both fixed: the traversal test hung instead of failing when the guard was removed, and now fails in under 1s. Unit tests were added for check_id and the glossary snapshot paths.
- Round 3: no findings. The reviewer verified that the test fails fast with the guard removed, and that the worktree is clean.

Verdict: approved by review. Worker checks: pytest all passed (1964+), ruff and pyright clean.

Open points for the human:
- StoreAccess.campaign and StoreAccess.run are context managers, because index readers are only valid while the index is open. TASK-101 callers must use 'with'.
- SSE sends a notice when a client connects. seq = total events across the watched logs, minus one. A campaign or run with no log gets 404 on its events route.
- Glossary terms come from the campaign or run snapshot, else from the current glossary, which is loaded once at server start (so glossary edits need a restart).
- When the store is busy, a cached view is served if one was seen before; otherwise 503.
- Adds dependencies: fastapi and uvicorn to alpha_nodes, and httpx to the root dev group. The root uv.lock changed (uv workspace).
- The CLI 'serve' command and writing sidecars at campaign start are left to TASK-101.
- No browser check against the TASK-103 UI yet. Do one after both land.

Landed 8d441dd..8d441dd on main
<!-- SECTION:FINAL_SUMMARY:END -->
