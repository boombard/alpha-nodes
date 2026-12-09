"""Citable ids: the closed set of strings a claim or flag may cite.

See documentation/design/core/ai-nodes.md, AI nodes (guard rails).
"""

from collections.abc import Mapping
from typing import Any

import pandas as pd
from pydantic import BaseModel

_CONTAINERS = (list, tuple, set, frozenset, dict, BaseModel)
# Containers still citable as a whole field (they render as one JSON block): plain mappings.
_CITABLE_CONTAINERS = (dict,)


def citable_ids(inputs: Mapping[str, Any]) -> frozenset[str]:
    """Ids a lens may cite about its `inputs`.

    Yields `n` for every input name, `n.<field>` for each scalar or mapping field of a model
    value, `n[<id>]` for each item of a list of models that have an `id`, and `n.<column>` for
    each column of a frame (the whole column; see design/core/ai-nodes.md, Context assembly).
    """
    ids: set[str] = set()
    for name, value in inputs.items():
        ids.add(name)
        if isinstance(value, BaseModel):
            for field in type(value).model_fields:
                field_value = getattr(value, field)
                if not isinstance(field_value, _CONTAINERS) or isinstance(field_value, _CITABLE_CONTAINERS):
                    ids.add(f"{name}.{field}")
        elif isinstance(value, pd.DataFrame):
            ids.update(f"{name}.{column}" for column in value.columns)
        elif isinstance(value, list):
            for item in value:
                item_id = getattr(item, "id", None) if isinstance(item, BaseModel) else None
                if item_id is not None:
                    ids.add(f"{name}[{item_id}]")
    return frozenset(ids)
