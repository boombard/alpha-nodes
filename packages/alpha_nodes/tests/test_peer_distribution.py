"""`peer_distribution` shared node (TASK-168): groups, values, equal-weight index, memo salt."""

import asyncio
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.datasets import FX, LISTINGS, PRICES, PROFILE
from alpha_nodes.nodes.peers import GROUPINGS, PeerDistributionNode, screen_label
from alpha_nodes.peers import PEER_FIELDS, POOL_KEY, PeerDistribution
from alpha_nodes.price_fields import field_value
from alpha_nodes.registry import build_registry
from alpha_nodes.series import total_return
from alpha_nodes.universe import ListingScreen
from lensgraph.campaign.models import PopulationSnapshot
from lensgraph.hashing import memo_key
from lensgraph.node import NodeContext
from lensgraph.sources import FakeClock, PostgresSourceStore, SourceUnavailable
from lensgraph.sources.models import DateInterval
from lensgraph.store.memory import InMemoryBlobStore, InMemoryRunIndex
from lensgraph.types import CandidateRef
from pg_fixtures import open_source_store
from pydantic import Field, ValidationError

from .evaluation.conftest import PriceFeed

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def prices(dates: pd.DatetimeIndex, closes: Sequence[float] | np.ndarray) -> pd.DataFrame:
    """A canonical prices frame (no dividends) on `dates`."""
    return pd.DataFrame(
        {"date": dates, "close": list(closes), "dividends": 0.0, "currency": "GBP", "quality": "ok"}
    )


def walk(n: int, seed: int, end: str = "2026-11-27") -> pd.DataFrame:
    """`n` business days ending at `end`, a seeded random walk."""
    days = pd.bdate_range(end=end, periods=n)
    rng = np.random.default_rng(seed)
    return prices(days, 100.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n))))


class FakeSlice:
    """The `.frame` carrier of a store read."""

    def __init__(self, frame: pd.DataFrame) -> None:
        self.frame = frame


class FakeStore:
    """In-memory source store: serves `frames`, records `ensure` calls, fails the symbols in `broken`.

    A chunk containing a broken symbol raises `SourceUnavailable`, so the node must retry per symbol.
    """

    def __init__(self, frames: dict[str, pd.DataFrame]) -> None:
        self.frames, self.broken = frames, set[str]()
        self.clock = FakeClock(NOW)
        self.ensured: list[list[str]] = []
        self.revisions: dict[str, int] = {}
        self.queries: list[tuple[str, DateInterval | None, date | None]] = []

    async def ensure(
        self, dataset: str, entities: Sequence[str], interval: DateInterval | None = None
    ) -> None:
        self.ensured.append(list(entities))
        bad = [e for e in entities if e in self.broken]
        if bad:
            raise SourceUnavailable(f"boom {bad[0]}")

    def revision(self, datasets: Sequence[str]) -> str:
        return repr(sorted((d, self.revisions.get(d, 0)) for d in datasets))

    def query(
        self,
        dataset: str,
        entity: str,
        interval: DateInterval | None = None,
        *,
        as_of: date | None = None,
    ) -> FakeSlice:
        assert dataset == "prices"
        self.queries.append((entity, interval, as_of))
        frame = self.frames.get(entity, prices(pd.DatetimeIndex([]), []))
        return FakeSlice(frame)


class StubScreen(ListingScreen):
    """A `ListingScreen` whose snapshot is a fixed member list (symbol -> listing country)."""

    members: dict[str, str] = Field(default_factory=dict)

    async def snapshot(self, services: Any) -> PopulationSnapshot:
        return PopulationSnapshot(
            members=[
                CandidateRef(id=s, attrs={"listing_country": c})
                for s, c in sorted(self.members.items())
            ]
        )


def screen(members: dict[str, str]) -> StubScreen:
    return StubScreen(countries=["GB", "DE"], min_mcap_usd=1e8, min_adv_usd=1e5, members=members)


