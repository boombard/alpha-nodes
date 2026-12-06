"""yfinance profile: normalisation from recorded fixtures, provider fetch, canary comparison."""

import importlib.util
import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pandas as pd
import pandera.pandas as pa
import pytest
import yfinance as yf
import yfinance.cache as yf_cache
from alpha_nodes import datasets
from alpha_nodes.datasets import PROFILE, ProfileSchema
from alpha_nodes.providers.yfinance import provider as provider_mod
from alpha_nodes.providers.yfinance.history import YFHistoryPayload, normalise_prices
from alpha_nodes.providers.yfinance.profile import (
    YAHOO_SECTORS,
    YFPrimaryListing,
    YFProfilePayload,
    normalise_profile,
)
from alpha_nodes.providers.yfinance.provider import YFinanceProvider, symbol_mic
from alpha_nodes.sectors import INDUSTRY_INVESTMENT_FUNDS, SECTORS
from curl_cffi.requests.exceptions import ConnectionError as CurlConnectionError
from curl_cffi.requests.exceptions import HTTPError as CurlHTTPError
from lensgraph.sources import DuckDBSourceStore, FakeClock, NormalisedMeta, RawResponse, WorkItem
from lensgraph.store.memory import InMemoryBlobStore
from yfinance.exceptions import YFRateLimitError, YFTzMissingError

from .conftest import YF_FIXTURES

SYMBOLS = [
    "BP.L",
    "HSBA.L",
    "VOD.L",
    "ASML.AS",
    "SAP.DE",
    "NESN.SW",
    "NOVO-B.CO",
    "AAPL",
    "VUSD.L",
    "BOOT.L",
    "ALCLS.PA",
]
NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


def load(symbol: str) -> YFProfilePayload:
    """A fresh copy of the recorded profile payload, safe to mutate into a variant."""
    return YFProfilePayload.model_validate_json(
        (YF_FIXTURES / f"profile_{symbol}.json").read_text()
    )


def norm(payload: YFProfilePayload) -> pd.DataFrame:
    return normalise_profile(payload, symbol_mic(payload.symbol))


