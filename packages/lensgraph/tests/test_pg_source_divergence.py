"""`PostgresSourceStore` schema divergence (`local_copy`) and the explicit `upgrade_sources`.

A changed dataset lives in the checkout's own database; main applies additive changes with
`upgrade_sources`. See documentation/design/core/source-store.md, Schema hash and divergence.
Branch variants of the toy `assays` dataset: `ASSAYS_V2` adds a nullable `note` column (additive);
`ASSAYS_RETYPED` turns `od600` into an integer (not additive).
"""

import asyncio
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from typing import Any

import pandas as pd
import pandera.pandas as pa
import pytest
from lensgraph.db.engine import make_engine
from lensgraph.sources import Dataset, DateInterval, FakeClock, RawResponse
from lensgraph.sources.pg_schema import SchemaNotAdditive, SourceSchemaMismatch, facts_schema
from lensgraph.sources.pg_store import PostgresSourceStore
from lensgraph.sources.pg_upgrade import UpgradeAction, plan_upgrade, upgrade_sources
from lensgraph.store.memory import InMemoryBlobStore
from pandera.typing import Series
from sqlalchemy import Engine, inspect, text
from toy.sources_catalog import ASSAYS, STRAIN_INFO, FakeAssayProvider

T0 = datetime(2026, 3, 10, 12, tzinfo=UTC)
WINDOW = DateInterval(start=date(2026, 3, 1), end=date(2026, 3, 3))


class AssayV2Schema(pa.DataFrameModel):
    """`AssaySchema` plus an optional free-text note."""

    day: Series[pd.Timestamp]
    od600: Series[float] = pa.Field(gt=0)
    note: Series[str] = pa.Field(nullable=True)


class AssayRetypedSchema(pa.DataFrameModel):
    """`AssaySchema` with `od600` retyped to an integer: not an additive change."""

    day: Series[pd.Timestamp]
    od600: Series[int]


def _variant(schema: Any) -> Dataset:
    return ASSAYS.model_copy(update={"frame_schema": schema})


ASSAYS_V2 = _variant(AssayV2Schema)
ASSAYS_RETYPED = _variant(AssayRetypedSchema)


class FakeAssayV2Provider(FakeAssayProvider):
    """The toy provider, also filling the v2 `note` column."""

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = super().normalise(dataset, raw, payload)
        if "note" in dataset.frame_schema.to_schema().columns:
            frame["note"] = "n"
        return frame


@pytest.fixture
def engines(pg_dsn_factory: Callable[[], str]) -> Iterator[tuple[Engine, Engine]]:
    """(shared, local) engines on two separate migrated databases."""
    shared, local = make_engine(pg_dsn_factory()), make_engine(pg_dsn_factory())
    yield shared, local
    shared.dispose()
    local.dispose()


@pytest.fixture
def open_store(
    engines: tuple[Engine, Engine],
) -> Iterator[Callable[..., PostgresSourceStore]]:
    """Open a store: `open_store(assays=ASSAYS_V2, divergence="local_copy", local=True)`."""
    shared, local = engines
    stores: list[PostgresSourceStore] = []
    blobs = InMemoryBlobStore()  # shared, as the real raw-blob directory is

    def make(
        assays: Dataset = ASSAYS, *, local_engine: bool = True, **kwargs: object
    ) -> PostgresSourceStore:
        provider = FakeAssayV2Provider()
        store = PostgresSourceStore(
            shared,
            blobs,
            {"assays": assays, "strain_info": STRAIN_INFO},
            {"assays": [provider], "strain_info": [provider]},
            local_engine=local if local_engine else None,
            clock=FakeClock(T0),
            **kwargs,  # type: ignore[arg-type]
        )
        stores.append(store)
        return store

    yield make
    for store in stores:
        store.close()


def count(engine: Engine, table: str, where: str = "true") -> int:
    with engine.connect() as con:
        return con.execute(text(f'SELECT count(*) FROM "{table}" WHERE {where}')).scalar_one()


def seed_shared(open_store: Callable[..., PostgresSourceStore]) -> None:
    """Fetch assays S1 and strain_info S1 into the shared database with the main (v1) schema."""
    main = open_store()
    asyncio.run(main.ensure("assays", ["S1"], WINDOW))
    asyncio.run(main.get("strain_info", "S1"))
    main.close()


def branch(open_store: Callable[..., PostgresSourceStore]) -> PostgresSourceStore:
    """A worktree store on the v2 `assays` schema, in local_copy mode."""
    return open_store(ASSAYS_V2, divergence="local_copy")


def test_local_copy_routes_changed_dataset_only(open_store: Callable[..., PostgresSourceStore]):
    seed_shared(open_store)
    assert branch(open_store).routing() == {"assays": "local", "strain_info": "shared"}


