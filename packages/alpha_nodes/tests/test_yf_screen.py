"""yfinance screen -> `listings`: recorded gb/ch screens, pagination, failure semantics, store caching."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from alpha_nodes import datasets
from alpha_nodes.datasets import DATASETS, LISTINGS, ListingSchema
from alpha_nodes.providers.yfinance import provider as provider_mod
from alpha_nodes.providers.yfinance import screen as screen_mod
from alpha_nodes.providers.yfinance.provider import YFinanceProvider, symbol_mic
from alpha_nodes.providers.yfinance.screen import (
    YFScreenPayload,
    fetch_screen,
    normalise_listings,
)
from curl_cffi.requests.exceptions import HTTPError as CurlHTTPError
from lensgraph.sources import DuckDBSourceStore, FakeClock, NormalisedMeta, RawResponse, WorkItem
from lensgraph.store.memory import InMemoryBlobStore

from .conftest import YF_FIXTURES
from .yf_replay import YFReplay

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def _load(country: str) -> YFScreenPayload:
    path = YF_FIXTURES / "screen" / f"screen_{country}.json"
    return YFScreenPayload.model_validate_json(path.read_text())


def _quote(symbol: str | None, **fields: Any) -> dict[str, Any]:
    base = {"currency": "GBp", "regularMarketPrice": 100.0, "marketCap": 5e9, "longName": "X"}
    return {"symbol": symbol, **base, **fields}


class FakeScreen:
    """Stands in for `yfinance.screen`: serves `pages` in order; an Exception entry is raised."""

    def __init__(self, pages: list[list[dict[str, Any]] | Exception], total: int) -> None:
        self.pages, self.total = pages, total
        self.offsets: list[int] = []

    def __call__(self, query: Any, *, offset: int, size: int, **_: Any) -> dict[str, Any]:
        self.offsets.append(offset)
        page = self.pages[len(self.offsets) - 1] if len(self.offsets) <= len(self.pages) else []
        if isinstance(page, Exception):
            raise page
        return {"total": self.total, "quotes": page}


@pytest.fixture
def fake_screen(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Install a `FakeScreen` as `yfinance.screen`; call the returned factory with its pages."""

    def install(pages: list[list[dict[str, Any]] | Exception], total: int) -> FakeScreen:
        fake = FakeScreen(pages, total)
        monkeypatch.setattr(screen_mod.yf, "screen", fake)
        return fake

    return install


@pytest.mark.parametrize("country", ["GB", "CH"])
def test_screen_replay_normalises(country: str) -> None:
    payload = _load(country)
    frame = normalise_listings(payload, symbol_mic)
    ListingSchema.validate(frame)
    NormalisedMeta.validate(frame)
    assert len(frame) > 0
    assert frame["symbol"].is_unique
    ok = frame[frame["quality"] != "rejected"]
    assert len(ok) > 0 and all(len(m) == 4 and m.isupper() for m in ok["exchange"])


def test_screen_replay_gb_normalises() -> None:
    frame = normalise_listings(_load("GB"), symbol_mic)
    assert len(frame) > 3000
    bp = frame[frame["symbol"] == "BP.L"].iloc[0]
    assert (
        bp["exchange"] == "XLON" and bp["currency"] == "GBp"
    )  # as quoted; the population converts
    assert bp["market_cap"] > 0 and bp["price"] > 0


def test_unknown_suffix_listing_is_rejected_with_reason() -> None:
    frame = normalise_listings(_load("GB"), symbol_mic)
    rejected = frame[frame["quality"] == "rejected"]
    assert len(rejected) > 0
    assert all(r[0].startswith("unknown_exchange_suffix:") for r in rejected["quality_reasons"])


def test_screen_paginates_until_total(fake_screen: Any) -> None:
    pages = [
        [_quote(f"A{i}.L") for i in range(2)],
        [_quote("B0.L"), _quote("B1.L")],
        [_quote("C0.L")],
    ]
    fake = fake_screen(pages, 5)
    payload = fetch_screen("GB", page_size=2)
    assert fake.offsets == [0, 2, 4]
    assert payload.total == 5 and [q["symbol"] for q in payload.quotes][-1] == "C0.L"
    assert len(payload.quotes) == 5


def test_screen_keeps_only_the_normalised_fields(fake_screen: Any) -> None:
    fake_screen([[_quote("A.L", beta=1.2, marketState="REGULAR")]], 1)
    (quote,) = fetch_screen("GB").quotes
    assert set(quote) == {"symbol", "currency", "regularMarketPrice", "marketCap", "longName"}