def _canary() -> Any:
    path = Path(__file__).parents[1] / "scripts" / "canary.py"
    spec = importlib.util.spec_from_file_location("canary", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_bp_reports_usd_trades_gbp() -> None:
    payload = load("BP.L")
    assert payload.info["currency"] == "GBp"
    row = norm(payload).iloc[0]
    assert row["trading_currency"] == "GBP"
    assert row["reporting_currency"] == "USD"
    assert row["repairs"] == ["minor_unit"]
    assert row["quality"] == "ok"  # differing currencies are normal, not suspect
    assert row["exchange"] == "XLON"


@pytest.mark.parametrize("symbol", SYMBOLS)
def test_profile_validates_for_every_fixture(symbol: str) -> None:
    frame = norm(load(symbol))
    assert len(frame) == 1
    ProfileSchema.validate(frame)
    NormalisedMeta.validate(frame)
    assert frame["quality"].iloc[0] != "rejected"


def test_dual_listing_has_isin() -> None:
    """AAPL's fixture is the one whose Yahoo `isin` came back well-formed (most are "-")."""
    assert norm(load("AAPL"))["isin"].iloc[0] == "US0378331005"
    assert norm(load("BP.L"))["isin"].iloc[0] is None


def test_listing_date_and_text_fields_mapped() -> None:
    payload = load("BP.L")
    row = norm(payload).iloc[0]
    assert row["listing_date"] == pd.Timestamp("1988-06-30") or row["listing_date"].year == 1988
    assert row["name"] == payload.info["longName"]
    assert row["sector"] == payload.info["sector"]
    assert row["business_summary"] == payload.info["longBusinessSummary"]
    assert row["shares_outstanding"] == payload.info["sharesOutstanding"]


def test_no_yahoo_ratios_ingested() -> None:
    frame = norm(load("BP.L"))
    expected = {*ProfileSchema.to_schema().columns, "repairs", "quality", "quality_reasons"}
    assert set(frame.columns) == {*expected, "known_at"}
    assert "marketCap" not in frame.columns


@pytest.mark.parametrize("bad", [None, 0, -5])
def test_missing_shares_marked_suspect(bad: int | None) -> None:
    payload = load("BP.L")
    if bad is None:
        del payload.info["sharesOutstanding"]
    else:
        payload.info["sharesOutstanding"] = bad
    row = norm(payload).iloc[0]
    assert row["quality"] == "suspect"
    assert row["quality_reasons"] == ["no_shares"]
    assert pd.isna(row["shares_outstanding"])
    ProfileSchema.validate(norm(payload))


def test_etf_fixture_without_shares_is_suspect() -> None:
    assert norm(load("VUSD.L"))["quality"].iloc[0] == "suspect"


def test_missing_name_rejected_and_short_name_is_fallback() -> None:
    payload = load("BP.L")
    short = payload.info["longName"]
    payload.info["shortName"] = short
    del payload.info["longName"]
    assert norm(payload)["name"].iloc[0] == short
    del payload.info["shortName"]
    row = norm(payload).iloc[0]
    assert row["quality"] == "rejected"


def test_valid_isin_kept_and_corrupted_check_digit_dropped() -> None:
    valid = norm(load("AAPL")).iloc[0]
    assert valid["isin"] == "US0378331005"
    assert valid["quality"] == "ok"
    bad = load("AAPL")
    bad.isin = "US0378331006"  # check digit corrupted
    row = norm(bad).iloc[0]
    assert row["isin"] is None
    assert row["quality"] == "suspect"
    assert row["quality_reasons"] == ["bad_isin"]
    bad.isin = "NOTANISIN"  # wrong shape
    assert norm(bad).iloc[0]["quality_reasons"] == ["bad_isin"]


def test_missing_trading_currency_raises() -> None:
    payload = load("BP.L")
    del payload.info["currency"]
    with pytest.raises(ValueError, match="BP.L"):
        norm(payload)


# --- provider -------------------------------------------------------------------------------


class InfoStub:
    """Replacement for `yfinance.Ticker` serving `.info` and `.isin` or raising."""

    def __init__(self) -> None:
        self.answers: dict[str, YFProfilePayload | Exception] = {}

    def __call__(self, symbol: str) -> Any:
        answer = self.answers[symbol]

        class _T:
            @property
            def info(self) -> dict[str, Any]:
                if isinstance(answer, Exception):
                    raise answer
                return answer.info

            @property
            def isin(self) -> str:
                assert isinstance(answer, YFProfilePayload)
                return answer.isin or "-"

        return _T()


@pytest.fixture
def info_stub(monkeypatch: pytest.MonkeyPatch) -> Iterator[InfoStub]:
    stub = InfoStub()
    monkeypatch.setattr(provider_mod.yf, "Ticker", stub)
    monkeypatch.setattr(yf_cache, "set_cache_location", lambda _dir: None)
    saved = (yf.config.debug.hide_exceptions, yf.config.network.retries)
    yield stub
    yf.config.debug.hide_exceptions, yf.config.network.retries = saved


@pytest.fixture
def provider(info_stub: InfoStub, tmp_path: Path) -> YFinanceProvider:
    return YFinanceProvider(tmp_path, FakeClock(NOW))


def _fetch(provider: YFinanceProvider, symbol: str):
    (outcome,) = provider.fetch(
        PROFILE, [WorkItem(dataset="profile", entity=symbol, interval=None)]
    )
    return outcome


def test_profile_in_capabilities_and_fetch_outcomes_classified(
    provider: YFinanceProvider, info_stub: InfoStub
) -> None:
    assert "profile" in provider.capabilities.datasets
    assert provider.capabilities.pit_reliable["profile"] is False
    assert provider.normaliser_version("profile")

    info_stub.answers["BP.L"] = load("BP.L")
    ok = _fetch(provider, "BP.L")
    assert ok.kind == "ok"
    assert ok.settled_through is None
    assert YFProfilePayload.model_validate(ok.payload) == load("BP.L")

    not_found = CurlHTTPError("HTTP Error 404: ")
    not_found.response = SimpleNamespace(status_code=404)  # type: ignore[assignment]
    cases: list[tuple[Exception, str]] = [
        (YFRateLimitError(), "rate_limited"),
        (not_found, "empty"),
        (CurlConnectionError("down"), "unreachable"),
        (RuntimeError("boom"), "error"),
    ]
    for exc, kind in cases:
        info_stub.answers["X.L"] = exc
        assert _fetch(provider, "X.L").kind == kind

    empty = load("BP.L").model_copy(update={"info": {}})
    info_stub.answers["X.L"] = empty
    assert _fetch(provider, "X.L").kind == "empty"


def test_stub_info_for_unknown_symbol_is_empty(
    provider: YFinanceProvider, info_stub: InfoStub
) -> None:
    """Yahoo answers `.info` for an unknown symbol with a non-empty stub, not {}."""
    info_stub.answers["GONE.L"] = YFProfilePayload(
        symbol="GONE.L", info={"trailingPegRatio": None}, isin=None
    )
    outcome = _fetch(provider, "GONE.L")
    assert outcome.kind == "empty"
    assert "no currency" in (outcome.message or "")


def test_unrecognised_currency_in_info_is_error(
    provider: YFinanceProvider, info_stub: InfoStub
) -> None:
    info_stub.answers["ODD.L"] = YFProfilePayload(
        symbol="ODD.L", info={"currency": "pounds", "longName": "Odd plc"}, isin=None
    )
    outcome = _fetch(provider, "ODD.L")
    assert outcome.kind == "error"
    assert "pounds" in (outcome.message or "")


def test_provider_normalise_profile_accepts_stored_dict(provider: YFinanceProvider) -> None:
    payload = load("BP.L")
    raw = RawResponse(
        raw_id="r1",
        provider="yfinance",
        dataset="profile",
        entity="BP.L",
        interval=None,
        payload_hash="h",
        fetched_at=NOW,
        library_version="1.8.0",
    )
    frame = provider.normalise(datasets.PROFILE, raw, payload.model_dump(mode="json"))
    assert frame["trading_currency"].iloc[0] == "GBP"


# --- canary comparison ------------------------------------------------------------------------


@pytest.fixture
def fixture_frame(yf_payload: Callable[[str], YFHistoryPayload]) -> pd.DataFrame:
    return normalise_prices(yf_payload("prices_BP.L"), "XLON")


def test_canary_compare_clean_when_equal(fixture_frame: pd.DataFrame) -> None:
    assert _canary().compare_prices(fixture_frame, fixture_frame.copy()) == []


def test_canary_compare_flags_unit_drift(fixture_frame: pd.DataFrame) -> None:
    scaled = fixture_frame.copy()
    for col in ("open", "high", "low", "close"):
        scaled[col] = scaled[col] * 100
    problems = _canary().compare_prices(fixture_frame, scaled)
    assert any("close" in p for p in problems)


def test_canary_compare_flags_currency_and_repairs(fixture_frame: pd.DataFrame) -> None:
    live = fixture_frame.copy()
    live["currency"] = "USD"
    live["repairs"] = [[] for _ in range(len(live))]
    problems = " | ".join(_canary().compare_prices(fixture_frame, live))
    assert "currency" in problems
    assert "repairs" in problems


def test_canary_compare_flags_dtype_and_column_changes(fixture_frame: pd.DataFrame) -> None:
    live = fixture_frame.copy()
    live["volume"] = live["volume"].astype(float)
    assert any("dtype of volume" in p for p in _canary().compare_prices(fixture_frame, live))
    assert any(
        "columns" in p for p in _canary().compare_prices(fixture_frame, live.drop(columns="open"))
    )


def test_canary_compare_profile_currencies() -> None:
    old = norm(load("BP.L"))
    assert _canary().compare_profile(old, old.copy()) == []
    new = old.copy()
    new["reporting_currency"] = "EUR"
    assert any("reporting_currency" in p for p in _canary().compare_profile(old, new))


@pytest.mark.parametrize("yahoo_name", sorted(YAHOO_SECTORS))
def test_profile_sector_mapped_to_canonical(yahoo_name: str) -> None:
    payload = load("AAPL")
    payload.info["sector"] = yahoo_name
    row = norm(payload).iloc[0]
    assert row["sector"] == YAHOO_SECTORS[yahoo_name]
    assert row["sector"] in SECTORS
    assert row["quality"] == "ok"
    ProfileSchema.validate(norm(payload))


def test_every_canonical_sector_is_reachable_from_yahoo() -> None:
    assert len(SECTORS) == 11 and set(YAHOO_SECTORS.values()) == set(SECTORS)


def test_profile_unmapped_sector_is_null_with_reason() -> None:
    payload = load("AAPL")
    payload.info["sector"] = "Crypto Assets"
    row = norm(payload).iloc[0]
    assert pd.isna(row["sector"])
    assert row["quality"] == "suspect"
    assert "unmapped_sector:Crypto Assets" in row["quality_reasons"]


def test_profile_missing_sector_is_null_without_reason() -> None:
    row = norm(load("VUSD.L")).iloc[0]  # an ETF: Yahoo gives no sector
    assert pd.isna(row["sector"])
    assert not any(r.startswith("unmapped_sector") for r in row["quality_reasons"])


def test_profile_schema_rejects_non_canonical_sector(profile_frame: pd.DataFrame) -> None:
    profile_frame["sector"] = ["Financial Services"]  # Yahoo's name, not ours
    with pytest.raises(pa.errors.SchemaError):
        ProfileSchema.validate(profile_frame)
    profile_frame["sector"] = ["Financials"]
    ProfileSchema.validate(profile_frame)


def test_profile_country_mapped_to_iso_alpha2() -> None:
    assert norm(load("BP.L")).iloc[0]["country"] == "GB"
    assert norm(load("NESN.SW")).iloc[0]["country"] == "CH"


def test_profile_unmapped_country_is_null_with_reason() -> None:
    payload = load("AAPL")
    payload.info["country"] = "Atlantis"
    row = norm(payload).iloc[0]
    assert pd.isna(row["country"])
    assert row["quality"] == "suspect"
    assert "unmapped_country:Atlantis" in row["quality_reasons"]


def test_profile_schema_rejects_non_alpha2_country(profile_frame: pd.DataFrame) -> None:
    profile_frame["country"] = ["United Kingdom"]
    with pytest.raises(pa.errors.SchemaError):
        ProfileSchema.validate(profile_frame)
    profile_frame["country"] = ["GB"]
    ProfileSchema.validate(profile_frame)


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("United Kingdom", "GB"), ("Czech Republic", "CZ"), ("Hong Kong", "HK"),
        ("South Korea", "KR"), ("Germany", "DE"), ("Taiwan", "TW"), ("Russia", "RU"),
        ("Turkey", "TR"), ("Vietnam", "VN"), ("United States", "US"),
    ],
)  # fmt: skip
def test_yahoo_country_aliases(raw: str, code: str) -> None:
    from alpha_nodes.providers.yfinance.profile import YAHOO_COUNTRIES

    assert YAHOO_COUNTRIES[raw] == code


