"""Observer hook: callbacks that mirror the run index writes, for live viewers and logs.

See documentation/design/core/nodes.md, Execution (observer) and Campaigns (observer). Each callback
fires right after the matching index write and receives what the index stored, read back from
it, so a log of the callbacks can answer the same reads as the index. Callbacks get lensgraph
models only; lensgraph has no event models, sinks or files.
"""

import logging
from typing import TYPE_CHECKING, Any

from .plan import NodeResult
from .plangraph import PlanGraph
from .records import LLMCall, RunInfo

if TYPE_CHECKING:  # campaign.loop imports run, which imports this module
    from .campaign.models import CampaignRecord, CampaignRunLink, CandidateDecision, DrawRecord

logger = logging.getLogger("lensgraph.observe")


class Observer:
    """No-op base class: subclass and override the callbacks you need.

    Pass an instance as `observer=` to `arun` or `acampaign`. Callbacks run on the event-loop
    thread, so keep them quick. Exceptions are swallowed and logged by `guarded`.
    """

    def run_started(self, info: RunInfo, config: dict[str, Any], plan: PlanGraph) -> None:
        """After the run row and its plan are written (status "running")."""

    def node_finished(self, run_id: str, result: NodeResult) -> None:
        """After one node instance's result is written, in record order."""

    def run_finished(self, info: RunInfo, llm_calls: list[LLMCall]) -> None:
        """After the final status ("ok", "failed" or "aborted") and the LLM calls are written."""

    def campaign_started(self, record: "CampaignRecord") -> None:
        """After the campaign row is written (status "running")."""

    def draws_recorded(self, campaign_id: str, draws: list["DrawRecord"]) -> None:
        """After a batch's draws are written; `draws` are just that batch's."""

    def run_linked(self, campaign_id: str, link: "CampaignRunLink") -> None:
        """After a per-candidate-set run is linked to the campaign."""

    def decisions_recorded(self, campaign_id: str, decisions: list["CandidateDecision"]) -> None:
        """After a flush of decisions; `decisions` are just the newly written tail."""

    def campaign_finished(self, record: "CampaignRecord") -> None:
        """After the final status is written; fires on every exit path of a started campaign."""


_CALLBACKS = tuple(n for n in vars(Observer) if not n.startswith("_"))


class _Guarded(Observer):
    """Wraps an observer so no callback exception escapes; failures are logged and swallowed."""

    def __init__(self, inner: Observer) -> None:
        self._inner = inner
        for name in _CALLBACKS:
            setattr(self, name, self._wrap(name))

    def _wrap(self, name: str) -> Any:
        def call(*args: Any, **kwargs: Any) -> None:
            try:
                getattr(self._inner, name)(*args, **kwargs)
            except Exception:  # an observer must never break a run
                logger.exception("observer callback %s failed", name)

        return call


def guarded(observer: Observer | None) -> Observer:
    """`observer` wrapped so each callback's exception is logged on "lensgraph.observe" and never raised.

    `None` gives a plain no-op `Observer`. `arun` and `acampaign` apply this to their `observer`.
    """
    if observer is None:
        return Observer()
    if isinstance(observer, _Guarded):
        return observer
    return _Guarded(observer)
