"""The finance routes: the campaign table and the company page; see documentation/design/frontend.md, Server.

`finance_router` is mounted beside the generic router by `alpha_nodes.web.server.app`. Finished
views are cached like the generic ones.
"""

from collections.abc import Callable

from fastapi import APIRouter
from lensgraph.glossary import GlossaryExport
from lensgraph.registry import NodeRegistry

from .. import routes
from ..server.access import StoreAccess, UnknownId
from ..server.generic import served
from ..server.glossary import glossary_for
from ..views import field_terms
from .company import build_company_view
from .models import CampaignTable, CompanyView
from .table import build_campaign_table


def finance_router(
    access: StoreAccess, registry: NodeRegistry, glossary: Callable[[], GlossaryExport]
) -> APIRouter:
    """Routes for `CampaignTable` and `CompanyView`, built over the campaign's glossary snapshot (else the current one)."""
    router = APIRouter()
    root = access.store_root

    @router.get(routes.CAMPAIGN_TABLE)
    def campaign_table(campaign_id: str) -> CampaignTable:
        def produce() -> CampaignTable:
            with access.campaign(campaign_id) as (reader, runs, note, record):
                export, _ = glossary_for(root, "campaigns", campaign_id, access.blobs, glossary())
                return access.cached(
                    "table", campaign_id, record.finished_at,
                    lambda: build_campaign_table(
                        campaign_id, reader, runs, access.blobs, registry, field_terms(export), export,
                        source=note,
                    ),
                )  # fmt: skip

        return served(access, "table", campaign_id, produce)

    @router.get(routes.COMPANY)
    def company(campaign_id: str, candidate: str) -> CompanyView:
        def produce() -> CompanyView:
            with access.campaign(campaign_id) as (reader, runs, note, record):
                if candidate not in {d.candidate for d in reader.campaign_draws(campaign_id)}:
                    raise UnknownId(candidate)
                export, _ = glossary_for(root, "campaigns", campaign_id, access.blobs, glossary())
                return access.cached(
                    "company", f"{campaign_id}/{candidate}", record.finished_at,
                    lambda: build_company_view(
                        campaign_id, candidate, reader, runs, access.blobs, registry,
                        store_root=root, glossary=export, source=note,
                    ),
                )  # fmt: skip

        return served(access, "company", f"{campaign_id}/{candidate}", produce)

    return router