def test_yahoo_countries_are_known_codes_and_unmapped_stays_suspect() -> None:
    from alpha_nodes.geography import is_country
    from alpha_nodes.providers.yfinance.profile import YAHOO_COUNTRIES

    assert all(is_country(c) for c in YAHOO_COUNTRIES.values())
    payload = load("BP.L")
    payload.info["country"] = "Atlantis"
    row = norm(payload).iloc[0]
    assert pd.isna(row["country"]) and row["quality"] == "suspect"


@pytest.mark.parametrize(
    ("raw", "canonical"),
    [
        ("Banks - Regional", "Banks"),
        ("Banks - Diversified", "Banks"),
        ("Insurance - Life", "Insurance"),
        ("Insurance - Property & Casualty", "Insurance"),
        ("Closed-End Fund - Debt", "Investment Funds"),
        ("Closed-End Fund - Equity", "Investment Funds"),
        ("Machinery", "Machinery"),
        ("Insurance Brokers", "Insurance Brokers"),
    ],
)
def test_industry_is_canonicalised_for_not_applicable_groups(raw, canonical):
    from alpha_nodes.providers.yfinance.profile import canonical_industry

    assert canonical_industry(raw) == canonical


# -- funds without a Yahoo sector (TASK-109) ----------------------------------------------------
# Fixtures `profile_{MNKS,HGT,AAS,0QYP,LIN.DE}` are real payloads extracted from the stored raw
# responses (fetched 2026-12-05, yfinance 1.8.0); see fixtures/yfinance/README.md.


