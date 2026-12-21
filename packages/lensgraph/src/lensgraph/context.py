"""Rendering node outputs as the user message of an AI lens.

Every citable id (see citations.py) gets a block headed `### [<id>]`, so the model can only be
told about, and cite, ids the guard rail will accept. See documentation/design/core/ai-nodes.md,
AI nodes (guard rails), Context assembly.
"""

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

import pandas as pd
from pydantic import BaseModel

from .citations import citable_ids
from .types import Absent
from .units import Unit, format_value


def unavailable_inputs(inputs: Mapping[str, Any]) -> frozenset[str]:
    """Names of inputs with nothing to show (absent, None or an empty list); never citable."""
    return frozenset(
        n
        for n, v in inputs.items()
        if v is None or isinstance(v, Absent) or (isinstance(v, list | tuple) and not v)
    )


def _unit_fields(name: str, units: Mapping[str, Unit]) -> dict[str, Unit]:
    """The `input.field` -> unit entries of input `name`, keyed by field."""
    return {p.partition(".")[2]: u for p, u in units.items() if p.partition(".")[0] == name}


def _json(value: Any, fields: Mapping[str, Unit] | None = None) -> str:
    """JSON of `value`; fields with a unit in `fields` are replaced by their formatted string."""
    if isinstance(value, BaseModel):
        if not fields or not set(fields) & set(type(value).model_fields):
            return value.model_dump_json()
        row = value.model_dump(mode="json")
        shown = {k: format_value(v, fields[k], row) if k in fields and v is not None else v for k, v in row.items()}
        return json.dumps(shown, default=str)
    return json.dumps(value, default=str)


def _json_list(items: list[Any], fields: Mapping[str, Unit]) -> str:
    """JSON of a list input whose items have no citable ids, unit fields formatted per item."""
    return json.dumps([json.loads(_json(item, fields)) for item in items], default=str)


def _column_note(name: str, frame: pd.DataFrame) -> str:
    """The header line telling the model which `name.<column>` ids it may cite (the whole column)."""
    columns = ", ".join(sorted(f"{name}.{c}" for c in frame.columns))
    return f"Cite a column as {name}.<column>: {columns}"


def _block(cid: str, body: str, note: str = "") -> str:
    return f"### [{cid}]\n{note}\n{body}" if note else f"### [{cid}]\n{body}"


def _formatted_frame(frame: pd.DataFrame, fields: Mapping[str, Unit]) -> pd.DataFrame:
    """A copy of `frame` whose unit columns hold formatted strings; headers are left unchanged."""
    shown = frame.copy()
    rows = frame.to_dict("records")
    for column, unit in fields.items():
        if column in frame.columns:
            shown[column] = [
                None if pd.isna(row[column]) else format_value(row[column], unit, row) for row in rows
            ]
    return shown


MISSING = "—"
_SUFFIX = re.compile(r"^-?[\d.]+(\D.*)$")  # a formatted number and its suffix: "229bn", "15.3%", "5bn shares"


def _index_label(value: Any) -> str:
    """An index value (or hoisted constant) as text: dates without the time part."""
    return str(value.date()) if isinstance(value, pd.Timestamp) else str(value)


def _row_cells(
    values: Sequence[Any], unit: Unit | None, rows: Sequence[Mapping[str, Any]]
) -> list[str]:
    """One field's cells across the index values: formatted by `unit` if it has one, else plain."""
    cells: list[str] = []
    for value, row in zip(values, rows, strict=True):
        if value is None or pd.isna(value):
            cells.append(MISSING)
        elif unit is not None:
            cells.append(str(format_value(value, unit, row)))
        else:
            cells.append(_index_label(value))
    return cells


MIXED_SCALE_NOTE = (
    "Each row has its own scale, shown in its unit cell; compare values on different rows "
    "only after applying it."
)
"""Note added to a metric-major table whose rows hoist different scales (design/core/ai-nodes.md, Rendering)."""


def _hoist_suffix(cells: list[str]) -> tuple[list[str], str]:
    """Move a suffix (`bn`, `%`, `bn shares`) shared by every present cell out of the cells: (cells, suffix)."""
    present = [_SUFFIX.match(c) for c in cells if c != MISSING]
    suffixes = {m.group(1) for m in present if m}
    if not present or None in present or len(suffixes) != 1:
        return cells, ""
    suffix = next(iter(suffixes))
    return [c if c == MISSING else c.removesuffix(suffix) for c in cells], suffix.strip()


