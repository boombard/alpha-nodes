"""Finance web contracts and the complete contract model list; see documentation/design/frontend.md, Views.

`CONTRACT_MODELS` is every model the app reads: `alpha_nodes.web.schema.GENERIC_MODELS` plus the
finance views. The schema functions here are `alpha_nodes.web.schema`'s bound to that list; the UI's
gen-types script runs `python -m alpha_nodes.web.finance`. It also exports the builders
shared by the finance views: `build_campaign_table`, `build_company_view`, `build_portfolio_view` and the
which-run and section-status rules (`company_run`, `merged_results`, `scoped_results`, `section_status`, `stage_needing`).
"""

from typing import Any

from pydantic import BaseModel

from .. import schema
from .company import build_company_view
from .holdings import build_ticket_view
from .models import (
    AccountUpdate,
    AccountView,
    BacktestListView,
    BacktestView,
    CampaignTable,
    CompanyView,
    HoldingsConfirmRequest,
    HoldingsDraftView,
    OrderTicketPage,
    OrderTicketView,
    PortfolioEmpty,
    PortfolioView,
    SymbolOption,
)
from .portfolio import build_portfolio_view
from .profile import read_profile
from .sections import company_run, merged_results, scoped_results, section_status, stage_needing
from .table import COLUMNS, build_campaign_table

__all__ = [
    "COLUMNS",
    "CONTRACT_MODELS",
    "build_campaign_table",
    "build_company_view",
    "build_portfolio_view",
    "build_ticket_view",
    "company_run",
    "contract_schema",
    "main",
    "merged_results",
    "read_profile",
    "schema_hash",
    "scoped_results",
    "section_status",
    "stage_needing",
]

CONTRACT_MODELS: tuple[type[BaseModel], ...] = (
    *schema.GENERIC_MODELS, CampaignTable, CompanyView, PortfolioView, PortfolioEmpty,
    HoldingsDraftView, HoldingsConfirmRequest, OrderTicketView, OrderTicketPage, SymbolOption,
    AccountView, AccountUpdate, BacktestListView, BacktestView,
)


def contract_schema() -> dict[str, Any]:
    """JSON Schema over `CONTRACT_MODELS`; see `alpha_nodes.web.schema.contract_schema`."""
    return schema.contract_schema(CONTRACT_MODELS)


def schema_hash() -> str:
    """16 hex chars of sha256 over `contract_schema()`; changes whenever the contract changes."""
    return schema.schema_hash(CONTRACT_MODELS)


def main() -> None:
    """Print `{"hash", "schema"}` over `CONTRACT_MODELS`; the input of the UI's gen-types script."""
    schema.main(CONTRACT_MODELS)
