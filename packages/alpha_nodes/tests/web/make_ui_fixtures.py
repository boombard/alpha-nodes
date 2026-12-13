"""Write the UI's vitest fixtures (`packages/alpha-nodes-ui/fixtures/*.json`) with the real builders.

    uv run python packages/alpha_nodes/tests/web/make_ui_fixtures.py

`run-view.json` is the toy run's `RunView`, `runs.json` the `RunListItem`s of the toy run and of
the replayed finance campaign's runs, `campaign-view.json` / `campaign-table.json` that campaign's
`CampaignView` and `CampaignTable`, `campaigns.json` its `CampaignListItem` (the list page's
fixture, with a stalled copy added), `company-accepted.json` / `company-price-reject.json` / `company-metric-reject.json` the
`CompanyView`s of BP.L (accepted), SAP.DE (rejected at the price gate) and VOD.L (metric gate), `portfolio.json` / `portfolio-empty.json` the `PortfolioView` of a hand-built one-name portfolio of that campaign (BP.L held, the rest not) and the `PortfolioEmpty` of a store without one, `glossary.json` the finance glossary export, `routes.json` the API path table. Python checks each fixture
validates against its model (`test_ui_fixtures.py`), not byte equality: timestamps differ per build.
"""

import importlib
import json
import sys
import tempfile
import types
from datetime import UTC, datetime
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


def _campaign_fixtures(root: Path, campaign_id: str):
    """The finance campaign's `CampaignView`, `CampaignTable` and `CampaignListItem`s (real builders)."""
    from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
    from alpha_nodes.registry import build_registry
    from alpha_nodes.web.finance.table import COLUMNS, build_campaign_table
    from alpha_nodes.web.views import SourceNote, build_campaign_view, campaign_list_item
    from lensgraph.glossary import Glossary, contract_model
    from lensgraph.store.duckdb_index import DuckDBRunIndex
    from lensgraph.store.files import FileBlobStore

    source = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)
    glossary, registry = Glossary.load(FINANCE_GLOSSARY_DIR), build_registry()
    terms: dict[str, str] = {}
    for column in COLUMNS:
        node, _, field = column.source.partition(".")
        if column.source.startswith("attrs.") or (model := contract_model(registry.get(node).output)) is None:
            continue
        if term := glossary.term_for(model, field):
            terms[f"{model.__name__}.{field}"] = term
    index = DuckDBRunIndex.open_read_only(root / "index.duckdb")
    blobs = FileBlobStore(root / "blobs")
    try:
        view = build_campaign_view(campaign_id, index, index, blobs, source=source)
        table = build_campaign_table(
            campaign_id, index, index, blobs, registry, terms, glossary.export(), source=source
        )
    finally:
        index.close()
    item = campaign_list_item(view)
    stalled_source = source.model_copy(update={"stalled": True, "last_activity": datetime(2026, 12, 5, 10, tzinfo=UTC)})
    stalled = item.model_copy(
        update={"campaign_id": "stalled-campaign", "status": "running", "finished_at": None,
                "started_at": datetime(2026, 12, 6, 9, tzinfo=UTC), "source": stalled_source}
    )
    return view, table, [stalled, item]


def _company_fixtures(root: Path, campaign_id: str):
    """`CompanyView`s of an accepted company (BP.L), one rejected at the price gate (SAP.DE) and one at the metric gate (VOD.L)."""
    from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
    from alpha_nodes.registry import build_registry
    from alpha_nodes.web.finance import build_company_view
    from alpha_nodes.web.views import SourceNote
    from lensgraph.glossary import Glossary
    from lensgraph.store.duckdb_index import DuckDBRunIndex
    from lensgraph.store.files import FileBlobStore

    source = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)
    glossary, registry = Glossary.load(FINANCE_GLOSSARY_DIR).export(), build_registry()
    index = DuckDBRunIndex.open_read_only(root / "index.duckdb")
    blobs = FileBlobStore(root / "blobs")
    try:
        return {
            name: build_company_view(
                campaign_id, candidate, index, index, blobs, registry,
                store_root=root, glossary=glossary, source=source,
            )
            for name, candidate in (("company-accepted", "BP.L"), ("company-price-reject", "SAP.DE"), ("company-metric-reject", "VOD.L"))
        }
    finally:
        index.close()


