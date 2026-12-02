"""The finance `listing_screen` population: screened listings, filtered in USD, de-duplicated.

Provider-neutral: it reads the canonical `listings`, `profile` and `fx` datasets through the
source store (`services["sources"]`), whichever provider the config wires to them, and imports
nothing from `providers/`. See documentation/design/finance.md, Universe campaign, and
documentation/design/core.md, Campaigns.
"""

import re
from collections.abc import Mapping
from datetime import timedelta
from typing import Any, ClassVar

import pandas as pd
from lensgraph.campaign.models import Exclusion, PopulationSnapshot
from lensgraph.campaign.population import Population
from lensgraph.sources import DateInterval, SourceUnavailable
from lensgraph.types import CandidateRef
from pydantic import Field, field_validator

from alpha_nodes.sectors import SECTORS
from alpha_nodes.units import to_major

EXCHANGE_COUNTRY: dict[str, str] = {
    "XLON": "GB", "XPAR": "FR", "XAMS": "NL", "XBRU": "BE", "XLIS": "PT", "XDUB": "IE",
    "XETR": "DE", "XMIL": "IT", "XMAD": "ES", "XSWX": "CH", "XSTO": "SE", "XCSE": "DK",
    "XOSL": "NO", "XHEL": "FI", "XNYS": "US",
}  # fmt: skip
"""MIC -> ISO 3166 alpha-2 (upper case, like `ProfileSchema.country`) of the screened exchanges.

The home-listing rule compares it with the issuer's profile country (see `dedupe_listings`).
"""

_LEGAL_SUFFIXES = frozenset({"plc", "ag", "sa", "se", "nv", "ab", "asa", "spa", "oyj", "as"})
_FX_LOOKBACK = timedelta(days=10)  # covers weekends and holidays when picking the latest rate


def _normalise_name(name: object) -> str:
    """Casefolded name without punctuation and trailing legal suffixes ("Novo Nordisk A/S" -> "novo nordisk")."""
    if not isinstance(name, str):
        return ""
    words = re.sub(r"[^\w\s]", "", name.casefold()).split()
    while words and words[-1] in _LEGAL_SUFFIXES:
        words.pop()
    return " ".join(words)


def _group_key(row: Mapping[str, Any]) -> tuple[str, str]:
    """ISIN when the profile gave one, else the normalised name; a row with neither stands alone."""
    isin = row["isin"]
    if isinstance(isin, str) and isin.strip() not in ("", "-"):
        return ("isin", isin.strip())
    name = _normalise_name(row["name"])
    return ("name", name) if name else ("symbol", str(row["symbol"]))


def dedupe_listings(listings: pd.DataFrame) -> tuple[pd.DataFrame, list[Exclusion]]:
    """Keep one listing per company by the home-listing rule; the dropped ones become exclusions.

    Pure. Input columns: symbol, name, exchange (MIC), isin, country (ISO alpha-2 of the issuer),
    adv_usd. Listings group by ISIN where present, else by normalised name (the ISIN only groups;
    it is never a join key for data). In a group of 2+ the listing whose exchange country equals
    `country` is kept; with none or several such, the highest `adv_usd` among the candidates
    (the matches if several, else all) wins, ties going to the lowest symbol. Dropped listings
    are `Exclusion(reason="duplicate_of <symbol>")`. Returns the kept rows sorted by symbol.
    """
    rows = sorted(listings.to_dict("records"), key=lambda r: str(r["symbol"]))
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(_group_key(row), []).append(row)
    dropped: list[Exclusion] = []
    dropped_symbols: set[str] = set()
    for group in groups.values():
        if len(group) < 2:
            continue
        home = [r for r in group if EXCHANGE_COUNTRY.get(str(r["exchange"])) == r["country"]]

        def liquidity(r: dict[str, Any]) -> float:
            adv = r["adv_usd"]
            return float("-inf") if pd.isna(adv) else float(adv)

        keep = str(min(home or group, key=lambda r: (-liquidity(r), str(r["symbol"])))["symbol"])
        for row in group:
            if row["symbol"] != keep:
                dropped_symbols.add(str(row["symbol"]))
                dropped.append(Exclusion(id=str(row["symbol"]), reason=f"duplicate_of {keep}"))
    kept = [r for r in rows if str(r["symbol"]) not in dropped_symbols]
    frame = pd.DataFrame(kept, columns=list(listings.columns))
    return frame, sorted(dropped, key=lambda e: e.id)


