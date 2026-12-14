"""Point-in-time source store contract, run on `DuckDBSourceStore` and `PostgresSourceStore`.

Persistence, versions, fallback, resume, offline, renormalise, expire. The `backend` fixture
parametrizes every test; the few that read a backend's internals go through `db_rows`, and
the DuckDB-only ones (reopen adds a column) use the `duckdb_only` fixture.
"""

import asyncio
import re
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from lensgraph.db.engine import make_engine
from lensgraph.sources import (
    FACT_META_COLUMNS,
    Dataset,
    DateInterval,
    DuckDBSourceStore,
    FakeClock,
    FetchOutcome,
    Provider,
    RateLimitPolicy,
    RawResponse,
    SourceSlice,
    SourceUnavailable,
    WorkItem,
)
from lensgraph.sources.pg_store import PostgresSourceStore
from lensgraph.store.memory import InMemoryBlobStore
from lensgraph.types import GlobalFailure
from sqlalchemy import Engine, text
from toy import sources_catalog
from toy.sources_catalog import ASSAYS, STRAIN_INFO, FakeAssayProvider, FakeBulkAssayProvider

T0 = datetime(2026, 3, 10, 12, tzinfo=UTC)
AnyStore = DuckDBSourceStore | PostgresSourceStore
MakeStore = Callable[..., AnyStore]


def march(a: int, b: int | None = None) -> DateInterval:
    """The closed interval of March 2026 days `a`..`b` (a single day when `b` is omitted)."""
    return DateInterval(start=date(2026, 3, a), end=date(2026, 3, b or a))


def day(d: int) -> date:
    return date(2026, 3, d)


class RestatingProvider(FakeAssayProvider):
    """Reports `restated_before` on every ok date-axis outcome while it is set."""

    def __init__(self, name: str = "fake") -> None:
        super().__init__(name)
        self.restated_before: date | None = None

    def fetch(self, dataset: Dataset, items: list[WorkItem]) -> list[FetchOutcome]:
        outcomes = super().fetch(dataset, items)
        return [
            o.model_copy(update={"restated_before": self.restated_before})
            if o.kind == "ok" and o.item.interval is not None
            else o
            for o in outcomes
        ]


class FlaggingProvider(FakeAssayProvider):
    """Marks `rejected_days` as rejected and, when `publish_lag` is set, reports `known_at`."""

    def __init__(self, name: str = "fake") -> None:
        super().__init__(name)
        self.rejected_days: set[date] = set()
        self.publish_lag: timedelta | None = None

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = super().normalise(dataset, raw, payload)
        if dataset.name == ASSAYS.name:
            bad = frame["day"].dt.date.isin(self.rejected_days)
            frame.loc[bad, "quality"] = "rejected"
            frame.loc[bad, "quality_reasons"] = pd.Series([["bad_row"]] * int(bad.sum()), index=frame.index[bad])
            if self.publish_lag is not None:
                frame["known_at"] = (frame["day"] + self.publish_lag).dt.tz_localize("UTC")
        return frame


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(T0)


@pytest.fixture
def fake() -> FakeAssayProvider:
    return FakeAssayProvider()


@pytest.fixture
def bulk() -> FakeBulkAssayProvider:
    return FakeBulkAssayProvider()


@pytest.fixture
def blobs() -> InMemoryBlobStore:
    return InMemoryBlobStore()


@pytest.fixture(params=["duckdb", "postgres"])
def backend(request: pytest.FixtureRequest) -> str:
    """The store implementation under test."""
    return request.param


@pytest.fixture
def duckdb_only(backend: str) -> None:
    """Skip a test that exercises DuckDB-only behaviour (reopen migrating a table in place)."""
    if backend != "duckdb":
        pytest.skip("DuckDB-only: the Postgres store never alters a facts table (test_pg_source_reads.py)")


@pytest.fixture
def make_store(
    backend: str,
    clock: FakeClock,
    blobs: InMemoryBlobStore,
    fake: FakeAssayProvider,
    request: pytest.FixtureRequest,
) -> Iterator[MakeStore]:
    """Factory for stores over the toy datasets; every store it makes is closed at teardown.

    `path` names the database: the same path reopens the same data, `":memory:"` is always new.
    On Postgres each path is a database of its own.
    """
    stores: list[AnyStore] = []
    engines: dict[str, Engine] = {}
    datasets = {ASSAYS.name: ASSAYS, STRAIN_INFO.name: STRAIN_INFO}
    # resolved here, in setup, not inside a test: the duration guard exempts the server start only there
    new_dsn = request.getfixturevalue("pg_dsn_factory") if backend == "postgres" else None

    def engine_for(path: Path | str) -> Engine:
        key = str(path)
        if key == ":memory:":
            key += str(len(engines))
        if key not in engines:
            assert new_dsn is not None
            engines[key] = make_engine(new_dsn())
        return engines[key]

    def make(
        *,
        assays: Sequence[Provider] | None = None,
        info: Sequence[Provider] | None = None,
        path: Path | str = ":memory:",
        **kwargs: Any,
    ) -> AnyStore:
        providers = {ASSAYS.name: assays or [fake], STRAIN_INFO.name: info or assays or [fake]}
        kwargs["clock"] = kwargs.pop("clock", clock)
        store: AnyStore
        if backend == "duckdb":
            store = DuckDBSourceStore(path, blobs, datasets, providers, **kwargs)
        else:
            store = PostgresSourceStore(engine_for(path), blobs, datasets, providers, **kwargs)
        stores.append(store)
        return store

    yield make
    for store in stores:
        store.close()
    for engine in engines.values():
        engine.dispose()


def duck(store: AnyStore) -> DuckDBSourceStore:
    """The store as a `DuckDBSourceStore`, for the DuckDB-only tests that use its connection."""
    assert isinstance(store, DuckDBSourceStore)
    return store


