"""The generic read-only routes: campaign and run lists and views, change notices, glossaries.

See documentation/design/frontend.md, Server and Views. Paths are the constants in
`alpha_nodes.web.routes`. Finished views come from `StoreAccess.cached`; a store held by a
running campaign serves a view seen before, else `StoreBusy` (the app turns that into a 503).
Generic: no finance imports.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse
from lensgraph.glossary import GlossaryExport

from .. import routes
from ..events import EventLogCampaignReader, campaign_log_path, run_log_path
from ..events.sink import notices_log_path
from ..views import (
    CampaignListItem,
    CampaignView,
    RunListItem,
    RunView,
    build_campaign_view,
    build_run_view,
    campaign_list_item,
    field_terms,
    run_list_item,
)
from .access import StoreAccess, StoreBusy, UnknownId, check_id
from .glossary import find_glossary_snapshot, glossary_for
from .sse import change_notices

ORIGIN_HEADER = "X-Glossary-Origin"


def served[V](access: StoreAccess, kind: str, id: str, produce: Callable[[], V]) -> V:
    """`produce()`, or the last finished view of (kind, id) if the store is busy and one was seen."""
    try:
        return produce()
    except StoreBusy:
        seen: V | None = access.last_cached(kind, id)
        if seen is None:
            raise
        return seen


def event_stream(
    log: Literal["campaign", "run"], id: str, paths: Callable[[], list[Path]]
) -> StreamingResponse:
    """The `text/event-stream` response of `change_notices` over `paths`."""
    return StreamingResponse(
        change_notices(log, id, paths),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )


def generic_router(access: StoreAccess, glossary: Callable[[], GlossaryExport]) -> APIRouter:
    """The generic routes: lists, `CampaignView`, `RunView`, events and glossaries."""
    router = APIRouter()
    root = access.store_root

    def campaign_view(campaign_id: str) -> CampaignView:
        def produce() -> CampaignView:
            with access.campaign(campaign_id) as (reader, runs, note, record):
                return access.cached(
                    "campaign", campaign_id, record.finished_at,
                    lambda: build_campaign_view(campaign_id, reader, runs, access.blobs, source=note),
                )  # fmt: skip

        return served(access, "campaign", campaign_id, produce)

    def run_item(run_id: str, campaign_id: str | None) -> RunListItem:
        def produce() -> RunListItem:
            with access.run(run_id) as (reader, note, info):
                return access.cached(
                    "run_item", run_id, info.finished_at,
                    lambda: run_list_item(run_id, reader, campaign_id=campaign_id, source=note),
                )  # fmt: skip

        return served(access, "run_item", run_id, produce)

    @router.get(routes.CAMPAIGNS)
    def campaigns() -> list[CampaignListItem]:
        return [campaign_list_item(campaign_view(cid)) for cid in access.campaign_ids()]

    @router.get(routes.CAMPAIGN)
    def campaign(campaign_id: str) -> CampaignView:
        return campaign_view(campaign_id)

    @router.get(routes.RUNS)
    def runs() -> list[RunListItem]:
        return [run_item(rid, cid) for rid, cid in access.run_ids()]

    @router.get(routes.RUN)
    def run(run_id: str) -> RunView:
        def produce() -> RunView:
            with access.run(run_id) as (reader, note, info):
                export, _ = glossary_for(root, "runs", run_id, access.blobs, glossary())
                return access.cached(
                    "run", run_id, info.finished_at,
                    lambda: build_run_view(
                        run_id, reader, access.blobs, source=note, field_terms=field_terms(export)
                    ),
                )  # fmt: skip

        return served(access, "run", run_id, produce)

    @router.get(routes.CAMPAIGN_EVENTS)
    def campaign_events(campaign_id: str) -> StreamingResponse:
        check_id(campaign_id)
        if not campaign_log_path(root, campaign_id).exists():
            raise UnknownId(campaign_id)

        def paths() -> list[Path]:
            try:
                links = EventLogCampaignReader(root).campaign_runs(campaign_id)
            except KeyError:  # the log has no start event yet
                links = []
            return [
                campaign_log_path(root, campaign_id), notices_log_path(root, campaign_id),
                *(run_log_path(root, ln.run_id) for ln in links),
            ]

        return event_stream("campaign", campaign_id, paths)

    @router.get(routes.RUN_EVENTS)
    def run_events(run_id: str) -> StreamingResponse:
        check_id(run_id)
        if not run_log_path(root, run_id).exists():
            raise UnknownId(run_id)
        return event_stream("run", run_id, lambda: [run_log_path(root, run_id)])

    @router.get(routes.GLOSSARY)
    def current_glossary() -> GlossaryExport:
        return glossary()

    @router.get(routes.GLOSSARY_SNAPSHOT)
    def glossary_snapshot(content_hash: str) -> GlossaryExport:
        found = find_glossary_snapshot(root, content_hash, access.blobs)
        if found is None:
            raise UnknownId(content_hash)
        return found

    @router.get(routes.CAMPAIGN_GLOSSARY)
    def campaign_glossary(campaign_id: str) -> JSONResponse:
        if campaign_id not in access.campaign_ids():
            raise UnknownId(campaign_id)
        export, origin = glossary_for(root, "campaigns", campaign_id, access.blobs, glossary())
        return JSONResponse(export.model_dump(mode="json"), headers={ORIGIN_HEADER: origin})

    @router.get(routes.RUN_GLOSSARY)
    def run_glossary(run_id: str) -> JSONResponse:
        if run_id not in {rid for rid, _ in access.run_ids()}:
            raise UnknownId(run_id)
        export, origin = glossary_for(root, "runs", run_id, access.blobs, glossary())
        return JSONResponse(export.model_dump(mode="json"), headers={ORIGIN_HEADER: origin})

    return router