@pytest.mark.parametrize("symbol", ["MNKS.L", "HGT.L"])
def test_investment_trust_without_profile_block_is_investment_funds(symbol: str) -> None:
    row = norm(load(symbol)).iloc[0]
    assert row["industry"] == INDUSTRY_INVESTMENT_FUNDS
    assert pd.isna(row["sector"])  # no canonical sector fits a fund; null is deliberate
    assert row["quality"] == "ok"
    ProfileSchema.validate(norm(load(symbol)))


def test_etf_quote_type_is_investment_funds() -> None:
    row = norm(load("VUSD.L")).iloc[0]  # typed signal: quoteType ETF
    assert row["industry"] == INDUSTRY_INVESTMENT_FUNDS


def test_yahoo_industry_label_beats_the_name_heuristic() -> None:
    payload = load("MNKS.L")
    payload.info["industry"] = "Asset Management"
    assert norm(payload).iloc[0]["industry"] == "Asset Management"


def test_fund_like_name_with_a_profile_block_is_not_a_fund() -> None:
    payload = load("AAPL")
    payload.info["longName"] = "Apple Trust Ord"
    payload.info.pop("industry", None)
    assert norm(payload).iloc[0]["industry"] != INDUSTRY_INVESTMENT_FUNDS


def test_operating_company_without_sector_is_unchanged() -> None:
    """A London line of a US company: Yahoo gives no sector or industry; we invent neither."""
    row = norm(load("0QYP.L")).iloc[0]
    assert pd.isna(row["sector"]) and row["industry"] is None
    assert row["country"] == "US"