def db_rows(store: AnyStore, sql: str, *params: Any) -> list[Any]:
    """Run `sql` (positional `?` placeholders) against a store's own database; rows or [] for a statement."""
    if isinstance(store, DuckDBSourceStore):
        return store._con.execute(sql, list(params)).fetchall()  # pyright: ignore[reportPrivateUsage]
    counter = iter(range(len(params)))
    statement = re.sub(r"\?", lambda _: f":p{next(counter)}", sql)
    with store._engine.begin() as con:  # pyright: ignore[reportPrivateUsage]
        result = con.execute(text(statement), {f"p{i}": v for i, v in enumerate(params)})
        return list(result.all()) if result.returns_rows else []


_ASSAY_COLUMNS = (
    "day, od600, entity, provider, params, fetch_id, first_seen_at, known_at, normaliser_version, "
    "repairs, quality, quality_reasons"
)


def clone_assay_version(store: AnyStore, from_day: int, as_day: int | None = None) -> None:
    """Insert another stored version of the assays fact on `from_day`, optionally moved to `as_day`."""
    columns = _ASSAY_COLUMNS if as_day is None else _ASSAY_COLUMNS.replace("day,", "?,", 1)
    args = [] if as_day is None else [datetime(2026, 3, as_day)]
    db_rows(
        store,
        f'INSERT INTO "facts_assays" ({_ASSAY_COLUMNS}) SELECT {columns} FROM "facts_assays" WHERE day = ?',
        *args,
        datetime(2026, 3, from_day),
    )


async def get(
    store: AnyStore, entity: str = "S1", a: int = 1, b: int = 3, **kwargs: Any
) -> SourceSlice:
    return await store.get("assays", entity, march(a, b), **kwargs)


def days_of(slice_: SourceSlice) -> list[int]:
    return [d.day for d in slice_.frame["day"]]


def version_count(store: AnyStore, dataset: str = "assays") -> int:
    return db_rows(store, f'SELECT count(*) FROM "facts_{dataset}"')[0][0]


async def test_second_get_makes_no_provider_calls(make_store: MakeStore, fake: FakeAssayProvider) -> None:
    store = make_store()
    first = await get(store)
    second = await get(store)
    assert len(fake.calls) == 1
    assert days_of(first) == days_of(second) == [1, 2, 3]
    assert second.provider == "fake" and second.pit_reliable and not second.empty
    assert set(FACT_META_COLUMNS) <= set(second.frame.columns) and "od600" in second.frame.columns


async def test_mid_range_hole_fetches_only_the_hole(make_store: MakeStore, fake: FakeAssayProvider) -> None:
    store = make_store()
    await get(store, a=1, b=3)
    await get(store, a=7, b=9)
    slice_ = await get(store, a=1, b=9)
    assert [c[0].interval for c in fake.calls] == [march(1, 3), march(7, 9), march(4, 6)]
    assert days_of(slice_) == list(range(1, 10))


async def test_rows_after_settled_not_stored_and_tail_logged(
    make_store: MakeStore, fake: FakeAssayProvider
) -> None:
    fake.settled_through = day(3)
    store = make_store()
    slice_ = await get(store, a=1, b=5)
    assert days_of(slice_) == [1, 2, 3]
    assert version_count(store) == 3
    assert store.coverage("assays", "S1", "fake").intervals == (march(1, 3),)
    unsettled = [a for a in store.attempts("assays", "S1") if a.kind == "unsettled"]
    assert [a.interval for a in unsettled] == [march(4, 5)]


async def test_unchanged_refetch_adds_no_version(
    make_store: MakeStore, fake: FakeAssayProvider, clock: FakeClock
) -> None:
    store = make_store()
    await store.get("strain_info", "S1")
    clock.advance(91 * 86400)
    await store.get("strain_info", "S1")
    assert len(fake.calls) == 2  # refetched after the ttl...
    assert version_count(store, "strain_info") == 1  # ...but nothing changed


