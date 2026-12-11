"""Spike step 0: load the GB lab panel offline and read-only, cache it under `.spike_state/`.

Run: `uv run python spikes/m13-portfolio/load_panel.py`. Never fetches and never writes to the shared store.
"""

import asyncio
import json
from pathlib import Path

from alpha_nodes.evaluation.panel import load_panel
from alpha_nodes.evaluation.report import load_lab_config
from lensgraph.sources import build_source_store
from lensgraph.store.files import FileBlobStore

REPO = Path(__file__).resolve().parents[2]
STORE = REPO / ".lensgraph"  # worktree clone of the shared store (coordinator-approved); the shared store is never touched
STATE = Path(__file__).resolve().parent / ".spike_state"


def main() -> None:
    """Load the GB panel from the shared store (read_only, offline) and cache it as parquet + JSON."""
    cfg = load_lab_config(REPO / "runs/m9_lab.yaml")
    market = next(m for m in cfg.lab.markets if m.name == "GB")
    store = build_source_store(cfg.sources, STORE, FileBlobStore(STORE / "blobs"), offline=True)
    try:
        panel = asyncio.run(load_panel(cfg.lab, market, store, offline=True))
    finally:
        store.close()
    STATE.mkdir(exist_ok=True)
    panel.tr.to_parquet(STATE / "gb_tr.parquet")
    panel.close.to_parquet(STATE / "gb_close.parquet")
    meta = {
        "sectors": panel.sectors,
        "formation": [d.strftime("%Y-%m-%d") for d in panel.formation],
        "cost": market.cost.model_dump() if market.cost else None,
        "coverage": panel.coverage.model_dump(mode="json"),
    }
    (STATE / "gb_meta.json").write_text(json.dumps(meta, indent=1, default=str))
    print(panel.tr.shape, panel.tr.index[0], panel.tr.index[-1], "formation", len(panel.formation))
    print("cost", meta["cost"], "members", panel.coverage.members, "with prices", panel.coverage.with_prices)


if __name__ == "__main__":
    main()
