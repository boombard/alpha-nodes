"""yfinance profile payloads: the stored raw model, and its normalisation to `profile`.

See documentation/design/finance.md, "yfinance fetching and throttling" (Profile cost) and
"Data quality: yfinance quirks" (principles 1 and 2).
"""

import json
import re
from datetime import UTC, date, datetime
from typing import Any

import pandas as pd
from pydantic import BaseModel

from alpha_nodes.geography import countries
from alpha_nodes.sectors import INDUSTRY_BANKS, INDUSTRY_INSURANCE, INDUSTRY_INVESTMENT_FUNDS
from alpha_nodes.units import to_major

PROFILE_NORMALISER_VERSION = "5"
"""Bump when `normalise_profile` changes behaviour.

Nothing renormalises stored profiles automatically: the store stamps `normaliser_version` on write
but never compares it on read, and profiles have a 90-day TTL. Run
`store.renormalise("profile", "yfinance")` (no CLI command exists) after a bump, or industry-based
abstains (v5) silently never fire on stored profiles.


2: `sector` is a canonical `SECTORS` name (mapped from Yahoo's); stored v1 profiles need `renormalise`.
3: `country` is an upper-case ISO 3166 alpha-2 code (mapped from Yahoo's country name); stored v2
profiles need `renormalise`.
4: `YAHOO_COUNTRIES` is built from the M49 country names plus `_YAHOO_COUNTRY_ALIASES`; stored v3
profiles need `renormalise`.
5: `industry` is a canonical `FINANCIAL_INDUSTRIES` name for banks, insurers and closed-end funds
(`canonical_industry`); stored v4 profiles need `renormalise`.
"""

YAHOO_SECTORS: dict[str, str] = {
    "Communication Services": "Communication Services",
    "Consumer Cyclical": "Consumer Discretionary",
    "Consumer Defensive": "Consumer Staples",
    "Energy": "Energy",
    "Financial Services": "Financials",
    "Healthcare": "Health Care",
    "Industrials": "Industrials",
    "Technology": "Information Technology",
    "Basic Materials": "Materials",
    "Real Estate": "Real Estate",
    "Utilities": "Utilities",
}
"""Yahoo's sector names -> the canonical `alpha_nodes.sectors.SECTORS`. A name not here is never guessed."""

_YAHOO_INDUSTRY_PREFIXES: dict[str, str] = {
    "Banks - ": INDUSTRY_BANKS,
    "Insurance - ": INDUSTRY_INSURANCE,
    "Closed-End Fund - ": INDUSTRY_INVESTMENT_FUNDS,
}
"""Prefixes of Yahoo's industry names -> canonical industry. Insurance brokers and asset managers are
operating businesses and keep Yahoo's label."""


def canonical_industry(raw: str | None) -> str | None:
    """Yahoo's industry mapped to a canonical not-applicable industry, else the label unchanged."""
    if raw is None:
        return None
    return next((v for k, v in _YAHOO_INDUSTRY_PREFIXES.items() if raw.startswith(k)), raw)


_YAHOO_COUNTRY_ALIASES: dict[str, str] = {
    "United Kingdom": "GB", "United States": "US", "Czech Republic": "CZ",
    "Hong Kong": "HK", "Macau": "MO", "South Korea": "KR", "North Korea": "KP",
    "Russia": "RU", "Turkey": "TR", "Vietnam": "VN", "Netherlands": "NL", "Taiwan": "TW",
    "Iran": "IR", "Syria": "SY", "Laos": "LA", "Moldova": "MD", "Tanzania": "TZ",
    "Venezuela": "VE", "Bolivia": "BO", "Brunei": "BN", "Palestine": "PS",
    "Ivory Coast": "CI", "Macedonia": "MK", "Cape Verde": "CV", "Swaziland": "SZ",
    "Falkland Islands": "FK", "Vatican City": "VA", "Micronesia": "FM", "East Timor": "TL",
    "Congo (Kinshasa)": "CD", "Congo (Brazzaville)": "CG", "Curacao": "CW",
    "U.S. Virgin Islands": "VI", "British Virgin Islands": "VG",
}  # fmt: skip
"""Yahoo country names that differ from the M49 names in `countries()`, -> upper-case ISO alpha-2."""

YAHOO_COUNTRIES: dict[str, str] = {
    **{c.name: c.code for c in countries().values()},
    **_YAHOO_COUNTRY_ALIASES,
}
"""Yahoo's country names -> upper-case ISO 3166 alpha-2: the M49 names, then the aliases.

A name not here is never guessed (`unmapped_country:<raw>`)."""


class YFProfilePayload(BaseModel):
    """The verbatim `Ticker.info` and ISIN for one symbol, JSON-safe; stored as the raw payload.

    Facts are rebuilt from this on renormalise (core.md, Source store).
    """

    symbol: str
    info: dict[str, Any]  # Ticker.info
    isin: str | None  # Ticker.isin; None when Yahoo returns "-" or nothing


