"""A demo server for the Portfolio tab's orders section (test support, not shipped).

    uv run python packages/alpha_nodes/tests/web/serve_orders_demo.py --port 8765 [--dir D] [--delay 2]
        [--no-portfolio] [--with-ticket]

Builds the toy store, its stored portfolio and a campaign YAML naming a `toy` account (created in the demo database, the portfolio's account) and a second account, `isa` (smaller minimum trade, fractional US), so the account picker has two to choose from, in a temp dir, writes a
synthetic PNG there, and serves the real app (`create_app`) on 127.0.0.1 with the screenshot read replaced by a
`FunctionModel` that answers four scripted rows (`ok`, an unmatched non-member, `value_mismatch`, `no_quote`) after
`--delay` seconds, and the source store replaced by the seeded toy one. No network, no real model call, no account
data. The index and source stores are Postgres databases: the tests pass a fresh one per store; `main` creates
scratch databases on the server `LENSGRAPH_PG_URL` names (the index goes to `LENSGRAPH_INDEX_DB`: point that at a scratch database). `--no-portfolio` stores no portfolio (import disabled); `--with-ticket` saves one ticket first.
`build_demo_app` is the in-process entry the tests use.
"""

import asyncio
import importlib
import sys
import tempfile
import types
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import click
import yaml
from fastapi import FastAPI
from lensgraph.store.location import StoreLocation

TESTS = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)
"""The fixed clock: the toy closes run to this day."""
ROWS = [
    {"name_shown": "Foxtrot Inc", "quantity": 20, "value": None, "currency": None, "row_text": "Foxtrot Inc 20"},
    {"name_shown": "Odd Name Ltd", "quantity": 5, "value": None, "currency": None, "row_text": "Odd Name Ltd 5"},
    {"name_shown": "Bravo Bank PLC", "quantity": 100, "value": 1.0, "currency": "GBP", "row_text": "Bravo Bank PLC 100 1.00 GBP"},
    {"name_shown": "Hotel Group", "quantity": 7, "value": None, "currency": None, "row_text": "Hotel Group 7"},
]
"""The scripted screenshot read: one `ok`, one unmatched non-member, one `value_mismatch`, one `no_quote` row."""


def _toy() -> types.ModuleType:
    """Import `portfolio/conftest.py` and `test_holdings_cli.py` outside pytest (as `make_ui_fixtures.py` does)."""
    if "_atests" not in sys.modules:
        sys.path[:0] = [str(TESTS), str(TESTS.parents[1] / "lensgraph" / "tests")]
        pkg = types.ModuleType("_atests")
        pkg.__path__ = [str(TESTS)]
        sys.modules["_atests"] = pkg
    return importlib.import_module("_atests.portfolio.conftest")


