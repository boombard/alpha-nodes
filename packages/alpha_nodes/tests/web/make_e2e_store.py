"""Build the store the Playwright e2e serves (`packages/alpha-nodes-ui/tests/e2e/global-setup.ts`).

    uv run python packages/alpha_nodes/tests/web/make_e2e_store.py <store-dir>

The store holds the replayed M7 finance campaign (BP.L accepted; SAP.DE rejected at the
price gate; VOD.L at the metric gate; HSBA.L at the quality gate), recorded through the app's
`FinanceObserver` so it has events logs and glossary sidecars, plus one toy run that belongs to no
campaign. Offline and scripted: no network, no LLM. See documentation/design/frontend.md, Demo gate.
"""

import sys
from pathlib import Path

from make_ui_fixtures import _builders  # pyright: ignore[reportMissingImports]


def build_e2e_store(root: Path) -> str:
    """Write the finance campaign and the toy run into `root`; return the campaign id.

    The run index and source store go to the databases the `LENSGRAPH_*` settings name (`LENSGRAPH_PG_URL`,
    `LENSGRAPH_INDEX_DB`, `LENSGRAPH_SOURCES_DB`), which `alpha-nodes serve --store root` then reads: point them at a
    scratch database.
    """
    from alpha_nodes.cli import FinanceObserver
    from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
    from lensgraph.config import Settings
    from lensgraph.glossary import Glossary
    from lensgraph.store.location import StoreLocation

    builders = _builders()
    observer = FinanceObserver(root, Glossary.load(FINANCE_GLOSSARY_DIR).export())
    location = StoreLocation.from_settings(Settings(), root)
    builders.build_toy_run_store(location, observer=observer)
    finance = builders.build_finance_campaign_store(location, observer=observer)
    assert finance.campaign_id is not None
    return finance.campaign_id


if __name__ == "__main__":
    print(build_e2e_store(Path(sys.argv[1])))
