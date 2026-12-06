"""Cited values as JSON-safe views: `json_safe`, `frame_table` and `cited_view`.

Moved from `lensgraph.view.build` (which stays until the old view is removed; see
documentation/design/frontend.md, Removal from lensgraph) with one addition: `cited_view` fills
`CitedView.terms` from the glossary's field-to-term map (Views, `RunView`). Generic: no finance
imports.
"""

import math
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from enum import Enum
from typing import Any

import numpy as np
import pandas as pd
from lensgraph.charts import LineChart
from lensgraph.lineage import CitedValue
from lensgraph.units import Unit, format_value, units_for_cite
from pydantic import BaseModel

from .models import CitedView, TableData


def json_safe(value: Any) -> Any:
    """Convert `value` to JSON-native data: no NaN/inf (-> None), ISO datetimes, no numpy types.

    Models become dicts, sets become sorted lists, and anything unknown becomes its `str()`.
    """
    if value is None or isinstance(value, bool | str):
        return value
    if value is pd.NaT or value is pd.NA:
        return None
    if isinstance(value, np.generic):
        return json_safe(value.item())
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, datetime | date):  # pd.Timestamp is a datetime
        return value.isoformat()
    if isinstance(value, Enum):
        return json_safe(value.value)
    if isinstance(value, BaseModel):
        return json_safe(value.model_dump(mode="json"))
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, set | frozenset):
        return sorted((json_safe(v) for v in value), key=repr)
    if isinstance(value, list | tuple):
        return [json_safe(v) for v in value]
    return str(value)


def _with_display(table: TableData, units: Mapping[str, Unit]) -> TableData:
    """`table` plus the unit ids and formatted cells of the columns that have a unit.

    Each row is the formatting context, so a unit's `prefix_field` finds its sibling column. A
    table with no unit column is returned unchanged (`display_rows` stays None).
    """
    unit_cols = {c: units[c] for c in table.columns if c in units}
    if not unit_cols:
        return table
    display = [
        [
            format_value(v, unit_cols[c], dict(zip(table.columns, row, strict=True)))
            if c in unit_cols and isinstance(v, int | float) and not isinstance(v, bool)
            else None
            for c, v in zip(table.columns, row, strict=True)
        ]
        for row in table.rows
    ]
    return table.model_copy(
        update={"units": {c: u.id for c, u in unit_cols.items()}, "display_rows": display}
    )


def _display_fields(fields: Mapping[str, Any], units: Mapping[str, Unit]) -> dict[str, str] | None:
    """Formatted strings of the numeric `fields` that have a unit (siblings give the prefix)."""
    out: dict[str, str] = {}
    for name, unit in units.items():
        value = fields.get(name)
        if isinstance(value, int | float) and not isinstance(value, bool):
            text = format_value(value, unit, fields)
            if text is not None:
                out[name] = text
    return out or None


def frame_table(frame: pd.DataFrame, *, max_rows: int) -> TableData:
    """A frame as a `TableData` of its last `max_rows` rows; a non-default index becomes columns."""
    if not isinstance(frame.index, pd.RangeIndex):
        frame = frame.reset_index()
    total = len(frame)
    tail = frame.tail(max_rows) if max_rows > 0 else frame.iloc[0:0]
    return TableData(
        columns=[str(c) for c in frame.columns],
        rows=[[json_safe(v) for v in row] for row in tail.itertuples(index=False, name=None)],
        total_rows=total,
        truncated=total > len(tail),
    )


def _models_table(items: list[BaseModel], *, max_rows: int) -> TableData:
    """A list of same-typed models as a table of their JSON fields (last `max_rows`)."""
    columns = list(type(items[0]).model_fields)
    tail = items[-max_rows:] if max_rows > 0 else []
    rows = []
    for item in tail:
        dumped = item.model_dump(mode="json")
        rows.append([json_safe(dumped.get(c)) for c in columns])
    return TableData(
        columns=columns, rows=rows, total_rows=len(items), truncated=len(items) > len(tail)
    )


def _units_for(cite: str, cite_units: Mapping[str, Unit]) -> dict[str, Unit]:
    """Field/column -> unit for `cite` out of a verdict's `cite_units` (`input.field` keys)."""
    return {path.split(".", 1)[1]: u for path, u in units_for_cite(cite, cite_units).items()}


def sum_costs(costs: Iterable[float | None]) -> float | None:
    """Total of `costs` in USD; None if any is unknown (never guessed). The one cost rule of the views."""
    items = list(costs)
    return None if None in items else float(sum(c for c in items if c is not None))


def _terms(model: str | None, names: list[str], field_terms: Mapping[str, str]) -> dict[str, str]:
    """`name -> term id` for each of `names` that `field_terms` has as `"<model>.<name>"`; no guesses."""
    if model is None:
        return {}
    return {n: t for n in names if (t := field_terms.get(f"{model}.{n}")) is not None}


def cited_view(
    cited: CitedValue,
    *,
    max_rows: int,
    cite_units: Mapping[str, Unit] | None = None,
    row: Mapping[str, Any] | None = None,
    parent_model: str | None = None,
    field_terms: Mapping[str, str] = {},
) -> CitedView:
    """The JSON-safe `CitedView` of a resolved citation (frames and model lists become tables).

    `cite_units` (from the verdict's provenance) adds display strings and table units, formatted
    by `lensgraph.units.format_value` so the UI has no formatter of its own; with none, the view
    is as before. `row` is the cited field's parent model, giving a field its `prefix_field`.

    `field_terms` (`views.glossary.field_terms`) fills `CitedView.terms`: a field cite looks up
    `"<parent_model>.<field>"` (`parent_model` is the class name of the field's parent), a model
    or item cite each of its fields, and a table of models each column, as `"<ModelName>.<column>"`.
    Frames get no terms. No match means no entry.
    """
    units = _units_for(cited.cite, cite_units or {})
    value = cited.value
    table: TableData | None = None
    json_value: Any = None
    display: dict[str, str] | None = None
    chart: LineChart | None = None
    terms: dict[str, str] = {}
    if isinstance(value, LineChart):
        chart = value
    elif isinstance(value, pd.DataFrame):
        table = _with_display(frame_table(value, max_rows=max_rows), units)
    elif (
        isinstance(value, list)
        and value
        and all(isinstance(v, BaseModel) and type(v) is type(value[0]) for v in value)
    ):
        table = _with_display(_models_table(value, max_rows=max_rows), units)
        terms = _terms(type(value[0]).__name__, table.columns, field_terms)
    else:
        json_value = json_safe(value)
        if cited.kind == "field":
            name = cited.cite.split(".", 1)[1]
            display = _display_fields({**(row or {}), name: json_value}, units)
            terms = _terms(parent_model, [name], field_terms)
        else:
            if isinstance(json_value, dict):
                display = _display_fields(json_value, units)
            if isinstance(value, BaseModel):
                terms = _terms(type(value).__name__, list(type(value).model_fields), field_terms)
    return CitedView(
        id=f"{cited.source_hash[:16]}:{cited.cite}",
        cite=cited.cite,
        source_hash=cited.source_hash,
        kind=cited.kind,
        table=table,
        json_value=json_value,
        display=display,
        chart=chart,
        terms=terms,
    )
