"""The finance routes: the campaign table, the company page, the portfolio, the accounts and the holdings write actions; see documentation/design/frontend.md, Server.

`finance_router` is mounted beside the generic router by `alpha_nodes.web.server.app`. Finished
views are cached like the generic ones.
"""

from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter, HTTPException
from lensgraph.glossary import GlossaryExport
from lensgraph.registry import NodeRegistry
from sqlalchemy.exc import IntegrityError

from ...portfolio.accounts import AccountSettings
from .. import routes
from ..server.access import StoreAccess, UnknownId, check_id
from ..server.glossary import glossary_for
from ..views import field_terms
from .backtests import build_backtest_list, load_backtest_view
from .company import build_company_view
from .holdings import account_view, holdings_router
from .models import (
    AccountUpdate,
    AccountView,
    BacktestListView,
    BacktestView,
    CampaignTable,
    CompanyView,
    PortfolioEmpty,
    PortfolioView,
)
from .portfolio import PortfolioAccess, build_portfolio_view
from .table import build_campaign_table


def finance_router(
    access: StoreAccess, registry: NodeRegistry, glossary: Callable[[], GlossaryExport],
    portfolios: PortfolioAccess, *, clock: Callable[[], datetime],
) -> APIRouter:
    """Routes for `CampaignTable`, `CompanyView`, `PortfolioView` and the accounts, built over the campaign's glossary snapshot (else the current one).

    Also mounts the two holdings write actions (`holdings.holdings_router`); the account PUT is the third write
    action. All of them go through the shared `portfolios` store.
    """
    router = APIRouter()
    router.include_router(holdings_router(access, portfolios, clock))
    root = access.store_root

    @router.get(routes.CAMPAIGN_TABLE)
    def campaign_table(campaign_id: str) -> CampaignTable:
        with access.campaign(campaign_id) as (reader, runs, note, record):
            export, _ = glossary_for(root, "campaigns", campaign_id, access.blobs, glossary())
            return access.cached(
                "table", campaign_id, record.finished_at,
                lambda: build_campaign_table(
                    campaign_id, reader, runs, access.blobs, registry, field_terms(export), export,
                    source=note,
                ),
            )  # fmt: skip

    @router.get(routes.COMPANY)
    def company(campaign_id: str, candidate: str) -> CompanyView:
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

    @router.get(routes.PORTFOLIO)
    def portfolio(campaign_id: str) -> PortfolioView | PortfolioEmpty:
        # Not cached: the CLI builds a portfolio after the campaign finished, so the campaign's
        # finish time cannot key it. The read is one small query.
        with access.campaign(campaign_id) as (reader, _, _, _):
            return build_portfolio_view(campaign_id, access.location, reader, portfolios.store)

    @router.get(routes.BACKTESTS)
    def backtests() -> BacktestListView:
        return build_backtest_list(root)

    @router.get(routes.BACKTEST)
    def backtest(backtest_id: str) -> BacktestView:
        check_id(backtest_id)
        try:
            return load_backtest_view(root, backtest_id)
        except KeyError:
            raise UnknownId(backtest_id) from None

    def account_of(account_id: str) -> AccountView:
        check_id(account_id)
        try:
            return account_view(portfolios.store.get_account(account_id))
        except KeyError:
            raise UnknownId(f"account {account_id}") from None

    @router.get(routes.ACCOUNTS)
    def accounts() -> list[AccountView]:
        return [account_view(a) for a in portfolios.store.list_accounts()]

    @router.get(routes.ACCOUNT)
    def account(account_id: str) -> AccountView:
        return account_of(account_id)

    @router.put(routes.ACCOUNT)
    def update_account(account_id: str, body: AccountUpdate) -> AccountView:
        existing = account_of(account_id)
        settings = AccountSettings(
            base_currency=body.base_currency, cost=body.cost, min_trade_value=body.min_trade_value, execution=body.execution
        )
        try:
            updated = portfolios.store.update_account(existing.account_id, name=body.name, broker=body.broker, settings=settings)
        except IntegrityError as exc:
            raise HTTPException(status_code=409, detail=f"an account named {body.name!r} already exists") from exc
        return account_view(updated)

    return router
