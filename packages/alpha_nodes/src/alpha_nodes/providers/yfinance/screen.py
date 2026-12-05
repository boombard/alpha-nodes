"""yfinance equity screen: the stored raw model, the paginated fetch, and the `listings` normalisation.

The listings of one country come from here (finance.md, "yfinance screen"). The country is an
upper-case ISO 3166 alpha-2 code on our side; Yahoo's screen "region" code and every other Yahoo
quirk stay in this module, so the `listings` contract is replaceable by a paid feed.
"""

from collections.abc import Callable
from typing import Any

import pandas as pd
import yfinance as yf
from pydantic import BaseModel
from yfinance import EquityQuery

from alpha_nodes.geography import is_country
from alpha_nodes.units import MINOR_UNITS, to_major

LISTINGS_NORMALISER_VERSION = "3"
"""Bump when `normalise_listings` changes behaviour; the store then renormalises.

2: `market_cap` is in the quoted currency's unit (Yahoo reports it in the major unit even for GBp
quotes, so it is multiplied by the minor-unit divisor); stored v1 listings need `renormalise`.

3: a symbol without a suffix (US) takes its MIC from the quote's Yahoo `exchange` code
(`YAHOO_US_EXCHANGE_MIC`); OTC and unknown codes make the row `rejected`.

Stored v2 payloads have no `exchange` field (it was dropped), so renormalising them marks every US
row `rejected` (`unknown_exchange:missing`): US listings stored before v3 must be fetched again.
"""

PAGE_SIZE = 250
"""Yahoo's maximum `size` per screen request (`yf.screen` refuses more)."""

_YAHOO_REGION_CODES = (
    "ae ar at au be br ca ch cl cn co cz de dk ee eg es fi fr gb gr hk hu id ie il in is it jp "
    "kr kw lk lt lv mx my nl no nz pe ph pk pl pt qa ro ru sa se sg sr th tr tw us ve vn za"
)
YAHOO_SCREEN_COUNTRY: dict[str, str] = {code.upper(): code for code in _YAHOO_REGION_CODES.split()}
"""Canonical country (upper-case ISO 3166 alpha-2) -> the code Yahoo's screen filter takes.

Yahoo calls this filter "region" (yfinance 1.8.0 `EQUITY_SCREENER_EQ_MAP["region"]`); that word
stays inside this adapter. A country absent here is one Yahoo cannot screen: `fetch_screen`
returns an empty payload for it, which the provider reports as `empty` ("not covered").
"""

YAHOO_US_EXCHANGE_MIC: dict[str, str] = {
    "NYQ": "XNYS",
    "NMS": "XNAS",
    "NGM": "XNAS",
    "NCM": "XNAS",
    "ASE": "XASE",
}
"""Yahoo quote `exchange` code of a suffix-less (US) symbol -> MIC. Anything else (PNK, OID and other
OTC codes, or a code we do not know) is rejected, so an OTC line never reads as tradable."""

_QUOTE_FIELDS = (
    "symbol",
    "longName",
    "shortName",
    "currency",
    "regularMarketPrice",
    "marketCap",
    "averageDailyVolume3Month",
    "exchange",
)
"""The screen-quote fields the normaliser reads; everything else Yahoo sends is dropped."""


class YFScreenPayload(BaseModel):
    """The collected pages of one country's equity screen, reduced to the fields we normalise.

    Stored as the raw payload; facts are rebuilt from it on renormalise (core.md, Source store).
    `total` is Yahoo's reported result count; `quotes` holds every page, in screen order.
    """

    country: str
    total: int
    quotes: list[dict[str, Any]]


class ScreenError(Exception):
    """A screen fetch that cannot be trusted: a short count or a premature empty page."""


def fetch_screen(
    country: str, *, page_size: int = PAGE_SIZE, session: Any = None
) -> YFScreenPayload:
    """Every page of the equity screen for `country` (upper-case ISO alpha-2), or raises; never partial.

    Pages are requested sorted by ticker, so offsets stay stable across the walk. A failing page
    propagates its exception; pages that do not add up to Yahoo's reported `total` raise
    `ScreenError`. A known country Yahoo cannot screen gives an empty payload (no request is made; the provider
    reports `empty`, which the population turns into a "not covered" note); anything that is not an
    upper-case ISO country code (e.g. lower case) raises `ValueError` naming it.
    """
    try:
        yahoo_code = YAHOO_SCREEN_COUNTRY[country]
    except KeyError:
        if is_country(country):
            return YFScreenPayload(country=country, total=0, quotes=[])
        raise ValueError(
            f"unknown country {country!r}: not an upper-case ISO 3166 alpha-2 code"
        ) from None
    query = EquityQuery("eq", ["region", yahoo_code])
    quotes: list[dict[str, Any]] = []
    total = 0
    offset = 0
    while True:
        page = yf.screen(
            query, offset=offset, size=page_size, sortField="ticker", sortAsc=True, session=session
        )
        total = int(page["total"])
        batch = page.get("quotes") or []
        quotes += [{k: q[k] for k in _QUOTE_FIELDS if k in q} for q in batch]
        offset += len(batch)
        if offset >= total or not batch:
            break
    if len(quotes) != total:
        raise ScreenError(
            f"screen {country!r}: collected {len(quotes)} quotes, Yahoo reported {total}"
        )
    return YFScreenPayload(country=country, total=total, quotes=quotes)