@pytest.fixture
def store() -> FakeStore:
    """Three symbols with 800 bars each (GB: AAA, BBB; DE: CCC)."""
    return FakeStore({s: walk(800, i) for i, s in enumerate(["AAA", "BBB", "CCC"])})


async def run_node(
    store: FakeStore, members: dict[str, str], as_of: date | None = None, **params: Any
) -> PeerDistribution:
    node = PeerDistributionNode(screen=screen(members), **params)
    ctx = NodeContext(run_id="r", candidate=None, as_of=as_of, services={"sources": store})
    return await node.run(ctx)


MEMBERS = {"AAA": "GB", "BBB": "GB", "CCC": "DE"}


async def test_groups_by_listing_country_and_pool(store: FakeStore) -> None:
    dist = await run_node(store, {"BBB": "GB", "CCC": "DE", "AAA": "GB"})
    assert set(dist.groups) == {"GB", "DE", POOL_KEY}
    assert dist.groups["GB"].symbols == ["AAA", "BBB"]
    assert dist.groups["DE"].symbols == ["CCC"]
    assert dist.groups[POOL_KEY].symbols == ["AAA", "BBB", "CCC"]
    assert dist.fields == list(PEER_FIELDS) and dist.grouping == "listing_country"
    pool, gb = dist.groups[POOL_KEY], dist.groups["GB"]
    for f in PEER_FIELDS:  # values aligned with the symbols, whichever group holds them
        assert gb.values[f] == pool.values[f][:2]
    assert dist.effective_date == date(2026, 11, 30)


async def test_values_equal_field_value(store: FakeStore) -> None:
    dist = await run_node(store, MEMBERS)
    pool = dist.groups[POOL_KEY]
    for i, symbol in enumerate(pool.symbols):
        tr = total_return(store.frames[symbol])
        for f in PEER_FIELDS:
            assert pool.values[f][i] == field_value(f, tr)
    assert pool.values["mom_12_1"][0] is not None


async def test_short_history_is_none_not_dropped(store: FakeStore) -> None:
    store.frames["SHORT"] = walk(100, 9)
    dist = await run_node(store, {**MEMBERS, "SHORT": "GB"})
    gb = dist.groups["GB"]
    assert "SHORT" in gb.symbols
    i = gb.symbols.index("SHORT")
    long_fields = (
        "mom_12_1",
        "mom_6_1",
        "season_1y",
        "vol_252",
        "max_dd_756",
    )  # need more than 100 bars
    assert all(gb.values[f][i] is None for f in long_fields)
    assert gb.values["rev_1m"][i] is not None  # its 22-bar window fits
    assert gb.values["mom_12_1"][gb.symbols.index("AAA")] is not None


async def test_fetch_failure_is_excluded_with_reason(store: FakeStore) -> None:
    store.broken.add("BBB")
    store.frames["EMPTY"] = prices(pd.DatetimeIndex([]), [])
    dist = await run_node(store, {**MEMBERS, "EMPTY": "DE"})
    assert dist.excluded["BBB"].startswith("fetch error: ")
    assert dist.excluded["EMPTY"] == "no prices"
    assert dist.groups["GB"].symbols == ["AAA"]
    assert dist.groups["DE"].symbols == ["CCC"]
    assert ["BBB"] in store.ensured  # the failing chunk was retried per symbol


async def test_prices_are_ensured_in_chunks_and_read_as_of(store: FakeStore) -> None:
    members = {f"S{i:03d}": "GB" for i in range(120)}
    store.frames.update({s: walk(30, i) for i, s in enumerate(members)})
    as_of = date(2026, 6, 30)
    await run_node(store, members, as_of=as_of, lookback_days=1500)
    assert [len(c) for c in store.ensured] == [50, 50, 20]
    _entity, interval, seen_as_of = store.queries[0]
    assert interval == DateInterval(start=as_of - timedelta(days=1500), end=as_of)
    assert seen_as_of == as_of


