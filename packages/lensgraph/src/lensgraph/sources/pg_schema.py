"""Facts-table layout for the Postgres source store: SQL types, DDL, schema hash, additive diff.

A dataset's facts table is built from its `frame_schema` at runtime, not by Alembic. `FactsSchema`
is the layout the store records in `dataset_schemas` and compares on open; see
documentation/design/core/source-store.md, Storage (Postgres), Schema hash and divergence.
"""

import hashlib
import json
from datetime import date
from typing import Any, Final

import pandas as pd
from pydantic import BaseModel, ConfigDict

from .models import FACT_META_COLUMNS, Dataset

META_VERSION: Final[int] = 1
"""Layout version of the meta columns; bump it when they change so every facts table gets a new hash."""


class SchemaNotAdditive(Exception):
    """A facts-table layout differs by more than added columns (a drop, a retype or changed keys)."""


class SourceSchemaMismatch(Exception):
    """A dataset's facts layout differs from the shared database's and `divergence` is `fail`."""

    def __init__(self, dataset: str, shared_hash: str, local_hash: str) -> None:
        super().__init__(
            f"source schema for dataset {dataset!r} differs from the shared database "
            f"(shared {shared_hash}, this checkout {local_hash}); run `lensgraph sources upgrade` "
            "on main, or open with sources_divergence=local_copy"
        )
        self.dataset = dataset


class FactsSchema(BaseModel):
    """The layout of one dataset's facts table: canonical columns and types, keys, meta version.

    Args:
        columns: canonical column name to Postgres type (DATE, TIMESTAMPTZ, TIMESTAMP, BOOLEAN,
            BIGINT, DOUBLE PRECISION, TEXT).
        keys: the dataset's key columns, in order.
        meta_version: layout version of the meta columns (`META_VERSION`).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset: str
    columns: dict[str, str]
    keys: list[str]
    meta_version: int = META_VERSION

    @property
    def schema_hash(self) -> str:
        """SHA-256 of the canonical JSON of columns, keys and meta version (column order is irrelevant)."""
        canonical = json.dumps(
            {"columns": self.columns, "keys": self.keys, "meta_version": self.meta_version},
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode()).hexdigest()


def quote_ident(name: str) -> str:
    """Quote an SQL identifier."""
    return '"' + name.replace('"', '""') + '"'


def sql_type(dtype: Any) -> str:
    """Postgres type for a canonical column's declared dtype (`TEXT` for anything non-numeric)."""
    if dtype is date:
        return "DATE"
    pandas_dtype = pd.api.types.pandas_dtype(dtype)
    if isinstance(pandas_dtype, pd.DatetimeTZDtype):
        return "TIMESTAMPTZ"
    return {
        "M": "TIMESTAMP",
        "b": "BOOLEAN",
        "i": "BIGINT",
        "u": "BIGINT",
        "f": "DOUBLE PRECISION",
    }.get(pandas_dtype.kind, "TEXT")


def facts_schema(dataset: Dataset) -> FactsSchema:
    """The facts layout of `dataset`, from its pandera schema. `ValueError` if a column clashes with a meta column."""
    columns = {
        name: sql_type(col.dtype.type if col.dtype is not None else str)
        for name, col in dataset.frame_schema.to_schema().columns.items()
    }
    clash = set(columns) & {*FACT_META_COLUMNS, "params"}
    if clash:
        raise ValueError(
            f"dataset {dataset.name!r}: canonical columns clash with meta: {sorted(clash)}"
        )
    return FactsSchema(dataset=dataset.name, columns=columns, keys=list(dataset.key_columns))


def create_facts_table_sql(schema: FactsSchema, table: str) -> list[str]:
    """DDL for the facts table `table` (unquoted name): the table, then its read index.

    Columns are the canonical ones, then the meta columns, ending in `version_seq` (drawn from
    the store-wide `fact_version_seq`; the greatest per key is the latest version). The index
    serves `query`: (entity, provider, params, keys..., version_seq DESC).
    """
    canonical = ", ".join(f"{quote_ident(c)} {t}" for c, t in schema.columns.items())
    keys = "".join(f"{quote_ident(k)}, " for k in schema.keys)
    return [
        f"""CREATE TABLE {quote_ident(table)} (
            {canonical}, entity TEXT, provider TEXT, params TEXT, fetch_id TEXT,
            first_seen_at TIMESTAMPTZ, known_at TIMESTAMPTZ, normaliser_version TEXT,
            repairs text[], quality TEXT, quality_reasons text[],
            version_seq BIGINT DEFAULT nextval('fact_version_seq'))""",
        (
            f"CREATE INDEX {quote_ident(table + '_read')} ON {quote_ident(table)} "
            f"(entity, provider, params, {keys}version_seq DESC)"
        ),
    ]


def additive_diff(old: FactsSchema, new: FactsSchema) -> list[str]:
    """The columns `new` adds to `old`, in `new`'s order.

    Raises `SchemaNotAdditive` for a dropped or retyped column, changed keys or a changed meta version.
    """
    if old.keys != new.keys:
        raise SchemaNotAdditive(f"{new.dataset!r}: keys changed from {old.keys} to {new.keys}")
    if old.meta_version != new.meta_version:
        raise SchemaNotAdditive(f"{new.dataset!r}: meta layout version changed")
    for name, type_ in old.columns.items():
        if name not in new.columns:
            raise SchemaNotAdditive(f"{new.dataset!r}: column {name!r} dropped")
        if new.columns[name] != type_:
            raise SchemaNotAdditive(
                f"{new.dataset!r}: column {name!r} retyped from {type_} to {new.columns[name]}"
            )
    return [c for c in new.columns if c not in old.columns]
