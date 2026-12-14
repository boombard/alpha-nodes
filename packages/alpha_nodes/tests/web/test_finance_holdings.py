# ruff: noqa: F811  (fixtures imported from the portfolio conftest are used as test arguments)
"""The portfolio write actions: import holdings screenshots, confirm them into the holdings file and an order ticket.

Server test client over the toy campaign and its stored portfolio, a scripted model and the seeded source
store (see design/frontend.md, Server: the scoped write-action exception).
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
from alpha_nodes.portfolio.build import build_portfolio
from alpha_nodes.portfolio.models import PortfolioSpec, SignalScores
from alpha_nodes.portfolio.orders import PLACEMENT_NOTE
from alpha_nodes.portfolio.store import latest_portfolio, latest_ticket, save_portfolio, save_ticket
from alpha_nodes.portfolio.trades import load_holdings
from alpha_nodes.web import routes
from alpha_nodes.web.events import campaign_log_path
from alpha_nodes.web.events.sink import notices_log_path
from alpha_nodes.web.finance.holdings import (
    MAX_IMAGE_BYTES,
    MAX_IMAGES,
    NEEDS_CONFIG,
    ORDERS_TERMS,
    build_ticket_view,
)
from alpha_nodes.web.finance.models import HoldingsDraftView, OrderTicketPage, OrderTicketView
from alpha_nodes.web.server.app import create_app
from fastapi.testclient import TestClient
from lensgraph import StoreLocked
from lensgraph.glossary import Glossary
from lensgraph.llm import LLMProfile, ProfileRegistry
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from ..portfolio.conftest import (  # noqa: F401  (fixtures)
    CAMPAIGN,
    SYMBOLS,
    _store_databases,
    _toy_sources,
    build_spec,
    config_file,
    cost_model,
    evidence,
    location_of,
    make_campaign,
    portfolio_spec,
    seed_feed,
    signal_scores,
    signal_specs,
    toy_sources,
)
from ..portfolio.test_holdings_cli import IMAGE, NAMES, model_says, shown  # noqa: F401  (fixtures and helpers)

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)
IMPORT = routes.HOLDINGS_IMPORT.format(campaign_id=CAMPAIGN)
CONFIRM = routes.HOLDINGS_CONFIRM.format(campaign_id=CAMPAIGN)
PNG = ("shot.png", IMAGE, "image/png")
ORDERS = routes.ORDERS.format(campaign_id=CAMPAIGN)
VALUE = 50_000  # IG's positions screen prints no cash or account value, so every confirm sends one


class Clock:
    """A settable UTC clock (the app's `clock`)."""

    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
async def store(make_campaign: Callable[..., Path], signal_scores: SignalScores, build_spec: PortfolioSpec, toy_sources: Callable[..., Any]) -> Path:
    """The toy store with named snapshot members and a stored portfolio, ready to import into and trade."""
    root = make_campaign(signal_scores, names=NAMES)
    save_portfolio(root, await build_portfolio(CAMPAIGN, build_spec, store=location_of(root), sources=toy_sources(seed_feed())))
    return root


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def config(config_file: Callable[..., Path]) -> Path:
    return config_file(holdings="held/holdings.yaml")


@pytest.fixture
def client(store: Path, config: Path, clock: Clock) -> TestClient:
    return TestClient(create_app(location_of(store), clock=clock, config=config), raise_server_exceptions=False)


def upload(client: TestClient, *images: tuple[str, bytes, str]) -> Any:
    return client.post(IMPORT, files=[("images", img) for img in images])


def draft_of(client: TestClient, model_says: Callable[..., Any], *rows: dict[str, Any]) -> HoldingsDraftView:
    model_says(*rows)
    response = upload(client, PNG)
    assert response.status_code == 200, response.text
    return HoldingsDraftView.model_validate(response.json())


def draft_of_screen(client: TestClient, monkeypatch: pytest.MonkeyPatch, screen: dict[str, Any]) -> HoldingsDraftView:
    """Like `draft_of` but the scripted model answers with `screen` whole (e.g. with printed cash)."""
    def answer(messages: list[Any], info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, screen)])

    registry = ProfileRegistry({"dev": LLMProfile(name="dev", model="test")}, model_overrides={"dev": FunctionModel(answer)})
    monkeypatch.setattr("alpha_nodes.portfolio.holdings_import.default_registry", lambda: registry)
    response = upload(client, PNG)
    assert response.status_code == 200, response.text
    return HoldingsDraftView.model_validate(response.json())


