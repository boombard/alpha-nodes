"""Stored backtest reports: one immutable JSON file per run under `<store root>/backtest/`.

See documentation/design/finance/evaluation.md, Portfolio backtest, Storage and exploration. The CLI saves
through `save_backtest`; the finance app lists and opens reports through `list_backtests` and `load_backtest`.
No `evaluation`, loop or `cvxpy` import here: only `backtest.models`, so the web app can use it.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from alpha_nodes.backtest.models import BacktestReport

log = logging.getLogger(__name__)
DIRECTORY = "backtest"


class BacktestListing(BaseModel):
    """One stored report in a listing: what the Backtests view needs to pick one, without loading the report.

    `start` and `end` are the first and last formation dates of the arms' months (the spec's `start` and `end`
    when no arm has a month).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    config_name: str
    created_at: datetime
    arms: list[str]
    start: date
    end: date
    path: Path


def save_backtest(report: BacktestReport, root: Path) -> Path:
    """Write `report` to `<root>/backtest/<config stem>-<UTC time>.json` and return the path; never overwrites.

    The file name is the config name (the YAML's stem) and the creation time to the second; when a file of that
    name exists (two saves in one second), `-2`, `-3`... is appended.
    """
    directory = root / DIRECTORY
    directory.mkdir(parents=True, exist_ok=True)
    stem = f"{report.config_name}-{report.created_at:%Y%m%dT%H%M%SZ}"
    path, n = directory / f"{stem}.json", 1
    while True:
        try:
            with path.open("x") as handle:
                handle.write(report.model_dump_json(indent=2))
            return path
        except FileExistsError:
            n += 1
            path = directory / f"{stem}-{n}.json"


def _listing(path: Path) -> BacktestListing:
    """The listing of one stored file, reading its JSON without validating the whole report.

    Raises:
        Exception: any parse or missing-key error; `list_backtests` turns it into a skipped file.
    """
    doc = json.loads(path.read_text())
    months = sorted(
        date.fromisoformat(m["formation_date"]) for a in doc["arms"] for m in a["months"]
    )
    spec = doc["spec"]
    start = months[0] if months else date.fromisoformat(spec["start"])
    end = months[-1] if months else date.fromisoformat(spec["end"] or spec["start"])
    return BacktestListing(
        id=doc["id"],
        config_name=doc["config_name"],
        created_at=datetime.fromisoformat(doc["created_at"]),
        arms=[a["arm"] for a in doc["arms"]],
        start=start,
        end=end,
        path=path,
    )


def list_backtests(root: Path) -> list[BacktestListing]:
    """Every stored report under `root`, newest first; a file that cannot be read is skipped with a warning."""
    listings: list[BacktestListing] = []
    for path in sorted((root / DIRECTORY).glob("*.json")):
        try:
            listings.append(_listing(path))
        except Exception as exc:  # noqa: BLE001 - any unreadable file is skipped, never a crash
            log.warning("skipping unreadable backtest report %s: %s", path, exc)
    return sorted(listings, key=lambda item: (item.created_at, item.path.name), reverse=True)


def load_backtest(root: Path, backtest_id: str) -> BacktestReport:
    """The stored report with that id.

    Raises:
        KeyError: no stored report has this id.
    """
    for item in list_backtests(root):
        if item.id == backtest_id:
            return BacktestReport.model_validate_json(item.path.read_text())
    raise KeyError(backtest_id)