def test_screen_page_failure_is_error_not_partial(fake_screen: Any, tmp_path: Path) -> None:
    fake_screen([[_quote("A.L"), _quote("B.L")], RuntimeError("boom")], 4)
    with pytest.raises(RuntimeError):
        fetch_screen("GB", page_size=2)
    provider = YFinanceProvider(tmp_path, FakeClock(NOW))
    fake_screen([[_quote("A.L"), _quote("B.L")], CurlHTTPError("HTTP Error 500: ")], 4)
    (outcome,) = provider.fetch(LISTINGS, [_item("GB")])
    assert outcome.kind == "error" and outcome.payload is None


def test_screen_short_count_is_error(fake_screen: Any, tmp_path: Path) -> None:
    fake_screen([[_quote("A.L"), _quote("B.L")], []], 4)  # Yahoo promised 4, served 2
    with pytest.raises(screen_mod.ScreenError):
        fetch_screen("GB", page_size=2)
    provider = YFinanceProvider(tmp_path, FakeClock(NOW))
    fake_screen([[_quote("A.L"), _quote("B.L")], []], 4)
    (outcome,) = provider.fetch(LISTINGS, [_item("GB")])
    assert outcome.kind == "error" and "2" in outcome.message and "4" in outcome.message


def test_screen_empty_country_is_empty(replay: YFReplay, tmp_path: Path) -> None:
    provider = YFinanceProvider(tmp_path, FakeClock(NOW))
    (outcome,) = provider.fetch(LISTINGS, [_item("LT")])  # a valid region with no recorded screen
    assert outcome.kind == "empty"


def test_country_yahoo_does_not_screen_is_empty_not_covered(
    replay: YFReplay, tmp_path: Path
) -> None:
    provider = YFinanceProvider(tmp_path, FakeClock(NOW))
    (outcome,) = provider.fetch(
        LISTINGS, [_item("LU")]
    )  # a real country, not in YAHOO_SCREEN_COUNTRY
    assert outcome.kind == "empty"
    assert replay.calls == []


def test_lower_case_country_is_error(replay: YFReplay, tmp_path: Path) -> None:
    provider = YFinanceProvider(tmp_path, FakeClock(NOW))
    (outcome,) = provider.fetch(LISTINGS, [_item("gb")])
    assert outcome.kind == "error"


def test_unknown_country_is_error(replay: YFReplay, tmp_path: Path) -> None:
    provider = YFinanceProvider(tmp_path, FakeClock(NOW))
    (outcome,) = provider.fetch(LISTINGS, [_item("ZZ")])
    assert outcome.kind == "error" and "'ZZ'" in outcome.message
    assert replay.calls == []  # never reached the network


def test_no_symbol_dropped_and_duplicate_kept_once() -> None:
    payload = YFScreenPayload(
        country="GB",
        total=4,
        quotes=[
            _quote("A.L", marketCap=1e9),
            _quote(None),
            _quote("A.L", marketCap=2e9),
            _quote(""),
        ],
    )
    frame = normalise_listings(payload, symbol_mic)
    assert (
        list(frame["symbol"]) == ["A.L"] and frame["market_cap"].iloc[0] == 1e11
    )  # GBp: pounds x 100


def test_missing_numbers_are_null_not_zero() -> None:
    payload = YFScreenPayload(
        country="GB",
        total=1,
        quotes=[
            _quote("A.L", marketCap=None, regularMarketPrice=0.0, averageDailyVolume3Month=None)
        ],
    )
    row = normalise_listings(payload, symbol_mic).iloc[0]
    assert pd.isna(row["market_cap"]) and pd.isna(row["price"]) and pd.isna(row["avg_volume_3m"])
    ListingSchema.validate(normalise_listings(payload, symbol_mic))


def test_listings_dataset_registered() -> None:
    assert DATASETS["listings"] is LISTINGS
    assert LISTINGS.key_columns == ("symbol",) and LISTINGS.axis == "none"
    assert "listings" in YFinanceProvider(Path("."), FakeClock(NOW)).capabilities.datasets  # type: ignore[arg-type]
    assert datasets.LISTINGS.frame_schema is ListingSchema


def _item(country: str) -> WorkItem:
    return WorkItem(dataset="listings", entity=country, interval=None)


