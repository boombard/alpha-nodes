"""The orders demo app (`serve_orders_demo.py`) imports and confirms through the real routes, with no model or network."""

from collections.abc import Callable
from pathlib import Path

import pytest
from alpha_nodes.web import routes
from alpha_nodes.web.finance.models import (
    AccountView,
    HoldingsDraftView,
    OrderTicketPage,
    OrderTicketView,
)
from fastapi.testclient import TestClient
from lensgraph.store.location import StoreLocation

from .serve_orders_demo import build_demo_app


@pytest.fixture
def demo(
    store_location: StoreLocation, monkeypatch: pytest.MonkeyPatch, pg_dsn_factory: Callable[[], str]
) -> tuple[TestClient, str, Path]:
    app, campaign, png = build_demo_app(store_location, monkeypatch.setattr, pg_dsn_factory)
    return TestClient(app, raise_server_exceptions=False), campaign, png


def test_demo_imports_four_statuses_and_confirms(demo: tuple[TestClient, str, Path]) -> None:
    client, campaign, png = demo
    page = OrderTicketPage.model_validate(client.get(routes.ORDERS.format(campaign_id=campaign)).json())
    assert page.ticket is None and page.import_enabled
    response = client.post(
        routes.HOLDINGS_IMPORT.format(campaign_id=campaign), files=[("images", ("positions.png", png.read_bytes(), "image/png"))]
    )
    assert response.status_code == 200, response.text
    draft = HoldingsDraftView.model_validate(response.json())
    assert {r.status for r in draft.rows} == {"ok", "unmatched", "value_mismatch", "no_quote"}
    confirm = client.post(
        routes.HOLDINGS_CONFIRM.format(campaign_id=campaign),
        json={"draft_id": draft.draft_id, "edits": {"Odd Name Ltd": "GGG"}, "account_value": 50_000},
    )
    assert confirm.status_code == 200, confirm.text
    view = OrderTicketView.model_validate(confirm.json())
    sides = [o.side for o in view.orders]
    assert sides == sorted(sides, key=lambda s: s != "sell")  # sells first


def test_demo_without_a_portfolio_disables_the_import(
    store_location: StoreLocation, monkeypatch: pytest.MonkeyPatch, pg_dsn_factory: Callable[[], str]
) -> None:
    app, campaign, _ = build_demo_app(store_location, monkeypatch.setattr, pg_dsn_factory, portfolio=False)
    page = OrderTicketPage.model_validate(TestClient(app).get(routes.ORDERS.format(campaign_id=campaign)).json())
    assert not page.import_enabled and page.ticket is None


def test_demo_serves_every_get_the_portfolio_tab_loads(demo: tuple[TestClient, str, Path]) -> None:
    """The campaign page's own GETs (campaign view, table, portfolio, orders, glossary, runs) all answer 200."""
    client, campaign, _ = demo
    for path in (routes.CAMPAIGN, routes.CAMPAIGN_TABLE, routes.PORTFOLIO, routes.ORDERS, routes.CAMPAIGN_GLOSSARY, routes.CAMPAIGNS, routes.RUNS, routes.GLOSSARY):
        response = client.get(path.format(campaign_id=campaign))
        assert response.status_code == 200, (path, response.text)


def test_demo_has_two_accounts_and_the_portfolio_stays_on_toy(demo: tuple[TestClient, str, Path]) -> None:
    client, campaign, _ = demo
    accounts = [AccountView.model_validate(a) for a in client.get(routes.ACCOUNTS).json()]
    assert sorted(a.name for a in accounts) == ["isa", "toy"]
    isa = next(a for a in accounts if a.name == "isa")
    assert isa.cost.fractional == {"US": True} and isa.min_trade_value == 250.0
    page = OrderTicketPage.model_validate(client.get(routes.ORDERS.format(campaign_id=campaign)).json())
    assert page.account is not None and page.account.name == "toy"
