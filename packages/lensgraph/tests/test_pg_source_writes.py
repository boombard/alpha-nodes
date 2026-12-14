"""`PostgresSourceStore` write side: COPY staging, ON CONFLICT coverage, locking, rollback.

The behaviour shared with `DuckDBSourceStore` is covered by `test_source_store.py` (parametrized);
this file holds what only the Postgres store does.
"""

import asyncio
import contextlib
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd
import pandera.pandas as pa
import pytest
from lensgraph.db.engine import make_engine
from lensgraph.sources import (
    Dataset,
    DateInterval,
    FakeClock,
    FetchOutcome,
    ProviderCapabilities,
    RateLimitPolicy,
    RawResponse,
    SourceUnavailable,
    WorkItem,
)
from lensgraph.sources.pg_store import PostgresSourceStore
from lensgraph.store.memory import InMemoryBlobStore
from pandera.typing import Series
from sqlalchemy import Engine, event, text
from toy.sources_catalog import ASSAYS, STRAIN_INFO, FakeAssayProvider

T0 = datetime(2026, 3, 10, 12, tzinfo=UTC)
WINDOW = DateInterval(start=date(2026, 3, 1), end=date(2026, 3, 3))


class MixedSchema(pa.DataFrameModel):
    """One column of each SQL type the facts tables use, nullable where a provider may omit it."""

    n: Series[int]
    ts: Series[pd.DatetimeTZDtype] = pa.Field(dtype_kwargs={"tz": "UTC"}, nullable=True)
    val: Series[float] = pa.Field(nullable=True)
    note: Series[str] = pa.Field(nullable=True)
    flag: Series[bool]


MIXED = Dataset(
    name="mixed",
    frame_schema=MixedSchema,
    key_columns=("n",),
    axis="none",
    ttl=timedelta(days=1),
    empty_ttl=timedelta(days=1),
)
TRICKY_NOTE = 'tab\t back\\slash, "quote" new\nline é'


class MixedProvider:
    """Serves three rows with a NULL float, NULL string and NaT, string escapes and list labels."""

    name = "mixed_provider"
    library_version = "1"
    capabilities = ProviderCapabilities(
        datasets=frozenset({"mixed"}), max_batch=1, rate_limit=RateLimitPolicy()
    )

    def normaliser_version(self, dataset: str) -> str:
        return "1"

    def fetch(self, dataset: Dataset, items: list[WorkItem]) -> list[FetchOutcome]:
        return [FetchOutcome(item=i, kind="ok", payload=pd.DataFrame({"x": [1]})) for i in items]

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        stamp = pd.Timestamp("2026-03-01 08:30", tz="Europe/Paris")
        return pd.DataFrame(
            {
                "n": [1, 2, 3],
                "ts": pd.Series([stamp, pd.NaT, stamp + pd.Timedelta(days=1)]).dt.tz_convert("UTC"),
                "val": [1.5, np.nan, 3.5],
                "note": ["a", None, TRICKY_NOTE],
                "flag": [True, False, True],
                "repairs": [["r1", "r2"], [], ["r3"]],
                "quality": ["ok", "ok", "suspect"],
                "quality_reasons": [[], [], ["odd"]],
            }
        )


