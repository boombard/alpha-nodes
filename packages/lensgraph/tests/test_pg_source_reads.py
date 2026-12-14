"""`PostgresSourceStore` open (schema hash, divergence) and read side, over seeded rows."""

import json
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime

import pandas as pd
import pandera.pandas as pa
import pytest
from lensgraph.db.engine import make_engine
from lensgraph.sources import Dataset, DateInterval, FakeClock, IntervalSet
from lensgraph.sources.coverage import CoverageState
from lensgraph.sources.pg_schema import SchemaNotAdditive, SourceSchemaMismatch, facts_schema
from lensgraph.sources.pg_store import PostgresSourceStore, facts_table
from lensgraph.store.memory import InMemoryBlobStore
from pandera.typing import Series
from sqlalchemy import Engine, text
from toy.sources_catalog import ASSAYS, STRAIN_INFO, AssaySchema, FakeAssayProvider

T0 = datetime(2026, 3, 10, 12, tzinfo=UTC)
DATASETS = {ASSAYS.name: ASSAYS, STRAIN_INFO.name: STRAIN_INFO}


def march(a: int, b: int | None = None) -> DateInterval:
    return DateInterval(start=date(2026, 3, a), end=date(2026, 3, b or a))


@pytest.fixture
def engine(pg_dsn: str) -> Iterator[Engine]:
    engine = make_engine(pg_dsn)
    yield engine
    engine.dispose()


@pytest.fixture
def providers() -> dict[str, list[FakeAssayProvider]]:
    fake = FakeAssayProvider("fake")
    return {ASSAYS.name: [fake], STRAIN_INFO.name: [fake]}


@pytest.fixture
def make_store(
    engine: Engine, providers: dict[str, list[FakeAssayProvider]]
) -> Iterator[Callable[..., PostgresSourceStore]]:
    """Factory for stores on the test database; every store it makes is closed at teardown."""
    stores: list[PostgresSourceStore] = []

    def make(**kwargs) -> PostgresSourceStore:
        kwargs.setdefault("datasets", DATASETS)
        kwargs.setdefault("providers", providers)
        store = PostgresSourceStore(engine, InMemoryBlobStore(), clock=FakeClock(T0), **kwargs)
        stores.append(store)
        return store

    yield make
    for store in stores:
        store.close()


@pytest.fixture
def store(make_store: Callable[..., PostgresSourceStore]) -> PostgresSourceStore:
    return make_store()


def seed(
    engine: Engine,
    day: int,
    od600: float | None,
    *,
    provider: str = "fake",
    entity: str = "s1",
    known_at: datetime = T0,
    quality: str = "ok",
    reasons: list[str] | None = None,
    repairs: list[str] | None = None,
    dataset: str = "assays",
) -> None:
    """Insert one fact version of the assays table (its `version_seq` follows insertion order)."""
    with engine.begin() as con:
        con.execute(
            text(
                f"INSERT INTO {facts_table(dataset)} (day, od600, entity, provider, params, fetch_id, "
                "first_seen_at, known_at, normaliser_version, repairs, quality, quality_reasons) "
                "VALUES (:day, :od, :entity, :provider, '{}', 'f1', :known, :known, 'n1', "
                ":repairs, :quality, :reasons)"
            ),
            {
                "day": datetime(2026, 3, day),
                "od": od600,
                "entity": entity,
                "provider": provider,
                "known": known_at,
                "repairs": repairs or [],
                "quality": quality,
                "reasons": reasons or [],
            },
        )


def table_columns(engine: Engine, table: str) -> list[str]:
    with engine.connect() as con:
        rows = con.execute(
            text(
                "SELECT column_name FROM information_schema.columns WHERE table_name = :t ORDER BY ordinal_position"
            ),
            {"t": table},
        )
        return [r[0] for r in rows]


def stored_hash(engine: Engine, dataset: str) -> str | None:
    with engine.connect() as con:
        return con.execute(
            text("SELECT schema_hash FROM dataset_schemas WHERE dataset = :d"), {"d": dataset}
        ).scalar()


# -- open ------------------------------------------------------------------------------------


def test_open_creates_table_and_records_hash(engine: Engine, store: PostgresSourceStore):
    assert table_columns(engine, "facts_assays")[:2] == ["day", "od600"]
    assert stored_hash(engine, "assays") == facts_schema(ASSAYS).schema_hash
    assert stored_hash(engine, "strain_info") == facts_schema(STRAIN_INFO).schema_hash


def test_open_same_hash_reuses_table(
    engine: Engine, make_store: Callable[..., PostgresSourceStore]
):
    first = make_store()
    seed(engine, 1, 1.0)
    second = make_store()
    assert len(second.query("assays", "s1").frame) == 1
    assert len(first.query("assays", "s1").frame) == 1


