"""`lensgraph.sources.pg_schema`: facts-table layout, schema hash and additive diff (no database)."""

import pytest
from lensgraph.sources.pg_schema import (
    FactsSchema,
    SchemaNotAdditive,
    SourceSchemaMismatch,
    additive_diff,
    create_facts_table_sql,
    facts_schema,
)
from toy.sources_catalog import ASSAYS, STRAIN_INFO


def schema(columns: dict[str, str], keys: list[str] | None = None) -> FactsSchema:
    return FactsSchema(dataset="d", columns=columns, keys=keys or ["day"], meta_version=1)


def test_facts_schema_from_dataset_maps_sql_types():
    fs = facts_schema(ASSAYS)
    assert fs.dataset == "assays"
    assert fs.columns == {"day": "TIMESTAMP", "od600": "DOUBLE PRECISION"}
    assert fs.keys == ["day"]
    assert facts_schema(STRAIN_INFO).columns == {"label": "TEXT", "lab": "TEXT"}


def test_facts_schema_hash_stable_across_column_order():
    a = schema({"day": "DATE", "x": "BIGINT"})
    b = schema({"x": "BIGINT", "day": "DATE"})
    assert a.schema_hash == b.schema_hash
    assert len(a.schema_hash) == 64


def test_facts_schema_hash_changes_on_new_column():
    assert schema({"day": "DATE"}).schema_hash != schema({"day": "DATE", "x": "BIGINT"}).schema_hash


def test_facts_schema_hash_changes_on_keys_type_and_meta_version():
    base = schema({"day": "DATE", "x": "BIGINT"})
    assert base.schema_hash != schema({"day": "DATE", "x": "BIGINT"}, keys=["day", "x"]).schema_hash
    assert base.schema_hash != schema({"day": "DATE", "x": "TEXT"}).schema_hash
    assert base.schema_hash != base.model_copy(update={"meta_version": 2}).schema_hash


def test_create_facts_table_sql_has_canonical_then_meta_columns_and_index():
    table_sql, index_sql = create_facts_table_sql(facts_schema(ASSAYS), "facts_assays")
    assert table_sql.startswith('CREATE TABLE "facts_assays" (')
    assert table_sql.index('"day" TIMESTAMP') < table_sql.index("entity TEXT")
    for fragment in (
        "repairs text[]",
        "quality_reasons text[]",
        "version_seq BIGINT DEFAULT nextval('fact_version_seq')",
        "known_at TIMESTAMPTZ",
    ):
        assert fragment in table_sql
    assert index_sql.startswith("CREATE INDEX")
    assert '(entity, provider, params, "day", version_seq DESC)' in index_sql


def test_additive_diff_lists_new_columns():
    old = schema({"day": "DATE"})
    new = schema({"day": "DATE", "x": "BIGINT", "y": "TEXT"})
    assert additive_diff(old, new) == ["x", "y"]
    assert additive_diff(new, new) == []


@pytest.mark.parametrize(
    "new",
    [
        schema({"x": "BIGINT"}),  # dropped day
        schema({"day": "TEXT", "x": "BIGINT"}),  # retyped
        schema({"day": "DATE", "x": "BIGINT"}, keys=["day", "x"]),  # changed keys
    ],
)
def test_additive_diff_rejects_drop_retype_and_key_change(new: FactsSchema):
    old = schema({"day": "DATE", "x": "BIGINT"})
    with pytest.raises(SchemaNotAdditive):
        additive_diff(old, new)


def test_source_schema_mismatch_message_names_dataset_hashes_and_command():
    message = str(SourceSchemaMismatch("assays", "aaa", "bbb"))
    assert "assays" in message and "aaa" in message and "bbb" in message
    assert "lensgraph sources upgrade" in message
