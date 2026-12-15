"""The finance `listing_screen` population: screened listings, filtered in USD, de-duplicated.

Provider-neutral: it reads the canonical `listings`, `profile` and `fx` datasets through the
source store (`services["sources"]`), whichever provider the config wires to them, and imports
nothing from `providers/`. See documentation/design/finance/universe.md, Universe campaign, and
documentation/design/core/campaigns.md, Campaigns.
"""

import re
from collections.abc import Mapping
from datetime import timedelta
from typing import Any, ClassVar, Self

import pandas as pd
from lensgraph.campaign.models import Exclusion, PopulationSnapshot
from lensgraph.campaign.population import Population
from lensgraph.sources import DateInterval, SourceUnavailable
from lensgraph.types import CandidateRef
from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from alpha_nodes.brokers import broker_allows, brokers
from alpha_nodes.geography import (
    countries,
    is_country,
    mic_country,
    regions,
    resolve_region,
)
from alpha_nodes.sectors import SECTORS
from alpha_nodes.units import to_major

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


def _group_keys(row: Mapping[str, Any]) -> list[tuple[str, str]]:
    """The identity keys a listing carries: its valid ISIN and its non-empty normalised name (maybe none)."""
    keys: list[tuple[str, str]] = []
    isin = row["isin"]
    if isinstance(isin, str) and isin.strip() not in ("", "-"):
        keys.append(("isin", isin.strip()))
    name = _normalise_name(row["name"])
    if name:
        keys.append(("name", name))
    return keys


