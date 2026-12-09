"""Broker exchange allow-lists: which exchanges a broker account can deal on.

Deliberately coarse: a listing on an allowed exchange counts as tradable; tradability is not
tracked stock by stock. Lists live in `reference/brokers.yaml`. Used by the `listing_screen`
population's `broker` filter; see documentation/design/finance/universe.md, Brokers.
"""

from collections.abc import Mapping
from datetime import date
from functools import cache
from pathlib import Path
from types import MappingProxyType

import yaml
from pydantic import BaseModel, ConfigDict

from alpha_nodes.geography import REFERENCE_DIR, is_mic, operating_mic

BROKERS_FILE = REFERENCE_DIR / "brokers.yaml"
"""The committed broker lists."""


class Broker(BaseModel):
    """One broker account's exchange allow-list.

    `checked` is the date the list was last compared with the broker's platform. `mics` are
    ISO 10383 MICs, validated against the committed MIC table at load.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    description: str
    checked: date
    mics: list[str]


def load_brokers(path: Path = BROKERS_FILE) -> Mapping[str, Broker]:
    """Read and validate a broker file; a MIC missing from the ISO 10383 table raises ValueError."""
    out: dict[str, Broker] = {}
    for key, raw in yaml.safe_load(path.read_text()).items():
        broker = Broker.model_validate(raw)
        unknown = [m for m in broker.mics if not is_mic(m)]
        if unknown:
            raise ValueError(
                f"broker {key!r}: MICs not in the ISO 10383 table: {', '.join(unknown)}"
            )
        out[key] = broker
    return MappingProxyType(out)


@cache
def brokers() -> Mapping[str, Broker]:
    """The committed brokers by name (cached, read-only)."""
    return load_brokers()


def broker_allows(broker: str, mic: str) -> bool:
    """True when `mic`, or its operating MIC, is on the broker's list (so XNGS counts as XNAS).

    Raises KeyError for an unknown broker name.
    """
    allowed = brokers()[broker].mics
    mic = mic.upper()
    return mic in allowed or operating_mic(mic) in allowed
