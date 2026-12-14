"""The finance routes: the campaign table, the company page, the portfolio and the holdings write actions; see documentation/design/frontend.md, Server.

`finance_router` is mounted beside the generic router by `alpha_nodes.web.server.app`. Finished
views are cached like the generic ones.
"""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter
from lensgraph.glossary import GlossaryExport
from lensgraph.registry import NodeRegistry

from .. import routes
from ..server.access import StoreAccess, UnknownId
from ..server.generic import served
from ..server.glossary import glossary_for
from ..views import field_terms
from .company import build_company_view
from .holdings import holdings_router
from .models import CampaignTable, CompanyView, PortfolioEmpty, PortfolioView
from .portfolio import build_portfolio_view
from .table import build_campaign_table


def finance_router(
    access: StoreAccess, registry: NodeRegistry, glossary: Callable[[], GlossaryExport],
    *, config: Path | None = None, clock: Callable[[], datetime],
) -> APIRouter:
    """Routes for `CampaignTable`, `CompanyView` and `PortfolioView`, built over the campaign's glossary snapshot (else the current one).

    Also mounts the two holdings write actions (`holdings.holdings_router`) over the campaign YAML `config`.
    """
    router = APIRouter()
    router.include_router(holdings_router(access, config, clock))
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
                        store=access.location, glossary=export, source=note,
                    ),
                )  # fmt: skip

        return served(access, "company", f"{campaign_id}/{candidate}", produce)

    @router.get(routes.PORTFOLIO)
    def portfolio(campaign_id: str) -> PortfolioView | PortfolioEmpty:
        # Not cached: the CLI builds a portfolio after the campaign finished, so the campaign's
        # finish time cannot key it. The read is a small JSON file.
        def produce() -> PortfolioView | PortfolioEmpty:
            with access.campaign(campaign_id) as (reader, _, _, _):
                return build_portfolio_view(campaign_id, root, reader)

        return served(access, "portfolio", campaign_id, produce)

    return router