def test_import_returns_draft(client: TestClient, model_says: Callable[..., Any], config: Path) -> None:
    calls = model_says(shown("Bravo Bank", 100), shown("Odd Name Ltd", 5))
    response = upload(client, PNG)
    assert response.status_code == 200, response.text
    draft = HoldingsDraftView.model_validate(response.json())
    assert len(calls) == 1 and draft.draft_id and draft.campaign_id == CAMPAIGN and not draft.all_ok
    bravo, odd = draft.rows
    assert (bravo.symbol, bravo.status, bravo.matched_by) == ("BBB.L", "ok", "name") and bravo.close.raw is not None
    assert (odd.symbol, odd.status) == (None, "unmatched") and odd.note
    assert not (config.parent / "held").exists()  # nothing is written before the user confirms


@pytest.mark.parametrize(
    ("images", "status"),
    [
        ([], 400),
        ([PNG] * (MAX_IMAGES + 1), 400),
        ([("big.png", b"x" * (MAX_IMAGE_BYTES + 1), "image/png")], 413),
        ([("notes.txt", b"hello", "text/plain")], 400),
        ([("fake.png", b"%PDF-1.7 not an image", "image/png")], 400),
    ],
    ids=["none", "too-many", "too-large", "not-an-image", "mislabelled"],
)
def test_import_rejects_too_many_or_too_large_images(
    client: TestClient, model_says: Callable[..., Any], images: list[tuple[str, bytes, str]], status: int
) -> None:
    calls = model_says()
    assert upload(client, *images).status_code == status
    assert calls == []  # no model call was made


def test_import_missing_key_400(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    response = upload(client, PNG)
    assert response.status_code == 400 and "ANTHROPIC_API_KEY" in response.json()["detail"]


def test_actions_need_the_serve_config_400(store: Path, model_says: Callable[..., Any]) -> None:
    bare = TestClient(create_app(location_of(store), clock=Clock()), raise_server_exceptions=False)
    model_says()
    for response in (upload(bare, PNG), bare.post(CONFIRM, json={"draft_id": "x"})):
        assert response.status_code == 400 and "--config" in response.json()["detail"]


def test_confirm_writes_holdings_and_returns_ticket(
    client: TestClient, model_says: Callable[..., Any], store: Path, config: Path
) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100), shown("Foxtrot Inc", 20), shown("Odd Name Ltd", 5))
    response = client.post(CONFIRM, json={"draft_id": draft.draft_id, "edits": {"Odd Name Ltd": "BBB.L"}, "account_value": VALUE})
    assert response.status_code == 200, response.text
    view = OrderTicketView.model_validate(response.json())
    out = config.parent / "held" / "holdings.yaml"
    assert {h.symbol: h.shares for h in load_holdings(out)} == {"BBB.L": 105.0, "FFF": 20.0}
    assert yaml.safe_load((out.parent / "holdings_aliases.yaml").read_text()) == {"Odd Name Ltd": "BBB.L"}
    record = next((store / "holdings").glob("*.json"))
    assert json.loads(record.read_text())["image_sha256"] and IMAGE.hex() not in record.read_text()
    stored = latest_ticket(store, CAMPAIGN)
    assert stored is not None and stored.ticket_id == view.ticket_id and stored.account_value == VALUE
    assert view == build_ticket_view(stored) and view.orders
    assert client.post(CONFIRM, json={"draft_id": draft.draft_id}).status_code == 404  # a draft is used once


def test_no_cash_or_account_value_on_screens_means_no_suggestion_and_confirm_needs_one(
    client: TestClient, model_says: Callable[..., Any], store: Path, config: Path
) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100))
    assert draft.suggested_account_value.raw is None and "enter the account value" in (draft.account_value_note or "")
    response = client.post(CONFIRM, json={"draft_id": draft.draft_id})
    assert response.status_code == 400 and "account value" in response.json()["detail"]
    assert not (config.parent / "held").exists() and latest_ticket(store, CAMPAIGN) is None  # nothing written
    assert client.post(CONFIRM, json={"draft_id": draft.draft_id, "account_value": VALUE}).status_code == 200  # the draft is kept