def test_operating_company_without_profile_block_and_fund_name_is_not_a_fund() -> None:
    row = norm(load("LIN.DE")).iloc[0]  # no profile block, but the name has no fund word
    assert row["industry"] is None


def test_trust_with_unrecognised_name_stays_unclassified() -> None:
    """Documented gap: no typed signal and no fund word in the name."""
    row = norm(load("AAS.L")).iloc[0]  # "Aberdeen Asia Focus PLC"
    assert row["industry"] is None


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Monks Ord", True),
        ("HgCapital Trust Ord", True),
        ("Schroder Asian Total Return Inv. Company", True),
        ("Templeton Emerging Mkts Invmt Tr TEMIT", True),
        ("Ashoka India Equity Investment Ord", True),
        ("Linde plc", False),
        ("Fordham Holdings", False),
        ("Trustpilot Group", False),
    ],
)
def test_fund_name_pattern(name: str, expected: bool) -> None:
    from alpha_nodes.providers.yfinance.profile import looks_like_fund_name

    assert looks_like_fund_name(name) is expected


# -- secondary listings take sector and industry from the primary listing (TASK-109, round 2) ----
# `search_*.json` and `profile_{MSFT,MSF.DE,LIN}.json` were recorded live once (2026-12-06,
# yfinance 1.8.0) by running `YFinanceProvider._primary_listing` for 0QYP.L and LIN.DE; see the
# fixtures README. Variants (a changed sector or website) are mutated copies of those.


class SearchStub:
    """Replacement for `yfinance.Search`: serves recorded `quotes` and counts the calls."""

    def __init__(self) -> None:
        self.quotes: list[dict[str, Any]] = []
        self.error: Exception | None = None
        self.queries: list[str] = []

    def __call__(self, query: str, **_kw: Any) -> Any:
        self.queries.append(query)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(quotes=self.quotes)


@pytest.fixture
def search_stub(monkeypatch: pytest.MonkeyPatch) -> SearchStub:
    stub = SearchStub()
    monkeypatch.setattr(provider_mod.yf, "Search", stub)
    return stub


def recorded_quotes(name: str) -> list[dict[str, Any]]:
    return json.loads((YF_FIXTURES / f"search_{name}.json").read_text())["quotes"]


def _serve_microsoft(search_stub: SearchStub, info_stub: InfoStub) -> None:
    """The recorded Microsoft search plus the profiles of the candidates the adapter probes."""
    search_stub.quotes = recorded_quotes("Microsoft_Corporation")
    info_stub.answers["0QYP.L"] = load("0QYP.L")
    info_stub.answers["MSFT"] = load("MSFT")
    info_stub.answers["MSF.DE"] = load("MSF.DE")


def _fetched(provider: YFinanceProvider, symbol: str) -> YFProfilePayload:
    outcome = _fetch(provider, symbol)
    assert outcome.kind == "ok"
    return YFProfilePayload.model_validate(outcome.payload)


def test_iob_line_gets_primary_listing_sector_with_provenance(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub
) -> None:
    _serve_microsoft(search_stub, info_stub)
    payload = _fetched(provider, "0QYP.L")
    assert payload.primary is not None and payload.primary.symbol == "MSFT"
    assert search_stub.queries == ["Microsoft Corporation"]
    row = norm(payload).iloc[0]
    assert row["sector"] == "Information Technology"
    assert row["industry"] == "Software - Infrastructure"
    assert "sector_from_primary:MSFT" in row["repairs"]
    assert row["quality"] == "ok"
    ProfileSchema.validate(norm(payload))