class WiderAssaySchema(AssaySchema):
    """`AssaySchema` plus a column, as a branch that added one would declare."""

    extra: Series[float] = pa.Field(nullable=True)


def widened() -> Dataset:
    return ASSAYS.model_copy(update={"frame_schema": WiderAssaySchema})


def test_open_changed_hash_fails_by_default(store: PostgresSourceStore, make_store):
    with pytest.raises(SourceSchemaMismatch) as err:
        make_store(datasets={"assays": widened()})
    message = str(err.value)
    assert "assays" in message
    assert facts_schema(ASSAYS).schema_hash in message
    assert facts_schema(widened()).schema_hash in message
    assert "lensgraph sources upgrade" in message


def test_open_never_alters_shared_table(engine: Engine, store: PostgresSourceStore, make_store):
    before = (table_columns(engine, "facts_assays"), stored_hash(engine, "assays"))
    with pytest.raises(SourceSchemaMismatch):
        make_store(datasets={"assays": widened()})
    assert (table_columns(engine, "facts_assays"), stored_hash(engine, "assays")) == before


class DroppedAssaySchema(pa.DataFrameModel):
    """`AssaySchema` without `od600`."""

    day: Series[pd.Timestamp]


class RetypedAssaySchema(pa.DataFrameModel):
    """`AssaySchema` with `od600` as an integer."""

    day: Series[pd.Timestamp]
    od600: Series[int]


NON_ADDITIVE = {
    "dropped": ASSAYS.model_copy(update={"frame_schema": DroppedAssaySchema}),
    "retyped": ASSAYS.model_copy(update={"frame_schema": RetypedAssaySchema}),
    "keys": ASSAYS.model_copy(update={"key_columns": ("day", "od600")}),
}


@pytest.mark.parametrize("divergence", ["fail", "local_copy"])
@pytest.mark.parametrize("change", sorted(NON_ADDITIVE))
def test_open_non_additive_change_raises_in_both_modes(
    engine: Engine, store: PostgresSourceStore, make_store, change: str, divergence: str
):
    before = (table_columns(engine, "facts_assays"), stored_hash(engine, "assays"))
    with pytest.raises(SchemaNotAdditive):
        make_store(
            datasets={"assays": NON_ADDITIVE[change]}, divergence=divergence, local_engine=engine
        )
    assert (table_columns(engine, "facts_assays"), stored_hash(engine, "assays")) == before


def test_open_unknown_provider_chain_fails(make_store):
    with pytest.raises(ValueError, match="no providers"):
        make_store(providers={})


# -- query -----------------------------------------------------------------------------------


def test_query_latest_version_per_key(engine: Engine, store: PostgresSourceStore):
    seed(engine, 1, 1.0)
    seed(engine, 2, 2.0)
    seed(engine, 1, 1.5)  # a later version of day 1
    frame = store.query("assays", "s1", march(1, 5)).frame
    assert list(frame["od600"]) == [1.5, 2.0]
    assert list(frame["day"].dt.day) == [1, 2]


def test_query_as_of_excludes_later_known_at(engine: Engine, store: PostgresSourceStore):
    seed(engine, 1, 1.0, known_at=datetime(2026, 3, 1, 8, tzinfo=UTC))
    seed(engine, 1, 9.0, known_at=datetime(2026, 3, 5, 8, tzinfo=UTC))
    seed(engine, 2, 2.0, known_at=datetime(2026, 3, 5, 8, tzinfo=UTC))
    early = store.query("assays", "s1", as_of=date(2026, 3, 4)).frame
    assert list(early["od600"]) == [1.0]
    same_day = store.query(
        "assays", "s1", as_of=date(2026, 3, 5)
    ).frame  # end of the as_of day counts
    assert list(same_day["od600"]) == [9.0, 2.0]
    assert list(store.query("assays", "s1").frame["od600"]) == [9.0, 2.0]


def test_query_hides_rejected_by_default(engine: Engine, store: PostgresSourceStore):
    seed(engine, 1, 1.0)
    seed(engine, 2, 2.0, quality="rejected", reasons=["bad_row"])
    seed(engine, 3, 3.0, quality="suspect", reasons=["spike"])
    assert list(store.query("assays", "s1").frame["od600"]) == [1.0, 3.0]
    everything = store.query("assays", "s1", include_rejected=True).frame
    assert list(everything["quality"]) == ["ok", "rejected", "suspect"]


def test_query_rejected_latest_hides_older_ok_version(engine: Engine, store: PostgresSourceStore):
    seed(engine, 1, 1.0)
    seed(engine, 1, 1.0, quality="rejected")
    assert store.query("assays", "s1").frame.empty