def test_printed_cash_gives_a_suggestion_that_confirm_uses(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, store: Path
) -> None:
    draft = draft_of_screen(client, monkeypatch, {"positions": [shown("Bravo Bank", 100)], "cash": 1000.0, "cash_currency": "GBP"})
    assert draft.suggested_account_value.raw is not None and draft.suggested_account_value.raw > 1000.0
    assert client.post(CONFIRM, json={"draft_id": draft.draft_id}).status_code == 200
    stored = latest_ticket(store, CAMPAIGN)
    assert stored is not None and stored.account_value == pytest.approx(draft.suggested_account_value.raw)


def test_confirm_with_an_unresolved_row_400_writes_nothing(
    client: TestClient, model_says: Callable[..., Any], store: Path, config: Path
) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100), shown("Odd Name Ltd", 5))
    response = client.post(CONFIRM, json={"draft_id": draft.draft_id})
    assert response.status_code == 400 and "Odd Name Ltd" in response.json()["detail"]
    assert not (config.parent / "held").exists() and not (store / "holdings").exists() and latest_ticket(store, CAMPAIGN) is None


def test_confirm_unknown_or_expired_draft_404(client: TestClient, model_says: Callable[..., Any], clock: Clock) -> None:
    assert client.post(CONFIRM, json={"draft_id": "nope"}).status_code == 404
    draft = draft_of(client, model_says, shown("Bravo Bank", 100))
    clock.now = datetime(2026, 11, 30, 13, 0, 1, tzinfo=UTC)  # a second past the hour
    assert client.post(CONFIRM, json={"draft_id": draft.draft_id}).status_code == 404


@pytest.mark.parametrize("action", ["import", "confirm"])
def test_store_locked_409(
    client: TestClient, model_says: Callable[..., Any], monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100))

    def locked(*_: Any, **__: Any) -> None:
        raise StoreLocked("sources")  # the lock paths are dead on Postgres; they go in TASK-250

    monkeypatch.setattr("alpha_nodes.portfolio.build.open_sources", locked)
    response = upload(client, PNG) if action == "import" else client.post(CONFIRM, json={"draft_id": draft.draft_id, "account_value": VALUE})
    assert response.status_code == 409 and "store busy" in response.json()["detail"]


def test_store_locked_after_holdings_written_409_keeps_the_draft(
    client: TestClient, model_says: Callable[..., Any], monkeypatch: pytest.MonkeyPatch, store: Path, config: Path
) -> None:
    """The narrow race: the lock appears after `save_import`; 409, holdings written, no ticket, and a rerun succeeds."""
    draft = draft_of(client, model_says, shown("Bravo Bank", 100))

    def locked(*_: Any, **__: Any) -> None:
        raise StoreLocked("index")  # dead lock path, goes in TASK-250

    with monkeypatch.context() as m:
        m.setattr("alpha_nodes.web.finance.holdings.save_ticket", locked)
        response = client.post(CONFIRM, json={"draft_id": draft.draft_id, "account_value": VALUE})
    assert response.status_code == 409 and "store busy" in response.json()["detail"]
    assert (config.parent / "held" / "holdings.yaml").exists() and latest_ticket(store, CAMPAIGN) is None
    assert client.post(CONFIRM, json={"draft_id": draft.draft_id, "account_value": VALUE}).status_code == 200


def test_other_routes_still_read_only(client: TestClient, store: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: Any, **__: Any) -> None:
        raise AssertionError("a GET route fetched or called the model")

    monkeypatch.setattr("alpha_nodes.portfolio.build.open_sources", forbidden)
    monkeypatch.setattr("alpha_nodes.portfolio.holdings_import.read_positions", forbidden)
    before = sorted(p.relative_to(store) for p in store.rglob("*"))
    for path in (routes.PORTFOLIO, routes.CAMPAIGN_GLOSSARY, routes.ORDERS):
        assert client.get(path.format(campaign_id=CAMPAIGN)).status_code == 200
    assert sorted(p.relative_to(store) for p in store.rglob("*")) == before
    paths = create_app(location_of(store)).openapi()["paths"]  # the schema route is off, the schema itself is still built
    writes = {path: {m.upper() for m in ops} for path, ops in paths.items() if set(ops) - {"get", "head"}}
    assert writes == {IMPORT.replace(CAMPAIGN, "{campaign_id}"): {"POST"}, CONFIRM.replace(CAMPAIGN, "{campaign_id}"): {"POST"}}


