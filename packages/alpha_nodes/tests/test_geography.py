"""Tests for the geography reference (countries, UN M49 levels, MICs, named regions)."""

from pathlib import Path

import pytest
from alpha_nodes.geography import (
    RegionCycle,
    UnknownRegion,
    countries,
    is_country,
    load_regions,
    mic_country,
    regions,
    resolve_region,
)


def test_countries_cover_m49_plus_overrides() -> None:
    table = countries()
    for code in ("GB", "JP", "TW", "US", "AU"):
        assert code in table
    assert len(table) >= 249
    for code, c in table.items():
        assert code == c.code and code.isupper() and len(code) == 2
        assert len(c.alpha3) == 3 and c.alpha3.isupper()
    assert table["TW"].un_subregion == "Eastern Asia"
    assert is_country("GB") and not is_country("gb") and not is_country("XX")


@pytest.mark.parametrize(
    ("code", "un_region", "un_subregion"),
    [
        ("GB", "Europe", "Northern Europe"),
        ("JP", "Asia", "Eastern Asia"),
        ("AU", "Oceania", "Australia and New Zealand"),
    ],
)
def test_un_levels(code: str, un_region: str, un_subregion: str) -> None:
    c = countries()[code]
    assert (c.un_region, c.un_subregion) == (un_region, un_subregion)


def test_example_regions_resolve() -> None:
    eu_uk = resolve_region("eu_uk")
    assert len(eu_uk) == 28 and {"GB", "DE"} <= eu_uk and "CH" not in eu_uk
    assert resolve_region("north_america") == {"US", "CA"}
    assert resolve_region("australasia") == {"AU", "NZ"}
    assert resolve_region("japan") == {"JP"}
    assert "GB" in resolve_region("europe") and "GB" not in resolve_region("europe_ex_uk")
    assert {"ZA", "AE"} <= resolve_region("emea") and "JP" not in resolve_region("emea")
    assert {"KZ", "UZ"} <= resolve_region("emea") and "KZ" not in resolve_region("apac")
    assert "AE" not in resolve_region("apac") and {"JP", "AU"} <= resolve_region("apac")
    assert {"US", "BR"} <= resolve_region("amer")
    assert resolve_region("nordics") == {"DK", "FI", "IS", "NO", "SE"}
    assert resolve_region("uk") == {"GB"}
    assert isinstance(resolve_region("uk"), frozenset)


def test_base_regions_generated() -> None:
    table = regions()
    assert {"eu", "un_europe", "un_northern_europe", "un_eastern_asia"} <= set(table)
    assert resolve_region("un_northern_europe") >= {"GB", "SE"}


def _write_regions(tmp_path: Path, body: str) -> dict:
    path = tmp_path / "regions.yaml"
    path.write_text(body)
    return dict(load_regions(path))


def test_unknown_region_or_code_raises(tmp_path: Path) -> None:
    with pytest.raises(UnknownRegion):
        resolve_region("atlantis")
    table = _write_regions(tmp_path, "regions:\n  - {name: bad, description: d, include: [ZZ]}\n")
    with pytest.raises(UnknownRegion):
        resolve_region("bad", table)


def test_region_cycle_raises(tmp_path: Path) -> None:
    table = _write_regions(
        tmp_path,
        "regions:\n"
        "  - {name: a, description: d, include: [b]}\n"
        "  - {name: b, description: d, include: [a]}\n",
    )
    with pytest.raises(RegionCycle):
        resolve_region("a", table)


@pytest.mark.parametrize(
    ("mic", "country"),
    [
        ("XLON", "GB"),
        ("XETR", "DE"),
        ("XTKS", "JP"),
        ("XASX", "AU"),
        ("PURE", "CA"),
        ("NOPE", None),
    ],
)
def test_mic_country(mic: str, country: str | None) -> None:
    assert mic_country(mic) == country


def test_every_regions_yaml_entry_is_known() -> None:
    required = {
        "eu_uk", "uk", "europe", "europe_ex_uk", "nordics", "japan",
        "north_america", "australia", "australasia", "emea", "amer", "apac",
    }  # fmt: skip
    assert required <= set(regions())
    for name, region in regions().items():
        assert name == region.name
        for entry in [*region.include, *region.exclude]:
            assert entry in regions() or is_country(entry), (name, entry)
        assert resolve_region(name)


def test_cached_mappings_are_read_only() -> None:
    with pytest.raises(TypeError):
        countries()["XX"] = countries()["GB"]  # type: ignore[index]
    with pytest.raises(TypeError):
        regions()["x"] = regions()["eu"]  # type: ignore[index]
