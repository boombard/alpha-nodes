"""One JSON Schema and hash over every model the app reads; see documentation/design/frontend.md, Views.

The UI's `gen-types` script runs `python -m alpha_nodes.web.finance` (not this module), which writes
`schema_hash()` into the generated types; a Python test compares the two, so it needs no Node. This
module is generic, so the model list is a required argument of every function: a default would
silently cover only part of the contract. `GENERIC_MODELS` is the generic part;
`alpha_nodes.web.finance` adds the finance views and binds the full `CONTRACT_MODELS`.
"""

import hashlib
import json
from collections.abc import Sequence
from typing import Any

from lensgraph.glossary import GlossaryExport
from pydantic import BaseModel

from .events.models import ChangeNotice
from .views.models import CampaignListItem, CampaignView, RunListItem, RunView

GENERIC_MODELS: tuple[type[BaseModel], ...] = (
    RunView, RunListItem, CampaignListItem, CampaignView, ChangeNotice, GlossaryExport,
)
"""Every generic model the app reads; finance adds its own (`alpha_nodes.web.finance.CONTRACT_MODELS`)."""


def contract_schema(models: Sequence[type[BaseModel]]) -> dict[str, Any]:
    """JSON Schema of `models` in serialization mode (defaulted fields count as present).

    Returns `{"$defs": <shared definitions>, "<ModelName>": <schema>, ...}`: one top-level entry
    per model, all referring into the one `$defs`.
    """
    defs: dict[str, Any] = {}
    out: dict[str, Any] = {}
    for model in models:
        schema = model.model_json_schema(mode="serialization", ref_template="#/$defs/{model}")
        defs.update(schema.pop("$defs", {}))
        out[model.__name__] = schema
    return {"$defs": defs, **out}


def schema_hash(models: Sequence[type[BaseModel]]) -> str:
    """16 hex chars of sha256 over the canonical JSON of `contract_schema(models)`."""
    canonical = json.dumps(contract_schema(models), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def main(models: Sequence[type[BaseModel]]) -> None:
    """Print `{"hash": ..., "schema": ...}` as JSON; the input of the UI's gen-types script."""
    print(json.dumps({"hash": schema_hash(models), "schema": contract_schema(models)}))
