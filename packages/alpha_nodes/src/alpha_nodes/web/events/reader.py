"""Tolerant events-log reader and log-backed `RunReader` / `CampaignReader` implementations.

See documentation/design/frontend.md, Events log (F20): a log is a complete record, so a view
built from a log equals one built from the index. Each call re-reads the file; no caching.
Generic: no finance imports.
"""

from datetime import datetime
from pathlib import Path
from typing import Any

from lensgraph.campaign.models import CampaignRecord, CampaignRunLink, CandidateDecision, DrawRecord
from lensgraph.plan import NodeResult
from lensgraph.plangraph import PlanGraph
from lensgraph.records import LLMCall, RunInfo
from pydantic import TypeAdapter, ValidationError

from .models import (
    CampaignEvent,
    CampaignFinished,
    CampaignStarted,
    RunEvent,
    RunFinished,
    RunStarted,
)
from .sink import campaign_log_path, run_log_path

_RUN_EVENT = TypeAdapter(RunEvent)
_CAMPAIGN_EVENT = TypeAdapter(CampaignEvent)


class EventLogError(Exception):
    """A line of an events log other than the last is unparsable; the message names file and line."""


def _read_lines(path: Path) -> list[str]:
    """The log's lines; undecodable bytes (a write cut inside a multibyte character) become U+FFFD.

    The damaged line then fails JSON validation and goes through the normal skip-if-final path.
    """
    return path.read_bytes().decode("utf-8", errors="replace").splitlines()


def _read_events[E](path: Path, adapter: TypeAdapter[E]) -> list[E]:
    """Parse each line of `path`; a bad final line (a write in progress or a crash) is skipped."""
    lines = _read_lines(path)
    events: list[E] = []
    for n, line in enumerate(lines, start=1):
        try:
            events.append(adapter.validate_json(line))
        except ValidationError as exc:
            if n == len(lines):
                break
            raise EventLogError(f"{path}: line {n} is not a valid event: {exc}") from exc
    return events


def read_run_events(path: Path) -> list[RunEvent]:
    """All parsable events of a run log, in file order (a truncated last line is ignored)."""
    return _read_events(path, _RUN_EVENT)


def read_campaign_events(path: Path) -> list[CampaignEvent]:
    """All parsable events of a campaign log, in file order (a truncated last line is ignored)."""
    return _read_events(path, _CAMPAIGN_EVENT)


def last_activity(path: Path) -> datetime | None:
    """`at` of the last parsable event in the log at `path`, or None when there is no log or no event.

    The "stalled" check uses it (frontend.md, Which source wins). Works for run and campaign logs.
    """
    if not path.exists():
        return None
    for line in reversed(_read_lines(path)):
        for adapter in (_RUN_EVENT, _CAMPAIGN_EVENT):
            try:
                return adapter.validate_json(line).at
            except ValidationError:
                continue
    return None


class EventLogRunReader:
    """`RunReader` over the run logs under `store_root`; `KeyError` for a run with no log."""

    def __init__(self, store_root: Path) -> None:
        self._root = store_root

    def _events(self, run_id: str) -> list[RunEvent]:
        path = run_log_path(self._root, run_id)
        if not path.exists():
            raise KeyError(run_id)
        events = read_run_events(path)
        if not events or not isinstance(events[0], RunStarted):
            raise KeyError(run_id)
        return events

    def run_info(self, run_id: str) -> RunInfo:
        """The latest `RunStarted.info`, replaced by `RunFinished.info` once the run finished."""
        info = None
        for e in self._events(run_id):
            if isinstance(e, (RunStarted, RunFinished)):
                info = e.info
        assert info is not None
        return info

    def run_config(self, run_id: str) -> dict[str, Any]:
        """The run's config, from `RunStarted`."""
        first = self._events(run_id)[0]
        assert isinstance(first, RunStarted)
        return first.config

    def plan_graph(self, run_id: str) -> PlanGraph:
        """The run's plan, from `RunStarted`."""
        first = self._events(run_id)[0]
        assert isinstance(first, RunStarted)
        return first.plan

    def node_results(self, run_id: str) -> list[NodeResult]:
        """Node results in event (record) order; only those finished so far while running."""
        return [e.result for e in self._events(run_id) if e.kind == "node_finished"]

    def llm_calls(self, run_id: str) -> list[LLMCall]:
        """The run's LLM calls from `RunFinished`; `[]` while it is still running."""
        for e in self._events(run_id):
            if isinstance(e, RunFinished):
                return e.llm_calls
        return []


class EventLogCampaignReader:
    """`CampaignReader` over the campaign logs under `store_root`; `KeyError` for no log."""

    def __init__(self, store_root: Path) -> None:
        self._root = store_root

    def _events(self, campaign_id: str) -> list[CampaignEvent]:
        path = campaign_log_path(self._root, campaign_id)
        if not path.exists():
            raise KeyError(campaign_id)
        events = read_campaign_events(path)
        if not events or events[0].kind != "campaign_started":
            raise KeyError(campaign_id)
        return events

    def campaign_record(self, campaign_id: str) -> CampaignRecord:
        """The latest `CampaignStarted.record`, replaced by `CampaignFinished.record` when present."""
        record = None
        for e in self._events(campaign_id):
            if isinstance(e, (CampaignStarted, CampaignFinished)):
                record = e.record
        assert record is not None
        return record

    def campaign_draws(self, campaign_id: str) -> list[DrawRecord]:
        """All draws, batches concatenated in event order."""
        return [d for e in self._events(campaign_id) if e.kind == "draws_recorded" for d in e.draws]

    def campaign_decisions(self, campaign_id: str) -> list[CandidateDecision]:
        """All decisions, flushes concatenated in event order."""
        return [d for e in self._events(campaign_id) if e.kind == "decisions_recorded" for d in e.decisions]

    def campaign_runs(self, campaign_id: str) -> list[CampaignRunLink]:
        """The linked runs in event order."""
        return [e.link for e in self._events(campaign_id) if e.kind == "run_linked"]