def test_query_interval_cuts_on_the_axis_column(engine: Engine, store: PostgresSourceStore):
    for d in (1, 2, 3):
        seed(engine, d, float(d))
    assert list(store.query("assays", "s1", march(2, 2)).frame["od600"]) == [2.0]


def test_query_returns_lists_and_utc_times(engine: Engine, store: PostgresSourceStore):
    seed(engine, 1, 1.0, repairs=["fill"], reasons=["a", "b"])
    frame = store.query("assays", "s1").frame
    assert frame.loc[0, "repairs"] == ["fill"]
    assert frame.loc[0, "quality_reasons"] == ["a", "b"]
    assert isinstance(frame.loc[0, "repairs"], list)
    for column in ("first_seen_at", "known_at"):
        assert str(frame[column].dtype) == "datetime64[ns, UTC]"
    assert frame.loc[0, "known_at"] == pd.Timestamp(T0)
    assert str(frame["day"].dtype) == "datetime64[ns]"
    assert frame["od600"].dtype == "float64"


def test_query_all_null_numeric_column_is_float(engine: Engine, store: PostgresSourceStore):
    """A numeric column that is NULL in every row arrives as NaN floats, not as an object column of None."""
    seed(engine, 1, None)
    seed(engine, 2, None)
    frame = store.query("assays", "s1").frame
    assert frame["od600"].dtype == "float64" and bool(frame["od600"].isna().all())


def test_facts_summary_counts_versions_quality_and_routing(engine: Engine, store: PostgresSourceStore):
    seed(engine, 1, 1.0)
    seed(engine, 2, 2.0, quality="suspect", reasons=["spike"])
    seed(engine, 3, 3.0, quality="rejected", reasons=["bad_row"])
    seed(engine, 1, 1.5)  # a later version of day 1: counted, as every stored version is
    seed(engine, 1, 9.0, provider="other")
    rows = {(r.dataset, r.provider): r for r in store.facts_summary()}
    fake = rows[("assays", "fake")]
    assert (fake.normaliser_version, fake.rows, fake.suspect, fake.rejected, fake.routing) == ("n1", 4, 1, 1, "shared")
    assert rows[("assays", "other")].rows == 1
    assert ("strain_info", "fake") not in rows  # a dataset with no facts has no row


def test_suspect_facts_lists_suspect_rows_with_their_reasons(engine: Engine, store: PostgresSourceStore):
    seed(engine, 1, 1.0)
    seed(engine, 3, 3.0, quality="suspect", reasons=["spike"])
    seed(engine, 2, 2.0, quality="suspect", reasons=["jump"], entity="s0")
    frame = store.suspect_facts("assays", "fake")
    assert list(frame["entity"]) == ["s0", "s1"] and list(frame["quality_reasons"]) == [["jump"], ["spike"]]
    assert list(frame.columns)[: list(frame.columns).index("entity")] == ["day", "od600"]
    assert len(store.suspect_facts("assays", "fake", limit=1)) == 1
    with pytest.raises(ValueError):
        store.suspect_facts("nope", "fake")


def test_query_empty_has_columns_and_dtypes(store: PostgresSourceStore):
    result = store.query("assays", "nobody")
    assert result.empty and result.provider is None
    assert list(result.frame.columns)[:2] == ["day", "od600"]
    assert str(result.frame["known_at"].dtype) == "datetime64[ns, UTC]"


def test_query_first_provider_with_facts_wins(engine: Engine, make_store):
    primary, backup = FakeAssayProvider("primary"), FakeAssayProvider("backup")
    store = make_store(providers={"assays": [primary, backup], "strain_info": [primary]})
    seed(engine, 1, 7.0, provider="backup")
    assert store.query("assays", "s1").provider == "backup"
    seed(engine, 1, 5.0, provider="primary", quality="rejected")
    served = store.query("assays", "s1")  # primary holds facts, all filtered out: no fallback
    assert served.provider == "primary" and served.frame.empty and not served.empty
    assert list(store.query("assays", "s1", include_rejected=True).frame["od600"]) == [5.0]


def test_query_snapshot_dataset_without_keys(engine: Engine, store: PostgresSourceStore):
    with engine.begin() as con:
        con.execute(
            text(
                f"INSERT INTO {facts_table('strain_info')} (label, lab, entity, provider, params, known_at, "
                "first_seen_at, quality, repairs, quality_reasons) VALUES ('a', 'x', 's1', 'fake', '{}', "
                ":t, :t, 'ok', '{}', '{}'), ('b', 'y', 's1', 'fake', '{}', :t, :t, 'ok', '{}', '{}')"
            ),
            {"t": T0},
        )
    frame = store.query("strain_info", "s1").frame
    assert list(frame["label"]) == ["b"]  # no key: the latest version is the whole snapshot


