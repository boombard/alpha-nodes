"""The events sink: an `Observer` that appends one JSON line per callback to a log under the store.

See documentation/design/frontend.md, Events log. Generic: no finance imports.
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lensgraph.campaign.models import CampaignRecord, CampaignRunLink, CandidateDecision, DrawRecord
from lensgraph.observe import Observer
from lensgraph.plan import NodeResult
from lensgraph.plangraph import PlanGraph
from lensgraph.records import LLMCall, RunInfo
from pydantic import BaseModel

from .models import (
    CampaignFinished,
    CampaignStarted,
    DecisionsRecorded,
    DrawsRecorded,
    NodeFinished,
    RunFinished,
    RunLinked,
    RunStarted,
)

LOG_NAME = "events.jsonl"


def run_log_path(store_root: Path, run_id: str) -> Path:
    """Where a run's events log lives: `<store>/runs/<run_id>/events.jsonl`."""
    return store_root / "runs" / run_id / LOG_NAME


def campaign_log_path(store_root: Path, campaign_id: str) -> Path:
    """Where a campaign's events log lives: `<store>/campaigns/<campaign_id>/events.jsonl`."""
    return store_root / "campaigns" / campaign_id / LOG_NAME


def _utc_now() -> datetime:
    return datetime.now(UTC)


class EventSink(Observer):
    """Appends each observer callback as a JSON line to the run's or campaign's events log.

    Pass as `observer=` to `arun` / `acampaign` (which guard it, so a write failure is logged,
    never raised). `run_started` / `campaign_started` truncate that log; every line is flushed at
    once so another process can read it while it grows. `seq` counts from 0 per log. Sequence
    counters are kept in memory per log id, so one sink must see a log from its start.
    See documentation/design/frontend.md, Events log.
    """

    def __init__(self, store_root: Path, clock: Callable[[], datetime] = _utc_now) -> None:
        self._root = store_root
        self._clock = clock
        self._seq: dict[Path, int] = {}

    def _append(self, path: Path, event_type: type[BaseModel], *, truncate: bool = False, **fields: Any) -> None:
        """Write one event of `event_type` to `path`, restarting the log first when `truncate`."""
        if truncate:
            self._seq[path] = 0
        seq = self._seq.get(path, 0)
        event = event_type(seq=seq, at=self._clock(), **fields)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w" if truncate else "a", encoding="utf-8") as f:
            f.write(json.dumps(event.model_dump(mode="json")) + "\n")
            f.flush()
        self._seq[path] = seq + 1

    def run_started(self, info: RunInfo, config: dict[str, Any], plan: PlanGraph) -> None:
        self._append(run_log_path(self._root, info.run_id), RunStarted, truncate=True,
                     info=info, config=config, plan=plan)

    def node_finished(self, run_id: str, result: NodeResult) -> None:
        self._append(run_log_path(self._root, run_id), NodeFinished, result=result)

    def run_finished(self, info: RunInfo, llm_calls: list[LLMCall]) -> None:
        self._append(run_log_path(self._root, info.run_id), RunFinished, info=info, llm_calls=llm_calls)

    def campaign_started(self, record: CampaignRecord) -> None:
        self._append(campaign_log_path(self._root, record.campaign_id), CampaignStarted,
                     truncate=True, record=record)

    def draws_recorded(self, campaign_id: str, draws: list[DrawRecord]) -> None:
        self._append(campaign_log_path(self._root, campaign_id), DrawsRecorded, draws=draws)

    def run_linked(self, campaign_id: str, link: CampaignRunLink) -> None:
        self._append(campaign_log_path(self._root, campaign_id), RunLinked, link=link)

    def decisions_recorded(self, campaign_id: str, decisions: list[CandidateDecision]) -> None:
        self._append(campaign_log_path(self._root, campaign_id), DecisionsRecorded, decisions=decisions)

    def campaign_finished(self, record: CampaignRecord) -> None:
        self._append(campaign_log_path(self._root, record.campaign_id), CampaignFinished, record=record)