def test_local_copy_copies_facts_coverage_raw_and_attempts(
    open_store: Callable[..., PostgresSourceStore], engines: tuple[Engine, Engine]
):
    shared, local = engines
    seed_shared(open_store)
    store = branch(open_store)
    assert count(local, "facts_assays") == count(shared, "facts_assays") == 3
    assert count(local, "coverage", "dataset = 'assays'") == 1
    assert count(local, "coverage", "dataset = 'strain_info'") == 0  # other datasets stay shared
    assert count(local, "raw_responses") == 1
    assert [a.kind for a in store.attempts("assays")] == ["ok"]
    assert len(store.raw_responses("assays", "fake")) == 1
    assert store.coverage("assays", "S1", "fake").intervals == (WINDOW,)
    assert len(store.query("assays", "S1", WINDOW).frame) == 3


def test_local_copy_new_column_null_on_copied_rows(open_store: Callable[..., PostgresSourceStore]):
    seed_shared(open_store)
    store = branch(open_store)
    frame = store.query("assays", "S1", WINDOW).frame
    assert "note" in frame.columns
    assert frame["note"].isna().to_numpy().all()


def test_local_writes_do_not_touch_shared(
    open_store: Callable[..., PostgresSourceStore], engines: tuple[Engine, Engine]
):
    shared, local = engines
    seed_shared(open_store)
    store = branch(open_store)
    before = {
        t: count(shared, t) for t in ("facts_assays", "raw_responses", "attempts", "coverage")
    }
    asyncio.run(store.ensure("assays", ["S2"], WINDOW))
    store.renormalise("assays", "fake")
    assert {t: count(shared, t) for t in before} == before
    assert count(local, "facts_assays", "entity = 'S2'") == 3
    assert count(local, "renormalisations") == 1
    assert len(store.renormalisations()) == 1
    assert count(shared, "renormalisations") == 0
    assert set(store.query("assays", "S2", WINDOW).frame["note"]) == {"n"}


def test_local_copy_reopen_does_not_recopy(
    open_store: Callable[..., PostgresSourceStore], engines: tuple[Engine, Engine]
):
    _, local = engines
    seed_shared(open_store)
    first = branch(open_store)
    asyncio.run(first.ensure("assays", ["S2"], WINDOW))
    first.close()
    second = branch(open_store)
    assert count(local, "facts_assays") == 6  # 3 copied + 3 fetched locally, nothing copied twice
    assert count(local, "raw_responses") == 2
    assert second.routing()["assays"] == "local"


def test_local_seq_continues_past_copied_rows(
    open_store: Callable[..., PostgresSourceStore], engines: tuple[Engine, Engine]
):
    _, local = engines
    seed_shared(open_store)
    store = branch(open_store)
    asyncio.run(store.ensure("assays", ["S2"], WINDOW))
    with local.connect() as con:
        copied = con.execute(
            text("SELECT max(version_seq) FROM facts_assays WHERE entity = 'S1'")
        ).scalar_one()
        fetched = con.execute(
            text("SELECT min(version_seq) FROM facts_assays WHERE entity = 'S2'")
        ).scalar_one()
        raws = con.execute(text("SELECT seq FROM raw_responses ORDER BY seq")).scalars().all()
    assert fetched > copied
    assert raws == sorted(set(raws)) and len(raws) == 2
    assert [a.entity for a in store.attempts("assays")] == ["S1", "S2"]


@pytest.mark.parametrize("divergence", ["fail", "local_copy"])
def test_non_additive_change_fails_in_both_modes(
    open_store: Callable[..., PostgresSourceStore], divergence: str
):
    seed_shared(open_store)
    with pytest.raises(SchemaNotAdditive):
        open_store(ASSAYS_RETYPED, divergence=divergence)


def test_additive_change_fails_by_default(open_store: Callable[..., PostgresSourceStore]):
    seed_shared(open_store)
    with pytest.raises(SourceSchemaMismatch, match="lensgraph sources upgrade"):
        open_store(ASSAYS_V2)


def test_local_copy_requires_local_engine(open_store: Callable[..., PostgresSourceStore]):
    with pytest.raises(ValueError, match="local_engine"):
        open_store(local_engine=False, divergence="local_copy")


def test_local_engine_must_differ_from_shared(
    open_store: Callable[..., PostgresSourceStore], engines: tuple[Engine, Engine]
):
    seed_shared(open_store)
    with pytest.raises(ValueError, match="different database"):
        PostgresSourceStore(
            engines[0],
            InMemoryBlobStore(),
            {"assays": ASSAYS_V2},
            {"assays": [FakeAssayV2Provider()]},
            local_engine=engines[0],
            divergence="local_copy",
        )


def test_local_copy_with_matching_schema_stays_shared(
    open_store: Callable[..., PostgresSourceStore], engines: tuple[Engine, Engine]
):
    seed_shared(open_store)
    store = open_store(divergence="local_copy")
    assert set(store.routing().values()) == {"shared"}
    with engines[1].connect() as con:  # the local database is not even touched
        assert con.execute(text("SELECT count(*) FROM dataset_schemas")).scalar_one() == 0


