"""`listing_screen` population and the home-listing de-dup (documentation/design/finance/universe.md, Universe campaign)."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pandas as pd
import pytest
from alpha_nodes.datasets import FX, LISTINGS, PROFILE
from alpha_nodes.providers.yfinance.profile import YFProfilePayload
from alpha_nodes.providers.yfinance.provider import YFinanceProvider
from alpha_nodes.providers.yfinance.screen import YFScreenPayload
from alpha_nodes.universe import ListingScreen, _latest_ok_message, dedupe_listings
from lensgraph.sources import FakeClock, PostgresSourceStore, RawResponse, WorkItem
from lensgraph.sources.models import (
    Dataset,
    FetchOutcome,
    ProviderCapabilities,
    RateLimitPolicy,
)
from lensgraph.store.memory import InMemoryBlobStore
from pg_fixtures import open_source_store
from pydantic import ValidationError

from .conftest import YF_FIXTURES
from .yf_replay import YFReplay

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


# ---- de-dup (pure) -------------------------------------------------------------------------


def _listings(*rows: dict[str, Any]) -> pd.DataFrame:
    base = {
        "name": "Acme",
        "exchange": "XLON",
        "isin": None,
        "company_country": "GB",
        "adv_usd": 1.0,
    }
    return pd.DataFrame([{**base, **r} for r in rows])


def _kept(frame: pd.DataFrame) -> list[str]:
    return sorted(frame["symbol"])


def test_dedupe_by_isin_keeps_home_listing() -> None:
    frame = _listings(
        {"symbol": "ABC.L", "name": "Abc plc", "isin": "GB0000000001", "adv_usd": 1.0},
        {"symbol": "ABC.DE", "name": "Totally different", "exchange": "XETR",
         "isin": "GB0000000001", "adv_usd": 9e9},
        {"symbol": "OTHER.L", "isin": "GB0000000002", "name": "Other"},
    )  # fmt: skip
    kept, dropped = dedupe_listings(frame)
    assert _kept(kept) == ["ABC.L", "OTHER.L"]  # home beats liquidity
    assert [(e.id, e.reason) for e in dropped] == [("ABC.DE", "duplicate_of ABC.L")]


def test_dedupe_by_name_when_no_isin() -> None:
    frame = _listings(
        {
            "symbol": "NOVO-B.CO",
            "name": "Novo Nordisk A/S",
            "exchange": "XCSE",
            "company_country": "DK",
        },
        {
            "symbol": "NOVOB.DE",
            "name": "NOVO NORDISK AS",
            "exchange": "XETR",
            "company_country": "DK",
        },
        {"symbol": "X.L", "name": "Novo Nordisk Holdings"},
    )
    kept, dropped = dedupe_listings(frame)
    assert _kept(kept) == ["NOVO-B.CO", "X.L"]
    assert [e.id for e in dropped] == ["NOVOB.DE"]


def test_dedupe_no_home_match_keeps_most_liquid() -> None:
    frame = _listings(
        {"symbol": "A.PA", "exchange": "XPAR", "company_country": "US", "adv_usd": 5.0},
        {"symbol": "A.DE", "exchange": "XETR", "company_country": "US", "adv_usd": 7.0},
    )
    kept, dropped = dedupe_listings(frame)
    assert _kept(kept) == ["A.DE"]
    assert dropped[0].reason == "duplicate_of A.DE"


def test_dedupe_several_home_matches_pick_most_liquid_among_them() -> None:
    frame = _listings(
        {"symbol": "A.L", "adv_usd": 5.0},
        {"symbol": "B.L", "adv_usd": 7.0},
        {"symbol": "C.DE", "exchange": "XETR", "adv_usd": 99.0},
    )
    kept, _ = dedupe_listings(frame)
    assert _kept(kept) == ["B.L"]


def test_dedupe_ties_by_symbol() -> None:
    frame = _listings({"symbol": "B.L", "adv_usd": 5.0}, {"symbol": "A.L", "adv_usd": 5.0})
    kept, dropped = dedupe_listings(frame)
    assert _kept(kept) == ["A.L"]
    assert dropped[0].id == "B.L"


def test_dedupe_leaves_unnamed_listings_alone() -> None:
    frame = _listings({"symbol": "A.L", "name": None}, {"symbol": "B.L", "name": None})
    kept, dropped = dedupe_listings(frame)
    assert _kept(kept) == ["A.L", "B.L"] and dropped == []


def test_dedupe_merges_isin_and_isinless_listing_by_name() -> None:
    frame = _listings(
        {"symbol": "AAPL", "name": "Apple Inc.", "isin": "US0378331005", "exchange": "XNAS",
         "company_country": "US"},
        {"symbol": "APC.DE", "name": "Apple Inc", "exchange": "XETR", "company_country": "US"},
    )  # fmt: skip
    kept, dropped = dedupe_listings(frame)
    assert _kept(kept) == ["AAPL"]
    assert [(e.id, e.reason) for e in dropped] == [("APC.DE", "duplicate_of AAPL")]


def test_dedupe_merges_adr_with_home_listing_by_name() -> None:
    frame = _listings(
        {"symbol": "ASML", "name": "ASML Holding N.V.", "isin": "USN070592100", "exchange": "XNAS",
         "company_country": "NL", "adv_usd": 9e9},
        {"symbol": "ASML.AS", "name": "ASML Holding N.V.", "isin": "NL0010273215", "exchange": "XAMS",
         "company_country": "NL"},
    )  # fmt: skip
    kept, _ = dedupe_listings(frame)
    assert _kept(kept) == ["ASML.AS"]


def test_dedupe_different_isins_and_names_stay_apart() -> None:
    frame = _listings(
        {"symbol": "A.L", "name": "Alpha", "isin": "GB0000000001"},
        {"symbol": "B.L", "name": "Beta", "isin": "GB0000000002"},
    )
    kept, dropped = dedupe_listings(frame)
    assert _kept(kept) == ["A.L", "B.L"] and dropped == []


def test_dedupe_groups_transitively() -> None:
    frame = _listings(
        {"symbol": "A.DE", "name": "One", "isin": "GB0000000001", "exchange": "XETR", "adv_usd": 9.0},
        {"symbol": "B.DE", "name": "Two", "isin": "GB0000000001", "exchange": "XETR", "adv_usd": 8.0},
        {"symbol": "C.L", "name": "Two", "adv_usd": 1.0},
    )  # fmt: skip
    kept, dropped = dedupe_listings(frame)
    assert _kept(kept) == ["C.L"]  # the only home (GB) listing, via the A-B ISIN and B-C name links
    assert [e.id for e in dropped] == ["A.DE", "B.DE"]


# ---- population ---------------------------------------------------------------------------

_PROFILE_BASE: dict[str, Any] = {
    "isin": None, "exchange": "XLON", "country": "GB", "trading_currency": "GBP",
    "reporting_currency": "GBP", "sector": "Energy", "industry": None, "shares_outstanding": 1e6,
    "listing_date": pd.NaT, "business_summary": None, "primary_listing": None,
}  # fmt: skip


def _quote(symbol: str, **fields: Any) -> dict[str, Any]:
    """A listings row (`ListingSchema` columns); pence quote, huge cap and volume by default."""
    base = {"symbol": symbol, "name": symbol, "exchange": "XLON", "currency": "GBp", "price": 100.0,
            "market_cap": 1e12, "avg_volume_3m": 1e6}  # fmt: skip
    return {**base, **fields}


class FakeFeed:
    """A non-yfinance provider serving `listings`, `profile` and `fx` from dicts.

    Payloads are canonical frames; `fetched` records every (dataset, entity) it was asked for.
    """

    name = "fakefeed"
    library_version = "fake-1"
    capabilities = ProviderCapabilities(
        datasets=frozenset({"listings", "profile", "fx"}),
        max_batch=10,
        rate_limit=RateLimitPolicy(concurrency=1, per_second=1000, burst=1000),
    )

    def __init__(
        self, listings: dict[str, list[dict[str, Any]]], profiles: dict[str, dict[str, Any]],
        fx: dict[str, float],
    ) -> None:  # fmt: skip
        self.listings, self.profiles, self.fx = listings, profiles, fx
        self.messages: dict[str, str] = {}  # entity -> message on its `ok` listings outcome
        self.fetched: list[tuple[str, str]] = []

    def normaliser_version(self, dataset: str) -> str:
        return "1"

    def fetch(self, dataset: Dataset, items: list[WorkItem]) -> list[FetchOutcome]:
        out = []
        for item in items:
            self.fetched.append((item.dataset, item.entity))
            if item.dataset == "listings" and item.entity in self.listings:
                payload = pd.DataFrame(self.listings[item.entity])
            elif item.dataset == "profile" and item.entity in self.profiles:
                payload = pd.DataFrame(
                    [{"name": item.entity, **_PROFILE_BASE, **self.profiles[item.entity]}]
                )
            elif item.dataset == "fx" and item.entity in self.fx and item.interval is not None:
                days = pd.date_range(item.interval.start, item.interval.end, freq="D")
                payload = pd.DataFrame({"date": days, "usd_per_unit": self.fx[item.entity]})
                out.append(
                    FetchOutcome(
                        item=item, kind="ok", payload=payload, settled_through=item.interval.end
                    )
                )
                continue
            else:
                out.append(FetchOutcome(item=item, kind="empty"))
                continue
            out.append(
                FetchOutcome(
                    item=item, kind="ok", payload=payload, message=self.messages.get(item.entity, "")
                )
            )
        return out

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = pd.DataFrame(payload).copy()
        frame["repairs"] = [[] for _ in range(len(frame))]
        frame["quality"] = "ok"
        frame["quality_reasons"] = [[] for _ in range(len(frame))]
        return frame


FX_RATES = {"GBP": 1.25, "EUR": 1.1}


@pytest.fixture
def feed_store(tmp_path: Path, pg_dsn) -> Iterator[tuple[PostgresSourceStore, FakeFeed]]:
    """A store over a `FakeFeed` with a small gb/de universe; `feed.listings`/`profiles` may be edited."""
    feed = FakeFeed(
        {"GB": [_quote("BP.L", name="BP plc"), _quote("SHEL.L", name="Shell plc")], "DE": []},
        {"BP.L": {"name": "BP plc"}, "SHEL.L": {"name": "Shell plc", "sector": "Utilities"}},
        FX_RATES,
    )
    store = open_source_store(
        pg_dsn, InMemoryBlobStore(), {"listings": LISTINGS, "profile": PROFILE, "fx": FX},
        {"listings": [feed], "profile": [feed], "fx": [feed]}, clock=FakeClock(NOW),
    )  # fmt: skip
    yield store, feed
    store.close()


def _screen(**params: Any) -> ListingScreen:
    return ListingScreen.model_validate(
        {"countries": ["GB"], "min_mcap_usd": 0, "min_adv_usd": 0, **params}
    )


async def _run(store: PostgresSourceStore, **params: Any):
    return await _screen(**params).snapshot({"sources": store})


async def test_population_with_fake_listings_provider(feed_store) -> None:
    store, _ = feed_store
    snap = await _run(store)
    assert [m.id for m in snap.members] == ["BP.L", "SHEL.L"]
    assert set(snap.members[0].attrs) == {
        "sector",
        "listing_country",
        "company_country",
        "un_region",
        "un_subregion",
        "exchange",
        "mcap_usd",
        "adv_usd",
        "name",
    }
    assert snap.members[1].attrs["sector"] == "Utilities"
    assert snap.excluded == []


def _offline_store(pg_dsn, feed: FakeFeed, days_later: int) -> PostgresSourceStore:
    """The store `feed_store` builds, reopened offline `days_later` days after the fetch day (as the lab's `--offline`)."""
    return open_source_store(
        pg_dsn, InMemoryBlobStore(), {"listings": LISTINGS, "profile": PROFILE, "fx": FX},
        {"listings": [feed], "profile": [feed], "fx": [feed]},
        clock=FakeClock(NOW + timedelta(days=days_later)), offline=True,
    )  # fmt: skip


async def test_offline_screen_uses_latest_stored_fx_rate(feed_store, tmp_path: Path, pg_dsn) -> None:
    """FX stored up to two days ago still converts the GBP listings when the store is offline today."""
    store, feed = feed_store
    first = await _run(store)
    store.close()
    offline = _offline_store(pg_dsn, feed, days_later=2)
    try:
        snap = await _run(offline)
    finally:
        offline.close()
    assert [m.id for m in snap.members] == [m.id for m in first.members] == ["BP.L", "SHEL.L"]
    assert snap.excluded == []
    assert snap.members[0].attrs["mcap_usd"] == pytest.approx(first.members[0].attrs["mcap_usd"])


async def test_offline_screen_without_stored_fx_still_excludes(feed_store, tmp_path: Path, pg_dsn) -> None:
    """A currency with no stored rate is excluded as `no fx rate`, never given a placeholder."""
    store, feed = feed_store
    feed.listings["GB"] = [_quote("BP.L", name="BP plc")]
    await store.ensure("listings", ["GB"])  # listings and profiles stored; fx never fetched
    await store.ensure("profile", ["BP.L"])
    store.close()
    offline = _offline_store(pg_dsn, feed, days_later=0)
    try:
        snap = await _run(offline)
    finally:
        offline.close()
    assert snap.members == []
    assert [e.reason for e in snap.excluded] == ["no fx rate for GBp"]


async def test_usd_filters_convert_pence(feed_store) -> None:
    store, feed = feed_store
    feed.listings["GB"] = [_quote("PENCE.L", market_cap=8e9, price=250.0, avg_volume_3m=4e5)]
    feed.profiles["PENCE.L"] = {}
    snap = await _run(store)
    attrs = snap.members[0].attrs
    assert attrs["mcap_usd"] == pytest.approx(8e9 / 100 * 1.25)  # 8bn pence = GBP 80m
    assert attrs["adv_usd"] == pytest.approx(4e5 * 250.0 / 100 * 1.25)


@pytest.mark.parametrize(
    ("quote", "params", "profile", "reason"),
    [
        ({"market_cap": None}, {}, {}, "no market cap"),
        ({"market_cap": 1e9}, {"min_mcap_usd": 1e9}, {}, "below min_mcap_usd"),  # GBP 10m = USD 12.5m
        ({"avg_volume_3m": 10.0}, {"min_adv_usd": 1e5}, {}, "below min_adv_usd"),
        ({"currency": "XYZ"}, {}, {}, "no fx rate for XYZ"),
        ({}, {}, None, "no profile"),
        ({}, {}, {"sector": None}, "no sector"),
        ({}, {"exclude_sectors": ["Energy"]}, {}, "excluded sector"),
    ],
)  # fmt: skip
async def test_exclusion_reasons_counted(feed_store, quote, params, profile, reason) -> None:
    store, feed = feed_store
    feed.listings["GB"] = [_quote("X.L", **quote)]
    if profile is None:
        feed.profiles.clear()
    else:
        feed.profiles["X.L"] = profile
    snap = await _run(store, **params)
    assert snap.members == []
    assert [(e.id, e.reason) for e in snap.excluded] == [("X.L", reason)]


async def test_duplicates_become_exclusions(feed_store) -> None:
    store, feed = feed_store
    feed.listings["GB"] = [_quote("ABC.L", name="Abc plc")]
    feed.listings["DE"] = [_quote("ABC.DE", name="ABC PLC", exchange="XETR", currency="EUR")]
    feed.profiles.update({"ABC.L": {}, "ABC.DE": {"exchange": "XETR"}})
    snap = await _run(store, countries=["GB", "DE"])
    assert [m.id for m in snap.members] == ["ABC.L"]
    assert [(e.id, e.reason) for e in snap.excluded] == [("ABC.DE", "duplicate_of ABC.L")]


def _gb_caps(feed, caps: dict[str, float]) -> None:
    """GB listings named after `caps` (symbol -> market cap in quote currency), all with profiles."""
    feed.listings["GB"] = [
        _quote(sym, name=f"{sym} plc", market_cap=cap) for sym, cap in caps.items()
    ]
    feed.profiles.update({sym: {} for sym in caps})


async def test_top_n_by_mcap_keeps_largest_per_country(feed_store) -> None:
    store, feed = feed_store
    _gb_caps(feed, {"A.L": 3e11, "B.L": 5e11, "C.L": 1e11, "D.L": 4e11})
    snap = await _run(store, top_n_by_mcap={"GB": 2})
    assert [m.id for m in snap.members] == ["B.L", "D.L"]


async def test_top_n_by_mcap_tie_goes_to_lower_symbol(feed_store) -> None:
    store, feed = feed_store
    _gb_caps(feed, {"B.L": 5e11, "A.L": 5e11})
    snap = await _run(store, top_n_by_mcap={"GB": 1})
    assert [m.id for m in snap.members] == ["A.L"]


async def test_top_n_by_mcap_other_countries_untouched(feed_store) -> None:
    store, feed = feed_store
    _gb_caps(feed, {"A.L": 3e11, "B.L": 5e11})
    de = ["X.DE", "Y.DE", "Z.DE"]
    feed.listings["DE"] = [
        _quote(s, name=f"{s} ag", exchange="XETR", currency="EUR", market_cap=1e9 * i)
        for i, s in enumerate(de, 1)
    ]
    feed.profiles.update({s: {"exchange": "XETR"} for s in de})
    snap = await _run(store, countries=["GB", "DE"], top_n_by_mcap={"GB": 1})
    assert [m.id for m in snap.members] == ["B.L", "X.DE", "Y.DE", "Z.DE"]


async def test_top_n_by_mcap_applies_after_floors_and_dedupe(feed_store) -> None:
    store, feed = feed_store
    # BIG.L is the largest but fails the ADV floor; DUP.L duplicates the home DUP.DE listing.
    feed.listings["GB"] = [
        _quote("BIG.L", name="Big plc", market_cap=9e11, avg_volume_3m=1),
        _quote("DUP.L", name="Dup plc", market_cap=8e11),
        _quote("MID.L", name="Mid plc", market_cap=5e11),
        _quote("LOW.L", name="Low plc", market_cap=1e11),
    ]
    feed.listings["DE"] = [_quote("DUP.DE", name="Dup plc", exchange="XETR", currency="EUR")]
    feed.profiles.update({s: {} for s in ["BIG.L", "DUP.L", "MID.L", "LOW.L"]})
    feed.profiles["DUP.DE"] = {"exchange": "XETR", "country": "DE"}
    snap = await _run(store, countries=["GB", "DE"], min_adv_usd=1e3, top_n_by_mcap={"GB": 1})
    assert [m.id for m in snap.members] == ["DUP.DE", "MID.L"]
    reasons = {e.id: e.reason for e in snap.excluded}
    assert reasons["BIG.L"] == "below min_adv_usd"
    assert reasons["DUP.L"] == "duplicate_of DUP.DE"
    assert reasons["LOW.L"] == "below top 1 by market cap in GB"


async def test_top_n_by_mcap_excluded_reason(feed_store) -> None:
    store, feed = feed_store
    _gb_caps(feed, {"A.L": 3e11, "B.L": 5e11})
    snap = await _run(store, top_n_by_mcap={"GB": 1})
    assert [(e.id, e.reason) for e in snap.excluded] == [("A.L", "below top 1 by market cap in GB")]


def test_top_n_by_mcap_unknown_country_rejected() -> None:
    with pytest.raises(ValidationError, match="not selected"):
        _screen(top_n_by_mcap={"DE": 5})
    with pytest.raises(ValidationError, match=">= 1"):
        _screen(top_n_by_mcap={"GB": 0})


@pytest.mark.parametrize("main_in_screen", [False, True])
async def test_secondary_line_is_excluded_with_its_main_listing(feed_store, main_in_screen) -> None:
    store, feed = feed_store
    feed.listings["GB"] = [_quote("0QYP.L", name="Microsoft Corp")]
    feed.profiles["0QYP.L"] = {"primary_listing": "MSFT"}
    if main_in_screen:
        feed.listings["GB"].append(_quote("MSFT", name="Microsoft Corporation"))
        feed.profiles["MSFT"] = {}
    snap = await _run(store)
    assert [m.id for m in snap.members] == (["MSFT"] if main_in_screen else [])
    assert [(e.id, e.reason) for e in snap.excluded] == [("0QYP.L", "secondary_of MSFT")]


async def test_secondary_check_comes_before_the_sector_checks(feed_store) -> None:
    store, feed = feed_store
    feed.listings["GB"] = [_quote("LIN.L")]
    feed.profiles["LIN.L"] = {"primary_listing": "LIN", "sector": None}
    snap = await _run(store, exclude_sectors=["Energy"])
    assert [(e.id, e.reason) for e in snap.excluded] == [("LIN.L", "secondary_of LIN")]


async def test_own_symbol_as_primary_listing_is_not_secondary(feed_store) -> None:
    store, feed = feed_store
    feed.listings["GB"] = [_quote("BP.L", name="BP plc")]
    feed.profiles["BP.L"] = {"primary_listing": "BP.L"}
    assert [m.id for m in (await _run(store)).members] == ["BP.L"]


async def test_profiles_only_fetched_after_usd_filters(feed_store) -> None:
    store, feed = feed_store
    feed.listings["GB"] = [
        _quote("BIG.L"),
        _quote("SMALL.L", market_cap=1e6),
        _quote("NOVOL.L", avg_volume_3m=1.0),
    ]
    feed.profiles.update({"BIG.L": {}, "SMALL.L": {}, "NOVOL.L": {}})
    await _run(store, min_mcap_usd=1e6, min_adv_usd=1e4)
    assert [e for d, e in feed.fetched if d == "profile"] == ["BIG.L"]


async def test_snapshot_deterministic_hash(feed_store) -> None:
    store, _ = feed_store
    assert (await _run(store)).snapshot_hash() == (await _run(store)).snapshot_hash()


def test_exclude_sectors_unknown_name_raises() -> None:
    with pytest.raises(ValidationError, match="Tech"):
        _screen(exclude_sectors=["Tech"])


def test_unknown_region_or_country_raises() -> None:
    with pytest.raises(ValidationError, match="nowhere"):
        _screen(regions=["nowhere"])
    with pytest.raises(ValidationError, match="ZZ"):
        _screen(countries=["ZZ"])
    with pytest.raises(ValidationError, match="gb"):  # lower case is not a country code
        _screen(countries=["gb"])
    with pytest.raises(ValidationError, match="ZZ"):
        _screen(exclude_countries=["ZZ"])


def test_requires_region_or_country() -> None:
    with pytest.raises(ValidationError, match="regions or countries"):
        ListingScreen(min_mcap_usd=0, min_adv_usd=0)


def test_selection_union_minus_excludes() -> None:
    screen = ListingScreen(
        regions=["eu_uk"], countries=["JP"], exclude_countries=["IE"], min_mcap_usd=0, min_adv_usd=0
    )
    selected = screen.selected_countries()
    assert selected == sorted(selected)
    assert {"GB", "DE", "FR", "JP"} <= set(selected)
    assert "IE" not in selected and "US" not in selected


async def test_uncovered_country_is_a_note_not_an_error(feed_store) -> None:
    store, _ = feed_store  # the feed knows GB and DE only; FR is not covered
    snap = await _run(store, countries=["GB", "FR"])
    assert [m.id for m in snap.members] == ["BP.L", "SHEL.L"]
    assert snap.notes == ["listings not covered: FR"]
    assert snap.snapshot_hash() != (await _run(store)).snapshot_hash()


async def test_foreign_line_excluded_by_listing_country(feed_store) -> None:
    store, feed = feed_store
    feed.listings["GB"] = [_quote("BP.L"), _quote("ABC.DE", exchange="XETR", currency="EUR")]
    feed.profiles.update({"BP.L": {}, "ABC.DE": {"exchange": "XETR"}})
    snap = await _run(store)
    assert [m.id for m in snap.members] == ["BP.L"]
    assert [(e.id, e.reason) for e in snap.excluded] == [
        ("ABC.DE", "listing country DE not selected")
    ]


async def test_unknown_exchange_is_excluded_as_unknown_listing_country(feed_store) -> None:
    store, feed = feed_store
    feed.listings["GB"] = [_quote("BP.L"), _quote("ODD.XX", exchange="ZZZZ")]
    feed.profiles.update({"BP.L": {}, "ODD.XX": {}})
    snap = await _run(store)
    assert [m.id for m in snap.members] == ["BP.L"]
    assert [(e.id, e.reason) for e in snap.excluded] == [
        ("ODD.XX", "unknown listing country (exchange ZZZZ)")
    ]


async def test_member_attrs_listing_and_company_country(feed_store) -> None:
    store, feed = feed_store
    feed.profiles["BP.L"] = {"country": "IE"}
    feed.profiles["SHEL.L"] = {"country": None}
    snap = await _run(store)
    bp, shel = (m.attrs for m in snap.members)
    assert bp["listing_country"] == "GB" and bp["company_country"] == "IE"
    assert bp["un_region"] == "Europe" and bp["un_subregion"] == "Northern Europe"
    assert shel["listing_country"] == "GB" and shel["company_country"] is None


def test_listings_entity_upper_case() -> None:
    from alpha_nodes.providers.yfinance.screen import YAHOO_SCREEN_COUNTRY

    assert "GB" in YAHOO_SCREEN_COUNTRY and "gb" not in YAHOO_SCREEN_COUNTRY


async def test_snapshot_replay_members_have_sector_and_usd_attrs(
    replay: YFReplay, tmp_path: Path, pg_dsn
) -> None:
    provider = YFinanceProvider(tmp_path, FakeClock(NOW))
    store = open_source_store(
        pg_dsn, InMemoryBlobStore(), {"listings": LISTINGS, "profile": PROFILE, "fx": FX},
        {"listings": [provider], "profile": [provider], "fx": [provider]}, clock=FakeClock(NOW),
    )  # fmt: skip
    try:
        snap = await ListingScreen(countries=["CH"], min_mcap_usd=2e11, min_adv_usd=1e6).snapshot(
            {"sources": store}
        )
    finally:
        store.close()
    nesn = next(m for m in snap.members if m.id == "NESN.SW")
    assert nesn.attrs["sector"] == "Consumer Staples" and nesn.attrs["listing_country"] == "CH"
    assert nesn.attrs["exchange"] == "XSWX"
    assert isinstance(nesn.attrs["mcap_usd"], float) and nesn.attrs["mcap_usd"] > 2e11
    assert all(m.attrs["sector"] for m in snap.members)
    assert any(
        e.reason == "no profile" for e in snap.excluded
    )  # recorded profiles exist for a few symbols only


async def test_replay_gb_large_caps_have_realistic_usd_magnitude(
    replay: YFReplay, tmp_path: Path, pg_dsn
) -> None:
    """The recorded gb screen quotes BP.L in pence; its USD cap must still be about USD 100bn."""
    template = YFProfilePayload.model_validate_json((YF_FIXTURES / "profile_BP.L.json").read_text())
    gb = YFScreenPayload.model_validate_json(
        (YF_FIXTURES / "screen" / "screen_gb.json").read_text()
    )
    for quote in gb.quotes:  # only a few profiles were recorded: every other symbol reuses BP.L's
        replay.profiles.setdefault(
            quote["symbol"], template.model_copy(update={"symbol": quote["symbol"]})
        )
    provider = YFinanceProvider(tmp_path, FakeClock(NOW))
    store = open_source_store(
        pg_dsn, InMemoryBlobStore(), {"listings": LISTINGS, "profile": PROFILE, "fx": FX},
        {"listings": [provider], "profile": [provider], "fx": [provider]}, clock=FakeClock(NOW),
    )  # fmt: skip
    try:
        snap = await ListingScreen(countries=["GB"], min_mcap_usd=1e11, min_adv_usd=0).snapshot(
            {"sources": store}
        )
    finally:
        store.close()
    caps = {m.id: m.attrs["mcap_usd"] for m in snap.members}
    assert {"BP.L", "AZN.L"} <= set(caps)
    for symbol in ("BP.L", "AZN.L"):
        assert 5e10 < float(caps[symbol] or 0) < 4e11


# ---- broker allow-list -----------------------------------------------------------------------


async def test_listing_screen_broker_excludes_with_reason(feed_store) -> None:
    store, feed = feed_store
    feed.listings["GB:XLON"] = [
        _quote("BP.L"),
        _quote("ODD.L", exchange="XLON"),
        _quote("X.L", exchange="XLIS"),  # a stray line on an exchange the broker does not offer
    ]
    feed.profiles.update({"BP.L": {}, "ODD.L": {}, "X.L": {}})
    snap = await _run(store, countries=["GB", "PT"], broker="ig_uk_share_dealing")
    assert sorted(m.id for m in snap.members) == ["BP.L", "ODD.L"]
    assert [(e.id, e.reason) for e in snap.excluded] == [
        ("X.L", "exchange not offered by ig_uk_share_dealing: XLIS")
    ]


def test_listing_screen_unknown_broker_raises() -> None:
    with pytest.raises(ValidationError, match="nobroker"):
        _screen(broker="nobroker")


async def test_broker_filter_before_profiles(feed_store) -> None:
    store, feed = feed_store
    feed.listings["GB:XLON"] = [_quote("BP.L"), _quote("X.L", exchange="XLIS")]
    feed.profiles.update({"BP.L": {}, "X.L": {}})
    await _run(store, countries=["GB", "PT"], broker="ig_uk_share_dealing")
    assert [e for d, e in feed.fetched if d == "profile"] == ["BP.L"]


# ---- venue-scoped listings (TASK-88) -----------------------------------------------------------


def test_listing_entities_without_broker_is_the_whole_country() -> None:
    assert _screen().listing_entities("GB") == ["GB"]


def test_listing_entities_with_broker_is_one_per_allowed_mic() -> None:
    screen = _screen(broker="ig_uk_share_dealing")
    assert screen.listing_entities("GB") == ["GB:XLON"]
    assert screen.listing_entities("DE") == ["DE:XETR"]
    assert screen.listing_entities("US") == ["US:XASE", "US:XNAS", "US:XNYS"]


def test_listing_entities_request_only_the_mics_the_broker_lists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A broker listing only XNYS gets only US:XNYS: segments such as XASE must be named to be fetched."""
    from alpha_nodes import universe
    from alpha_nodes.brokers import Broker

    nyse_only = Broker(name="x", description="x", checked=date(2026, 12, 5), mics=["XNYS"])
    monkeypatch.setattr(universe, "brokers", lambda: {"nyse_only": nyse_only})
    entities = ListingScreen.model_construct(broker="nyse_only").listing_entities("US")
    assert entities == ["US:XNYS"]


def test_listing_entities_is_empty_when_broker_offers_no_venue_in_country() -> None:
    assert _screen(broker="ig_uk_share_dealing").listing_entities("PT") == []


async def test_broker_skips_uncovered_country_with_a_note(feed_store) -> None:
    store, feed = feed_store
    feed.listings["GB:XLON"] = [_quote("BP.L")]
    feed.profiles["BP.L"] = {}
    snap = await _run(store, countries=["GB", "PT"], broker="ig_uk_share_dealing")
    assert [e for d, e in feed.fetched if d == "listings"] == ["GB:XLON"]
    assert snap.notes == ["broker ig_uk_share_dealing offers no venue in PT"]


async def test_broker_snapshot_requests_only_venue_entities(feed_store) -> None:
    store, feed = feed_store
    feed.listings.update({"GB:XLON": [_quote("BP.L")], "DE:XETR": [_quote("SAP.DE", exchange="XETR", currency="EUR")]})
    feed.profiles.update({"BP.L": {}, "SAP.DE": {"exchange": "XETR"}})
    snap = await _run(store, countries=["GB", "DE"], broker="ig_uk_share_dealing")
    assert [m.id for m in snap.members] == ["BP.L", "SAP.DE"]
    assert sorted(e for d, e in feed.fetched if d == "listings") == ["DE:XETR", "GB:XLON"]


async def test_no_broker_requests_the_whole_country(feed_store) -> None:
    store, feed = feed_store
    await _run(store)
    assert [e for d, e in feed.fetched if d == "listings"] == ["GB"]


async def test_uncovered_venue_is_a_note_naming_the_entity(feed_store) -> None:
    store, feed = feed_store
    feed.listings["GB:XLON"] = [_quote("BP.L")]
    feed.profiles["BP.L"] = {}
    snap = await _run(store, countries=["GB", "DE"], broker="ig_uk_share_dealing")
    assert snap.notes == ["listings not covered: DE:XETR"]


async def test_fetch_drift_is_a_snapshot_note(feed_store) -> None:
    store, feed = feed_store
    feed.messages["GB"] = "count drift 3"
    snap = await _run(store)
    assert snap.notes == ["listings fetch note: GB: count drift 3"]
    assert snap.snapshot_hash() != (await _run(store, countries=["GB", "FR"])).snapshot_hash()


async def test_no_drift_no_note(feed_store) -> None:
    store, _ = feed_store
    assert (await _run(store)).notes == []


# ---- the ok-outcome message contract -----------------------------------------------------------


class _Attempts:
    """A store stand-in whose attempt log is a fixed list of (kind, message)."""

    def __init__(self, *attempts: tuple[str, str]) -> None:
        self._attempts = [SimpleNamespace(kind=k, message=m) for k, m in attempts]

    def attempts(self, dataset: str, entity: str) -> list[Any]:
        return self._attempts


def test_latest_ok_message_ignores_a_later_error() -> None:
    store = _Attempts(("ok", "count drift 3"), ("error", "boom"))
    assert _latest_ok_message(store, "GB") == "count drift 3"


def test_latest_ok_message_ignores_earlier_ok_attempts() -> None:
    store = _Attempts(("ok", "count drift 3"), ("ok", ""))
    assert _latest_ok_message(store, "GB") == ""


def test_latest_ok_message_without_attempts_is_silent() -> None:
    assert _latest_ok_message(_Attempts(("error", "boom")), "GB") == ""