async def test_relabel_only_adds_version(
    make_store: MakeStore, fake: FakeAssayProvider, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake.spike_days = {day(2)}
    store = make_store()
    before = await get(store)
    assert before.frame.loc[before.frame["day"].dt.day == 2, "quality"].item() == "suspect"
    clock.advance(86400)
    monkeypatch.setattr(sources_catalog, "_SPIKE_RATIO", 1000.0)
    assert store.renormalise("assays", "fake") == 1  # od600 unchanged; only the label differs
    old = store.query("assays", "S1", march(1, 3), as_of=day(10)).frame
    new = store.query("assays", "S1", march(1, 3)).frame
    assert old.loc[old["day"].dt.day == 2, "quality"].item() == "suspect"
    assert new.loc[new["day"].dt.day == 2, "quality"].item() == "ok"
    assert version_count(store) == 4


async def test_changed_value_adds_version_and_as_of_sees_old(
    make_store: MakeStore, clock: FakeClock
) -> None:
    restating = RestatingProvider()
    store = make_store(assays=[restating])
    original = await get(store)
    clock.advance(86400)
    restating.restated_before, restating.spike_days = day(3), {day(2)}
    await get(store, a=1, b=5)  # restates days 1-2; day 2's value changes
    old = store.query("assays", "S1", march(1, 3), as_of=day(10)).frame
    new = store.query("assays", "S1", march(1, 3)).frame
    assert old["od600"].tolist() == original.frame["od600"].tolist()
    assert new.loc[new["day"].dt.day == 2, "od600"].item() > 50
    assert new.loc[new["day"].dt.day != 2, "od600"].tolist() == old.loc[old["day"].dt.day != 2, "od600"].tolist()
    assert version_count(store) == 3 + 2 + 1  # 3 original, 2 new days (4, 5)... plus 1 restated version of day 2


async def test_as_of_excludes_later_known_at(make_store: MakeStore, clock: FakeClock) -> None:
    store = make_store()
    await get(store, a=1, b=3)
    clock.advance(5 * 86400)
    await get(store, a=6, b=8)
    full = march(1, 8)
    assert days_of(store.query("assays", "S1", full, as_of=day(12))) == [1, 2, 3]
    assert days_of(store.query("assays", "S1", full, as_of=day(10))) == [1, 2, 3]  # end of that UTC day
    assert store.query("assays", "S1", full, as_of=day(9)).frame.empty
    assert days_of(store.query("assays", "S1", full, as_of=day(15))) == [1, 2, 3, 6, 7, 8]
    assert days_of(store.query("assays", "S1", full)) == [1, 2, 3, 6, 7, 8]


async def test_known_at_from_normaliser_wins_over_first_seen(make_store: MakeStore) -> None:
    flagging = FlaggingProvider()
    flagging.publish_lag = timedelta(days=30)  # every row is "published" 30 days after its day
    store = make_store(assays=[flagging])
    slice_ = await get(store)
    assert bool((slice_.frame["known_at"] > slice_.frame["first_seen_at"]).all())
    assert store.query("assays", "S1", march(1, 3), as_of=day(20)).frame.empty
    assert days_of(store.query("assays", "S1", march(1, 3), as_of=date(2026, 4, 1))) == [1, 2]


async def test_rejected_excluded_suspect_served_with_reasons(make_store: MakeStore) -> None:
    flagging = FlaggingProvider()
    flagging.rejected_days = {day(1)}
    flagging.spike_days = {day(3)}
    store = make_store(assays=[flagging])
    default = await get(store)
    assert days_of(default) == [2, 3]
    suspect = default.frame.loc[default.frame["day"].dt.day == 3].iloc[0]
    assert suspect["quality"] == "suspect" and list(suspect["quality_reasons"]) == ["jump_x100"]
    with_rejected = await get(store, include_rejected=True)
    assert days_of(with_rejected) == [1, 2, 3]


async def test_fallback_to_second_provider_on_empty(
    make_store: MakeStore, fake: FakeAssayProvider, bulk: FakeBulkAssayProvider
) -> None:
    fake.unknown = {"S9"}
    store = make_store(assays=[fake, bulk])
    slice_ = await get(store, "S9")
    assert slice_.provider == "fake_bulk" and not slice_.empty and days_of(slice_) == [1, 2, 3]
    assert not slice_.pit_reliable  # bulk declares no PIT reliability
    await get(store, "S9")
    assert (len(fake.calls), len(bulk.calls)) == (1, 1)  # empty is cached for `fake`
    assert [a.kind for a in store.attempts("assays", "S9") if a.provider == "fake"] == ["empty"]


async def test_all_providers_empty_gives_empty_slice(
    make_store: MakeStore, fake: FakeAssayProvider, bulk: FakeBulkAssayProvider
) -> None:
    fake.unknown = bulk.unknown = {"S9"}
    store = make_store(assays=[fake, bulk])
    slice_ = await get(store, "S9")
    assert slice_.empty and slice_.provider is None and not slice_.pit_reliable
    assert slice_.frame.empty
    assert {"day", "od600", *FACT_META_COLUMNS} <= set(slice_.frame.columns)
    await get(store, "S9")
    assert (len(fake.calls), len(bulk.calls)) == (1, 1)


async def test_known_empty_still_serves_stored_facts(
    make_store: MakeStore, fake: FakeAssayProvider, bulk: FakeBulkAssayProvider, clock: FakeClock
) -> None:
    store = make_store(assays=[fake, bulk])
    await get(store, a=1, b=3)
    fake.unknown = {"S1"}
    clock.advance(86400)
    widened = await get(store, a=1, b=6)  # fake is asked for the gap and answers `empty`
    assert widened.provider == "fake" and days_of(widened) == [1, 2, 3]
    clock.advance(86400)
    calls = len(fake.calls)
    again = await get(store, a=1, b=3)  # within empty_ttl: nothing is called
    assert len(fake.calls) == calls and bulk.calls == []
    assert again.provider == "fake" and days_of(again) == [1, 2, 3]


async def test_error_raises_source_unavailable_and_is_not_cached(
    make_store: MakeStore, fake: FakeAssayProvider
) -> None:
    fake.script["S1"] = ["error", "error", "error"]  # 1 try + 2 retries
    store = make_store()
    with pytest.raises(SourceUnavailable, match=r"assays.*S1.*fake|fake.*assays.*S1"):
        await get(store)
    assert len(fake.calls) == 3
    assert store.coverage("assays", "S1", "fake").is_empty() and version_count(store) == 0
    assert days_of(await get(store)) == [1, 2, 3]  # the script is exhausted: this one succeeds
    assert [a.kind for a in store.attempts("assays", "S1")] == ["error", "ok"]


async def test_global_failure_keeps_finished_items_and_resumes(
    make_store: MakeStore, fake: FakeAssayProvider, tmp_path: Path
) -> None:
    path = tmp_path / "source.duckdb"
    entities = ["S1", "S2", "S3", "S4"]
    serial = {"fake": RateLimitPolicy(concurrency=1, max_unreachable=0)}
    first = make_store(path=path, policy_overrides=serial)
    fake.script["S3"] = ["unreachable"]
    with pytest.raises(GlobalFailure):
        await first.ensure("assays", entities, march(1, 3))
    first.close()
    fake.calls.clear()
    fake.script.clear()
    second = make_store(path=path)
    assert second.coverage("assays", "S1", "fake").covers(march(1, 3))
    await second.ensure("assays", entities, march(1, 3))
    assert sorted(c[0].entity for c in fake.calls) == ["S3", "S4"]


async def test_ensure_batches_by_max_batch(make_store: MakeStore, bulk: FakeBulkAssayProvider) -> None:
    store = make_store(assays=[bulk])
    await store.ensure("assays", [f"S{i}" for i in range(7)], march(1, 3))
    assert sorted(len(c) for c in bulk.calls) == [2, 5]


async def test_restated_before_refetches_history_in_same_get(
    make_store: MakeStore, clock: FakeClock
) -> None:
    restating = RestatingProvider()
    store = make_store(assays=[restating])
    await get(store, a=1, b=3)
    clock.advance(86400)
    restating.restated_before, restating.spike_days = day(3), {day(2)}
    restating.calls.clear()
    slice_ = await get(store, a=1, b=5)
    assert [c[0].interval for c in restating.calls] == [march(4, 5), march(1, 2)]
    assert days_of(slice_) == [1, 2, 3, 4, 5]
    assert slice_.frame.loc[slice_.frame["day"].dt.day == 2, "od600"].item() > 50


async def test_snapshot_refetched_after_ttl(
    make_store: MakeStore, fake: FakeAssayProvider, clock: FakeClock
) -> None:
    store = make_store()
    first = await store.get("strain_info", "S1")
    assert first.frame["label"].tolist() == ["strain S1"]
    clock.advance(89 * 86400)
    await store.get("strain_info", "S1")
    assert len(fake.calls) == 1
    clock.advance(2 * 86400)
    await store.get("strain_info", "S1")
    assert len(fake.calls) == 2


async def test_offline_serves_covered_and_raises_on_gap(
    make_store: MakeStore, fake: FakeAssayProvider, clock: FakeClock, tmp_path: Path
) -> None:
    path = tmp_path / "source.duckdb"
    online = make_store(path=path)
    await get(online, a=1, b=3)
    await online.get("strain_info", "S1")
    online.close()
    calls = len(fake.calls)
    offline = make_store(path=path, offline=True)
    assert offline.offline and not make_store(path=tmp_path / "other.duckdb").offline
    assert days_of(await get(offline, a=1, b=3)) == [1, 2, 3]
    with pytest.raises(SourceUnavailable):
        await get(offline, a=1, b=5)
    with pytest.raises(SourceUnavailable):
        await get(offline, "S2")
    clock.advance(91 * 86400)
    with pytest.raises(SourceUnavailable):  # a due snapshot is a gap too
        await offline.get("strain_info", "S1")
    assert len(fake.calls) == calls


async def test_renormalise_rebuilds_without_fetch(
    make_store: MakeStore, fake: FakeAssayProvider, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake.spike_days = {day(3)}
    store = make_store()
    original = await get(store, a=1, b=5)
    assert original.frame.loc[original.frame["day"].dt.day == 3, "quality"].item() == "suspect"
    raw_before = store.raw_responses("assays", "fake")
    calls = len(fake.calls)
    clock.advance(86400)
    fake.normaliser_version_value = "2"
    monkeypatch.setattr(sources_catalog, "_SPIKE_RATIO", 1000.0)
    assert store.renormalise("assays", "fake") == 1
    rebuilt = store.query("assays", "S1", march(1, 5)).frame
    spike = rebuilt.loc[rebuilt["day"].dt.day == 3].iloc[0]
    assert (spike["quality"], spike["normaliser_version"]) == ("ok", "2")
    assert rebuilt["od600"].tolist() == original.frame["od600"].tolist()
    assert len(fake.calls) == calls
    assert store.raw_responses("assays", "fake") == raw_before
    (record,) = store.renormalisations()
    assert (record.dataset, record.provider, record.normaliser_version) == ("assays", "fake", "2")
    assert (record.raw_responses_read, record.rows_written) == (1, 1)
    assert record.started_at <= record.finished_at


def test_current_normaliser_version_follows_the_provider(make_store: MakeStore, fake: FakeAssayProvider) -> None:
    store = make_store()
    assert store.current_normaliser_version("assays", "fake") == "1"
    fake.normaliser_version_value = "2"
    assert store.current_normaliser_version("assays", "fake") == "2"
    with pytest.raises(ValueError, match="provider"):
        store.current_normaliser_version("assays", "nope")
    with pytest.raises(ValueError, match="dataset"):
        store.current_normaliser_version("nope", "fake")


async def test_policy_override_replaces_declared_policy(
    make_store: MakeStore, fake: FakeAssayProvider
) -> None:
    fake.script["S1"] = ["error"] * 3
    declared = make_store()  # declared max_error_retries = 2: three calls
    with pytest.raises(SourceUnavailable):
        await get(declared)
    assert len(fake.calls) == 3
    fake.calls.clear()
    fake.script["S1"] = ["error"] * 3
    overridden = make_store(policy_overrides={"fake": RateLimitPolicy(max_error_retries=0)})
    with pytest.raises(SourceUnavailable):
        await get(overridden)
    assert len(fake.calls) == 1


async def test_facts_table_columns_are_typed(make_store: MakeStore, duckdb_only: None) -> None:
    store = make_store()
    await get(store)
    types = dict(
        duck(store)._con.execute(  # pyright: ignore[reportPrivateUsage]
            "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'facts_assays'"
        ).fetchall()
    )
    assert types["od600"] == "DOUBLE"
    assert types["day"] in {"DATE", "TIMESTAMP"}
    assert types["repairs"] == types["quality_reasons"] == "VARCHAR[]"
    assert types["known_at"] == types["first_seen_at"] == "TIMESTAMP"


async def test_renormalise_after_restatement_adds_nothing_when_unchanged(
    make_store: MakeStore, clock: FakeClock
) -> None:
    restating = RestatingProvider()
    store = make_store(assays=[restating])
    await get(store, a=1, b=3)
    clock.advance(86400)
    restating.restated_before, restating.spike_days = day(3), {day(2)}
    await get(store, a=1, b=5)  # day 2 restated: two raw responses disagree on it
    latest = store.query("assays", "S1", march(1, 5)).frame
    versions = version_count(store)
    for _ in range(2):
        clock.advance(86400)
        assert store.renormalise("assays", "fake") == 0
    assert version_count(store) == versions
    assert store.query("assays", "S1", march(1, 5)).frame["od600"].tolist() == latest["od600"].tolist()


async def test_query_does_not_fall_through_when_primary_rows_filtered(
    make_store: MakeStore, fake: FakeAssayProvider, bulk: FakeBulkAssayProvider
) -> None:
    flagging = FlaggingProvider()
    flagging.rejected_days = {day(1), day(2), day(3)}
    store = make_store(assays=[flagging, bulk])
    await get(store)
    rejected = store.query("assays", "S1", march(1, 3))
    assert rejected.provider == "fake" and rejected.frame.empty and not rejected.empty
    assert {"day", "od600", *FACT_META_COLUMNS} <= set(rejected.frame.columns)
    early = store.query("assays", "S1", march(1, 3), as_of=day(9), include_rejected=True)
    assert early.provider == "fake" and early.frame.empty
    assert bulk.calls == []


async def test_duplicate_keys_from_normalise_are_an_entity_error(make_store: MakeStore) -> None:
    class Duplicating(FakeAssayProvider):
        def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
            frame = super().normalise(dataset, raw, payload)
            return pd.concat([frame, frame.iloc[:1]], ignore_index=True)

    store = make_store(assays=[Duplicating()])
    with pytest.raises(SourceUnavailable, match=r"normalise: ValueError.*duplicate keys"):
        await get(store)
    assert version_count(store) == 0 and store.coverage("assays", "S1", "fake").is_empty()


def latest_seq(store: AnyStore, d: int) -> int:
    return db_rows(store, "SELECT max(version_seq) FROM facts_assays WHERE day = ?", datetime(2026, 3, d))[0][0]


async def test_same_instant_versions_ordered_by_version_seq(make_store: MakeStore) -> None:
    restating = RestatingProvider()
    store = make_store(assays=[restating])
    await get(store, a=1, b=3)
    restating.restated_before, restating.spike_days = day(3), {day(2)}
    await get(store, a=1, b=5)  # no clock advance: both versions share first_seen_at
    frame = store.query("assays", "S1", march(2)).frame
    assert frame["od600"].item() > 50
    seqs = db_rows(
        store, "SELECT version_seq FROM facts_assays WHERE day = ? ORDER BY version_seq", datetime(2026, 3, 2)
    )
    assert len(seqs) == 2 and seqs[0][0] < seqs[1][0]


async def test_version_seq_survives_reopen(
    make_store: MakeStore, clock: FakeClock, tmp_path: Path
) -> None:
    path = tmp_path / "source.duckdb"
    first = make_store(assays=[RestatingProvider()], path=path)
    await get(first, a=1, b=3)
    before = latest_seq(first, 2)
    first.close()
    clock.advance(86400)
    restating = RestatingProvider()
    restating.restated_before, restating.spike_days = day(3), {day(2)}
    second = make_store(assays=[restating], path=path)
    await get(second, a=1, b=5)
    assert second.query("assays", "S1", march(2)).frame["od600"].item() > 50
    assert latest_seq(second, 2) > before


async def test_tripped_empty_streak_not_cached(
    make_store: MakeStore, fake: FakeAssayProvider, tmp_path: Path
) -> None:
    path = tmp_path / "source.duckdb"
    entities = [f"S{i}" for i in range(5)]
    fake.unknown = set(entities)
    policy = {"fake": RateLimitPolicy(concurrency=1, max_consecutive_empty=3)}
    first = make_store(path=path, policy_overrides=policy)
    with pytest.raises(GlobalFailure):
        await first.ensure("assays", entities, march(1, 3))
    assert all(a.kind == "empty" for a in first.attempts("assays"))  # logged, not cached
    first.close()
    fake.calls.clear()
    second = make_store(path=path)
    await second.ensure("assays", entities, march(1, 3))
    assert sorted(c[0].entity for c in fake.calls) == entities


class InterleavedProvider(FakeAssayProvider):
    """Orders two concurrent `ensure` calls: assays `NOSUCH` (empty), then a strain_info fetch,
    then assays `SLOW`, so the assays call is still running when the info outcome is settled."""

    def __init__(self) -> None:
        super().__init__()
        self.empty_fetched = threading.Event()
        self.info_fetched = threading.Event()

    def fetch(self, dataset: Dataset, items: list[WorkItem]) -> list[FetchOutcome]:
        entity = items[0].entity
        if dataset.name == STRAIN_INFO.name:
            assert self.empty_fetched.wait(5)
            time.sleep(0.2)  # the store settles (holds) the empty meanwhile
        elif entity == "SLOW":
            assert self.info_fetched.wait(5)
            time.sleep(0.2)  # the store settles the info outcome meanwhile
        outcomes = super().fetch(dataset, items)
        if dataset.name == STRAIN_INFO.name:
            self.info_fetched.set()
        elif entity == "NOSUCH":
            self.empty_fetched.set()
        return outcomes


async def test_concurrent_datasets_persist_a_held_empty_under_its_own_dataset(
    make_store: MakeStore,
) -> None:
    provider = InterleavedProvider()
    provider.unknown = {"NOSUCH"}
    policy = {"fake": RateLimitPolicy(concurrency=2, per_second=None, max_consecutive_empty=3)}
    store = make_store(assays=[provider], info=[provider], policy_overrides=policy)
    await asyncio.gather(
        store.ensure("assays", ["NOSUCH", "SLOW"], march(1, 3)),
        store.ensure("strain_info", ["S1"], None),
    )
    empties = [(a.dataset, a.entity) for a in store.attempts() if a.kind == "empty"]
    assert empties == [("assays", "NOSUCH")]
    provider.calls.clear()
    await store.ensure("assays", ["NOSUCH"], march(1, 3))
    assert provider.calls == []  # cached as empty under assays


class BadPayloadProvider(FakeAssayProvider):
    """`normalise` raises for the entity named in `bad`."""

    bad: str | None = None

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        if raw.entity == self.bad:
            raise KeyError("Close")
        return super().normalise(dataset, raw, payload)


async def test_normalise_failure_is_entity_error_not_crash(make_store: MakeStore) -> None:
    provider = BadPayloadProvider()
    provider.bad = "S2"
    store = make_store(assays=[provider])
    with pytest.raises(SourceUnavailable, match=r"assays.*S2.*fake.*normalise: KeyError"):
        await store.ensure("assays", ["S1", "S2", "S3"], march(1, 3))
    assert len(provider.calls) == 3  # not retried
    assert store.coverage("assays", "S1", "fake").covers(march(1, 3))
    assert store.coverage("assays", "S3", "fake").covers(march(1, 3))
    assert store.coverage("assays", "S2", "fake").is_empty()
    assert store.raw_responses("assays", "fake") and all(
        r.entity != "S2" for r in store.raw_responses("assays", "fake")
    )
    logged = [a for a in store.attempts("assays", "S2") if a.kind == "error"]
    assert len(logged) == 1 and logged[0].message.startswith("normalise: KeyError")
    provider.bad = None
    provider.calls.clear()
    assert days_of(await get(store, "S2")) == [1, 2, 3]  # a later get refetches it
    assert len(provider.calls) == 1


class LateLabelProvider(FakeAssayProvider):
    """Leaves `repairs` empty on every row but the last: a long history repaired only on its newest bar."""

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = super().normalise(dataset, raw, payload)
        if dataset.name == ASSAYS.name:
            frame["repairs"] = [[] for _ in range(len(frame) - 1)] + [["late_repair"]]
        return frame


async def test_label_list_first_non_empty_after_a_long_run_of_empty_ones_is_stored(
    make_store: MakeStore,
) -> None:
    """DuckDB infers a list column's type from a sample of a long frame; a sample of only empty lists must not break the insert."""
    store = make_store(assays=[LateLabelProvider()])
    # 2542 daily rows, the size of a ten-year SAP.DE history: DuckDB's sample of that frame misses the last row
    end = date(2026, 3, 9)
    slice_ = await store.get("assays", "S1", DateInterval(start=end - timedelta(days=2541), end=end))
    assert len(slice_.frame) == 2542
    assert slice_.frame["repairs"].iloc[-1] == ["late_repair"]
    assert slice_.frame["repairs"].iloc[0] == []


class UnconvertibleProvider(FakeAssayProvider):
    """Returns a value DuckDB cannot convert to the canonical column type."""

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = super().normalise(dataset, raw, payload)
        if dataset.name == ASSAYS.name:
            frame["od600"] = frame["od600"].astype(object)
            frame.loc[frame.index[-1], "od600"] = "not a number"
        return frame


async def test_failing_insert_reports_its_own_error_not_transaction_aborted(make_store: MakeStore) -> None:
    store = make_store(assays=[UnconvertibleProvider()])
    with pytest.raises(SourceUnavailable) as raised:
        await store.get("assays", "S1", march(1, 3))
    assert "transaction is aborted" not in str(raised.value)
    assert "not a number" in str(raised.value) or "convert" in str(raised.value).lower()
    assert store.coverage("assays", "S1", "fake").is_empty()  # rolled back: nothing cached


class _DeepProvider(FakeAssayProvider):
    """A provider that declares it can supply at most 4 items of `assays`."""

    capabilities = FakeAssayProvider.capabilities.model_copy(update={"max_history": {"assays": 4}})


def test_history_limit_of_a_declaring_chain(make_store: MakeStore) -> None:
    store = make_store(assays=[_DeepProvider("deep")])
    assert store.history_limit("assays") == 4
    assert store.history_limit("strain_info") is None


def test_history_limit_is_unknown_when_undeclared(make_store: MakeStore) -> None:
    assert make_store().history_limit("assays") is None


class _ShallowProvider(FakeAssayProvider):
    capabilities = FakeAssayProvider.capabilities.model_copy(update={"max_history": {"assays": 4}})


class _DeeperProvider(FakeAssayProvider):
    capabilities = FakeAssayProvider.capabilities.model_copy(update={"max_history": {"assays": 10}})


def test_history_limit_is_largest_over_the_chain(make_store: MakeStore) -> None:
    store = make_store(assays=[_ShallowProvider("a"), _DeeperProvider("b")])
    assert store.history_limit("assays") == 10


def test_history_limit_unknown_when_any_chain_member_undeclared(make_store: MakeStore) -> None:
    store = make_store(assays=[_ShallowProvider("a"), FakeAssayProvider("b")])
    assert store.history_limit("assays") is None


def test_history_limit_unknown_dataset_is_a_clear_error(make_store: MakeStore) -> None:
    with pytest.raises(ValueError, match="nope"):
        make_store().history_limit("nope")


async def test_reopen_adds_a_schema_column_the_old_table_lacks(
    make_store: MakeStore, tmp_path: Path, duckdb_only: None
) -> None:
    path = tmp_path / "s.duckdb"
    first = make_store(path=path)
    await first.get("strain_info", "S1")
    duck(first)._con.execute("ALTER TABLE facts_strain_info DROP COLUMN lab")  # the table as an older schema made it
    first.close()
    reopened = make_store(path=path)
    columns = [r[0] for r in duck(reopened)._con.execute("DESCRIBE facts_strain_info").fetchall()]
    assert "lab" in columns
    assert duck(reopened)._con.execute("SELECT lab FROM facts_strain_info").fetchall() == [(None,)]


async def test_renormalise_fills_a_column_added_on_reopen(
    make_store: MakeStore, tmp_path: Path, clock: FakeClock, duckdb_only: None
) -> None:
    path = tmp_path / "s.duckdb"
    first = make_store(path=path)
    await first.get("strain_info", "S1")
    row = duck(first)._con.execute("SELECT lab FROM facts_strain_info").fetchone()
    assert row is not None
    expected = row[0]
    duck(first)._con.execute("ALTER TABLE facts_strain_info DROP COLUMN lab")
    first.close()
    clock.advance(86400)
    reopened = make_store(path=path)
    assert duck(reopened)._con.execute("SELECT lab FROM facts_strain_info").fetchone() == (None,)
    assert reopened.renormalise("strain_info", "fake") == 1
    latest = duck(reopened)._con.execute(
        "SELECT lab FROM facts_strain_info ORDER BY version_seq DESC LIMIT 1"
    ).fetchone()
    assert latest == (expected,)


async def test_added_column_check_ignores_a_same_named_table_in_another_schema(
    make_store: MakeStore, tmp_path: Path, duckdb_only: None
) -> None:
    path = tmp_path / "s.duckdb"
    first = make_store(path=path)
    await first.get("strain_info", "S1")
    duck(first)._con.execute("ALTER TABLE facts_strain_info DROP COLUMN lab")  # pyright: ignore[reportPrivateUsage]
    duck(first)._con.execute("CREATE SCHEMA other")  # pyright: ignore[reportPrivateUsage]
    duck(first)._con.execute("CREATE TABLE other.facts_strain_info (lab VARCHAR)")  # pyright: ignore[reportPrivateUsage]
    first.close()
    reopened = make_store(path=path)
    own = duck(reopened)._con.execute(  # pyright: ignore[reportPrivateUsage]
        "SELECT column_name FROM information_schema.columns"
        " WHERE table_name = 'facts_strain_info' AND table_schema = 'main'"
    ).fetchall()
    assert ("lab",) in own


class RelabellingProvider(FakeAssayProvider):
    """Snapshot labels carry `suffix`, so a re-fetch after changing it yields a new fact version."""

    suffix = ""

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = super().normalise(dataset, raw, payload)
        if dataset.name == STRAIN_INFO.name:
            frame["label"] = frame["label"] + self.suffix
        return frame


async def test_expired_snapshot_is_refetched_and_history_is_kept(
    make_store: MakeStore, clock: FakeClock
) -> None:
    provider = RelabellingProvider()
    store = make_store(assays=[provider])
    await store.get("strain_info", "S1")
    clock.advance(86400)
    assert store.expire("strain_info", "fake", ["S1"]) == 1
    provider.suffix = " v2"
    clock.advance(86400)
    fresh = await store.get("strain_info", "S1")  # well inside the 90-day TTL
    assert len(provider.calls) == 2
    assert fresh.frame["label"].tolist() == ["strain S1 v2"]
    before = store.query("strain_info", "S1", as_of=(T0 + timedelta(days=1, hours=1)).date())
    assert before.frame["label"].tolist() == ["strain S1"]
    assert len(store.raw_responses("strain_info", "fake")) == 2  # nothing was deleted


async def test_expire_only_refetches_the_named_entities(make_store: MakeStore, fake: FakeAssayProvider) -> None:
    store = make_store()
    await store.get("strain_info", "S1")
    await store.get("strain_info", "S2")
    store.expire("strain_info", "fake", ["S1"])
    await store.get("strain_info", "S1")
    await store.get("strain_info", "S2")
    assert [c[0].entity for c in fake.calls] == ["S1", "S2", "S1"]


async def test_expire_counts_and_skips_unknown_entities(make_store: MakeStore) -> None:
    store = make_store()
    await store.get("strain_info", "S1")
    assert store.expire("strain_info", "fake", ["S1", "NOPE"]) == 1
    assert store.expire("strain_info", "fake", ["NOPE"]) == 0


def test_expire_rejects_date_axis_and_unknown_names(make_store: MakeStore) -> None:
    store = make_store()
    with pytest.raises(ValueError, match="snapshot"):
        store.expire("assays", "fake", ["S1"])
    with pytest.raises(ValueError, match="dataset"):
        store.expire("nope", "fake", ["S1"])
    with pytest.raises(ValueError, match="provider"):
        store.expire("strain_info", "nope", ["S1"])


async def test_expired_cached_empty_is_refetched(make_store: MakeStore, fake: FakeAssayProvider) -> None:
    store = make_store()
    fake.unknown = {"S1"}
    assert (await store.get("strain_info", "S1")).frame.empty
    await store.get("strain_info", "S1")
    assert len(fake.calls) == 1  # the empty answer is cached
    fake.unknown = set()
    assert store.expire("strain_info", "fake", ["S1"]) == 1
    assert (await store.get("strain_info", "S1")).frame["label"].tolist() == ["strain S1"]
    assert len(fake.calls) == 2


async def test_expire_is_logged(make_store: MakeStore, clock: FakeClock) -> None:
    store = make_store()
    await store.get("strain_info", "S1")
    store.expire("strain_info", "fake", ["S1", "NOPE"])
    [record] = store.expirations()
    assert (record.dataset, record.provider, record.expired, record.unknown) == (
        "strain_info", "fake", 1, ("NOPE",),
    )
    assert record.at == clock.now()


# -- renormalise --retract (documentation/design/core/source-store.md, Source store: the append-only exception) --


class DroppingProvider(FakeAssayProvider):
    """A normaliser that stops producing `drop_days` (a fixed rule that now calls them non-data)."""

    def __init__(self, name: str = "fake") -> None:
        super().__init__(name)
        self.drop_days: set[date] = set()

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = super().normalise(dataset, raw, payload)
        if dataset.name == ASSAYS.name:
            frame = pd.DataFrame(frame.loc[~frame["day"].dt.date.isin(self.drop_days)])
        return frame


def stored_days(store: AnyStore, entity: str) -> list[int]:
    rows = db_rows(
        store, 'SELECT day FROM "facts_assays" WHERE entity = ? ORDER BY day, version_seq', entity
    )
    return [r[0].day for r in rows]


async def seeded_dropping(
    make_store: MakeStore, clock: FakeClock, **kwargs: Any
) -> tuple[AnyStore, DroppingProvider]:
    """A store holding S1 and S2 for days 1-5, then a normaliser that drops day 3 and a new version."""
    provider = DroppingProvider()
    store = make_store(assays=[provider], **kwargs)
    await get(store, "S1", 1, 5)
    await get(store, "S2", 1, 5)
    clock.advance(86400)
    provider.drop_days, provider.normaliser_version_value = {day(3)}, "2"
    return store, provider


async def test_renormalise_retract_deletes_unproduced_keys(make_store: MakeStore, clock: FakeClock) -> None:
    store, _ = await seeded_dropping(make_store, clock)
    store.renormalise("assays", "fake", retract=True)
    assert stored_days(store, "S1") == stored_days(store, "S2") == [1, 2, 4, 5]
    assert days_of(store.query("assays", "S1", march(1, 5))) == [1, 2, 4, 5]
    assert store.coverage("assays", "S1", "fake").intervals == (march(1, 5),)  # coverage unchanged


async def test_renormalise_retract_deletes_every_version(
    make_store: MakeStore, fake: FakeAssayProvider, clock: FakeClock
) -> None:
    provider = DroppingProvider()
    store = make_store(assays=[provider])
    await get(store, "S1", 1, 3)
    provider.drop_days = {day(2)}
    provider.normaliser_version_value = "2"
    assert store.renormalise("assays", "fake") == 0
    clone_assay_version(store, 2)  # a second stored version of day 2 (as a restatement would leave)
    assert stored_days(store, "S1").count(2) == 2
    store.renormalise("assays", "fake", retract=True)
    assert stored_days(store, "S1") == [1, 3]
    (record,) = store.renormalisations()[-1:]
    assert record.rows_retracted == 2


async def test_renormalise_without_retract_keeps_unproduced_keys(
    make_store: MakeStore, clock: FakeClock
) -> None:
    store, _ = await seeded_dropping(make_store, clock)
    store.renormalise("assays", "fake")
    assert stored_days(store, "S1") == [1, 2, 3, 4, 5]
    assert store.renormalisations()[-1].rows_retracted == 0


async def test_renormalise_retract_logs_count(make_store: MakeStore, clock: FakeClock) -> None:
    store, _ = await seeded_dropping(make_store, clock)
    written = store.renormalise("assays", "fake", retract=True)
    (record,) = store.renormalisations()
    assert (record.rows_retracted, record.rows_written) == (2, written)  # day 3 of S1 and of S2


async def test_renormalise_retract_keeps_group_without_raw(make_store: MakeStore, clock: FakeClock) -> None:
    store, _ = await seeded_dropping(make_store, clock)
    db_rows(store, "DELETE FROM raw_responses WHERE entity = 'S2'")
    store.renormalise("assays", "fake", retract=True)
    assert stored_days(store, "S1") == [1, 2, 4, 5]
    assert stored_days(store, "S2") == [1, 2, 3, 4, 5]


async def test_renormalise_retract_is_atomic(
    make_store: MakeStore, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, provider = await seeded_dropping(make_store, clock)
    original = provider.normalise

    def failing(dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        if raw.entity == "S2":
            raise ValueError("boom")
        return original(dataset, raw, payload)

    monkeypatch.setattr(provider, "normalise", failing)
    with pytest.raises(ValueError, match="boom"):
        store.renormalise("assays", "fake", retract=True)
    assert stored_days(store, "S1") == [1, 2, 3, 4, 5]
    assert store.renormalisations() == []


async def test_renormalise_retract_missing_blob_deletes_nothing(
    make_store: MakeStore, clock: FakeClock, blobs: InMemoryBlobStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, _ = await seeded_dropping(make_store, clock)
    real_get = blobs.get

    def missing_for_s2(h: str) -> Any:
        if h == store.raw_responses("assays", "fake")[-1].payload_hash:
            raise KeyError(h)
        return real_get(h)

    monkeypatch.setattr(blobs, "get", missing_for_s2)
    with pytest.raises(KeyError):
        store.renormalise("assays", "fake", retract=True)
    assert stored_days(store, "S1") == [1, 2, 3, 4, 5]


async def test_renormalise_retract_respects_settled_cut(
    make_store: MakeStore, fake: FakeAssayProvider, clock: FakeClock
) -> None:
    """Rows after `settled_through` are never facts, so retract does not resurrect or protect them."""
    provider = DroppingProvider()
    provider.settled_through = day(3)
    store = make_store(assays=[provider])
    await get(store, "S1", 1, 5)
    assert stored_days(store, "S1") == [1, 2, 3]
    clone_assay_version(store, 3, as_day=5)  # a stray fact past the settled day (the normaliser would cut it)
    store.renormalise("assays", "fake", retract=True)
    assert stored_days(store, "S1") == [1, 2, 3]


async def test_renormalise_retract_when_normaliser_produces_nothing(
    make_store: MakeStore, clock: FakeClock
) -> None:
    """A group the normaliser now yields nothing for loses every key; other groups are untouched."""
    store, provider = await seeded_dropping(make_store, clock)
    provider.drop_days = {day(d) for d in range(1, 6)}
    original = provider.normalise

    def only_s1_empty(dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = original(dataset, raw, payload)
        return frame if raw.entity != "S2" else FakeAssayProvider.normalise(provider, dataset, raw, payload)

    provider.normalise = only_s1_empty  # type: ignore[method-assign]
    store.renormalise("assays", "fake", retract=True)
    assert stored_days(store, "S1") == []
    assert stored_days(store, "S2") == [1, 2, 3, 4, 5]
    assert store.coverage("assays", "S1", "fake").intervals == (march(1, 5),)
    assert store.renormalisations()[-1].rows_retracted == 5


async def test_revision_is_stable_across_fetches(make_store: MakeStore) -> None:
    store = make_store()
    before = store.revision(["assays", "strain_info"])
    await get(store, "S1")
    await store.ensure("assays", ["S2"], march(1, 3))
    await store.get("strain_info", "S1")
    assert store.revision(["assays", "strain_info"]) == before
    assert store.revision(["strain_info", "assays"]) == before  # order does not matter


async def test_revision_changes_after_renormalise_retract_and_expire(make_store: MakeStore) -> None:
    store = make_store()
    await get(store, "S1")
    await store.get("strain_info", "S1")
    seen = {store.revision(["assays"])}
    store.renormalise("assays", "fake")
    seen.add(store.revision(["assays"]))
    store.renormalise("assays", "fake", retract=True)
    seen.add(store.revision(["assays"]))
    assert len(seen) == 3
    info = store.revision(["strain_info"])
    assert store.expire("strain_info", "fake", ["S1"]) == 1
    assert store.revision(["strain_info"]) != info
    store.expire("strain_info", "fake", ["NOPE"])  # a call that expires nothing is still logged
    assert len(store.expirations()) == 2


async def test_revision_is_per_dataset(make_store: MakeStore) -> None:
    store = make_store()
    await get(store, "S1")
    assays, info = store.revision(["assays"]), store.revision(["strain_info"])
    store.renormalise("assays", "fake")
    assert store.revision(["assays"]) != assays
    assert store.revision(["strain_info"]) == info
    both = store.revision(["assays", "strain_info"])
    store.expire("strain_info", "fake", ["S1"])
    assert store.revision(["assays", "strain_info"]) != both


def test_revision_unknown_dataset_raises(make_store: MakeStore) -> None:
    with pytest.raises(ValueError, match="unknown dataset"):
        make_store().revision(["assays", "typo"])