def test_local_copy_rebuilds_a_stale_local_table(
    open_store: Callable[..., PostgresSourceStore], engines: tuple[Engine, Engine]
):
    _, local = engines
    seed_shared(open_store)
    branch(open_store).close()
    with local.begin() as con:  # simulate a local copy left by another branch schema
        con.execute(text("UPDATE dataset_schemas SET schema_hash = 'stale'"))
        con.execute(text("DELETE FROM facts_assays WHERE version_seq > 0"))
    store = branch(open_store)
    assert len(store.query("assays", "S1", WINDOW).frame) == 3
    assert count(local, "facts_assays") == 3


def test_after_upgrade_main_open_succeeds(
    open_store: Callable[..., PostgresSourceStore], engines: tuple[Engine, Engine]
):
    seed_shared(open_store)
    with pytest.raises(SourceSchemaMismatch):
        open_store(ASSAYS_V2)
    upgrade_sources(engines[0], {"assays": ASSAYS_V2, "strain_info": STRAIN_INFO})
    main = open_store(ASSAYS_V2)
    assert main.routing() == {"assays": "shared", "strain_info": "shared"}
    assert main.query("assays", "S1", WINDOW).frame["note"].isna().to_numpy().all()


# -- upgrade_sources ----------------------------------------------------------

V1: dict[str, Dataset] = {"assays": ASSAYS, "strain_info": STRAIN_INFO}
V2: dict[str, Dataset] = {"assays": ASSAYS_V2, "strain_info": STRAIN_INFO}


@pytest.fixture
def engine(pg_dsn: str) -> Iterator[Engine]:
    engine = make_engine(pg_dsn)
    yield engine
    engine.dispose()


@pytest.fixture
def seeded(engine: Engine) -> Engine:
    """A shared database whose tables were created by a v1 store."""
    provider = FakeAssayProvider()
    PostgresSourceStore(
        engine,
        InMemoryBlobStore(),
        V1,
        {"assays": [provider], "strain_info": [provider]},
        clock=FakeClock(T0),
    ).close()
    return engine


def stored_hash(engine: Engine, dataset: str) -> str:
    with engine.connect() as con:
        return con.execute(
            text("SELECT schema_hash FROM dataset_schemas WHERE dataset = :d"), {"d": dataset}
        ).scalar_one()


def test_upgrade_sources_adds_column_and_updates_hash(seeded: Engine):
    actions = upgrade_sources(seeded, V2)
    assert actions == [
        UpgradeAction(dataset="assays", action="columns_added", columns=["note"]),
        UpgradeAction(dataset="strain_info", action="unchanged", columns=[]),
    ]
    assert stored_hash(seeded, "assays") == facts_schema(ASSAYS_V2).schema_hash
    assert "note" in {c["name"] for c in inspect(seeded).get_columns("facts_assays")}
    assert upgrade_sources(seeded, V2)[0].action == "unchanged"  # idempotent


def test_upgrade_sources_creates_tables_on_empty_database(pg_dsn: str):
    engine = make_engine(pg_dsn)
    try:
        actions = upgrade_sources(engine, V1)
        assert [(a.dataset, a.action) for a in actions] == [
            ("assays", "created"),
            ("strain_info", "created"),
        ]
        assert stored_hash(engine, "assays") == facts_schema(ASSAYS).schema_hash
    finally:
        engine.dispose()


def test_upgrade_sources_dry_run_changes_nothing(seeded: Engine):
    before = stored_hash(seeded, "assays")
    planned = plan_upgrade(seeded, V2)
    assert planned[0] == UpgradeAction(dataset="assays", action="columns_added", columns=["note"])
    assert stored_hash(seeded, "assays") == before
    assert "note" not in {c["name"] for c in inspect(seeded).get_columns("facts_assays")}


def test_upgrade_sources_atomic_on_non_additive(seeded: Engine):
    datasets = {"strain_info": STRAIN_INFO, "assays": ASSAYS_RETYPED}
    before = stored_hash(seeded, "assays")
    with pytest.raises(SchemaNotAdditive):
        upgrade_sources(seeded, datasets)
    assert stored_hash(seeded, "assays") == before
    cols = {c["name"] for c in inspect(seeded).get_columns("facts_assays")}
    assert cols == {"day", "od600", *cols & {"entity", "provider", "params", "fetch_id",
        "first_seen_at", "known_at", "normaliser_version", "repairs", "quality",
        "quality_reasons", "version_seq"}}  # fmt: skip


def test_upgrade_sources_atomic_mid_transaction(seeded: Engine, monkeypatch: pytest.MonkeyPatch):
    """A failure while applying the second dataset rolls back the first dataset's ALTER."""
    import lensgraph.sources.pg_upgrade as module

    real = module._apply
    seen: list[str] = []

    def failing(con, layout, action):  # type: ignore[no-untyped-def]
        seen.append(layout.dataset)
        real(con, layout, action)
        if len(seen) == 2:
            raise RuntimeError("boom")

    monkeypatch.setattr(module, "_apply", failing)
    datasets = {**V2, "extra": ASSAYS.model_copy(update={"name": "extra"})}
    with pytest.raises(RuntimeError):
        upgrade_sources(seeded, datasets)
    assert "note" not in {c["name"] for c in inspect(seeded).get_columns("facts_assays")}
    assert "facts_extra" not in inspect(seeded).get_table_names()