def test_ticket_change_notice_emitted(client: TestClient, model_says: Callable[..., Any], store: Path) -> None:
    """The campaign's real events route (not a hand-made path list) reports the new ticket."""
    log = campaign_log_path(store, CAMPAIGN)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps({"seq": 0, "kind": "campaign_finished"}) + "\n")  # a finished log: the stream ends after one frame

    def seq() -> int:
        with client.stream("GET", routes.CAMPAIGN_EVENTS.format(campaign_id=CAMPAIGN)) as response:
            (frame,) = [line for line in response.iter_lines() if line.startswith("data: ")]
        return json.loads(frame.removeprefix("data: "))["seq"]

    before = seq()
    draft = draft_of(client, model_says, shown("Bravo Bank", 100))
    assert client.post(CONFIRM, json={"draft_id": draft.draft_id, "account_value": VALUE}).status_code == 200
    assert notices_log_path(store, CAMPAIGN).exists() and seq() == before + 1


def confirm_ticket(client: TestClient, model_says: Callable[..., Any], clock: Clock | None = None) -> OrderTicketView:
    """Import one row and confirm it (the clock's day sets the ticket's `as_of`)."""
    draft = draft_of(client, model_says, shown("Bravo Bank", 100))
    response = client.post(CONFIRM, json={"draft_id": draft.draft_id, "account_value": VALUE})
    assert response.status_code == 200, response.text
    return OrderTicketView.model_validate(response.json())


def orders_page(client: TestClient) -> OrderTicketPage:
    response = client.get(ORDERS)
    assert response.status_code == 200, response.text
    return OrderTicketPage.model_validate(response.json())


def test_orders_page_without_ticket_lists_cli_commands(client: TestClient, model_says: Callable[..., Any], config: Path) -> None:
    model_says()  # the scripted registry needs no API key
    page = orders_page(client)
    assert page.ticket is None and page.import_enabled and page.import_note is None
    assert len(page.commands) == 2 and all(CAMPAIGN in c and str(config) in c for c in page.commands)
    assert (page.max_images, page.max_image_mb) == (5, 10) and page.terms == ORDERS_TERMS


def test_orders_page_serves_the_latest_ticket_view(
    client: TestClient, model_says: Callable[..., Any], clock: Clock, store: Path
) -> None:
    confirm_ticket(client, model_says)
    clock.now = datetime(2026, 12, 1, 12, tzinfo=UTC)
    confirm_ticket(client, model_says)
    latest = latest_ticket(store, CAMPAIGN)
    assert latest is not None and latest.as_of.isoformat() == "2026-12-01"
    page = orders_page(client)
    portfolio = latest_portfolio(store, CAMPAIGN)
    assert portfolio is not None and page.ticket is not None and page.ticket.ticket_id == latest.ticket_id
    assert page.ticket.model_dump(mode="json") == build_ticket_view(latest, portfolio.spec.base_currency).model_dump(mode="json")


def test_orders_page_base_currency_from_the_ticket_portfolio(
    store: Path, model_says: Callable[..., Any], client: TestClient
) -> None:
    confirm_ticket(client, model_says)
    stored, ticket = latest_portfolio(store, CAMPAIGN), latest_ticket(store, CAMPAIGN)
    assert stored is not None and ticket is not None
    save_portfolio(store, stored.model_copy(update={"portfolio_id": "eur", "spec": stored.spec.model_copy(update={"base_currency": "EUR"})}))
    save_ticket(store, ticket.model_copy(update={"portfolio_id": "eur", "ticket_id": "eurticket", "as_of": datetime(2026, 12, 2).date()}))
    bare = TestClient(create_app(location_of(store), clock=Clock()), raise_server_exceptions=False)  # no --config
    page = orders_page(bare)
    assert page.ticket is not None and page.ticket.base_currency == "EUR" and "EUR" in (page.ticket.account_value.display or "")


def test_orders_page_ticket_without_its_portfolio_404(store: Path, model_says: Callable[..., Any], client: TestClient) -> None:
    confirm_ticket(client, model_says)
    ticket = latest_ticket(store, CAMPAIGN)
    assert ticket is not None
    save_ticket(store, ticket.model_copy(update={"portfolio_id": "gone", "ticket_id": "orphan", "as_of": datetime(2026, 12, 2).date()}))
    response = client.get(ORDERS)
    assert response.status_code == 404 and "gone" in response.json()["detail"]


