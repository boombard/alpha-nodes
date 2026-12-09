---
id: TASK-94
title: >-
  M8.1 Contracts: lensgraph observer hook, read-only index reads and reader
  protocols
status: Done
assignee: []
created_date: '2026-12-05T14:30:09Z'
updated_date: '2026-12-06T08:44:19Z'
labels:
  - core
  - contracts
milestone: m-8
dependencies:
  - TASK-80
references:
  - documentation/design/frontend.md
  - documentation/design/core/nodes.md and documentation/design/core/artifact-store.md
type: feature
ordinal: 90000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M8 lensgraph contracts: a no-op observer hook wired into `arun`, the executor and `acampaign`, read-only index access with read methods, and the `RunReader` / `CampaignReader` protocols. This is the only lensgraph change in M8 before the removal task. Spec: `documentation/design/frontend.md`, "Lensgraph: an observer hook (F8) and index reads (F22)" and decisions F19-F23; milestone M8.

**Design rules (TASK-93 planning, 2026-12-05):**
- Each callback fires right after the matching index write and passes what the index stored, **read back** from the index (F23), so a log of the callbacks can answer the same reads as the index (TASK-96 tests that invariant).
- No node-started event. Callbacks receive lensgraph models only; there are no event models, sinks or files in lensgraph.
- Observer exceptions never break a run or campaign: `guarded` logs and swallows them.
- `open_read_only` never runs schema statements. A file held by another process raises `StoreLocked`, which viewers treat as an expected state.

## Files
- Create:
  - `packages/lensgraph/src/lensgraph/observe.py`: `Observer`, `guarded`
- Modify:
  - `packages/lensgraph/src/lensgraph/store/base.py`: `StoreLocked`, `RunReader`, `CampaignReader`
  - `packages/lensgraph/src/lensgraph/store/duckdb_index.py`: `open_read_only`, `list_runs`, `list_campaigns`, `campaign_record`, `campaign_draws`, `campaign_decisions`, `campaign_runs`
  - `packages/lensgraph/src/lensgraph/campaign/models.py`: `CampaignRecord`, `CampaignRunLink`
  - `packages/lensgraph/src/lensgraph/run.py`, `executor/base.py`, `executor/asyncio_executor.py`, `campaign/loop.py`: the `observer` parameter and callbacks
  - `packages/lensgraph/src/lensgraph/__init__.py`, `campaign/__init__.py`: exports
  - `documentation/design/core/nodes.md`: Execution (observer), Artifact store and run index (read-only access, reads), Campaigns (observer)
- Test: `packages/lensgraph/tests/test_observe.py`, `packages/lensgraph/tests/test_index_reads.py`

## Interfaces
Consumes: `RunInfo`, `LLMCall`, `NodeResult`, `PlanGraph`, `DrawRecord`, `CandidateDecision`, `arun`, `acampaign`, `AsyncioExecutor`.

