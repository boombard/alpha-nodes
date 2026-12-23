"""`fundamental_peer_distribution` shared node (TASK-182): sector-within-region groups, parity with the candidate's calc nodes."""

import asyncio
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.nodes import peers
from alpha_nodes.nodes.fundamental_calcs import (
    AnnualFundamentals,
    BalanceSheet,
    CapitalReturns,
    CashGeneration,
    FundamentalTrend,
    Profitability,
)
from alpha_nodes.nodes.fundamental_peers import FundamentalPeerDistributionNode
from alpha_nodes.nodes.valuation_calcs import Valuation
from alpha_nodes.peers import (
    FUNDAMENTAL_FIELD_SOURCES,
    FUNDAMENTAL_PEER_FIELDS,
    MAX_PEER_PERIOD_AGE_MONTHS,
    PERIOD_AGE_FIELD,
    SECTOR_REGION_GROUPING,
    PeerDistribution,
)
from alpha_nodes.registry import build_registry
from alpha_nodes.universe import ListingScreen
from lensgraph.campaign.models import PopulationSnapshot
from lensgraph.graph import build_plan
from lensgraph.node import NodeContext
from lensgraph.sources import FakeClock, SourceUnavailable
from lensgraph.sources.models import DateInterval
from lensgraph.types import CandidateRef
from pydantic import Field, ValidationError

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
TODAY = NOW.date()
Rows = Callable[..., pd.DataFrame]
Members = Mapping[str, tuple[str, str | None]]
FX = pd.DataFrame(
    {
        "entity": ["GBP", "GBP"],
        "date": pd.to_datetime(["2026-01-02", "2026-11-27"]),
        "usd_per_unit": [1.2, 1.3],
    }
)
NO_FX = pd.DataFrame({"entity": [], "date": pd.to_datetime([]), "usd_per_unit": []})


def prices(currency: str = "USD", seed: int = 0, n: int = 40) -> pd.DataFrame:
    """`n` business days of prices ending 2026-11-27."""
    days = pd.bdate_range(end="2026-11-27", periods=n)
    rng = np.random.default_rng(seed)
    close = 20.0 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    return pd.DataFrame({"date": days, "close": close, "currency": currency})


def filings(
    rows: Rows, last: str = "2025-12-31", scale: float = 1.0, currency: str = "USD"
) -> pd.DataFrame:
    """Five annual periods ending at `last`, growing with `scale`."""
    end = cast(pd.Timestamp, pd.Timestamp(last))
    items = []
    for i in range(5):
        k = (1 + 0.1 * i) * scale
        items.append(
            {
                "period_end": (end - pd.DateOffset(years=4 - i)).strftime("%Y-%m-%d"),
                "currency": currency,
                "revenue": 1000 * k,
                "gross_profit": 400 * k,
                "operating_income": 150 * k,
                "net_income": 100 * k,
                "depreciation_amortization": 40 * k,
                "operating_cash_flow": 180 * k,
                "capex": 50 * k,
                "total_debt": 300.0,
                "cash": 80.0,
                "total_equity": 900 * k,
                "common_equity": 900 * k,
                "total_assets": 2000 * k,
                "total_liabilities": 1100 * k,
                "shares_outstanding": 50.0,
                "shares_diluted": 50.0,
            }
        )
    return rows(*items)


class FakeSlice:
    """The `.frame` carrier of a store read."""

    def __init__(self, frame: pd.DataFrame) -> None:
        self.frame = frame


class FakeStore:
    """In-memory source store with `profile`, `fundamentals` and `prices` frames per symbol.

    A chunk holding a symbol in `broken` raises `SourceUnavailable`, so the node must retry per symbol.
    """

    def __init__(self) -> None:
        self.frames: dict[str, dict[str, pd.DataFrame]] = {
            "profile": {},
            "fundamentals": {},
            "prices": {},
        }
        self.broken = set[str]()
        self.clock = FakeClock(NOW)
        self.ensured: list[tuple[str, list[str], DateInterval | None]] = []
        self.revisions: dict[str, int] = {}

    def add(
        self, symbol: str, industry: str | None, fundamentals: pd.DataFrame, price: pd.DataFrame
    ) -> None:
        self.frames["profile"][symbol] = pd.DataFrame({"industry": [industry]})
        self.frames["fundamentals"][symbol] = fundamentals
        self.frames["prices"][symbol] = price

    async def ensure(
        self, dataset: str, entities: Sequence[str], interval: DateInterval | None = None
    ) -> None:
        self.ensured.append((dataset, list(entities), interval))
        if bad := [e for e in entities if e in self.broken]:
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
        include_rejected: bool = False,
    ) -> FakeSlice:
        return FakeSlice(self.frames[dataset][entity])