async def test_equal_weight_index(store: FakeStore) -> None:
    days = pd.bdate_range("2026-01-05", periods=4)
    store.frames["AAA"] = prices(days, [100, 110, 121, 133.1])
    store.frames["BBB"] = prices(
        days[1:], [50, 55, 44]
    )  # listed on the second day: joins from its second bar
    dist = await run_node(store, {"AAA": "GB", "BBB": "GB"}, fields=("mom_12_1",))
    gb = dist.groups["GB"]
    assert gb.index_dates == [d.date() for d in days]
    # day2: AAA +10% only; day3: mean(+10%, +10%); day4: mean(+10%, -20%) = -5%
    expected = [1.0, 1.1, 1.1 * 1.1, 1.1 * 1.1 * 0.95]
    np.testing.assert_allclose(gb.index_levels, expected)
    assert gb.index_counts == [1, 2, 2, 2]  # members with a bar on each date


async def test_subset_of_fields_and_no_index(store: FakeStore) -> None:
    dist = await run_node(store, MEMBERS, fields=("mom_6_1", "vol_252"), with_index=False)
    assert dist.fields == ["mom_6_1", "vol_252"]
    for g in dist.groups.values():
        assert set(g.values) == {"mom_6_1", "vol_252"}
        assert g.index_dates == [] and g.index_levels == []


def test_memo_salt_changes_with_effective_date(store: FakeStore) -> None:
    node = PeerDistributionNode(screen=screen(MEMBERS))
    services = {"sources": store}
    before = node.memo_salt(services)
    assert before == node.memo_salt(services)
    store.clock.advance(86400)
    assert node.memo_salt(services) != before


def test_memo_salt_carries_screen_and_params(store: FakeStore) -> None:
    services = {"sources": store}
    base = PeerDistributionNode(screen=screen(MEMBERS)).memo_salt(services)
    other_screen = PeerDistributionNode(
        screen=StubScreen(countries=["GB"], min_mcap_usd=5e8, min_adv_usd=1e5, members=MEMBERS)
    )
    variants: list[Callable[[], PeerDistributionNode]] = [
        lambda: other_screen,
        lambda: PeerDistributionNode(screen=screen(MEMBERS), fields=("mom_12_1",)),
        lambda: PeerDistributionNode(screen=screen(MEMBERS), with_index=False),
    ]
    assert len({v().memo_salt(services) for v in variants} | {base}) == 4
    assert "2026-11-30" in base


def test_screen_label_mentions_top_n() -> None:
    plain = StubScreen(countries=["GB", "US"], min_mcap_usd=1e8, min_adv_usd=1e5)
    cut = plain.model_copy(update={"top_n_by_mcap": {"US": 500, "GB": 50}})
    assert "top_n_by_mcap" not in screen_label(plain)
    assert "top_n_by_mcap=GB:50,US:500" in screen_label(cut)


def test_empty_top_n_keeps_the_memo_salt_and_a_set_one_changes_it(store: FakeStore) -> None:
    """Existing peer memo keys stay valid: an empty `top_n_by_mcap` is not part of the salted dump."""
    services = {"sources": store}
    plain = screen(MEMBERS)
    explicit_empty = plain.model_copy(update={"top_n_by_mcap": {}})
    cut = plain.model_copy(update={"top_n_by_mcap": {"GB": 5}})
    assert "top_n_by_mcap" not in plain.model_dump(mode="json")
    salt = PeerDistributionNode(screen=plain).memo_salt(services)
    assert PeerDistributionNode(screen=explicit_empty).memo_salt(services) == salt
    assert "top_n_by_mcap" not in salt
    assert PeerDistributionNode(screen=cut).memo_salt(services) != salt


def test_screen_required() -> None:
    with pytest.raises(ValidationError):
        PeerDistributionNode()  # type: ignore[call-arg]


def test_unknown_grouping_rejected() -> None:
    with pytest.raises(ValidationError):
        PeerDistributionNode(screen=screen(MEMBERS), grouping="sector")  # type: ignore[arg-type]
    assert GROUPINGS["listing_country"]({"listing_country": "GB"}) == "GB"