class ListingScreen(Population):
    """The full screened listing set of some regions, filtered in USD, with canonical sectors.

    Registered as the campaign population `listing_screen` (documentation/design/finance.md,
    Universe campaign). Members are `CandidateRef(id=symbol)` with attrs sector, country,
    exchange, mcap_usd, adv_usd and name; every listing left out is an `Exclusion` with a
    counted reason. Profiles are fetched only for listings that pass the USD filters.

    Args:
        regions: ISO 3166 alpha-2 codes, lower case (the `listings` entities).
        min_mcap_usd: minimum market cap in USD.
        min_adv_usd: minimum 3-month average daily traded value in USD
            (`avg_volume_3m * price`, converted like the market cap).
        exclude_sectors: canonical `SECTORS` names to leave out.
    """

    name: ClassVar[str] = "listing_screen"
    regions: list[str] = Field(min_length=1)
    min_mcap_usd: float = Field(ge=0)
    min_adv_usd: float = Field(ge=0)
    exclude_sectors: list[str] = Field(default_factory=list)

    @field_validator("regions")
    @classmethod
    def _regions_alpha2(cls, regions: list[str]) -> list[str]:
        for region in regions:
            if not re.fullmatch(r"[a-z]{2}", region):
                raise ValueError(f"region {region!r} is not a lower-case ISO 3166 alpha-2 code")
        return regions

    @field_validator("exclude_sectors")
    @classmethod
    def _sectors_canonical(cls, sectors: list[str]) -> list[str]:
        for sector in sectors:
            if sector not in SECTORS:
                raise ValueError(
                    f"unknown sector {sector!r}; canonical sectors: {', '.join(SECTORS)}"
                )
        return sectors

    async def snapshot(self, services: Mapping[str, Any]) -> PopulationSnapshot:
        """Screen, filter in USD, attach profile sector and country, de-duplicate; sorted by symbol.

        Uses the latest stored fx rate on or before today on the store's clock
        (`services["sources"].clock`; one fetch per currency). A provider `GlobalFailure` propagates; per-listing failures are exclusions.
        """
        store = services["sources"]
        today = store.clock.now().date()
        listings = await self._load_listings(store)
        excluded: list[Exclusion] = []
        rates = await _fx_rates(store, set(listings["major"].dropna()), today)

        passed: list[dict[str, Any]] = []
        for row in listings.to_dict("records"):
            reason, mcap, adv = self._usd_check(row, rates)
            if reason:
                excluded.append(Exclusion(id=str(row["symbol"]), reason=reason))
            else:
                passed.append({"symbol": row["symbol"], "exchange": row["exchange"], "name": row["name"],
                               "mcap_usd": mcap, "adv_usd": adv})  # fmt: skip

        profiles = await _load_profiles(store, [p["symbol"] for p in passed])
        survivors: list[dict[str, Any]] = []
        for item in passed:
            profile = profiles.get(item["symbol"])
            reason = None
            if profile is None:
                reason = "no profile"
            elif not isinstance(profile["sector"], str):
                reason = "no sector"
            elif profile["sector"] in self.exclude_sectors:
                reason = "excluded sector"
            if reason:
                excluded.append(Exclusion(id=item["symbol"], reason=reason))
                continue
            assert profile is not None
            survivors.append({**item, "sector": profile["sector"], "isin": profile["isin"],
                              "country": profile["country"], "profile_name": profile["name"]})  # fmt: skip

        members: list[CandidateRef] = []
        if survivors:
            frame = pd.DataFrame(survivors)
            frame["name"] = frame["name"].where(frame["name"].notna(), frame["profile_name"])
            kept, duplicates = dedupe_listings(frame)
            excluded.extend(duplicates)
            for row in kept.to_dict("records"):
                country, name = row["country"], row["name"]
                members.append(CandidateRef(id=str(row["symbol"]), attrs={
                    "sector": str(row["sector"]),
                    "country": country if isinstance(country, str) else EXCHANGE_COUNTRY.get(str(row["exchange"])),
                    "exchange": str(row["exchange"]),
                    "mcap_usd": float(row["mcap_usd"]),
                    "adv_usd": float(row["adv_usd"]),
                    "name": name if isinstance(name, str) else None,
                }))  # fmt: skip
        members.sort(key=lambda m: m.id)
        return PopulationSnapshot(
            members=members, excluded=sorted(excluded, key=lambda e: (e.id, e.reason))
        )

    async def _load_listings(self, store: Any) -> pd.DataFrame:
        """The regions' listings in one frame, first occurrence of a symbol wins; adds `major` and `divisor`."""
        frames = [(await store.get("listings", region)).frame for region in self.regions]
        columns = ["symbol", "name", "exchange", "currency", "price", "market_cap", "avg_volume_3m"]
        frame = pd.concat([f[columns] for f in frames], ignore_index=True).drop_duplicates("symbol")
        majors, divisors = [], []
        for currency in frame["currency"]:
            try:
                major, divisor = to_major(str(currency))
            except ValueError:
                major, divisor = None, 1
            majors.append(major)
            divisors.append(divisor)
        return frame.assign(major=majors, divisor=divisors)

    def _usd_check(
        self, row: Mapping[str, Any], rates: Mapping[str, float]
    ) -> tuple[str | None, float, float]:
        """(exclusion reason or None, market cap in USD, average daily traded value in USD)."""
        rate = rates.get(row["major"]) if isinstance(row["major"], str) else None
        if rate is None:
            return f"no fx rate for {row['currency']}", 0.0, 0.0
        if pd.isna(row["market_cap"]):
            return "no market cap", 0.0, 0.0
        mcap = float(row["market_cap"]) / row["divisor"] * rate
        if mcap < self.min_mcap_usd:
            return "below min_mcap_usd", mcap, 0.0
        if pd.isna(row["price"]) or pd.isna(row["avg_volume_3m"]):
            return "below min_adv_usd", mcap, 0.0
        adv = float(row["avg_volume_3m"]) * float(row["price"]) / row["divisor"] * rate
        if adv < self.min_adv_usd:
            return "below min_adv_usd", mcap, adv
        return None, mcap, adv