class StubScreen(ListingScreen):
    """A `ListingScreen` whose snapshot is a fixed member list: symbol -> (sector, un_region)."""

    members: Members = Field(default_factory=dict)

    async def snapshot(self, services: Any) -> PopulationSnapshot:
        return PopulationSnapshot(
            members=[
                CandidateRef(id=s, attrs={"sector": sec, "un_region": reg})
                for s, (sec, reg) in sorted(self.members.items())
            ]
        )


def screen(members: Members) -> StubScreen:
    return StubScreen(
        countries=["GB", "DE"], min_mcap_usd=1e8, min_adv_usd=1e5, members=dict(members)
    )


@pytest.fixture
def store(fundamentals_rows: Rows) -> FakeStore:
    """Four healthy USD members: two Industrials and two Utilities (scales differ so values differ)."""
    s = FakeStore()
    for i, sym in enumerate(["AAA", "BBB", "CCC", "DDD"]):
        s.add(sym, "Machinery", filings(fundamentals_rows, scale=1 + 0.2 * i), prices(seed=i))
    return s


async def run_node(
    store: FakeStore,
    members: Members,
    fx: pd.DataFrame = FX,
    as_of: date | None = None,
    **params: Any,
) -> PeerDistribution:
    node = FundamentalPeerDistributionNode(screen=screen(members), **params)
    ctx = NodeContext(run_id="r", candidate=None, as_of=as_of, services={"sources": store})
    return await node.run(ctx, fx)


EUROPE = {
    "AAA": ("Industrials", "Europe"),
    "BBB": ("Industrials", "Europe"),
    "CCC": ("Utilities", "Europe"),
    "DDD": ("Utilities", "Europe"),
}


async def test_groups_sector_within_un_region(store: FakeStore) -> None:
    dist = await run_node(store, EUROPE)
    assert set(dist.groups) == {
        "Industrials@Europe",
        "Utilities@Europe",
    }  # one region: no @screen, no pool
    assert dist.groups["Industrials@Europe"].symbols == ["AAA", "BBB"]
    assert dist.grouping == SECTOR_REGION_GROUPING
    assert all(
        g.index_dates == [] and g.index_levels == [] and g.index_counts == []
        for g in dist.groups.values()
    )


async def test_screen_wide_group_when_screen_spans_regions(store: FakeStore) -> None:
    dist = await run_node(
        store, {"AAA": ("Industrials", "Americas"), "BBB": ("Industrials", "Europe")}
    )
    assert set(dist.groups) == {"Industrials@Americas", "Industrials@Europe", "Industrials@screen"}
    assert dist.groups["Industrials@screen"].symbols == ["AAA", "BBB"]
    assert dist.groups["Industrials@Americas"].symbols == ["AAA"]


async def test_member_without_region_only_in_screen_group(store: FakeStore) -> None:
    dist = await run_node(
        store,
        {
            "AAA": ("Industrials", "Americas"),
            "BBB": ("Industrials", "Europe"),
            "CCC": ("Industrials", None),
        },
    )
    assert dist.groups["Industrials@screen"].symbols == ["AAA", "BBB", "CCC"]
    assert "CCC" not in dist.groups["Industrials@Europe"].symbols