def test_query_unknown_dataset_raises(store: PostgresSourceStore):
    with pytest.raises(ValueError, match="unknown dataset"):
        store.query("nope", "s1")


# -- other reads ---------------------------------------------------------------------------------


def test_history_limit_and_normaliser_version(store: PostgresSourceStore):
    assert store.history_limit("assays") is None or isinstance(store.history_limit("assays"), int)
    assert store.current_normaliser_version("assays", "fake") == FakeAssayProvider(
        "x"
    ).normaliser_version("assays")
    with pytest.raises(ValueError, match="unknown provider"):
        store.current_normaliser_version("assays", "zzz")
    with pytest.raises(ValueError, match="unknown dataset"):
        store.history_limit("nope")


def test_clock_offline_close(make_store):
    store = make_store(offline=True)
    assert store.offline is True
    assert store.clock.now() == T0
    store.close()


def test_logs_round_trip(engine: Engine, store: PostgresSourceStore):
    with engine.begin() as con:
        con.execute(
            text(
                "INSERT INTO raw_responses (raw_id, provider, dataset, entity, params, interval_start, "
                "interval_end, payload_hash, fetched_at, library_version) VALUES "
                "('r1', 'fake', 'assays', 's1', '{}', '2026-03-01', '2026-03-05', 'h1', :t, 'v1'), "
                "('r2', 'fake', 'assays', 's2', '{}', NULL, NULL, 'h2', :t, 'v1')"
            ),
            {"t": T0},
        )
        con.execute(
            text(
                "INSERT INTO attempts (provider, dataset, entity, params, interval_start, interval_end, "
                "kind, attempted_at, message) VALUES ('fake', 'assays', 's1', '{}', '2026-03-01', "
                "'2026-03-05', 'ok', :t, ''), ('fake', 'assays', 's2', '{}', NULL, NULL, 'error', :t, 'boom')"
            ),
            {"t": T0},
        )
        con.execute(
            text(
                "INSERT INTO coverage (dataset, entity, provider, params, state) "
                "VALUES ('assays', 's1', 'fake', '{}', CAST(:state AS jsonb))"
            ),
            {
                "state": CoverageState(
                    settled=IntervalSet(intervals=(march(1, 5),))
                ).model_dump_json()
            },
        )
    raw = store.raw_responses("assays", "fake")
    assert [r.raw_id for r in raw] == ["r1", "r2"]
    assert raw[0].interval == march(1, 5) and raw[1].interval is None
    assert raw[0].fetched_at == T0 and raw[0].params == {}
    attempts = store.attempts("assays")
    assert [(a.entity, a.kind, a.message) for a in attempts] == [
        ("s1", "ok", ""),
        ("s2", "error", "boom"),
    ]
    assert attempts[0].at == T0 and attempts[0].at.tzinfo is not None
    assert [a.entity for a in store.attempts(entity="s2")] == ["s2"]
    assert store.coverage("assays", "s1", "fake").intervals == (march(1, 5),)
    assert store.coverage("assays", "s9", "fake").intervals == ()


def seed_logs(engine: Engine) -> None:
    with engine.begin() as con:
        con.execute(
            text(
                "INSERT INTO renormalisations (dataset, provider, normaliser_version, started_at, "
                "finished_at, raw_responses_read, rows_written, rows_retracted) "
                "VALUES ('assays', 'fake', 'n2', :t, :t, 3, 2, 1)"
            ),
            {"t": T0},
        )
        con.execute(
            text(
                "INSERT INTO expirations (dataset, provider, expired_at, expired, unknown) "
                "VALUES ('strain_info', 'fake', :t, 2, CAST(:u AS jsonb))"
            ),
            {"t": T0, "u": json.dumps(["ghost"])},
        )


def test_renormalisations_and_expirations_logs(engine: Engine, store: PostgresSourceStore):
    seed_logs(engine)
    (renorm,) = store.renormalisations()
    assert (renorm.dataset, renorm.rows_written, renorm.rows_retracted) == ("assays", 2, 1)
    assert renorm.started_at == T0
    (expiry,) = store.expirations()
    assert (expiry.dataset, expiry.expired, expiry.unknown) == ("strain_info", 2, ("ghost",))


def test_revision_changes_on_renormalisation_row(engine: Engine, store: PostgresSourceStore):
    before = store.revision(["assays", "strain_info"])
    seed(engine, 1, 1.0)  # an ordinary fact write leaves the token alone
    assert store.revision(["assays", "strain_info"]) == before
    seed_logs(engine)
    after = store.revision(["assays", "strain_info"])
    assert after != before
    assert store.revision(["strain_info"]) != json.dumps({"strain_info": [None, None]})
    assert store.revision(["assays"]) == store.revision(["assays", "assays"])
    with pytest.raises(ValueError, match="unknown dataset"):
        store.revision(["nope"])