def _portfolio_fixtures(root: Path, campaign_id: str):
    """`PortfolioEmpty` first, then (after saving a hand-built portfolio of BP.L into the store) the `PortfolioView`."""
    from datetime import date

    from alpha_nodes.portfolio.models import (
        CostModel,
        ExpectedReturns,
        PortfolioResult,
        PortfolioSpec,
        SignalEvidence,
        TargetWeights,
        Trade,
        TradeList,
    )
    from alpha_nodes.portfolio.store import save_portfolio
    from alpha_nodes.web.finance.portfolio import build_portfolio_view
    from lensgraph.store.duckdb_index import DuckDBRunIndex

    def build():
        index = DuckDBRunIndex.open_read_only(root / "index.duckdb")
        try:
            return build_portfolio_view(campaign_id, root, index)
        finally:
            index.close()

    empty = build()
    formation = date(2026, 11, 30)
    cost = CostModel(buy_bps={"GB": 50.0}, sell_bps={"GB": 10.0}, flat_fee={"GB": 5.0}, source="prior:fixture")
    save_portfolio(root, PortfolioResult(
        portfolio_id="fixture", campaign_id=campaign_id, created_at=datetime(2026, 12, 1, 9, tzinfo=UTC),
        formation_date=formation, spec=PortfolioSpec(cost=cost), scores_effective_date=formation,
        expected=ExpectedReturns(
            formation_date=formation, symbols=["BP.L"], mu=[0.01], composite=[0.6], scale=0.02, coverage=[1],
            contributions={"mom_12_1": [0.01]}, flags={"BP.L": ["prior_used", "no_rank:earnings_yield"]},
        ),
        target=TargetWeights(
            formation_date=formation, policy="mean_variance", weights={"BP.L": 0.1}, cash=0.9,
            solver_status="optimal", ex_ante_vol=0.2, binding=["max_weight:BP.L"],
        ),
        trades=TradeList(
            trades=[Trade(symbol="BP.L", side="buy", shares=1000.5, price=4.5, currency="GBP", value_base=5000.0, cost_base=30.0)],
            skipped=[], total_cost_base=30.0, turnover=0.1,
        ),
        evidence=[
            SignalEvidence(signal_id="mom_12_1", market="GB", status="measured", ic_mean=0.04, ic_se=0.01,
                           window_end=date(2025, 12, 31), source="lab:fixture"),
            SignalEvidence(signal_id="earnings_yield", market="GB", status="prior", ic_mean=0.02,
                           window_end=date(2025, 12, 31), source="prior:fixture"),
        ],
        notes=["Survivorship: fixture note.", "prior used: earnings_yield in GB (prior:fixture)"],
    ))  # fmt: skip
    return empty, build()


def main(out: Path = OUT) -> None:
    """Build the toy and finance stores in temp dirs and write the three fixture files."""
    from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
    from alpha_nodes.web import routes
    from alpha_nodes.web.views import SourceNote, build_run_view
    from lensgraph.glossary import Glossary
    from lensgraph.store.duckdb_index import DuckDBRunIndex
    from lensgraph.store.files import FileBlobStore

    glossary = Glossary.load(FINANCE_GLOSSARY_DIR).export()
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
        campaign_view, campaign_table, campaigns = _campaign_fixtures(finance.root, finance.campaign_id)
        companies = _company_fixtures(finance.root, finance.campaign_id)
        portfolio_empty, portfolio = _portfolio_fixtures(finance.root, finance.campaign_id)
        runs = [*_run_items(toy.root, None), *_run_items(finance.root, finance.campaign_id)]

    def write(name: str, text: str) -> None:
        (out / f"{name}.json").write_text(text + "\n")

    write("run-view", view.model_dump_json(indent=1))
    write("runs", json.dumps([r.model_dump(mode="json") for r in runs], indent=1))
    write("campaign-view", campaign_view.model_dump_json(indent=1))
    write("campaign-table", campaign_table.model_dump_json(indent=1))
    for name, company in companies.items():
        write(name, company.model_dump_json(indent=1))
    write("portfolio-empty", portfolio_empty.model_dump_json(indent=1))
    write("portfolio", portfolio.model_dump_json(indent=1))
    write("glossary", glossary.model_dump_json(indent=1))
    write("campaigns", json.dumps([c.model_dump(mode="json") for c in campaigns], indent=1))
    write(
        "routes",
        json.dumps(
            {n: v for n, v in vars(routes).items() if n.isupper() and isinstance(v, str)}, indent=1
        ),
    )
    print(f"wrote fixtures to {out}")


if __name__ == "__main__":
    main()
