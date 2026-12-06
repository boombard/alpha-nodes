"""Event models: one JSONL line per observer callback, plus the SSE change notice.

See documentation/design/frontend.md, Events log. Each event carries `seq` (0-based, per log) and
`at` (UTC). Events hold lensgraph models exactly as the index stored them, so a log answers the
same reads as the index. `RunEvent` and `CampaignEvent` are discriminated on `kind`; parse a log
line with `TypeAdapter(RunEvent)` / `TypeAdapter(CampaignEvent)`. Generic: no finance imports.
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from lensgraph.campaign.models import (
    CampaignRecord,
    CampaignRunLink,
    CandidateDecision,
    DrawRecord,
)
from lensgraph.plan import NodeResult
from lensgraph.plangraph import PlanGraph
from lensgraph.records import LLMCall, RunInfo
from pydantic import BaseModel, ConfigDict, Field


class _Event(BaseModel):
    """Base of every event: immutable, strict; `seq` orders events within one log."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    seq: int
    at: datetime


class RunStarted(_Event):
    """The run row and plan were written (status "running")."""

    kind: Literal["run_started"] = "run_started"
    info: RunInfo
    config: dict[str, Any]
    plan: PlanGraph


class NodeFinished(_Event):
    """One node instance's result was written."""

    kind: Literal["node_finished"] = "node_finished"
    result: NodeResult


class RunFinished(_Event):
    """The run's final status and its LLM calls were written."""

    kind: Literal["run_finished"] = "run_finished"
    info: RunInfo
    llm_calls: list[LLMCall]


RunEvent = Annotated[RunStarted | NodeFinished | RunFinished, Field(discriminator="kind")]
"""One line of a run's event log."""


class CampaignStarted(_Event):
    """The campaign row was written (status "running")."""

    kind: Literal["campaign_started"] = "campaign_started"
    record: CampaignRecord


class DrawsRecorded(_Event):
    """A batch's draws were written (just that batch's)."""

    kind: Literal["draws_recorded"] = "draws_recorded"
    draws: list[DrawRecord]


class RunLinked(_Event):
    """A per-candidate-set run was linked to the campaign."""

    kind: Literal["run_linked"] = "run_linked"
    link: CampaignRunLink


class DecisionsRecorded(_Event):
    """A flush of decisions was written (just the new tail)."""

    kind: Literal["decisions_recorded"] = "decisions_recorded"
    decisions: list[CandidateDecision]


class CampaignFinished(_Event):
    """The campaign's final status was written."""

    kind: Literal["campaign_finished"] = "campaign_finished"
    record: CampaignRecord


CampaignEvent = Annotated[
    CampaignStarted | DrawsRecorded | RunLinked | DecisionsRecorded | CampaignFinished,
    Field(discriminator="kind"),
]
"""One line of a campaign's event log."""


class ChangeNotice(BaseModel):
    """The SSE payload: log `id` of kind `log` now has events up to `seq`; the UI refetches."""

    log: Literal["campaign", "run"]
    id: str
    seq: int