@pytest.fixture
def store(replay: YFReplay, tmp_path: Path) -> Iterator[DuckDBSourceStore]:
    provider = YFinanceProvider(tmp_path, FakeClock(NOW))
    s = DuckDBSourceStore(
        tmp_path / "sources.duckdb",
        InMemoryBlobStore(),
        {"listings": LISTINGS},
        {"listings": [provider]},
        clock=FakeClock(NOW),
    )
    yield s
    s.close()


async def test_listings_through_source_store_cached(
    replay: YFReplay, store: DuckDBSourceStore
) -> None:
    first = (await store.get("listings", "CH", None)).frame
    calls = len(replay.calls)
    assert calls >= 1 and len(first) > 0
    second = (await store.get("listings", "CH", None)).frame
    assert len(replay.calls) == calls  # no provider call: served from the store
    assert len(second) == len(first)


def test_provider_normalise_dispatches_listings(tmp_path: Path) -> None:
    provider = YFinanceProvider(tmp_path, FakeClock(NOW))
    raw = RawResponse(
        raw_id="r1", provider="yfinance", dataset="listings", entity="CH", interval=None,
        payload_hash="h", fetched_at=NOW, library_version="1.8.0",
    )  # fmt: skip
    frame = provider.normalise(LISTINGS, raw, _load("CH").model_dump())
    ListingSchema.validate(frame)
    assert provider.normaliser_version("listings") == screen_mod.LISTINGS_NORMALISER_VERSION
    assert provider_mod  # imported for the monkeypatch targets above


def test_normalise_uses_the_injected_mic_function() -> None:
    def mic(symbol: str) -> str:
        if symbol.startswith("B"):
            raise ValueError("unknown suffix")
        return "XTST"

    frame = normalise_listings(
        YFScreenPayload(country="GB", total=2, quotes=[_quote("A.L"), _quote("B.ZZ")]), mic
    )
    assert list(frame["exchange"]) == ["XTST", ""]
    assert list(frame["quality"]) == ["ok", "rejected"]


def test_market_cap_converted_to_the_quoted_unit() -> None:
    payload = YFScreenPayload(
        country="GB",
        total=3,
        quotes=[
            _quote("A.L", marketCap=2e9),  # GBp: Yahoo's cap is in pounds, price in pence
            _quote("B.L", currency="GBP", marketCap=2e9),
            _quote("C.L", currency="USD", marketCap=2e9),
        ],
    )
    frame = normalise_listings(payload, symbol_mic).set_index("symbol")
    assert frame["market_cap"].to_dict() == {"A.L": 2e11, "B.L": 2e9, "C.L": 2e9}
    assert frame["price"].to_dict() == {"A.L": 100.0, "B.L": 100.0, "C.L": 100.0}  # price untouched


def test_recorded_gb_caps_in_pence() -> None:
    frame = normalise_listings(_load("GB"), symbol_mic).set_index("symbol")
    assert 5e10 < frame.loc["BP.L", "market_cap"] / 100 < 4e11  # about GBP 86bn, held in pence


def test_suffix_ax_vi() -> None:
    assert symbol_mic("BHP.AX") == "XASX"
    assert symbol_mic("VOE.VI") == "XWBO"


@pytest.mark.parametrize(
    ("code", "mic"),
    [("NYQ", "XNYS"), ("NMS", "XNAS"), ("NGM", "XNAS"), ("NCM", "XNAS"), ("ASE", "XASE")],
)
def test_us_quote_exchange_to_mic(code: str, mic: str) -> None:
    payload = YFScreenPayload(
        country="US", total=1, quotes=[_quote("AAPL", exchange=code, currency="USD")]
    )
    frame = normalise_listings(payload, symbol_mic)
    assert frame.iloc[0]["exchange"] == mic and frame.iloc[0]["quality"] == "ok"


@pytest.mark.parametrize("code", ["PNK", "OID", "XYZ", None])
def test_us_otc_quote_rejected(code: str | None) -> None:
    extra = {} if code is None else {"exchange": code}
    payload = YFScreenPayload(
        country="US", total=1, quotes=[_quote("NSRGY", currency="USD", **extra)]
    )
    row = normalise_listings(payload, symbol_mic).iloc[0]
    assert row["quality"] == "rejected" and row["exchange"] == ""
    assert list(row["quality_reasons"]) == [f"unknown_exchange:{code or 'missing'}"]
