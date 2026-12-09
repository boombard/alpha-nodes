"""Broker exchange allow-lists (documentation/design/finance/universe.md, Brokers)."""

from pathlib import Path

import pytest
from alpha_nodes.brokers import Broker, broker_allows, brokers, load_brokers

IG = "ig_uk_share_dealing"
IG_MICS = {"XLON", "XETR", "XAMS", "XWBO", "XASX", "XNYS", "XASE", "XNAS"}


def test_ig_share_dealing_mics() -> None:
    broker = brokers()[IG]
    assert set(broker.mics) == IG_MICS
    for mic in IG_MICS:
        assert broker_allows(IG, mic)
    assert not broker_allows(IG, "MLXB")
    assert not broker_allows(IG, "XBRU")  # Brussels is deliberately not offered


def test_segment_mic_allowed_via_operating_mic() -> None:
    assert broker_allows(IG, "XNGS")  # Nasdaq Global Select -> operating XNAS
    assert not broker_allows(IG, "XPAR")


def test_unknown_broker_name_raises() -> None:
    with pytest.raises(KeyError, match="nope"):
        broker_allows("nope", "XLON")


def test_unknown_mic_in_yaml_raises(tmp_path: Path) -> None:
    path = tmp_path / "brokers.yaml"
    path.write_text(
        "b:\n  name: B\n  description: d\n  checked: 2026-12-02\n  mics: [XLON, ZZZZ]\n"
    )
    with pytest.raises(ValueError, match="ZZZZ"):
        load_brokers(path)


def test_brokers_are_frozen_and_read_only() -> None:
    broker = brokers()[IG]
    assert isinstance(broker, Broker)
    with pytest.raises(TypeError):
        brokers()["x"] = broker  # type: ignore[index]