def _group_listings(rows: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Connected components of listings linked by a shared ISIN or a shared normalised name (union-find).

    A listing with neither key stands alone. Order within a group follows `rows`.
    """
    parent = list(range(len(rows)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    first_with_key: dict[tuple[str, str], int] = {}
    for i, row in enumerate(rows):
        for key in _group_keys(row):
            parent[find(i)] = find(first_with_key.setdefault(key, i))
    groups: dict[int, list[dict[str, Any]]] = {}
    for i, row in enumerate(rows):
        groups.setdefault(find(i), []).append(row)
    return list(groups.values())


def dedupe_listings(listings: pd.DataFrame) -> tuple[pd.DataFrame, list[Exclusion]]:
    """Keep one listing per company by the home-listing rule; the dropped ones become exclusions.

    Pure. Input columns: symbol, name, exchange (MIC), isin, company_country (ISO alpha-2 of the issuer),
    adv_usd. Listings group when they share a valid ISIN **or** a normalised name, transitively (an
    ISIN-less secondary line joins its company by name; an ADR with its own ISIN joins its home share by
    name; the ISIN only groups, it is never a join key for data). In a group of 2+ the listing whose
    exchange country (`mic_country`) equals `company_country` is kept; with none or several such, the
    highest `adv_usd` among the candidates (the matches if several, else all) wins, ties going to the
    lowest symbol. Dropped listings are `Exclusion(reason="duplicate_of <symbol>")`.
    Returns the kept rows sorted by symbol. See design/finance/universe.md, rule 5.
    """
    rows = sorted(listings.to_dict("records"), key=lambda r: str(r["symbol"]))
    dropped: list[Exclusion] = []
    dropped_symbols: set[str] = set()
    for group in _group_listings(rows):
        if len(group) < 2:
            continue
        home = [r for r in group if mic_country(str(r["exchange"])) == r["company_country"]]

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
    """The screened listings of some regions and countries, filtered in USD, with canonical sectors.

    Registered as the campaign population `listing_screen` (documentation/design/finance/universe.md,
    Universe campaign and Geography). Membership is by *listing country* (the exchange's
    country, `mic_country`): a listing on an unselected country's exchange is excluded, even
    when it came out of a selected country's screen. Members are `CandidateRef(id=symbol)` with
    attrs sector, listing_country, company_country (may be None), un_region, un_subregion,
    exchange, mcap_usd, adv_usd and name; every listing left out is an `Exclusion` with a
    counted reason. Profiles are fetched only for listings that pass the USD filters.

    Args:
        regions: names from `alpha_nodes.geography.regions()` (e.g. `eu_uk`).
        countries: upper-case ISO 3166 alpha-2 codes. Selected = regions + countries -
            exclude_countries; at least one of regions/countries is required.
        exclude_countries: codes removed from the selection.
        min_mcap_usd: minimum market cap in USD.
        min_adv_usd: minimum 3-month average daily traded value in USD
            (`avg_volume_3m * price`, converted like the market cap).
        exclude_sectors: canonical `SECTORS` names to leave out.
        broker: name from `alpha_nodes.brokers.brokers()`; only the venues it offers are fetched
            (one `listings` entity `CC:MIC` per allowed MIC in each selected country, `listing_entities`),
            and a listing on an exchange it does not offer is still excluded
            (`exchange not offered by <broker>: <MIC>`) before profiles are fetched. Exclusion counts for the
            venues that are not fetched do not appear.
        top_n_by_mcap: country code -> n. After every other filter (floors, broker, sectors,
            secondary lines, de-duplication), keep only that listing country's n largest members by
            USD market cap (ties by symbol); the rest are excluded as
            `below top <n> by market cap in <CC>`. Countries not listed are unchanged. Keys must be
            selected countries, values >= 1 (design/finance/universe.md, Snapshot steps).
    """

    name: ClassVar[str] = "listing_screen"
    regions: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    exclude_countries: list[str] = Field(default_factory=list)
    min_mcap_usd: float = Field(ge=0)
    min_adv_usd: float = Field(ge=0)
    exclude_sectors: list[str] = Field(default_factory=list)
    broker: str | None = None
    top_n_by_mcap: dict[str, int] = Field(default_factory=dict)

    @field_validator("regions")
    @classmethod
    def _regions_known(cls, names: list[str]) -> list[str]:
        known = regions()
        for name in names:
            if name not in known:
                raise ValueError(f"unknown region {name!r}; known: {', '.join(sorted(known))}")
        return names

    @field_validator("countries", "exclude_countries")
    @classmethod
    def _countries_known(cls, codes: list[str]) -> list[str]:
        for code in codes:
            if not is_country(code):
                raise ValueError(f"unknown country code {code!r} (upper-case ISO 3166 alpha-2)")
        return codes

    @model_validator(mode="after")
    def _something_selected(self) -> Self:
        if not self.regions and not self.countries:
            raise ValueError("listing_screen needs at least one of regions or countries")
        unselected = sorted(set(self.top_n_by_mcap) - set(self.selected_countries()))
        if unselected:
            raise ValueError(f"top_n_by_mcap countries not selected: {', '.join(unselected)}")
        return self

    @model_serializer(mode="wrap")
    def _omit_empty_top_n(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """Leave an empty `top_n_by_mcap` out of the dump, so the memo salts that dump the screen
        (peer_distribution, fundamental_peers) keep their keys for screens that do not use it."""
        dumped = handler(self)
        if not self.top_n_by_mcap:
            dumped.pop("top_n_by_mcap", None)
        return dumped

    @field_validator("top_n_by_mcap")
    @classmethod
    def _top_n_positive(cls, caps: dict[str, int]) -> dict[str, int]:
        for country, n in caps.items():
            if n < 1:
                raise ValueError(f"top_n_by_mcap[{country!r}] must be >= 1, got {n}")
        return caps

    def selected_countries(self) -> list[str]:
        """Countries selected: regions (resolved) plus countries, minus exclude_countries; sorted."""
        selected = set(self.countries)
        for name in self.regions:
            selected |= resolve_region(name)
        return sorted(selected - set(self.exclude_countries))

    @field_validator("broker")
    @classmethod
    def _broker_known(cls, name: str | None) -> str | None:
        if name is not None and name not in brokers():
            raise ValueError(f"unknown broker {name!r}; known: {', '.join(sorted(brokers()))}")
        return name

    @field_validator("exclude_sectors")
    @classmethod
    def _sectors_canonical(cls, sectors: list[str]) -> list[str]:
        for sector in sectors:
            if sector not in SECTORS:
                raise ValueError(
                    f"unknown sector {sector!r}; canonical sectors: {', '.join(SECTORS)}"
                )
        return sectors

    def listing_entities(self, country: str) -> list[str]:
        """The `listings` entities to fetch for one selected country, sorted.

        Without a broker, the whole country (`CC`). With one, a `CC:MIC` per MIC the broker lists
        literally in that country, so only listings a campaign can draw from are fetched
        (design/finance/universe.md, Universe campaign). A country where the broker lists no MIC gives `[]`: nothing
        there could pass the broker check, so it is not fetched (the snapshot notes it). A broker
        list must name every venue segment it wants fetched; the operating-MIC match in
        `broker_allows` is only the backstop on fetched rows.
        """
        if self.broker is None:
            return [country]
        mics = sorted(m for m in brokers()[self.broker].mics if mic_country(m) == country)
        return [f"{country}:{mic}" for mic in mics]

    async def snapshot(self, services: Mapping[str, Any]) -> PopulationSnapshot:
        """Screen, filter in USD, drop secondary lines, attach profile sector and countries, de-duplicate; sorted by symbol.

        With a broker, a selected country where it lists no MIC is not fetched and adds the note
        `broker <name> offers no venue in <CC>` (one per country, sorted, first). A selected country (or broker venue, `CC:MIC`) whose listings the provider cannot serve (an
        empty result) adds the note `listings not covered: <entity>`; a screen whose count drifted
        while it was fetched adds `listings fetch note: <entity>: <provider message>`; a listing whose exchange country is not selected is
        excluded (`listing country <CC> not selected`, or `unknown listing country (exchange <MIC>)`).

        Uses the latest stored fx rate on or before today on the store's clock
        (`services["sources"].clock`; one fetch per currency). A provider `GlobalFailure` propagates; per-listing failures are exclusions.
        """
        store = services["sources"]
        today = store.clock.now().date()
        selected = set(self.selected_countries())
        broker_notes = [
            f"broker {self.broker} offers no venue in {country}"
            for country in sorted(selected)
            if self.broker is not None and not self.listing_entities(country)
        ]
        listings, uncovered, fetch_notes = await self._load_listings(store, sorted(selected))
        excluded: list[Exclusion] = []
        in_selection = listings["listing_country"].isin(sorted(selected))
        for row in listings.loc[~in_selection].to_dict("records"):
            country = row["listing_country"]
            reason = (
                f"listing country {country} not selected"
                if isinstance(country, str)
                else f"unknown listing country (exchange {row['exchange']})"
            )
            excluded.append(Exclusion(id=str(row["symbol"]), reason=reason))
        listings = listings.loc[in_selection]
        rates = await _fx_rates(store, set(listings["major"].dropna()), today)

        passed: list[dict[str, Any]] = []
        for row in listings.to_dict("records"):
            if self.broker and not broker_allows(self.broker, str(row["exchange"])):
                reason = f"exchange not offered by {self.broker}: {row['exchange']}"
                excluded.append(Exclusion(id=str(row["symbol"]), reason=reason))
                continue
            reason, mcap, adv = self._usd_check(row, rates)
            if reason:
                excluded.append(Exclusion(id=str(row["symbol"]), reason=reason))
            else:
                passed.append({"symbol": row["symbol"], "exchange": row["exchange"], "name": row["name"],
                               "listing_country": row["listing_country"], "mcap_usd": mcap, "adv_usd": adv})  # fmt: skip

        profiles = await _load_profiles(store, [p["symbol"] for p in passed])
        survivors: list[dict[str, Any]] = []
        for item in passed:
            profile = profiles.get(item["symbol"])
            reason = None
            if profile is None:
                reason = "no profile"
            elif isinstance(profile["primary_listing"], str) and profile["primary_listing"] != item["symbol"]:
                reason = f"secondary_of {profile['primary_listing']}"
            elif not isinstance(profile["sector"], str):
                reason = "no sector"
            elif profile["sector"] in self.exclude_sectors:
                reason = "excluded sector"
            if reason:
                excluded.append(Exclusion(id=item["symbol"], reason=reason))
                continue
            assert profile is not None
            survivors.append({**item, "sector": profile["sector"], "isin": profile["isin"],
                              "company_country": profile["country"], "profile_name": profile["name"]})  # fmt: skip

        members: list[CandidateRef] = []
        if survivors:
            frame = pd.DataFrame(survivors)
            frame["name"] = frame["name"].where(frame["name"].notna(), frame["profile_name"])
            kept, duplicates = dedupe_listings(frame)
            excluded.extend(duplicates)
            kept, cut = self._cut_top_n(kept)
            excluded.extend(cut)
            for row in kept.to_dict("records"):
                company_country, name = row["company_country"], row["name"]
                listing_country = str(row["listing_country"])
                place = countries()[listing_country]
                members.append(CandidateRef(id=str(row["symbol"]), attrs={
                    "sector": str(row["sector"]),
                    "listing_country": listing_country,
                    "company_country": company_country if isinstance(company_country, str) else None,
                    "un_region": place.un_region,
                    "un_subregion": place.un_subregion,
                    "exchange": str(row["exchange"]),
                    "mcap_usd": float(row["mcap_usd"]),
                    "adv_usd": float(row["adv_usd"]),
                    "name": name if isinstance(name, str) else None,
                }))  # fmt: skip
        members.sort(key=lambda m: m.id)
        return PopulationSnapshot(
            members=members,
            excluded=sorted(excluded, key=lambda e: (e.id, e.reason)),
            notes=broker_notes
            + [f"listings not covered: {entity}" for entity in uncovered]
            + fetch_notes,
        )

    def _cut_top_n(self, kept: pd.DataFrame) -> tuple[pd.DataFrame, list[Exclusion]]:
        """Apply `top_n_by_mcap` to the de-duplicated survivors: the cut rows' exclusions and the rest."""
        cut: list[Exclusion] = []
        for country, n in self.top_n_by_mcap.items():
            rows = kept.loc[kept["listing_country"] == country]
            ranked = rows.sort_values(["mcap_usd", "symbol"], ascending=[False, True])
            beyond = ranked.iloc[n:]
            cut.extend(
                Exclusion(id=str(symbol), reason=f"below top {n} by market cap in {country}")
                for symbol in beyond["symbol"]
            )
            kept = kept.drop(index=beyond.index)
        return kept, cut

    async def _load_listings(
        self, store: Any, selected: list[str]
    ) -> tuple[pd.DataFrame, list[str], list[str]]:
        """The selected countries' listings in one frame, the entities the provider did not cover, and fetch notes.

        Fetches `listing_entities(country)` for each country. First occurrence of a symbol wins.
        Adds `listing_country` (from the exchange MIC; None when unknown), `major` and `divisor`.
        An entity whose listings come back empty is reported as uncovered; a non-empty message on
        the entity's latest `ok` fetch attempt (the provider's drift record) becomes a note; a
        `SourceUnavailable` from the store still propagates.
        """
        columns = ["symbol", "name", "exchange", "currency", "price", "market_cap", "avg_volume_3m"]
        frames, uncovered, notes = [], [], []
        for entity in (e for country in selected for e in self.listing_entities(country)):
            frame = (await store.get("listings", entity)).frame
            if frame.empty:
                uncovered.append(entity)
                continue
            frames.append(frame[columns])
            message = _latest_ok_message(store, entity)
            if message:
                notes.append(f"listings fetch note: {entity}: {message}")
        frame = (
            pd.concat(frames, ignore_index=True).drop_duplicates("symbol")
            if frames
            else pd.DataFrame(columns=columns)
        )
        majors, divisors = [], []
        for currency in frame["currency"]:
            try:
                major, divisor = to_major(str(currency))
            except ValueError:
                major, divisor = None, 1
            majors.append(major)
            divisors.append(divisor)
        listing_country = [mic_country(str(mic)) for mic in frame["exchange"]]
        frame = frame.assign(major=majors, divisor=divisors, listing_country=listing_country)
        return frame, uncovered, notes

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


def _latest_ok_message(store: Any, entity: str) -> str:
    """Message of the latest `ok` listings fetch attempt for `entity` ("" when none or silent).

    Non-ok attempts and earlier `ok` ones are ignored. The provider's drift record is not in the
    normalised frame, so the population's drift note depends on the attempt log.
    """
    for attempt in reversed(store.attempts("listings", entity)):
        if attempt.kind == "ok":
            return attempt.message
    return ""


async def _fx_rates(store: Any, currencies: set[str], today: Any) -> dict[str, float]:
    """Latest stored USD per unit on or before `today`, for each major currency; one without a rate is absent.

    Looks back `_FX_LOOKBACK` days. When the store cannot serve the interval (offline, with stored
    rates ending before `today`), falls back to the rows it already holds in that lookback
    (`store.query`, never a fetch); no stored rate in it leaves the currency absent (a counted
    `no fx rate` exclusion), never a placeholder. See design/finance/universe.md, Listing screen.
    """
    rates: dict[str, float] = {"USD": 1.0}
    interval = DateInterval(start=today - _FX_LOOKBACK, end=today)
    for currency in sorted(currencies - {"USD"}):
        try:
            frame = (await store.get("fx", currency, interval)).frame
        except SourceUnavailable:
            frame = store.query("fx", currency, interval).frame
        frame = frame[frame["date"].dt.date <= today]
        if not frame.empty:
            rates[currency] = float(frame.sort_values("date")["usd_per_unit"].iloc[-1])
    return rates


async def _load_profiles(store: Any, symbols: list[str]) -> dict[str, dict[str, Any]]:
    """Profile row (name, isin, country, sector, primary_listing) per symbol; symbols without a usable profile are absent."""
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
                for k in ("name", "isin", "country", "sector", "primary_listing")
            }
    return profiles