def test_orders_page_import_disabled_without_config(store: Path) -> None:
    page = orders_page(TestClient(create_app(location_of(store), clock=Clock()), raise_server_exceptions=False))
    assert not page.import_enabled and page.import_note == NEEDS_CONFIG
    assert all("<config>" in c for c in page.commands)


def test_orders_page_import_disabled_without_key(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    page = orders_page(client)
    assert not page.import_enabled and "ANTHROPIC_API_KEY" in (page.import_note or "")


def test_orders_page_unknown_campaign_404(client: TestClient) -> None:
    assert client.get(routes.ORDERS.format(campaign_id="nope")).status_code == 404
    assert client.get(routes.ORDERS.format(campaign_id="..%2Fx")).status_code in (400, 404)


def test_draft_view_lists_members_and_value_at_close(client: TestClient, model_says: Callable[..., Any]) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100, 1000.0), shown("Odd Name Ltd", 5))
    assert [m.symbol for m in draft.members] == sorted(SYMBOLS) and draft.members[0].name == NAMES[0]
    bravo, odd = draft.rows
    assert bravo.close.raw is not None and bravo.value_at_close.raw == pytest.approx(100 * bravo.close.raw)
    assert odd.value_at_close.raw is None
    assert bravo.value_at_close.display and bravo.value_at_close.display.endswith(" GBP")  # carries the currency code
    assert odd.value_at_close.display is None


def test_ticket_view_close_is_shown_in_the_limit_unit() -> None:
    from datetime import date

    from alpha_nodes.portfolio.models import Order
    from alpha_nodes.web.finance import holdings

    def order(unit: str, scale: int) -> Order:
        return Order(symbol="X", side="buy", order_type="limit", shares=1, level=4.6, level_display=4.6 * scale, display_unit=unit,
                     expiry="day", offset_bps=100.0, close=4.55, as_of=date(2026, 12, 1), flags=[])

    assert holdings.close_display(order("GBp", 100)) == "455.00 GBp"
    assert holdings.close_display(order("USD", 1)) == "4.55 USD"


def test_confirm_applies_quantity_corrections(
    client: TestClient, model_says: Callable[..., Any], store: Path, config: Path
) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100), shown("Foxtrot Inc", 20))
    response = client.post(CONFIRM, json={"draft_id": draft.draft_id, "quantities": {"Bravo Bank": 120}, "account_value": VALUE})
    assert response.status_code == 200, response.text
    assert {h.symbol: h.shares for h in load_holdings(config.parent / "held" / "holdings.yaml")} == {"BBB.L": 120.0, "FFF": 20.0}
    record = json.loads(next((store / "holdings").glob("*.json")).read_text())
    assert record["quantities"] == {"Bravo Bank": 120}


def test_confirm_rejects_a_nonpositive_quantity_422(client: TestClient, model_says: Callable[..., Any]) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100))
    for bad in (0, -3):
        response = client.post(CONFIRM, json={"draft_id": draft.draft_id, "quantities": {"Bravo Bank": bad}, "account_value": VALUE})
        assert response.status_code == 422


def test_confirm_quantity_for_an_unknown_or_skipped_row_400_writes_nothing(
    client: TestClient, model_says: Callable[..., Any], store: Path, config: Path
) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100), shown("Foxtrot Inc", 20))
    for body in ({"quantities": {"Nope": 1}}, {"edits": {"Foxtrot Inc": None}, "quantities": {"Foxtrot Inc": 1}}):
        response = client.post(CONFIRM, json={"draft_id": draft.draft_id, "account_value": VALUE, **body})
        assert response.status_code == 400
    assert not (config.parent / "held").exists() and latest_ticket(store, CAMPAIGN) is None


def test_ticket_view_splits_shortfall_from_notes(client: TestClient, model_says: Callable[..., Any], store: Path) -> None:
    confirm_ticket(client, model_says)
    ticket = latest_ticket(store, CAMPAIGN)
    assert ticket is not None
    notes = [PLACEMENT_NOTE, "worst case: if every order fills at its limit, cash is short by 5.00 GBP", "no price for X"]
    view = build_ticket_view(ticket.model_copy(update={"notes": notes}))
    assert view.shortfall == [notes[1]] and view.notes == ["no price for X"] and view.placement == PLACEMENT_NOTE


def test_orders_terms_resolve_in_the_glossary() -> None:
    ids = {e.id for e in Glossary.load(FINANCE_GLOSSARY_DIR).export().entries}
    assert set(ORDERS_TERMS.values()) <= ids