def _transposed_body(tail: pd.DataFrame, index: str, fields: Mapping[str, Unit]) -> str | None:
    """The metric-major table of `tail`, or None when it can't be shown that way.

    One row per column, one column per `index` value; missing cells show `MISSING`. Columns equal
    in every row go into a one-line note (only with 2+ rows, and never a column with a unit or
    all null: those stay in the table so they are formatted and marked), and a unit prefix or suffix shared by a row's cells
    moves into that row's `unit` cell. None (caller falls back to CSV) when `index` is not a
    column or its values are not unique. When the rows hoist more than one distinct scale, `MIXED_SCALE_NOTE`
    follows the first line (design/core/ai-nodes.md, Rendering); rows without a hoisted scale don't count.
    """
    if index not in tail.columns or not bool(tail[index].is_unique):
        return None
    constant = (
        {
            c: tail[c].iloc[0]
            for c in tail.columns
            if c != index
            and c not in fields
            and bool(tail[c].notna().any())
            and len(tail[c].drop_duplicates()) == 1
        }
        if len(tail) >= 2
        else {}
    )
    shown = [c for c in tail.columns if c != index and c not in constant]
    # a constant prefix column (currency) is stated once in the note, not in each cell
    rows = [{k: v for k, v in r.items() if k not in constant} for r in tail.to_dict("records")]
    table: list[list[str]] = []
    scales: set[str] = set()
    for column in shown:
        unit = fields.get(column)
        cells = _row_cells(tail[column].tolist(), unit, rows)
        cells, scale = _hoist_suffix(cells) if unit is not None else (cells, "")
        if scale:
            scales.add(scale)
        prefix = constant.get(unit.prefix_field) if unit is not None and unit.prefix_field else None
        table.append([column, " ".join(str(x) for x in (prefix, scale) if x), *cells])
    heads = ["field", "unit", *(_index_label(v) for v in tail[index])]
    lines = [f"One column per {index}; {MISSING} = not reported."]
    if len(scales) > 1:
        lines.append(MIXED_SCALE_NOTE)
    if constant:
        lines.append(
            "Same in every column: " + ", ".join(f"{c}={_index_label(v)}" for c, v in constant.items())
        )
    lines += ["| " + " | ".join(heads) + " |", "|" + "|".join("---" for _ in heads) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in table]
    return "\n".join(lines)


def _frame_body(
    frame: pd.DataFrame,
    max_rows: int,
    fields: Mapping[str, Unit] | None = None,
    index: str | None = None,
) -> str:
    """A frame's last `max_rows` rows: metric-major if `index` is given and usable, else CSV."""
    tail = frame.tail(max_rows)
    note = "" if len(frame) <= max_rows else f"(showing last {max_rows} of {len(frame)} rows)\n"
    table = _transposed_body(tail, index, fields or {}) if index else None
    if table is not None:
        return note + table
    return note + (_formatted_frame(tail, fields) if fields else tail).to_csv(index=False).rstrip()


def _blocks(
    name: str, value: Any, max_rows: int, fields: Mapping[str, Unit], index: str | None = None
) -> list[str]:
    """One block per citable id of the input `name`, node-level block first."""
    if isinstance(value, pd.DataFrame):
        body = _frame_body(value, max_rows, fields, index)
        return [_block(name, body, _column_note(name, value))]
    ids = sorted(citable_ids({name: value}) - {name})
    if isinstance(value, BaseModel):
        # Each citable field has its own block; the node block carries only what has none.
        own = {cid.removeprefix(f"{name}.") for cid in ids}
        rest = {k: v for k, v in value.model_dump(mode="json").items() if k not in own}
        body = json.dumps(rest, default=str) if rest else "(each field is in the blocks below)"
        return [_block(name, body)] + [
            _block(cid, _json(_field_value(value, cid.removeprefix(f"{name}."), fields)))
            for cid in ids
        ]
    if isinstance(value, list):
        by_id = {
            f"{name}[{item.id}]": item  # type: ignore[attr-defined]
            for item in value
            if isinstance(item, BaseModel) and getattr(item, "id", None) is not None
        }
        # Items keep their input order; the node-level block summarises the collection.
        header = _block(name, f"{len(value)} items" if by_id else _json_list(value, fields))
        return [header] + [_block(cid, _json(item, fields)) for cid, item in by_id.items()]
    return [_block(name, _json(value))]


def _field_value(model: BaseModel, field: str, fields: Mapping[str, Unit]) -> Any:
    """A model field's value for its own `### [input.field]` block: the formatted string if it has a unit."""
    value = getattr(model, field)
    if field in fields and value is not None:
        return format_value(value, fields[field], model.model_dump(mode="json"))
    return value


def render_context(
    inputs: Mapping[str, Any],
    depth_notes: Mapping[str, str] | None = None,
    *,
    max_rows: int = 50,
    units: Mapping[str, Unit] | None = None,
    frame_index: Mapping[str, str] | None = None,
) -> str:
    """Render `inputs` as the prompt's evidence, one block per citable id, ordered by input name.

    Frames show their last `max_rows` rows as CSV (with a truncation note), models and list
    items render as JSON, and unavailable inputs (see `unavailable_inputs`) are announced as
    `NOT AVAILABLE` and are not citable. `depth_notes` (input name -> sentence) tell the model
    how thin an input is; they are appended after the evidence.

    `units` maps `input.field` to its `Unit` (a lens's bound unit map): such model fields and
    frame cells render formatted by `format_value`, headers unchanged, so the model sees "15.3%"
    rather than 0.153 (design/core/glossary-units.md, Units). Without it, values render raw.

    `frame_index` maps a frame input to its index column (e.g. a period end): such a frame renders
    metric-major, one row per field and one column per index value, instead of row-per-period CSV
    (design/core/ai-nodes.md, Context assembly). A model's citable fields are shown once, in their own blocks.
    """
    unavailable = unavailable_inputs(inputs)
    parts: list[str] = []
    for name in sorted(inputs):
        value = inputs[name]
        if name in unavailable:
            reason = value.reason if isinstance(value, Absent) else "no data"
            parts.append(f"### {name}: NOT AVAILABLE ({reason})")
        else:
            fields = _unit_fields(name, units or {})
            parts.extend(_blocks(name, value, max_rows, fields, (frame_index or {}).get(name)))
    if depth_notes:
        parts.append("## Input depth\n" + "\n".join(depth_notes[n] for n in sorted(depth_notes)))
    return "\n\n".join(parts)