def has_exchange_suffix(symbol: str) -> bool:
    """True when a Yahoo symbol carries an exchange suffix (`BP.L`); a suffix-less symbol is a US listing."""
    head, dot, _ = symbol.rpartition(".")
    return bool(dot and head)


def _positive(value: Any, *, allow_zero: bool = False) -> float | None:
    """`value` as a float when it is a number above zero (or zero when allowed), else None."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if value > 0 or (allow_zero and value == 0) else None


def _name(quote: dict[str, Any]) -> str | None:
    """Long name, else short name, else None."""
    for key in ("longName", "shortName"):
        value = quote.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return None


def normalise_listings(payload: YFScreenPayload, mic: Callable[[str], str]) -> pd.DataFrame:
    """Map a screen payload to `ListingSchema` rows plus the `NormalisedMeta` columns.

    A quote without a symbol is dropped, and a repeated symbol keeps its first occurrence. The
    exchange of a suffixed symbol is `mic(symbol)`, the MIC of its Yahoo suffix (the provider passes
    `symbol_mic`, which raises ValueError for a suffix it does not know); a suffix we do not map
    (Cboe, Aquis and similar secondary venues) makes the row `rejected` with
    `unknown_exchange_suffix:<suffix>` and an empty exchange, so it is stored but hidden from
    the default read. A symbol without a suffix (US) takes its MIC from the quote's Yahoo `exchange`
    code (`YAHOO_US_EXCHANGE_MIC`); an OTC, unknown or missing code is `rejected` with
    `unknown_exchange:<code>` (`missing` when absent). A missing currency is likewise `rejected`
    (`no_currency`). Price, market
    cap and volume that are missing or non-positive become null, never 0. `known_at` is NaT, so
    the store stamps first sight.

    Yahoo's `marketCap` is in the major unit even when `currency` is a minor unit (BP.L: price in
    pence, cap in pounds); it is multiplied by the minor-unit divisor so `price` and `market_cap`
    are both in `currency`'s unit, as `ListingSchema` states.
    """
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for quote in payload.quotes:
        symbol = quote.get("symbol")
        if not isinstance(symbol, str) or not symbol or symbol in seen:
            continue
        seen.add(symbol)
        reasons: list[str] = []
        exchange = ""
        if has_exchange_suffix(symbol):
            try:
                exchange = mic(symbol)
            except ValueError:
                reasons.append(f"unknown_exchange_suffix:{symbol.rpartition('.')[2]}")
        else:
            code = quote.get("exchange")
            exchange = YAHOO_US_EXCHANGE_MIC.get(code, "") if isinstance(code, str) else ""
            if not exchange:
                reasons.append(
                    f"unknown_exchange:{code if isinstance(code, str) and code else 'missing'}"
                )
        currency = quote.get("currency")
        if not isinstance(currency, str) or not currency:
            currency = ""
            reasons.append("no_currency")
        market_cap = _positive(quote.get("marketCap"))
        if market_cap is not None and currency in MINOR_UNITS:
            market_cap *= to_major(currency)[1]
        rows.append(
            {
                "symbol": symbol,
                "name": _name(quote),
                "exchange": exchange,
                "currency": currency,
                "price": _positive(quote.get("regularMarketPrice")),
                "market_cap": market_cap,
                "avg_volume_3m": _positive(quote.get("averageDailyVolume3Month"), allow_zero=True),
                "repairs": [],
                "quality": "rejected" if reasons else "ok",
                "quality_reasons": reasons,
            }
        )
    frame = pd.DataFrame(
        rows,
        columns=[
            "symbol", "name", "exchange", "currency", "price", "market_cap", "avg_volume_3m",
            "repairs", "quality", "quality_reasons",
        ],
    )  # fmt: skip
    for column in ("price", "market_cap", "avg_volume_3m"):
        frame[column] = frame[column].astype("float64")
    frame["known_at"] = pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns, UTC]")
    return frame