def payload_from_ticker(symbol: str, info: dict[str, Any], isin: object) -> YFProfilePayload:
    """Capture `Ticker.info` and `Ticker.isin` as a `YFProfilePayload` (JSON-safe copy).

    Yahoo answers "-" (or nothing) when it has no ISIN; that becomes None.
    """
    return YFProfilePayload(
        symbol=symbol,
        info=json.loads(json.dumps(info, default=str)),
        isin=isin if isinstance(isin, str) and isin not in ("", "-") else None,
    )


def is_valid_isin(code: str) -> bool:
    """True for a well-formed ISIN: 2 letters, 9 alphanumerics, Luhn check digit (ISO 6166)."""
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", code):
        return False
    digits = "".join(str(int(c, 36)) for c in code)  # letters become 10..35
    total = 0
    for pos, ch in enumerate(reversed(digits)):
        d = int(ch)
        if pos % 2 == 1:
            d *= 2
            d = d - 9 if d > 9 else d
        total += d
    return total % 10 == 0


def _text(info: dict[str, Any], key: str) -> str | None:
    """A non-blank string field of `.info`, else None."""
    value = info.get(key)
    return value if isinstance(value, str) and value.strip() else None


def _listing_date(info: dict[str, Any]) -> date | None:
    """First trade date (UTC day); None when Yahoo gave none."""
    millis = info.get("firstTradeDateMilliseconds")
    seconds = info.get("firstTradeDateEpochUtc")  # the name the design guessed; absent in 1.8.0
    if isinstance(millis, int | float):
        return datetime.fromtimestamp(millis / 1000, UTC).date()
    if isinstance(seconds, int | float):
        return datetime.fromtimestamp(seconds, UTC).date()
    return None


def normalise_profile(payload: YFProfilePayload, mic: str) -> pd.DataFrame:
    """Map a profile payload to one `ProfileSchema` row plus the `NormalisedMeta` columns.

    Only identity, listing facts, currencies and share count are taken; Yahoo's ratios and
    market cap are ignored (finance.md, principle 1). The trading currency is converted to
    its major unit (`minor_unit` repair). A missing or non-positive share count becomes NaN
    and the row `suspect` (`no_shares`); an ISIN that fails shape or check digit becomes None
    and the row `suspect` (`bad_isin`); a missing name makes it `rejected`. Differing
    trading and reporting currencies are normal (BP.L) and not flagged. A missing trading
    currency raises ValueError: there is no honest placeholder. Yahoo's sector is mapped to the
    canonical `SECTORS`; a name not in `YAHOO_SECTORS` becomes null and the row `suspect`
    (`unmapped_sector:<raw>`); country is mapped to ISO alpha-2 through `YAHOO_COUNTRIES` the same
    way (`unmapped_country:<raw>`). `known_at` is NaT, so the
    store stamps first sight.
    """
    info = payload.info
    currency = info.get("currency")
    if currency is None:
        raise ValueError(f"{payload.symbol}: Yahoo info has no trading currency")
    trading, divisor = to_major(str(currency))
    reporting: str | None = None
    reasons: list[str] = []
    sector: str | None = None
    if (raw_sector := _text(info, "sector")) is not None:
        sector = YAHOO_SECTORS.get(raw_sector)
        if sector is None:
            reasons.append(f"unmapped_sector:{raw_sector}")
    country: str | None = None
    if (raw_country := _text(info, "country")) is not None:
        country = YAHOO_COUNTRIES.get(raw_country)
        if country is None:
            reasons.append(f"unmapped_country:{raw_country}")
    if (financial := _text(info, "financialCurrency")) is not None:
        try:
            reporting = to_major(financial)[0]
        except ValueError:
            reasons.append("bad_reporting_currency")
    isin = payload.isin
    if isin is not None and not is_valid_isin(isin):
        isin = None
        reasons.append("bad_isin")
    shares = info.get("sharesOutstanding")
    if not isinstance(shares, int | float) or shares <= 0:
        shares = None
        reasons.append("no_shares")
    name = _text(info, "longName") or _text(info, "shortName")
    rejected = name is None
    quality = "rejected" if rejected else ("suspect" if reasons else "ok")
    return pd.DataFrame(
        {
            "name": [name or ""],
            "isin": [isin],
            "exchange": [mic],
            "country": [country],
            "trading_currency": [trading],
            "reporting_currency": [reporting],
            "sector": [sector],
            "industry": [canonical_industry(_text(info, "industry"))],
            "shares_outstanding": pd.array([shares], dtype="float64"),
            "listing_date": pd.to_datetime([_listing_date(info)]).astype("datetime64[ns]"),
            "business_summary": [_text(info, "longBusinessSummary")],
            "repairs": [["minor_unit"] if divisor != 1 else []],
            "quality": [quality],
            "quality_reasons": [(["no_name"] if rejected else []) + reasons],
            "known_at": pd.to_datetime([None], utc=True).astype("datetime64[ns, UTC]"),
        }
    )
