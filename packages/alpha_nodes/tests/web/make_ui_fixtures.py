"""Write the UI's vitest fixtures (`packages/alpha-nodes-ui/fixtures/*.json`) with the real builders.

    uv run python packages/alpha_nodes/tests/web/make_ui_fixtures.py

`run-view.json` is the toy run's `RunView`, `runs.json` the `RunListItem`s of the toy run and of
the replayed finance campaign's runs, `routes.json` the API path table. Python checks each fixture
validates against its model (`test_ui_fixtures.py`), not byte equality: timestamps differ per build.
"""

import importlib
import json
import sys
import tempfile
import types
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parents[3] / "alpha-nodes-ui" / "fixtures"


def _builders() -> types.ModuleType:
    """Import `web/conftest.py` (the store builders) outside pytest, as package `_atests.web`."""
    sys.path[:0] = [str(TESTS), str(TESTS.parents[1] / "lensgraph" / "tests")]
    pkg = types.ModuleType("_atests")
    pkg.__path__ = [str(TESTS)]
    sys.modules["_atests"] = pkg
    return importlib.import_module("_atests.web.conftest")


def _run_items(root: Path, campaign_id: str | None):
    """The `RunListItem` of every run in the store at `root`, read through the real builder."""
    from alpha_nodes.web.views import SourceNote, run_list_item
    from lensgraph.store.duckdb_index import DuckDBRunIndex

    source = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)
    index = DuckDBRunIndex.open_read_only(root / "index.duckdb")
    try:
        links = {}
        if campaign_id:
            links = {link.run_id: campaign_id for link in index.campaign_runs(campaign_id)}
        return [
            run_list_item(r.run_id, index, campaign_id=links.get(r.run_id), source=source)
            for r in index.list_runs()
        ]
    finally:
        index.close()


def main(out: Path = OUT) -> None:
    """Build the toy and finance stores in temp dirs and write the three fixture files."""
    from alpha_nodes.web import routes
    from alpha_nodes.web.views import SourceNote, build_run_view
    from lensgraph.store.duckdb_index import DuckDBRunIndex
    from lensgraph.store.files import FileBlobStore

    builders = _builders()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        toy = builders.build_toy_run_store(Path(tmp) / "toy")
        finance = builders.build_finance_campaign_store(Path(tmp) / "finance")
        source = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)
        index = DuckDBRunIndex.open_read_only(toy.root / "index.duckdb")
        try:
            assert toy.run_id is not None
            view = build_run_view(toy.run_id, index, FileBlobStore(toy.root / "blobs"), source=source)
        finally:
            index.close()
        runs = [*_run_items(toy.root, None), *_run_items(finance.root, finance.campaign_id)]

    def write(name: str, text: str) -> None:
        (out / f"{name}.json").write_text(text + "\n")

    write("run-view", view.model_dump_json(indent=1))
    write("runs", json.dumps([r.model_dump(mode="json") for r in runs], indent=1))
    write(
        "routes",
        json.dumps(
            {n: v for n, v in vars(routes).items() if n.isupper() and isinstance(v, str)}, indent=1
        ),
    )
    print(f"wrote fixtures to {out}")


if __name__ == "__main__":
    main()
