"""Explicit upgrade of the shared source-store schema (`lensgraph sources upgrade`).

Opening a `PostgresSourceStore` never alters the shared database; this module is the one path that
does: the Alembic upgrade of the fixed tables, then per dataset create a missing facts table or
`ALTER TABLE ... ADD COLUMN`, and update the stored hash. See
documentation/design/core/source-store.md, Schema hash and divergence (Upgrade).
"""

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Connection, Engine, inspect, text

from ..db.migrate import upgrade
from ..graph import ParamsError
from .catalog import SourceCatalog, SourcesConfig
from .models import Dataset
from .pg_schema import FactsSchema, additive_diff, create_facts_table_sql, facts_schema, quote_ident

__all__ = ["UpgradeAction", "catalog_datasets", "plan_upgrade", "upgrade_sources"]


class UpgradeAction(BaseModel):
    """What an upgrade does (or would do) for one dataset.

    Args:
        dataset: the dataset name.
        action: `created` (no facts table yet), `unchanged` (same layout hash) or `columns_added`.
        columns: the columns added, in schema order (empty unless `columns_added`).
    """

    model_config = ConfigDict(frozen=True)

    dataset: str
    action: Literal["created", "unchanged", "columns_added"]
    columns: list[str] = []


def catalog_datasets(config: SourcesConfig) -> dict[str, Dataset]:
    """The datasets a `sources:` section serves, from its catalog (no provider is built).

    Raises `ParamsError` when the catalog cannot be loaded or names unknown datasets.
    """
    from ..config import load_object  # config imports sources.catalog; avoid a cycle at import time

    try:
        catalog = load_object(config.catalog)
    except (ImportError, AttributeError) as exc:
        raise ParamsError(str(exc)) from exc
    if not isinstance(catalog, SourceCatalog):
        raise ParamsError(f"sources.catalog {config.catalog!r} is not a SourceCatalog")
    unknown = sorted(set(config.providers) - set(catalog.datasets))
    if unknown:
        raise ParamsError(f"sources.providers names unknown datasets: {unknown}")
    return {name: catalog.datasets[name] for name in config.providers}


def _stored(con: Connection, dataset: str) -> FactsSchema | None:
    """The layout recorded in `dataset_schemas`, or None (also when the table does not exist yet)."""
    if not inspect(con).has_table("dataset_schemas"):
        return None
    row = con.execute(
        text("SELECT columns FROM dataset_schemas WHERE dataset = :d"), {"d": dataset}
    ).scalar()
    return None if row is None else FactsSchema.model_validate(row)


def _decide(stored: FactsSchema | None, layout: FactsSchema) -> UpgradeAction:
    """The action taking `stored` to `layout`; `SchemaNotAdditive` for a drop, retype or key change."""
    if stored is None:
        return UpgradeAction(dataset=layout.dataset, action="created")
    if stored.schema_hash == layout.schema_hash:
        return UpgradeAction(dataset=layout.dataset, action="unchanged")
    return UpgradeAction(
        dataset=layout.dataset, action="columns_added", columns=additive_diff(stored, layout)
    )


def plan_upgrade(engine: Engine, datasets: Mapping[str, Dataset]) -> list[UpgradeAction]:
    """What `upgrade_sources` would do, changing nothing (the `--dry-run` report).

    Raises `SchemaNotAdditive` for the first dataset whose change is not additive.
    """
    with engine.connect() as con:
        return [_decide(_stored(con, name), facts_schema(ds)) for name, ds in datasets.items()]


def _apply(con: Connection, layout: FactsSchema, action: UpgradeAction) -> None:
    """Carry out one dataset's action on `con` and record the new layout and hash."""
    table = f"facts_{layout.dataset}"
    if action.action == "created":
        for statement in create_facts_table_sql(layout, table):
            con.exec_driver_sql(statement)
        con.execute(
            text(
                "INSERT INTO dataset_schemas (dataset, schema_hash, columns, updated_at) "
                "VALUES (:d, :h, CAST(:c AS jsonb), now())"
            ),
            {"d": layout.dataset, "h": layout.schema_hash, "c": layout.model_dump_json()},
        )
    elif action.action == "columns_added":
        for column in action.columns:
            con.exec_driver_sql(
                f"ALTER TABLE {quote_ident(table)} ADD COLUMN {quote_ident(column)} "
                f"{layout.columns[column]}"
            )
        con.execute(
            text(
                "UPDATE dataset_schemas SET schema_hash = :h, columns = CAST(:c AS jsonb), "
                "updated_at = now() WHERE dataset = :d"
            ),
            {"d": layout.dataset, "h": layout.schema_hash, "c": layout.model_dump_json()},
        )


def upgrade_sources(engine: Engine, datasets: Mapping[str, Dataset]) -> list[UpgradeAction]:
    """Bring the shared database to `datasets`' layouts: Alembic tables, then every facts table.

    A non-additive change (`SchemaNotAdditive`) is found before anything is altered, so nothing
    changes. The per-dataset create/ALTER steps and hash updates are one transaction, so a failure
    part-way leaves no dataset upgraded. Safe to repeat. Returns one action per dataset.
    """
    plan_upgrade(engine, datasets)  # raises before the first change
    upgrade(engine, "sources")
    layouts = {name: facts_schema(ds) for name, ds in datasets.items()}
    with engine.begin() as con:
        for name in sorted(layouts):  # the lock a store takes when it opens the dataset
            con.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"facts:{name}"}
            )
        actions = [_decide(_stored(con, name), layout) for name, layout in layouts.items()]
        for action in actions:
            _apply(con, layouts[action.dataset], action)
    return actions