async def test_values_equal_candidate_calc_outputs(store: FakeStore) -> None:
    """Parity: each stored value is the field the candidate path's calc nodes give on the same frames and day."""
    store.frames["fundamentals"]["BBB"] = store.frames["fundamentals"]["BBB"].copy()
    dist = await run_node(store, EUROPE)
    group = dist.groups["Industrials@Europe"]
    ctx = NodeContext(run_id="r", candidate=CandidateRef(id="BBB"), as_of=TODAY)
    nodes = {
        "profitability": Profitability(),
        "capital_returns": CapitalReturns(),
        "cash_generation": CashGeneration(),
        "fundamental_trend": FundamentalTrend(),
        "balance_sheet": BalanceSheet(),
    }
    for symbol in group.symbols:
        fundamentals = store.frames["fundamentals"][symbol]
        annual = AnnualFundamentals().run(ctx, fundamentals)
        results = {name: node.run(ctx, annual) for name, node in nodes.items()}
        results["valuation"] = Valuation().run(
            ctx, store.frames["prices"][symbol], fundamentals, FX
        )  # type: ignore[assignment]
        i = group.symbols.index(symbol)
        for field in FUNDAMENTAL_PEER_FIELDS:
            assert group.values[field][i] == getattr(
                results[FUNDAMENTAL_FIELD_SOURCES[field]], field
            )
    assert group.values["earnings_yield"][0] is not None and group.values["roe_mean"][0] is not None
    assert (
        group.values["roe_mean"][0] != group.values["roe_mean"][1]
        or group.values["op_margin_mean"][0] is not None
    )


async def test_financial_industry_excluded_with_reason(store: FakeStore) -> None:
    store.frames["profile"]["CCC"] = pd.DataFrame({"industry": ["Banks"]})
    dist = await run_node(store, EUROPE)
    assert dist.excluded["CCC"] == "financial industry: Banks"
    assert dist.groups["Utilities@Europe"].symbols == ["DDD"]


async def test_stale_peer_excluded(store: FakeStore, fundamentals_rows: Rows) -> None:
    store.frames["fundamentals"]["AAA"] = filings(fundamentals_rows, last="2025-04-30")  # 19 months
    store.frames["fundamentals"]["BBB"] = filings(fundamentals_rows, last="2025-06-30")  # 17 months
    dist = await run_node(store, EUROPE)
    assert dist.excluded["AAA"] == "latest period 2025-04-30 older than 18 months"
    assert "BBB" not in dist.excluded and "BBB" in dist.groups["Industrials@Europe"].symbols
    assert MAX_PEER_PERIOD_AGE_MONTHS == 18


async def test_no_fundamentals_excluded(store: FakeStore, fundamentals_rows: Rows) -> None:
    store.frames["fundamentals"]["AAA"] = fundamentals_rows()
    store.frames["fundamentals"]["BBB"] = filings(fundamentals_rows, last="2026-06-30").assign(
        filed_at=pd.Timestamp("2027-03-01")  # filed after the effective date: no period known
    )
    dist = await run_node(store, EUROPE)
    assert dist.excluded["AAA"] == "no fundamentals"
    assert dist.excluded["BBB"] == "no annual periods known"


async def test_fetch_failure_excluded_with_reason(store: FakeStore) -> None:
    store.broken.add("BBB")
    dist = await run_node(store, EUROPE)
    assert dist.excluded["BBB"].startswith("fetch error: ")
    assert dist.groups["Industrials@Europe"].symbols == ["AAA"]
    assert (
        "fundamentals",
        ["BBB"],
        None,
    ) in store.ensured  # the failing chunk was retried per symbol


