"""yfinance equity screen: the stored raw model, the paginated fetch, and the `listings` normalisation.

The population snapshot of one region comes from here (finance.md, "yfinance screen"). Region is an
ISO 3166 alpha-2 country code on our side; the Yahoo screen region code and every other Yahoo quirk
stay in this module, so the `listings` contract is replaceable by a paid feed.
"""

from collections.abc import Callable
from typing import Any

import pandas as pd
import yfinance as yf
from pydantic import BaseModel
from yfinance import EquityQuery

from alpha_nodes.units import MINOR_UNITS, to_major

LISTINGS_NORMALISER_VERSION = "2"
"""Bump when `normalise_listings` changes behaviour; the store then renormalises.

2: `market_cap` is in the quoted currency's unit (Yahoo reports it in the major unit even for GBp
quotes, so it is multiplied by the minor-unit divisor); stored v1 listings need `renormalise`.
"""

PAGE_SIZE = 250
"""Yahoo's maximum `size` per screen request (`yf.screen` refuses more)."""

_YAHOO_REGION_CODES = (
    "ae ar at au be br ca ch cl cn co cz de dk ee eg es fi fr gb gr hk hu id ie il in is it jp "
    "kr kw lk lt lv mx my nl no nz pe ph pk pl pt qa ro ru sa se sg sr th tr tw us ve vn za"
)
YAHOO_REGION: dict[str, str] = {code: code for code in _YAHOO_REGION_CODES.split()}
"""ISO 3166 alpha-2 code (lower case) -> the region code Yahoo's screen filter takes.

Yahoo's codes happen to equal ISO's for every region it lists (yfinance 1.8.0
`EQUITY_SCREENER_EQ_MAP["region"]`); the map is explicit so a code Yahoo does not support is an
error naming it, never a silent empty screen.
"""

_QUOTE_FIELDS = (
    "symbol",
    "longName",
    "shortName",
    "currency",
    "regularMarketPrice",
    "marketCap",
    "averageDailyVolume3Month",
)
"""The screen-quote fields the normaliser reads; everything else Yahoo sends is dropped."""


class YFScreenPayload(BaseModel):
    """The collected pages of one region's equity screen, reduced to the fields we normalise.

    Stored as the raw payload; facts are rebuilt from it on renormalise (core.md, Source store).
    `total` is Yahoo's reported result count; `quotes` holds every page, in screen order.
    """

    region: str
    total: int
    quotes: list[dict[str, Any]]


class ScreenError(Exception):
    """A screen fetch that cannot be trusted: a short count or a premature empty page."""


def fetch_screen(
    region: str, *, page_size: int = PAGE_SIZE, session: Any = None
) -> YFScreenPayload:
    """Every page of the equity screen for `region` (ISO alpha-2), or raises; never a partial result.

    Pages are requested sorted by ticker, so offsets stay stable across the walk. A failing page
    propagates its exception; pages that do not add up to Yahoo's reported `total` raise
    `ScreenError`. An unsupported region raises `ValueError` naming it.
    """
    try:
        yahoo_region = YAHOO_REGION[region]
    except KeyError:
        raise ValueError(
            f"unknown region {region!r}: not an ISO 3166 alpha-2 code Yahoo screens"
        ) from None
    query = EquityQuery("eq", ["region", yahoo_region])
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
            f"screen {region!r}: collected {len(quotes)} quotes, Yahoo reported {total}"
        )
    return YFScreenPayload(region=region, total=total, quotes=quotes)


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
    exchange is `mic(symbol)`, the MIC of the symbol's Yahoo suffix (the provider passes
    `symbol_mic`, which raises ValueError for a suffix it does not know); a suffix we do not map
    (Cboe, Aquis and similar secondary venues) makes the row `rejected` with
    `unknown_exchange_suffix:<suffix>` and an empty exchange, so it is stored but hidden from
    the default read. A missing currency is likewise `rejected` (`no_currency`). Price, market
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
        try:
            exchange = mic(symbol)
        except ValueError:
            exchange = ""
            reasons.append(f"unknown_exchange_suffix:{symbol.rpartition('.')[2]}")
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