def rendezvous(store: PostgresSourceStore, method: str, barrier: threading.Barrier, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make `store.<method>` wait at `barrier` once it has run, i.e. inside the persist transaction.

    With the advisory lock the other store is blocked outside and never arrives, so the wait times out
    (tolerated); without it both are inside at once and the barrier releases them together.
    """
    real = getattr(store, method)
    arrived: list[bool] = []

    def wrapped(*args: Any, **kwargs: Any) -> Any:
        result = real(*args, **kwargs)
        if not arrived:
            arrived.append(True)
            with contextlib.suppress(threading.BrokenBarrierError):
                # on the pass path the store holding the lock always waits out this full timeout: the blocked store never arrives
                barrier.wait(timeout=0.3)
        return result

    monkeypatch.setattr(store, method, wrapped)


def run_in_threads(calls: list[Callable[[], Any]]) -> list[BaseException]:
    """Run each call in its own thread, wait for all and return the exceptions they raised."""
    errors: list[BaseException] = []

    def guarded(call: Callable[[], Any]) -> None:
        try:
            call()
        except BaseException as exc:  # noqa: BLE001 - returned to the test
            errors.append(exc)

    threads = [threading.Thread(target=guarded, args=(c,)) for c in calls]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    return errors


class UnconvertibleProvider(FakeAssayProvider):
    """Returns a value Postgres cannot store in the canonical float column."""

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = super().normalise(dataset, raw, payload)
        frame["od600"] = frame["od600"].astype(object)
        frame.loc[frame.index[-1], "od600"] = "not a number"
        return frame


@pytest.fixture
def engine(pg_dsn: str) -> Iterator[Engine]:
    engine = make_engine(pg_dsn)
    yield engine
    engine.dispose()


@pytest.fixture
def make_store(engine: Engine) -> Iterator[Callable[..., PostgresSourceStore]]:
    """Factory for stores on the test database; every store it makes is closed at teardown."""
    stores: list[PostgresSourceStore] = []

    def make(provider: Any = None, **kwargs: Any) -> PostgresSourceStore:
        provider = provider or FakeAssayProvider()
        datasets = {d.name: d for d in (ASSAYS, STRAIN_INFO, MIXED)}
        chains = {ASSAYS.name: [provider], STRAIN_INFO.name: [provider], "mixed": [MixedProvider()]}
        store = PostgresSourceStore(
            engine, InMemoryBlobStore(), datasets, chains, clock=FakeClock(T0), **kwargs
        )
        stores.append(store)
        return store

    yield make
    for store in stores:
        store.close()


def count(engine: Engine, table: str) -> int:
    with engine.connect() as con:
        return con.execute(text(f'SELECT count(*) FROM "{table}"')).scalar_one()


def test_concurrent_stores_same_entity_no_duplicate_versions(
    engine: Engine, make_store: Callable[..., PostgresSourceStore], monkeypatch: pytest.MonkeyPatch
) -> None:
    barrier = threading.Barrier(2)
    stores = [make_store(), make_store()]
    for store in stores:  # both transactions are open and past their first step before either appends
        rendezvous(store, "_append_versions", barrier, monkeypatch)
    errors = run_in_threads([lambda s=s: asyncio.run(s.ensure("assays", ["S1"], WINDOW)) for s in stores])
    assert not errors
    assert count(engine, "facts_assays") == 3  # one version per day, not two
    assert count(engine, "coverage") == 1
    assert len(stores[0].query("assays", "S1", WINDOW).frame) == 3


async def test_overlapping_expire_calls_in_reversed_order_both_complete(
    make_store: Callable[..., PostgresSourceStore], monkeypatch: pytest.MonkeyPatch
) -> None:
    barrier = threading.Barrier(2)
    stores = [make_store(), make_store()]
    for entity in ("A", "B"):
        await stores[0].get("strain_info", entity)
    for store in stores:  # each holds its first lock before trying the second: a cycle unless locks are ordered
        rendezvous(store, "_lock", barrier, monkeypatch)
    orders = (["A", "B"], ["B", "A"])
    errors = run_in_threads([lambda s=s, o=o: s.expire("strain_info", "fake", o) for s, o in zip(stores, orders)])
    assert not errors
    assert [r.expired for r in stores[0].expirations()] == [2, 2]


async def test_second_store_sees_first_stores_facts_without_reopen(
    make_store: Callable[..., PostgresSourceStore],
) -> None:
    first_provider, second_provider = FakeAssayProvider(), FakeAssayProvider()
    first, second = make_store(first_provider), make_store(second_provider)
    assert second.query("assays", "S1", WINDOW).empty
    await first.get("assays", "S1", WINDOW)
    assert len(second.query("assays", "S1", WINDOW).frame) == 3
    assert (await second.get("assays", "S1", WINDOW)).provider == "fake"
    assert second_provider.calls == []  # served from what the first store wrote


async def test_copy_staging_handles_nulls_lists_and_tz(
    make_store: Callable[..., PostgresSourceStore],
) -> None:
    store = make_store()
    frame = (await store.get("mixed", "E")).frame
    assert frame["n"].tolist() == [1, 2, 3]
    assert frame["ts"].tolist()[0] == pd.Timestamp("2026-03-01 07:30", tz="UTC")
    assert pd.isna(frame["ts"].iloc[1])
    assert frame["val"].iloc[0] == 1.5 and pd.isna(frame["val"].iloc[1])
    assert (
        frame["note"].iloc[0] == "a"
        and pd.isna(frame["note"].iloc[1])
        and frame["note"].iloc[2] == TRICKY_NOTE
    )
    assert frame["flag"].tolist() == [True, False, True]
    assert frame["repairs"].tolist() == [["r1", "r2"], [], ["r3"]]
    assert frame["quality_reasons"].tolist() == [[], [], ["odd"]]
    assert (
        store.renormalise("mixed", "mixed_provider") == 0
    )  # nulls compare equal to nulls: no new versions


async def test_persist_rolls_back_on_normalise_error(
    engine: Engine, make_store: Callable[..., PostgresSourceStore]
) -> None:
    store = make_store(UnconvertibleProvider())
    with pytest.raises(SourceUnavailable, match="normalise:"):
        await store.get("assays", "S1", WINDOW)
    assert (
        count(engine, "facts_assays")
        == count(engine, "raw_responses")
        == count(engine, "coverage")
        == 0
    )
    assert [a.kind for a in store.attempts("assays", "S1")] == [
        "error"
    ]  # logged on its own, after the rollback


async def test_writes_stage_with_temp_table_and_upsert_coverage(
    engine: Engine, make_store: Callable[..., PostgresSourceStore]
) -> None:
    statements: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def capture(_c: Any, _cur: Any, statement: str, *_a: Any) -> None:
        statements.append(statement)

    store = make_store()
    await store.get("assays", "S1", WINDOW)
    await store.get("assays", "S1", DateInterval(start=WINDOW.start, end=date(2026, 3, 5)))
    joined = "\n".join(statements)
    assert "CREATE TEMP TABLE" in joined and "ON COMMIT DROP" in joined
    assert "ON CONFLICT (dataset, entity, provider, params) DO UPDATE" in joined
    assert count(engine, "coverage") == 1  # the second write replaced the row
    assert store.coverage("assays", "S1", "fake").covers(
        DateInterval(start=WINDOW.start, end=date(2026, 3, 5))
    )