async def test_calc_error_excluded_with_reason(
    store: FakeStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(self: Profitability, ctx: NodeContext, annual: pd.DataFrame) -> Any:
        raise ZeroDivisionError

    monkeypatch.setattr(Profitability, "run", boom)
    dist = await run_node(store, EUROPE)
    assert set(dist.excluded.values()) == {"calc error: ZeroDivisionError"} and not dist.groups


async def test_missing_fx_gives_none_yields_not_excluded(
    store: FakeStore, fundamentals_rows: Rows
) -> None:
    store.add(
        "GBP1", "Machinery", filings(fundamentals_rows, currency="EUR"), prices("GBP")
    )  # reported in EUR, priced in GBP
    dist = await run_node(store, {**EUROPE, "GBP1": ("Industrials", "Europe")}, fx=NO_FX)
    group = dist.groups["Industrials@Europe"]
    i = group.symbols.index("GBP1")
    assert (
        group.values["earnings_yield"][i] is None
        and group.values["owner_earnings_yield"][i] is None
    )
    assert group.values["roe_mean"][i] is not None and group.values["debt_to_equity"][i] is not None
    assert "GBP1" not in dist.excluded


async def test_period_age_field_carried(store: FakeStore) -> None:
    dist = await run_node(store, EUROPE)
    assert dist.fields == [*FUNDAMENTAL_PEER_FIELDS, PERIOD_AGE_FIELD]
    group = dist.groups["Industrials@Europe"]
    assert group.values[PERIOD_AGE_FIELD] == [float((TODAY - date(2025, 12, 31)).days)] * 2


async def test_fundamentals_and_prices_ensured_in_chunks(
    store: FakeStore, fundamentals_rows: Rows, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(peers, "CHUNK_SIZE", 5)  # the production size is 50; a small one keeps the setup cheap
    members = {f"S{i:03d}": ("Industrials", "Europe") for i in range(12)}
    for sym in members:
        store.add(sym, "Machinery", filings(fundamentals_rows), prices())
    as_of = date(2026, 6, 30)
    await run_node(store, members, as_of=as_of, price_lookback_days=30)
    by_dataset = {
        d: [len(c) for ds, c, _ in store.ensured if ds == d] for d in ("fundamentals", "prices")
    }
    assert by_dataset == {"fundamentals": [5, 5, 2], "prices": [5, 5, 2]}
    intervals = {ds: {repr(i) for d, _, i in store.ensured if d == ds} for ds in by_dataset}
    assert intervals["fundamentals"] == {"None"}
    assert intervals["prices"] == {repr(DateInterval(start=as_of - timedelta(days=30), end=as_of))}


def test_memo_salt_changes_with_effective_date_and_params(store: FakeStore) -> None:
    services = {"sources": store}
    base = FundamentalPeerDistributionNode(screen=screen(EUROPE))
    salt = base.memo_salt(services)
    assert salt == base.memo_salt(services) and "2026-11-30" in salt
    store.clock.advance(86400)
    assert base.memo_salt(services) != salt
    store.clock.advance(-86400)
    variants: list[Callable[[], FundamentalPeerDistributionNode]] = [
        lambda: FundamentalPeerDistributionNode(screen=screen({"AAA": ("Utilities", "Europe")})),
        lambda: FundamentalPeerDistributionNode(screen=screen(EUROPE), fields=("roe_mean",)),
        lambda: FundamentalPeerDistributionNode(screen=screen(EUROPE), max_period_age_months=12),
        lambda: FundamentalPeerDistributionNode(screen=screen(EUROPE), price_lookback_days=10),
    ]
    assert len({v().memo_salt(services) for v in variants} | {salt}) == 5


def test_memo_salt_differs_offline(store: FakeStore) -> None:
    """An offline run's thinner distribution is not reused by an online run."""
    node = FundamentalPeerDistributionNode(screen=screen(EUROPE))
    online = node.memo_salt({"sources": store})
    store.offline = True  # type: ignore[attr-defined]
    assert node.memo_salt({"sources": store}) != online


def test_screen_required() -> None:
    with pytest.raises(ValidationError):
        FundamentalPeerDistributionNode()  # type: ignore[call-arg]


def test_node_is_registered_shared_and_memoized() -> None:
    node_cls = cast(Any, build_registry()).get("fundamental_peer_distribution")
    assert node_cls is FundamentalPeerDistributionNode
    assert node_cls.scope == "shared" and node_cls.memoize


def test_plan_builds_with_shared_fx_input() -> None:
    plan = build_plan(
        ["fundamental_peer_distribution"],
        build_registry(),
        [CandidateRef(id="AAA")],
        node_params={
            "fundamental_peer_distribution": {
                "screen": {"countries": ["GB"], "min_mcap_usd": 1e8, "min_adv_usd": 1e5}
            }
        },
    )
    assert {k.name for k in plan.nodes} >= {"fundamental_peer_distribution", "fx"}


def test_memo_salt_follows_store_revision_of_datasets_read(store: FakeStore) -> None:
    """A renormalise of any dataset the node reads changes the salt; an unrelated one and an ordinary fetch do not."""
    node = FundamentalPeerDistributionNode(screen=screen(EUROPE))
    services = {"sources": store}
    salt = node.memo_salt(services)
    asyncio.run(store.ensure("fundamentals", ["AAA"]))
    assert node.memo_salt(services) == salt
    store.revisions["news"] = 1
    assert node.memo_salt(services) == salt
    for dataset in ("fundamentals", "prices", "profile", "listings", "fx"):
        store.revisions[dataset] = 1
        assert node.memo_salt(services) != salt
        salt = node.memo_salt(services)


def test_memo_salt_without_a_store_has_no_revision() -> None:
    assert "store_revision" not in FundamentalPeerDistributionNode(screen=screen(EUROPE)).memo_salt({})