def test_secondary_lines_record_their_primary_listing(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub
) -> None:
    _serve_microsoft(search_stub, info_stub)
    row = norm(_fetched(provider, "0QYP.L")).iloc[0]
    assert row["primary_listing"] == "MSFT"
    search_stub.quotes = recorded_quotes("Linde_plc")
    info_stub.answers["LIN.DE"] = load("LIN.DE")
    info_stub.answers["LIN"] = load("LIN")
    assert norm(_fetched(provider, "LIN.DE")).iloc[0]["primary_listing"] == "LIN"


def test_listing_without_a_primary_has_null_primary_listing() -> None:
    assert norm(load("0QYP.L")).iloc[0]["primary_listing"] is None


def test_primary_listing_equal_to_own_symbol_is_null() -> None:
    payload = load("0QYP.L")
    payload.primary = YFPrimaryListing(symbol="0QYP.L", sector="Technology", industry="Software - Infrastructure")
    assert norm(payload).iloc[0]["primary_listing"] is None


async def test_store_from_before_primary_listing_upgrades_on_reopen_and_renormalise(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub, tmp_path: Path
) -> None:
    """An old facts_profile (no `primary_listing`) gains the column on reopen; renormalise fills it."""
    _serve_microsoft(search_stub, info_stub)
    path, blobs = tmp_path / "store.duckdb", InMemoryBlobStore()

    def open_store() -> DuckDBSourceStore:
        return DuckDBSourceStore(
            path, blobs, {"profile": PROFILE}, {"profile": [provider]}, clock=FakeClock(NOW)
        )

    store = open_store()
    await store.ensure("profile", ["0QYP.L"])
    store._con.execute("ALTER TABLE facts_profile DROP COLUMN primary_listing")  # a pre-v8 table
    store.close()
    store = open_store()
    try:
        assert store._con.execute("SELECT primary_listing FROM facts_profile").fetchall() == [(None,)]
        assert store.renormalise("profile", "yfinance") == 1
        assert store.query("profile", "0QYP.L").frame.iloc[-1]["primary_listing"] == "MSFT"
    finally:
        store.close()


def test_renormalise_from_stored_payload_keeps_the_primary(provider: YFinanceProvider) -> None:
    """The lookup result lives in the stored raw payload, so `normalise` stays offline."""
    stored = load("0QYP.L").model_dump(mode="json") | {
        "primary": {"symbol": "MSFT", "sector": "Technology", "industry": "Software - Infrastructure"}
    }
    raw = SimpleNamespace()  # unused by the profile mapping
    row = provider.normalise(PROFILE, raw, stored).iloc[0]  # type: ignore[arg-type]
    assert row["sector"] == "Information Technology"


def test_primary_without_a_match_leaves_sector_null(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub
) -> None:
    _serve_microsoft(search_stub, info_stub)
    search_stub.quotes = [{**q, "longname": "Unrelated Holdings"} for q in search_stub.quotes]
    payload = _fetched(provider, "0QYP.L")
    assert payload.primary is None
    row = norm(payload).iloc[0]
    assert pd.isna(row["sector"]) and row["industry"] is None and row["repairs"] == []


def test_primary_with_different_company_name_is_not_a_match(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub
) -> None:
    _serve_microsoft(search_stub, info_stub)
    search_stub.quotes = [{**q, "longname": "Microsoft India Limited"} for q in search_stub.quotes]
    assert _fetched(provider, "0QYP.L").primary is None


def test_ambiguous_primary_candidates_leave_sector_null(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub
) -> None:
    _serve_microsoft(search_stub, info_stub)
    other = info_stub.answers["MSF.DE"]
    assert isinstance(other, YFProfilePayload)
    other.info["sector"] = "Financial Services"  # a different company with the same name
    other.info.pop("website", None)
    assert _fetched(provider, "0QYP.L").primary is None


def test_candidate_with_a_different_website_is_rejected(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub
) -> None:
    _serve_microsoft(search_stub, info_stub)
    for symbol in ("MSFT", "MSF.DE"):
        candidate = info_stub.answers[symbol]
        assert isinstance(candidate, YFProfilePayload)
        candidate.info["website"] = "https://www.example.org"
    assert _fetched(provider, "0QYP.L").primary is None


