---
id: TASK-96
title: 'M8.3 Events log: JSONL sink observer and log-backed run and campaign readers'
status: Done
assignee: []
created_date: '2026-12-05T14:30:12Z'
updated_date: '2026-12-06T09:40:49Z'
labels:
  - finance
milestone: m-8
dependencies:
  - TASK-95
references:
  - documentation/design/frontend.md
type: feature
ordinal: 92000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The events log: an `Observer` that appends JSON lines per campaign and per run, a tolerant reader, and log-backed readers that implement lensgraph's `RunReader` / `CampaignReader`, so every view can be built from a log exactly as from the index (F20). Includes the invariant tests and the activity helper used for "stalled". Spec: `documentation/design/frontend.md`, Events log (live progress); milestone M8.

**Design rules:**
- Files: `<store>/runs/<run_id>/events.jsonl` and `<store>/campaigns/<campaign_id>/events.jsonl`. Each line is one `RunEvent` / `CampaignEvent` JSON object; `seq` counts from 0 per log. Lines are flushed per event (readable by another process at once).
- `run_started` truncates that run's log; `campaign_started` truncates that campaign's log (a restarted id starts fresh).
- The reader skips a truncated or unparsable **final** line; a bad line anywhere else raises `EventLogError` naming the file and line.
- **Invariant:** for a finished run or campaign, the log readers return records equal to the index's (`DuckDBRunIndex`) for every reader method. The observer passes read-back records (TASK-94), so this is equality, not "close enough".

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/web/events/sink.py`: `EventSink(Observer)`, `run_log_path`, `campaign_log_path`
  - `packages/alpha_nodes/src/alpha_nodes/web/events/reader.py`: `read_run_events`, `read_campaign_events`, `EventLogError`, `EventLogRunReader`, `EventLogCampaignReader`, `last_activity`
  - `packages/alpha_nodes/tests/web/test_events.py` (its own observed toy run and campaign, built as the TASK-95 conftest builds `toy_run_store` / `toy_campaign_store` but with `observer=EventSink(root)`; reuse the conftest's builder functions rather than copying them)
- Modify: `packages/alpha_nodes/src/alpha_nodes/web/events/__init__.py` (exports)

## Interfaces
Consumes: the toy store builders in `packages/alpha_nodes/tests/web/conftest.py` (TASK-95); `Observer`, `RunReader`, `CampaignReader`, `CampaignRecord`, `CampaignRunLink` (TASK-94); event models (TASK-95).

Produces:
```python
# web/events/sink.py
def run_log_path(store_root: Path, run_id: str) -> Path
def campaign_log_path(store_root: Path, campaign_id: str) -> Path
class EventSink(Observer):
    def __init__(self, store_root: Path, clock: Callable[[], datetime] = <utc now>) -> None
    # writes RunStarted/NodeFinished/RunFinished to the run's log, campaign events to the campaign's log
# web/events/reader.py
class EventLogError(Exception): ...
def read_run_events(path: Path) -> list[RunEvent]
def read_campaign_events(path: Path) -> list[CampaignEvent]
class EventLogRunReader:            # implements RunReader for the runs whose logs are under store_root
    def __init__(self, store_root: Path) -> None   # KeyError from run_info etc. when the run has no log
class EventLogCampaignReader:       # implements CampaignReader
    def __init__(self, store_root: Path) -> None
def last_activity(path: Path) -> datetime | None   # `at` of the last parsable event, None if no log
```
Reader semantics: `run_info` is the latest `RunStarted.info`, replaced by `RunFinished.info` when present; `node_results` in event order; `llm_calls` from `RunFinished` (`[]` while running); `campaign_record` from `CampaignStarted`, replaced by `CampaignFinished`; draws, decisions and runs concatenated in event order. Each reader re-reads the file on each call (logs are small); no caching here.

## Steps
- [ ] Write the failing tests:
  - `test_sink_writes_one_line_per_callback_with_seq`
  - `test_run_started_truncates_existing_log`, `test_campaign_started_truncates_existing_log`
  - `test_reader_skips_truncated_final_line`, `test_reader_raises_on_bad_middle_line`
  - `test_run_log_reader_equals_index` (toy run: every `RunReader` method equal to `DuckDBRunIndex` for that run)
  - `test_campaign_log_reader_equals_index` (toy campaign: every `CampaignReader` method equal; and every linked run's log reader equals the index)
  - `test_running_run_reader_partial` (a log with `RunStarted` and two `NodeFinished` only: status "running", two node results, `llm_calls == []`)
  - `test_last_activity` (None without a log; the last event's `at` otherwise)
  - `test_sink_error_does_not_break_campaign` (an unwritable store dir for logs: campaign finishes; error logged by `guarded`)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/web/test_events.py -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): events log sink and log-backed readers (TASK-<n>)`.

Out of scope: choosing between index and log (TASK-100), SSE (TASK-100), the CLI wiring (TASK-101), the finance campaign store fixture (TASK-98).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 EventSink writes one JSON line per callback with a per-log seq and truncates a log on run or campaign restart
- [x] #2 The reader skips a truncated final line and raises EventLogError on a bad line elsewhere
- [x] #3 EventLogRunReader and EventLogCampaignReader return records equal to the index for a finished toy run and campaign
- [x] #4 A partial run log reads as running with the node results so far
- [x] #5 last_activity gives the last event time, None without a log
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
Worker: dispatch ctx_f344c72723a6, worktree task-96

round 1 sent: 1 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-96 (M8.3 Events log) review summary

Worker summary: adds web/events/sink.py, an EventSink observer. It writes one JSONL line per callback with a per-log seq number, and run_started/campaign_started truncate the log. Adds web/events/reader.py, with readers backed by the log for runs and campaigns, equal to the index readers for finished runs and partial for running ones, plus last_activity. 13 tests in tests/web/test_events.py. pytest 1873 passed, ruff clean, pyright 0 errors.

Rounds: 2.
- Round 1: 1 finding. The reader used read_text, so a final line cut inside a multibyte UTF-8 character raised UnicodeDecodeError instead of being skipped. Fixed: a shared _read_lines helper decodes the bytes with errors="replace", and a regression test covers both read_run_events and last_activity.
- Round 2: the fix was verified in the diff since b88964d; no findings.

Verdict: ready for human review.

Open points (rulings accepted in review):
- EventSink keeps its seq counters in memory, per log path. A second process appending to an existing log would restart at seq 0. The limitation is documented in the docstring.
- A log that is empty or does not start with run_started/campaign_started reads as KeyError, the same as a missing log.
- test_events.py loads tests/web/conftest.py by path through importlib, because its module name clashes with lensgraph's conftest.
- No design doc change was needed; the code matches documentation/design/frontend.md, "Events log".

Landed e4633fd..e4633fd on main
<!-- SECTION:FINAL_SUMMARY:END -->