async def _fx_rates(store: Any, currencies: set[str], today: Any) -> dict[str, float]:
    """USD per unit for each major currency on or before `today`; a currency with no rate is absent."""
    rates: dict[str, float] = {"USD": 1.0}
    interval = DateInterval(start=today - _FX_LOOKBACK, end=today)
    for currency in sorted(currencies - {"USD"}):
        try:
            frame = (await store.get("fx", currency, interval)).frame
        except SourceUnavailable:
            continue
        frame = frame[frame["date"].dt.date <= today]
        if not frame.empty:
            rates[currency] = float(frame.sort_values("date")["usd_per_unit"].iloc[-1])
    return rates


async def _load_profiles(store: Any, symbols: list[str]) -> dict[str, dict[str, Any]]:
    """Profile row (name, isin, country, sector) per symbol; symbols without a usable profile are absent."""
    if not symbols:
        return {}
    try:
        await store.ensure("profile", symbols)
    except SourceUnavailable:
        pass  # the entities that did fetch are persisted; the rest read as empty below
    profiles: dict[str, dict[str, Any]] = {}
    for symbol in symbols:
        frame = store.query("profile", symbol).frame
        if not frame.empty:
            row = frame.iloc[-1]
            profiles[symbol] = {
                k: (None if pd.isna(row[k]) else row[k])
                for k in ("name", "isin", "country", "sector")
            }
    return profiles