def test_node_is_registered_shared_and_memoized() -> None:
    node_cls = cast(Any, build_registry()).get("peer_distribution")
    assert node_cls is PeerDistributionNode
    assert PeerDistributionNode.scope == "shared" and PeerDistributionNode.memoize


def test_memo_salt_differs_offline(store: FakeStore) -> None:
    """An offline run's distribution (peers it could not fetch excluded) is not reused by an online run."""
    node = PeerDistributionNode(screen=screen(MEMBERS))
    online = node.memo_salt({"sources": store})
    store.offline = True  # type: ignore[attr-defined]
    assert node.memo_salt({"sources": store}) != online


def test_memo_salt_follows_prices_revision(store: FakeStore) -> None:
    """A renormalise of `prices` changes the salt; an ordinary fetch or another dataset does not."""
    node = PeerDistributionNode(screen=screen(MEMBERS))
    services = {"sources": store}
    salt = node.memo_salt(services)
    asyncio.run(store.ensure("prices", ["AAA"]))
    store.revisions["fundamentals"] = 1
    assert node.memo_salt(services) == salt
    for dataset in ("prices", "listings", "fx", "profile"):
        store.revisions[dataset] = 1
        assert node.memo_salt(services) != salt
        salt = node.memo_salt(services)


def test_memo_salt_without_a_store_has_no_revision() -> None:
    assert "store_revision" not in PeerDistributionNode(screen=screen(MEMBERS)).memo_salt({})


@pytest.fixture
def real_store(tmp_path: Path, pg_dsn) -> Iterator[PostgresSourceStore]:
    """A real `PostgresSourceStore` serving `prices` from the evaluation tests' fake feed (today 2026-11-30)."""
    feed = PriceFeed({"AAA.L": date(2025, 1, 2), "BBB.L": date(2025, 6, 2)}, NOW.date())
    store = open_source_store(
        pg_dsn,
        InMemoryBlobStore(),
        {"listings": LISTINGS, "profile": PROFILE, "fx": FX, "prices": PRICES},
        {d: [feed] for d in ("listings", "profile", "fx", "prices")},
        clock=FakeClock(NOW),
    )
    yield store
    store.close()


def test_renormalised_prices_are_not_a_same_day_memo_hit(real_store: PostgresSourceStore) -> None:
    """The TASK-191 incident: memoize, renormalise the source facts, same day: the second run misses the cache."""
    node = PeerDistributionNode(screen=screen({"AAA.L": "GB", "BBB.L": "GB"}))
    ctx = NodeContext(run_id="r", candidate=None, as_of=None, services={"sources": real_store})
    index = InMemoryRunIndex()

    def key() -> str:
        return memo_key(node, {}, None, node.memo_salt(ctx.services))

    first = key()
    asyncio.run(node.run(ctx))
    index.save_memo(first, "out")
    assert index.lookup_memo(key()) == "out"  # ordinary fetches by the run did not change the key
    real_store.renormalise("prices", "pricefeed")
    assert index.lookup_memo(key()) is None


@pytest.mark.parametrize("dataset", ["listings", "fx"])
def test_screen_dataset_renormalise_or_expire_misses_the_memo(
    real_store: PostgresSourceStore, dataset: str
) -> None:
    """A renormalise or expire of a dataset the screen snapshot reads changes the salt on a real store."""
    node = PeerDistributionNode(screen=screen({"AAA.L": "GB"}))
    services = {"sources": real_store}
    salt = node.memo_salt(services)
    real_store.renormalise(dataset, "pricefeed")
    renormalised = node.memo_salt(services)
    assert renormalised != salt
    if dataset == "listings":  # a snapshot dataset; `fx` is date-axis and cannot expire
        real_store.expire(dataset, "pricefeed", ["AT"])
        assert node.memo_salt(services) != renormalised