Produces:
```python
# campaign/models.py (frozen, extra="forbid")
class CampaignRecord(BaseModel):
    campaign_id: str; config: dict[str, Any]; snapshot_hash: str
    started_at: datetime; finished_at: datetime | None    # UTC-aware, as RunInfo
    status: str                                           # "running", "ok", "aborted", "failed"
    result_hash: str | None
class CampaignRunLink(BaseModel): run_id: str; batch: int; stage: str
# store/base.py
class StoreLocked(Exception): ...          # a DuckDB file (index or source store) is held by another process
class RunReader(Protocol):
    def run_info(self, run_id: str) -> RunInfo: ...              # KeyError: unknown run
    def run_config(self, run_id: str) -> dict[str, Any]: ...
    def plan_graph(self, run_id: str) -> PlanGraph: ...
    def node_results(self, run_id: str) -> list[NodeResult]: ...   # record order
    def llm_calls(self, run_id: str) -> list[LLMCall]: ...
class CampaignReader(Protocol):
    def campaign_record(self, campaign_id: str) -> CampaignRecord: ...   # KeyError: unknown
    def campaign_draws(self, campaign_id: str) -> list[DrawRecord]: ...        # seq order
    def campaign_decisions(self, campaign_id: str) -> list[CandidateDecision]: ...
    def campaign_runs(self, campaign_id: str) -> list[CampaignRunLink]: ...
# store/duckdb_index.py: DuckDBRunIndex implements both
@classmethod
def open_read_only(cls, path: Path) -> "DuckDBRunIndex"   # FileNotFoundError if missing; StoreLocked if held
def list_runs(self) -> list[RunInfo]                       # by (started_at, run_id)
def list_campaigns(self) -> list[CampaignRecord]           # by (started_at, campaign_id); [] when the table is absent
# observe.py
class Observer:                     # no-op base class; subclasses override what they need
    def run_started(self, info: RunInfo, config: dict[str, Any], plan: PlanGraph) -> None
    def node_finished(self, run_id: str, result: NodeResult) -> None
    def run_finished(self, info: RunInfo, llm_calls: list[LLMCall]) -> None
    def campaign_started(self, record: CampaignRecord) -> None
    def draws_recorded(self, campaign_id: str, draws: list[DrawRecord]) -> None
    def run_linked(self, campaign_id: str, link: CampaignRunLink) -> None
    def decisions_recorded(self, campaign_id: str, decisions: list[CandidateDecision]) -> None
    def campaign_finished(self, record: CampaignRecord) -> None
def guarded(observer: Observer | None) -> Observer   # None -> Observer(); each call's exception logged on logger "lensgraph.observe", never raised
# new keyword parameters (default None = no observer)
async def arun(..., observer: Observer | None = None) -> RunResult
async def acampaign(..., observer: Observer | None = None) -> CampaignResult   # passed to every arun
Executor.execute(..., observer: Observer | None = None)                        # node_finished after index.record_node
```
Call points:
- `arun`: after `start_run` and `record_plan`, `run_started(index.run_info(id), index.run_config(id), index.plan_graph(id))`. After the final `finish_run` (ok, failed, or the executor's aborted) and after the LLM calls are recorded, `run_finished(index.run_info(id), index.llm_calls(id))`.
- `acampaign`: `campaign_started(index.campaign_record(id))` after `start_campaign`; `draws_recorded` after `record_draws`; `run_linked` after `record_campaign_run`; `decisions_recorded` with the flushed tail after `record_decisions`; `campaign_finished(index.campaign_record(id))` after `finish_campaign`, on every exit path.
- Read-only reads on an index file written before the campaign tables existed return `[]` / KeyError, never a schema error.

## Steps
- [ ] Write the failing tests:
  - `test_open_read_only_reads_closed_index` (write a toy run, close, reopen read-only: run_info/node_results equal)
  - `test_open_read_only_missing_file_raises`
  - `test_open_read_only_locked_raises_index_locked` (a subprocess holds a writer connection; wait for its ready line)
  - `test_read_only_old_index_without_campaign_tables` (only the runs tables: `list_campaigns() == []`)
  - `test_list_runs_and_campaigns_ordered`
  - `test_campaign_rows_roundtrip` (draws, decisions, runs read back in seq order; `campaign_record` after finish has status, finished_at, result_hash)
  - `test_observer_sees_run_in_order` (toy run: run_started first, one node_finished per index node result in order and equal, run_finished last; every record equals the index read)
  - `test_observer_on_aborted_run` (run_finished with status "aborted")
  - `test_observer_error_does_not_break_run` (an observer raising in every callback: run ok, errors in caplog)
  - `test_campaign_observer_matches_index` (toy campaign with ToyPopulation: callbacks' records equal the index reads)
- [ ] Run `uv run pytest packages/lensgraph/tests/test_observe.py packages/lensgraph/tests/test_index_reads.py -q`. Expected: FAIL.
- [ ] Implement. Update design/core/nodes.md (Execution, Artifact store and run index, Campaigns).
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS (no existing test changes).
- [ ] Commit: `feat(lensgraph): observer hook and read-only index reads (TASK-<n>)`.

Out of scope: event models, sinks or files (TASK-96); any view code; removing `lensgraph.view` (M8 removal task); replacing `ORDER BY rowid` in the run tables.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Observer (no-op base) and guarded() exist; arun, the executor and acampaign accept observer=None and call it after each matching index write
- [x] #2 Callbacks pass read-back index records: a toy run's and a toy campaign's callback records equal the index reads
- [x] #3 An observer that raises never breaks a run or campaign; errors are logged
- [x] #4 DuckDBRunIndex.open_read_only runs no schema statements and raises StoreLocked when another process holds the file
- [x] #5 list_runs, list_campaigns and the campaign row reads return seq-ordered records; an index without campaign tables lists none
- [x] #6 design/core/nodes.md Execution, Artifact store and run index, and Campaigns describe the observer and the reads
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
Worker: dispatch ctx_eec3b791da06, worktree task-94

round 1 sent: 3 findings (head a6ce3c2)

round 3 sent (human request): 1 finding, seq column replaces rowid ordering (head 20df0b7)

round 4 sent: 3 findings (legacy NULL seq backfill, legacy read helper + doc wording, _seq init) (head c77406e)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-94 review summary

Worker summary: adds lensgraph/observe.py (the Observer protocol, a guarded wrapper and a no-op default). arun, Executor.execute and acampaign take observer=None. Events are run_started, node_finished, run_finished, campaign events, draws_recorded and decisions_recorded, and their records are read back from the index so they equal index reads. Observer errors are logged on lensgraph.observe and never break a run. The index gains open_read_only (no schema statements, raises StoreLocked when locked), list_runs/list_campaigns, campaign row reads and last_node_result. RunReader and CampaignReader are protocols in store/base.py. node_results now has a portable seq column (filled as MAX(seq)+1 per run; the read-write open backfills legacy rows per run, a migration-only use of rowid). A read-only open of an unmigrated file reads legacy rows in unspecified scan order through _legacy_scan_rows. design/core/nodes.md, design/core/artifact-store.md and design/core/campaigns.md are updated (Execution, Artifact store and run index, Campaigns).

Commits: a6ce3c2, 20df0b7, c77406e, plus the round-4 fix commit (4 ahead of main). pytest 1843 passed; ruff and pyright clean.

Rounds: 4.
- Round 1, 3 findings, all fixed: the O(n^2) read-back was replaced by last_node_result and offset tail reads; the shared test helpers moved to tests/campaign_helpers.py and conftest.py; the _finished read-back can no longer overwrite an ok status.
- Round 2: none open (the rowid note was taken to the human).
- Round 3 (human request): node_results ordered by a seq column instead of rowid.
- Round 4, 3 findings, all fixed: legacy NULL-seq rows are backfilled on read-write open (last_node_result was wrong on a migrated file with no new rows); one legacy read-only helper, and design/core/artifact-store.md wording made accurate; _seq is initialised in __init__/open_read_only.

Verdict: ready for human review.

Open points:
- The backfill numbers all rows of a run but updates only NULL ones. A run with both numbered and NULL rows would get duplicate seq values. That can only happen with an index file written by the unmerged round-3 commit (c77406e), so it was accepted. The backfill test covers one run with two legacy rows; numbering restarting per run is not covered by a test (the reviewer verified it by hand).
- rowid ordering remains on llm_calls, plan_nodes and plan_edges. The task file puts these out of scope; convert them before the Postgres milestone.
- The offset argument on campaign_draws, campaign_decisions and campaign_runs exists only on DuckDBRunIndex, not on the RunReader/CampaignReader protocols. The loop is typed against the concrete index.
- The worker's rulings were accepted: TYPE_CHECKING-only imports in observe.py; empty draw/decision batches emit no event; a campaign also emits per-run events for its inner runs; extra exports (Observer, guarded, StoreLocked, RunReader, CampaignReader, CampaignRecord, CampaignRunLink); campaign_finished does not fire if the campaign fails before start_campaign.
- Files outside the task's Files list, approved as following from the findings: store/memory.py, tests/conftest.py, tests/campaign_helpers.py, tests/test_campaign_loop.py.

Landed d1d1dd4..d1d1dd4 on main
<!-- SECTION:FINAL_SUMMARY:END -->