def test_linde_without_website_takes_the_primary_by_name(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub
) -> None:
    search_stub.quotes = recorded_quotes("Linde_plc")
    info_stub.answers["LIN.DE"] = load("LIN.DE")
    info_stub.answers["LIN"] = load("LIN")
    payload = _fetched(provider, "LIN.DE")
    assert payload.primary is not None and payload.primary.symbol == "LIN"
    row = norm(payload).iloc[0]
    assert row["sector"] == "Materials" and "sector_from_primary:LIN" in row["repairs"]


def test_listing_with_its_own_sector_is_untouched_and_not_searched(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub
) -> None:
    info_stub.answers["AAPL"] = load("AAPL")
    payload = _fetched(provider, "AAPL")
    assert payload.primary is None and search_stub.queries == []
    payload.primary = YFPrimaryListing(symbol="XXXX", sector="Energy", industry="Oil & Gas")
    row = norm(payload).iloc[0]
    assert row["sector"] == "Information Technology"  # never overwritten
    assert not any(r.startswith("sector_from_primary") for r in row["repairs"])


def test_funds_are_not_searched(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub
) -> None:
    info_stub.answers["MNKS.L"] = load("MNKS.L")
    info_stub.answers["VUSD.L"] = load("VUSD.L")
    assert _fetched(provider, "MNKS.L").primary is None
    assert _fetched(provider, "VUSD.L").primary is None
    assert search_stub.queries == []


def test_primary_bank_industry_is_canonical() -> None:
    payload = load("0QYP.L")
    payload.primary = YFPrimaryListing(
        symbol="JPM", sector="Financial Services", industry="Banks - Diversified"
    )
    row = norm(payload).iloc[0]
    assert row["sector"] == "Financials" and row["industry"] == "Banks"


def test_search_failure_is_a_classified_fetch_error_not_a_cached_miss(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub
) -> None:
    info_stub.answers["0QYP.L"] = load("0QYP.L")
    search_stub.error = YFRateLimitError()
    assert _fetch(provider, "0QYP.L").kind == "rate_limited"


def _http_error(status: int) -> CurlHTTPError:
    exc = CurlHTTPError(f"HTTP Error {status}: ")
    exc.response = SimpleNamespace(status_code=status)  # type: ignore[assignment]
    return exc


@pytest.mark.parametrize(
    "failure",
    [
        _http_error(404),
        YFTzMissingError("MSFT"),
        YFProfilePayload(symbol="MSFT", info={}, isin=None),
        YFProfilePayload(symbol="MSFT", info={"longName": "Microsoft Corporation"}, isin=None),
    ],
    ids=["404", "tz_missing", "empty_info", "no_currency"],
)
def test_per_symbol_failure_of_a_candidate_skips_it(
    provider: YFinanceProvider,
    info_stub: InfoStub,
    search_stub: SearchStub,
    failure: Exception | YFProfilePayload,
) -> None:
    _serve_microsoft(search_stub, info_stub)
    info_stub.answers["MSFT"] = failure  # type: ignore[assignment]
    payload = _fetched(provider, "0QYP.L")  # the listing still fetches fine
    assert payload.primary is not None and payload.primary.symbol == "MSF.DE"


@pytest.mark.parametrize(
    ("failure", "kind"),
    [
        (YFRateLimitError(), "rate_limited"),
        (_http_error(403), "rate_limited"),
        (CurlConnectionError("down"), "unreachable"),
        (RuntimeError("boom"), "error"),
    ],
)
def test_retryable_candidate_failure_is_a_retryable_fetch_error(
    provider: YFinanceProvider,
    info_stub: InfoStub,
    search_stub: SearchStub,
    failure: Exception,
    kind: str,
) -> None:
    _serve_microsoft(search_stub, info_stub)
    info_stub.answers["MSFT"] = failure
    assert _fetch(provider, "0QYP.L").kind == kind


def test_empty_search_is_a_retryable_error_not_a_cached_no_match(
    provider: YFinanceProvider, info_stub: InfoStub, search_stub: SearchStub
) -> None:
    _serve_microsoft(search_stub, info_stub)
    search_stub.quotes = []
    outcome = _fetch(provider, "0QYP.L")
    assert outcome.kind == "error" and "empty Yahoo search" in (outcome.message or "")