def build_demo_app(
    location: StoreLocation, patch: Callable[[str, object], None], new_dsn: Callable[[], str], *,
    portfolio: bool = True, with_ticket: bool = False, delay_s: float = 0.0,
) -> tuple[FastAPI, str, Path]:
    """The demo app over a toy store at `location` (files under its root): (app, campaign id, path of the synthetic PNG).

    `patch(name, value)` replaces a dotted attribute (a pytest `monkeypatch.setattr`, or a plain setter in `main`);
    `new_dsn()` returns a fresh migrated database for each seeded source store.
    """
    from alpha_nodes.portfolio.build import build_portfolio
    from alpha_nodes.portfolio.models import Holding
    from alpha_nodes.portfolio.orders import build_orders
    from alpha_nodes.portfolio.pg_store import PortfolioStore
    from alpha_nodes.web.server.app import create_app
    from lensgraph.campaign.config import CampaignConfig
    from lensgraph.llm import LLMProfile, ProfileRegistry
    from pydantic_ai.messages import ModelResponse, ToolCallPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel

    toy = _toy()
    cli = importlib.import_module("_atests.portfolio.test_holdings_cli")
    root = location.root
    root.mkdir(parents=True, exist_ok=True)
    store, cfg = root / "store", root / "cfg" / "campaign.yaml"
    store.mkdir(exist_ok=True)
    location = location.model_copy(update={"root": store, "raw_blobs": store / "raw"})
    spec = toy.toy_build_spec(toy.PortfolioSpec(cost=toy.toy_cost_model()))
    scores = toy.toy_signal_scores(toy.toy_signal_specs(), toy.toy_evidence())
    toy.write_config(cfg, spec)
    portfolios = PortfolioStore.open(location)
    account = portfolios.create_account("toy", "ig", toy.toy_account_settings(spec))  # the account the config's block names
    isa = toy.toy_account_settings(spec)
    portfolios.create_account(
        "isa", "ig", isa.model_copy(update={"min_trade_value": 250.0, "cost": isa.cost.model_copy(update={"fractional": {"US": True}})})
    )  # a second account for the UI's picker; the portfolio stays `toy`'s
    doc = {k: v for k, v in yaml.safe_load(cfg.read_text()).items() if k != "portfolio"}
    stored = CampaignConfig.model_validate(doc).model_dump(mode="json")  # the campaign view validates the stored config
    toy.write_campaign(store, scores, names=cli.NAMES, config=stored, location=location)
    png = root / "positions.png"
    png.write_bytes(cli.IMAGE)

    def sources(skip: tuple[str, ...] = ()) -> Any:
        return toy.make_toy_sources(new_dsn(), toy.seed_feed(skip=skip))

    built = sources()
    try:
        if portfolio or with_ticket:
            portfolios.save_portfolio(
                asyncio.run(build_portfolio(toy.CAMPAIGN, spec, store=location, sources=built)), account.account_id, {}
            )
        if with_ticket:
            snapshot = toy.toy_snapshot(account, [Holding(symbol="FFF", shares=10)], as_of=NOW.date(), account_value=50_000.0)
            portfolios.save_holdings(snapshot)
            patch("alpha_nodes.portfolio.orders.open_sources_from", lambda raw, loc, *, offline: built)
            ticket, _ = asyncio.run(build_orders(portfolios, location, toy.CAMPAIGN, account="toy", as_of=NOW.date()))
            portfolios.save_ticket(ticket, snapshot.snapshot_id, account.account_id)
    finally:
        built.close()
        portfolios.close()

    async def answer(messages: list[Any], info: AgentInfo) -> ModelResponse:
        await asyncio.sleep(delay_s)
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"positions": ROWS})])

    registry = ProfileRegistry({"dev": LLMProfile(name="dev", model="test")}, model_overrides={"dev": FunctionModel(answer)})
    opened: list[int] = []

    def opener(config_path: Path, opened_for: StoreLocation, *, offline: bool) -> Any:
        opened.append(len(opened))
        return sources(skip=("HHH",))  # Hotel Group has no close: the `no_quote` row

    patch("alpha_nodes.portfolio.holdings_import.default_registry", lambda: registry)
    patch("alpha_nodes.portfolio.build.open_sources", opener)
    patch("alpha_nodes.portfolio.orders.open_sources_from", lambda raw, loc, *, offline: opener(cfg, loc, offline=offline))
    patch("alpha_nodes.portfolio.build.open_sources_from", lambda raw, loc, *, offline: opener(cfg, loc, offline=offline))
    app = create_app(location, clock=lambda: NOW)
    return app, toy.CAMPAIGN, png


@click.command()
@click.option("--port", default=8765, show_default=True, type=int)
@click.option("--dir", "directory", type=click.Path(path_type=Path), default=None, help="Where to build the store (default: a temp dir).")
@click.option("--delay", default=2.0, show_default=True, type=float, help="Seconds the scripted read waits, so progress shows.")
@click.option("--no-portfolio", is_flag=True, help="Store no portfolio: the import is disabled.")
@click.option("--with-ticket", is_flag=True, help="Save one order ticket first.")
def main(port: int, directory: Path | None, delay: float, no_portfolio: bool, with_ticket: bool) -> None:
    """Serve the orders demo on 127.0.0.1 and print the Portfolio tab URL and the PNG to drop."""
    import uvicorn

    def setter(name: str, value: object) -> None:
        module, _, attr = name.rpartition(".")
        setattr(importlib.import_module(module), attr, value)

    from lensgraph.config import Settings
    from scratch_db import scratch_dsn  # pyright: ignore[reportMissingImports]

    root = directory or Path(tempfile.mkdtemp(prefix="orders-demo-"))
    settings = Settings()
    app, campaign, png = build_demo_app(
        StoreLocation.from_settings(settings, root), setter, lambda: scratch_dsn(settings.pg_url),
        portfolio=not no_portfolio, with_ticket=with_ticket, delay_s=delay,
    )
    click.echo(f"Portfolio tab: http://127.0.0.1:{port}/#/campaigns/{campaign}/portfolio")
    click.echo(f"Screenshot to drop: {png}")
    uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
