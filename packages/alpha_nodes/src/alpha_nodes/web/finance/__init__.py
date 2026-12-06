"""Finance web contracts and the complete contract model list; see documentation/design/frontend.md, Views.

`CONTRACT_MODELS` is every model the app reads: `alpha_nodes.web.schema.GENERIC_MODELS` plus the
finance views. The schema functions here are `alpha_nodes.web.schema`'s bound to that list; the UI's
gen-types script runs `python -m alpha_nodes.web.finance`.
"""

from typing import Any

from pydantic import BaseModel

from .. import schema
from .models import CampaignTable, CompanyView

CONTRACT_MODELS: tuple[type[BaseModel], ...] = (*schema.GENERIC_MODELS, CampaignTable, CompanyView)


def contract_schema() -> dict[str, Any]:
    """JSON Schema over `CONTRACT_MODELS`; see `alpha_nodes.web.schema.contract_schema`."""
    return schema.contract_schema(CONTRACT_MODELS)


def schema_hash() -> str:
    """16 hex chars of sha256 over `contract_schema()`; changes whenever the contract changes."""
    return schema.schema_hash(CONTRACT_MODELS)


def main() -> None:
    """Print `{"hash", "schema"}` over `CONTRACT_MODELS`; the input of the UI's gen-types script."""
    schema.main(CONTRACT_MODELS)
