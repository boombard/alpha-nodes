"""Fetch daily prices for the spike universe into a spike-only store (never `.lensgraph`).

    uv run python spikes/m9-signal-lab/fetch.py

Network: yfinance via the `prices` provider of runs/m4_prices.yaml. Re-runs are served from the store.
"""

import asyncio
from datetime import date
from pathlib import Path

import exchange_calendars as xcals
from alpha_nodes import markets
from lensgraph.sources.catalog import SourcesConfig, build_source_store
from lensgraph.sources.models import DateInterval
from lensgraph.store.files import FileBlobStore
from universe import TICKERS

# FINDING: alpha_nodes.markets uses exchange_calendars' default window (first session 2006-12-08,
# i.e. 20 years back), so the store cannot be asked for 1993-2006. The spike widens the calendar here
# without touching packages/; M9 needs a real fix (see the report, proposed tasks).
markets._calendar.cache_clear()
_WIDE = {mic: xcals.get_calendar(mic, start="1990-01-02") for mic in ("XNYS",)}
markets._calendar = lambda mic: _WIDE[mic]  # type: ignore[assignment]

STATE = Path(__file__).parent / ".spike_state"
INTERVAL = DateInterval(start=date(1993, 6, 1), end=date(2009, 3, 31))


def open_store(read_only: bool = False, offline: bool | None = None):
    """The spike store, built from the same `sources:` block as runs/m4_prices.yaml (prices only)."""
    cfg = SourcesConfig(catalog="alpha_nodes.catalog:CATALOG", providers={"prices": ["yfinance"]})
    STATE.mkdir(exist_ok=True)
    return build_source_store(
        cfg, STATE / "store", FileBlobStore(STATE / "blobs"), read_only=read_only, offline=offline
    )


if __name__ == "__main__":
    store = open_store()
    failed: list[str] = []
    for t in TICKERS:  # one at a time: a ticker with no bars in the window would abort a batch
        try:
            asyncio.run(store.ensure("prices", [t], INTERVAL))
        except Exception as exc:  # noqa: BLE001 - spike: record and carry on
            failed.append(t)
            print(f"{t}: {type(exc).__name__}: {str(exc)[:90]}")
    print("fetch failures:", failed)
    ok = [t for t in TICKERS if not store.query("prices", t, INTERVAL).empty]
    print(f"{len(ok)}/{len(TICKERS)} tickers with data; missing: {sorted(set(TICKERS) - set(ok))}")
