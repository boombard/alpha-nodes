# ruff: noqa: F811  (fixtures imported from the portfolio conftest are used as test arguments)
"""The portfolio write actions: import holdings screenshots, confirm them into the account's holdings and an order ticket.

Server test client over the toy campaign and its stored portfolio, a scripted model and the seeded source
store (see design/frontend.md, Server: the scoped write-action exception).
"""

import inspect
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
from alpha_nodes.portfolio.build import build_portfolio
from alpha_nodes.portfolio.models import PortfolioSpec, SignalScores
from alpha_nodes.portfolio.orders import PLACEMENT_NOTE
from alpha_nodes.portfolio.pg_store import PortfolioStore
from alpha_nodes.web import routes
from alpha_nodes.web.events import campaign_log_path
from alpha_nodes.web.finance.holdings import (
    MAX_IMAGE_BYTES,
    MAX_IMAGES,
    NO_PORTFOLIO,
    ORDERS_TERMS,
    build_ticket_view,
)
from alpha_nodes.web.finance.models import (
    AccountView,
    HoldingsDraftView,
    OrderTicketPage,
    OrderTicketView,
)
from alpha_nodes.web.server.app import create_app
from fastapi.testclient import TestClient
from lensgraph.glossary import Glossary
from lensgraph.llm import LLMProfile, ProfileRegistry
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import create_engine, text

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
    portfolio_store,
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
async def store(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, build_spec: PortfolioSpec, toy_sources: Callable[..., Any],
    portfolio_store: PortfolioStore, config: Path,
) -> Path:
    """The toy store with named snapshot members and a stored portfolio of the account `toy`, ready to import into and trade."""
    root = make_campaign(signal_scores, names=NAMES)
    result = await build_portfolio(CAMPAIGN, build_spec, store=location_of(root), sources=toy_sources(seed_feed()))
    portfolio_store.save_portfolio(result, portfolio_store.get_account("toy").account_id, {})
    return root


@pytest.fixture(autouse=True)
def _stored_config_sources(monkeypatch: pytest.MonkeyPatch, _toy_sources: list[bool], toy_sources: Callable[..., Any]) -> None:
    """The import opens its sources from the campaign's stored config: serve the seeded toy store there too."""
    monkeypatch.setattr("alpha_nodes.portfolio.build.open_sources_from", lambda raw, loc, *, offline: toy_sources(seed_feed()))


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def config(config_file: Callable[..., Path]) -> Path:
    return config_file()


@pytest.fixture
def client(store: Path, config: Path, clock: Clock) -> TestClient:
    """The app over the store; `config` only creates the account `toy` (the app reads no campaign YAML)."""
    return TestClient(create_app(location_of(store), clock=clock), raise_server_exceptions=False)


def toy_id(portfolio_store: PortfolioStore) -> str:
    """The id of the account `toy`, which the `config` fixture creates."""
    return portfolio_store.get_account("toy").account_id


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


def test_import_returns_draft(client: TestClient, model_says: Callable[..., Any], portfolio_store: PortfolioStore) -> None:
    calls = model_says(shown("Bravo Bank", 100), shown("Odd Name Ltd", 5))
    response = upload(client, PNG)
    assert response.status_code == 200, response.text
    draft = HoldingsDraftView.model_validate(response.json())
    assert len(calls) == 1 and draft.draft_id and draft.campaign_id == CAMPAIGN and not draft.all_ok
    bravo, odd = draft.rows
    assert (bravo.symbol, bravo.status, bravo.matched_by) == ("BBB.L", "ok", "name") and bravo.close.raw is not None
    assert (odd.symbol, odd.status) == (None, "unmatched") and odd.note
    assert portfolio_store.latest_holdings(toy_id(portfolio_store)) is None  # nothing is stored before the user confirms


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


def test_orders_page_without_config_option(client: TestClient, model_says: Callable[..., Any]) -> None:
    """The app takes no campaign YAML: not in `create_app`, not in `serve`; the page and the import work from the store."""
    from alpha_nodes.cli import main

    assert "config" not in inspect.signature(create_app).parameters
    serve = next(c for c in main.commands.values() if c.name == "serve")
    assert "--config" not in {o for p in serve.params for o in p.opts}
    model_says()  # the scripted registry needs no API key
    page = orders_page(client)
    assert page.import_enabled and page.import_note is None and page.account is not None and page.account.name == "toy"


def test_confirm_writes_snapshot_aliases_ticket_and_notice_atomically(
    client: TestClient, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100), shown("Foxtrot Inc", 20), shown("Odd Name Ltd", 5))
    response = client.post(CONFIRM, json={"draft_id": draft.draft_id, "edits": {"Odd Name Ltd": "BBB.L"}, "account_value": VALUE})
    assert response.status_code == 200, response.text
    view = OrderTicketView.model_validate(response.json())
    account_id = toy_id(portfolio_store)
    snapshot = portfolio_store.latest_holdings(account_id)
    assert snapshot is not None and snapshot.source == "import" and snapshot.account_value == VALUE
    assert {h.symbol: h.shares for h in snapshot.holdings} == {"BBB.L": 105.0, "FFF": 20.0}
    assert portfolio_store.aliases(account_id) == {"Odd Name Ltd": "BBB.L"}
    assert snapshot.provenance is not None and snapshot.provenance.image_sha256 and IMAGE.hex() not in snapshot.provenance.model_dump_json()
    stored = portfolio_store.latest_ticket(CAMPAIGN)
    assert stored is not None and stored.ticket_id == view.ticket_id and stored.account_value == VALUE
    assert view == build_ticket_view(stored) and view.orders
    (notice,) = portfolio_store.notices(CAMPAIGN)
    assert notice.kind == "ticket_saved" and notice.fields == {"ticket_id": view.ticket_id}
    assert client.post(CONFIRM, json={"draft_id": draft.draft_id}).status_code == 404  # a draft is used once


def test_no_cash_or_account_value_on_screens_means_no_suggestion_and_confirm_needs_one(
    client: TestClient, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100))
    assert draft.suggested_account_value.raw is None and "enter the account value" in (draft.account_value_note or "")
    response = client.post(CONFIRM, json={"draft_id": draft.draft_id})
    assert response.status_code == 400 and "account value" in response.json()["detail"]
    assert portfolio_store.latest_holdings(toy_id(portfolio_store)) is None and portfolio_store.latest_ticket(CAMPAIGN) is None  # nothing written
    assert client.post(CONFIRM, json={"draft_id": draft.draft_id, "account_value": VALUE}).status_code == 200  # the draft is kept


def test_printed_cash_gives_a_suggestion_that_confirm_uses(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, portfolio_store: PortfolioStore
) -> None:
    draft = draft_of_screen(client, monkeypatch, {"positions": [shown("Bravo Bank", 100)], "cash": 1000.0, "cash_currency": "GBP"})
    assert draft.suggested_account_value.raw is not None and draft.suggested_account_value.raw > 1000.0
    assert client.post(CONFIRM, json={"draft_id": draft.draft_id}).status_code == 200
    stored = portfolio_store.latest_ticket(CAMPAIGN)
    assert stored is not None and stored.account_value == pytest.approx(draft.suggested_account_value.raw)


def test_confirm_with_an_unresolved_row_400_writes_nothing(
    client: TestClient, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100), shown("Odd Name Ltd", 5))
    response = client.post(CONFIRM, json={"draft_id": draft.draft_id})
    assert response.status_code == 400 and "Odd Name Ltd" in response.json()["detail"]
    assert portfolio_store.latest_holdings(toy_id(portfolio_store)) is None and portfolio_store.latest_ticket(CAMPAIGN) is None


def test_confirm_unknown_or_expired_draft_404(client: TestClient, model_says: Callable[..., Any], clock: Clock) -> None:
    assert client.post(CONFIRM, json={"draft_id": "nope"}).status_code == 404
    draft = draft_of(client, model_says, shown("Bravo Bank", 100))
    clock.now = datetime(2026, 11, 30, 13, 0, 1, tzinfo=UTC)  # a second past the hour
    assert client.post(CONFIRM, json={"draft_id": draft.draft_id}).status_code == 404


def test_confirm_failure_writes_nothing(
    client: TestClient, model_says: Callable[..., Any], monkeypatch: pytest.MonkeyPatch, portfolio_store: PortfolioStore
) -> None:
    """A failure while saving the ticket (the last write of the transaction) rolls back the snapshot, aliases and notice; no 409; the draft stays."""
    draft = draft_of(client, model_says, shown("Bravo Bank", 100), shown("Odd Name Ltd", 5))
    body = {"draft_id": draft.draft_id, "edits": {"Odd Name Ltd": "FFF"}, "account_value": VALUE}

    def broken(*_: Any, **__: Any) -> None:
        raise RuntimeError("disk full")

    with monkeypatch.context() as m:
        m.setattr(PortfolioStore, "_save_ticket", staticmethod(broken))
        response = client.post(CONFIRM, json=body)
    assert response.status_code == 500
    account_id = toy_id(portfolio_store)
    assert portfolio_store.latest_holdings(account_id) is None and portfolio_store.latest_ticket(CAMPAIGN) is None
    assert portfolio_store.aliases(account_id) == {} and portfolio_store.notices(CAMPAIGN) == []
    assert client.post(CONFIRM, json=body).status_code == 200  # the draft was kept: a rerun succeeds


TABLES = ("accounts", "account_aliases", "holdings_snapshots", "portfolios", "order_tickets", "notices")


def row_counts(store: Path) -> dict[str, int]:
    """Rows of every finance table in the test's index database."""
    engine = create_engine(location_of(store).index_dsn)
    try:
        with engine.connect() as con:
            return {t: con.execute(text(f"SELECT count(*) FROM {t}")).scalar_one() for t in TABLES}
    finally:
        engine.dispose()


def test_other_routes_still_read_only(client: TestClient, store: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: Any, **__: Any) -> None:
        raise AssertionError("a GET route fetched or called the model")

    monkeypatch.setattr("alpha_nodes.portfolio.build.open_sources", forbidden)
    monkeypatch.setattr("alpha_nodes.portfolio.build.open_sources_from", forbidden)
    monkeypatch.setattr("alpha_nodes.portfolio.orders.open_sources_from", forbidden)
    monkeypatch.setattr("alpha_nodes.portfolio.holdings_import.read_positions", forbidden)
    files = sorted(p.relative_to(store) for p in store.rglob("*"))
    before = row_counts(store)
    for path in (routes.PORTFOLIO, routes.CAMPAIGN_GLOSSARY, routes.ORDERS):
        assert client.get(path.format(campaign_id=CAMPAIGN)).status_code == 200
    assert client.get(routes.ACCOUNTS).status_code == 200
    assert sorted(p.relative_to(store) for p in store.rglob("*")) == files and row_counts(store) == before
    paths = create_app(location_of(store)).openapi()["paths"]  # the schema route is off, the schema itself is still built
    writes = {path: {m.upper() for m in set(ops) - {"get", "head"}} for path, ops in paths.items() if set(ops) - {"get", "head"}}
    assert writes == {
        IMPORT.replace(CAMPAIGN, "{campaign_id}"): {"POST"}, CONFIRM.replace(CAMPAIGN, "{campaign_id}"): {"POST"},
        routes.ACCOUNT: {"PUT"},
    }


def test_notice_row_triggers_change_notice(client: TestClient, model_says: Callable[..., Any], store: Path, portfolio_store: PortfolioStore) -> None:
    """The campaign's real events route (not a hand-made path list) reports a new `notices` row, as `notices.jsonl` did."""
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
    assert seq() == before + 1
    portfolio_store.append_notice(CAMPAIGN, "ticket_saved", NOW)
    assert seq() == before + 2


def account_body(account: AccountView, **changes: Any) -> dict[str, Any]:
    """A `PUT` body equal to `account`'s editable fields, with `changes` applied."""
    body = account.model_dump(mode="json", include={"name", "broker", "base_currency", "min_trade_value", "cost", "execution"})
    return {**body, **changes}


def test_account_routes_get_and_put(client: TestClient, portfolio_store: PortfolioStore) -> None:
    listed = [AccountView.model_validate(a) for a in client.get(routes.ACCOUNTS).json()]
    stored = portfolio_store.get_account("toy")
    assert [a.account_id for a in listed] == [stored.account_id]
    path = routes.ACCOUNT.format(account_id=stored.account_id)
    view = AccountView.model_validate(client.get(path).json())
    assert (view.name, view.broker, view.base_currency, view.cost) == ("toy", "ig", "GBP", stored.settings.cost)
    cost = view.cost.model_copy(update={"fx_bps": 25.0}).model_dump(mode="json")
    response = client.put(path, json=account_body(view, name="isa", min_trade_value=750.0, cost=cost, execution={"range_mult": 0.8}))
    assert response.status_code == 200, response.text
    updated = AccountView.model_validate(response.json())
    assert (updated.name, updated.min_trade_value, updated.cost.fx_bps, updated.execution.range_mult) == ("isa", 750.0, 25.0, 0.8)
    assert updated.updated_at > view.updated_at and updated.created_at == view.created_at
    saved = portfolio_store.get_account(stored.account_id)
    assert saved.name == "isa" and saved.settings.min_trade_value == 750.0 and saved.settings.cost.fx_bps == 25.0
    assert client.get(routes.ACCOUNT.format(account_id="nope")).status_code == 404
    assert client.put(routes.ACCOUNT.format(account_id="nope"), json=account_body(view)).status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"cost": {"buy_bps": {"GB": "lots"}, "sell_bps": {}, "flat_fee": {}}},  # no `source`, a text bps
        {"execution": {"min_offset_bps": 300.0}},  # above the default max
        {"min_trade_value": -1.0},
        {"name": ""},
    ],
    ids=["cost", "execution", "min-trade", "name"],
)
def test_put_account_rejects_invalid_cost_model(client: TestClient, portfolio_store: PortfolioStore, change: dict[str, Any]) -> None:
    stored = portfolio_store.get_account("toy")
    view = AccountView.model_validate(client.get(routes.ACCOUNT.format(account_id=stored.account_id)).json())
    response = client.put(routes.ACCOUNT.format(account_id=stored.account_id), json=account_body(view, **change))
    assert response.status_code == 422
    assert portfolio_store.get_account(stored.account_id) == stored  # nothing written


def test_put_account_name_taken_409(client: TestClient, portfolio_store: PortfolioStore) -> None:
    stored = portfolio_store.get_account("toy")
    other = portfolio_store.create_account("other", "ig", stored.settings)
    view = AccountView.model_validate(client.get(routes.ACCOUNT.format(account_id=other.account_id)).json())
    assert client.put(routes.ACCOUNT.format(account_id=other.account_id), json=account_body(view, name="toy")).status_code == 409


def test_account_defaults_to_the_portfolios_and_the_query_picks_another(
    client: TestClient, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    toy = portfolio_store.get_account("toy")
    other = portfolio_store.create_account("other", "ig", toy.settings)
    assert portfolio_store.latest_portfolio_account_id(CAMPAIGN) == toy.account_id
    default = orders_page(client).account
    assert default is not None and default.name == "toy"  # two accounts: the portfolio's wins
    page = client.get(ORDERS, params={"account": other.account_id}).json()
    assert page["account"]["name"] == "other"
    assert client.get(ORDERS, params={"account": "nope"}).status_code == 404
    model_says(shown("Bravo Bank", 100))
    response = upload(client, PNG)  # no ?account=: the portfolio's account
    assert response.status_code == 200, response.text
    draft = HoldingsDraftView.model_validate(response.json())
    assert client.post(CONFIRM, params={"account": other.account_id}, json={"draft_id": draft.draft_id, "account_value": VALUE}).status_code == 400
    assert client.post(CONFIRM, json={"draft_id": draft.draft_id, "account_value": VALUE}).status_code == 200
    assert portfolio_store.latest_holdings(toy.account_id) is not None and portfolio_store.latest_holdings(other.account_id) is None


def test_orders_page_shows_only_the_accounts_own_ticket(
    client: TestClient, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    toy = portfolio_store.get_account("toy")
    other = portfolio_store.create_account("other", "ig", toy.settings)
    ticket = confirm_ticket(client, model_says)  # saved for the portfolio's account, toy
    shown_ticket = orders_page(client).ticket
    assert shown_ticket is not None and shown_ticket.ticket_id == ticket.ticket_id
    mine = client.get(ORDERS, params={"account": toy.account_id}).json()
    assert mine["ticket"]["ticket_id"] == ticket.ticket_id
    theirs = client.get(ORDERS, params={"account": other.account_id}).json()
    assert theirs["ticket"] is None and theirs["account"]["name"] == "other"  # the page's no-ticket state


def test_default_account_without_a_portfolio_is_the_only_one(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config: Path, portfolio_store: PortfolioStore
) -> None:
    root = make_campaign(signal_scores, names=NAMES)  # no portfolio built
    bare = TestClient(create_app(location_of(root), clock=Clock()), raise_server_exceptions=False)
    assert orders_page(bare).account is not None  # `toy` is the only account
    portfolio_store.create_account("other", "ig", portfolio_store.get_account("toy").settings)
    assert orders_page(bare).account is None  # two accounts, no portfolio: no default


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


def test_orders_page_without_ticket_lists_cli_commands(client: TestClient, model_says: Callable[..., Any]) -> None:
    model_says()  # the scripted registry needs no API key
    page = orders_page(client)
    assert page.ticket is None and page.import_enabled and page.import_note is None
    assert len(page.commands) == 2 and all(CAMPAIGN in c and "<config>" in c for c in page.commands)
    assert (page.max_images, page.max_image_mb) == (5, 10) and page.terms == ORDERS_TERMS


def test_orders_page_serves_the_latest_ticket_view(
    client: TestClient, model_says: Callable[..., Any], clock: Clock, portfolio_store: PortfolioStore
) -> None:
    confirm_ticket(client, model_says)
    clock.now = datetime(2026, 12, 1, 12, tzinfo=UTC)
    confirm_ticket(client, model_says)
    latest = portfolio_store.latest_ticket(CAMPAIGN)
    assert latest is not None and latest.as_of.isoformat() == "2026-12-01"
    page = orders_page(client)
    portfolio = portfolio_store.latest_portfolio(CAMPAIGN)
    assert portfolio is not None and page.ticket is not None and page.ticket.ticket_id == latest.ticket_id
    assert page.ticket.model_dump(mode="json") == build_ticket_view(latest, portfolio.spec.base_currency).model_dump(mode="json")


def test_orders_page_base_currency_from_the_ticket_portfolio(
    store: Path, model_says: Callable[..., Any], client: TestClient, portfolio_store: PortfolioStore
) -> None:
    confirm_ticket(client, model_says)
    stored, ticket = portfolio_store.latest_portfolio(CAMPAIGN), portfolio_store.latest_ticket(CAMPAIGN)
    account_id = toy_id(portfolio_store)
    snapshot = portfolio_store.latest_holdings(account_id)
    assert stored is not None and ticket is not None and snapshot is not None
    portfolio_store.save_portfolio(
        stored.model_copy(update={"portfolio_id": "eur", "spec": stored.spec.model_copy(update={"base_currency": "EUR"})}), account_id, {}
    )
    portfolio_store.save_ticket(
        ticket.model_copy(update={"portfolio_id": "eur", "ticket_id": "eurticket", "as_of": datetime(2026, 12, 2).date()}),
        snapshot.snapshot_id, account_id,
    )
    page = orders_page(client)
    assert page.ticket is not None and page.ticket.base_currency == "EUR" and "EUR" in (page.ticket.account_value.display or "")


def test_orders_page_import_disabled_without_a_stored_portfolio(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config: Path
) -> None:
    root = make_campaign(signal_scores, names=NAMES)  # a campaign, no portfolio built
    page = orders_page(TestClient(create_app(location_of(root), clock=Clock()), raise_server_exceptions=False))
    assert not page.import_enabled and page.import_note == NO_PORTFOLIO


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
    client: TestClient, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100), shown("Foxtrot Inc", 20))
    response = client.post(CONFIRM, json={"draft_id": draft.draft_id, "quantities": {"Bravo Bank": 120}, "account_value": VALUE})
    assert response.status_code == 200, response.text
    snapshot = portfolio_store.latest_holdings(toy_id(portfolio_store))
    assert snapshot is not None and {h.symbol: h.shares for h in snapshot.holdings} == {"BBB.L": 120.0, "FFF": 20.0}
    assert snapshot.provenance is not None and snapshot.provenance.quantities == {"Bravo Bank": 120}


def test_confirm_rejects_a_nonpositive_quantity_422(client: TestClient, model_says: Callable[..., Any]) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100))
    for bad in (0, -3):
        response = client.post(CONFIRM, json={"draft_id": draft.draft_id, "quantities": {"Bravo Bank": bad}, "account_value": VALUE})
        assert response.status_code == 422


def test_confirm_quantity_for_an_unknown_or_skipped_row_400_writes_nothing(
    client: TestClient, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    draft = draft_of(client, model_says, shown("Bravo Bank", 100), shown("Foxtrot Inc", 20))
    for body in ({"quantities": {"Nope": 1}}, {"edits": {"Foxtrot Inc": None}, "quantities": {"Foxtrot Inc": 1}}):
        response = client.post(CONFIRM, json={"draft_id": draft.draft_id, "account_value": VALUE, **body})
        assert response.status_code == 400
    assert portfolio_store.latest_holdings(toy_id(portfolio_store)) is None and portfolio_store.latest_ticket(CAMPAIGN) is None


def test_ticket_view_splits_shortfall_from_notes(
    client: TestClient, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    confirm_ticket(client, model_says)
    ticket = portfolio_store.latest_ticket(CAMPAIGN)
    assert ticket is not None
    notes = [PLACEMENT_NOTE, "worst case: if every order fills at its limit, cash is short by 5.00 GBP", "no price for X"]
    view = build_ticket_view(ticket.model_copy(update={"notes": notes}))
    assert view.shortfall == [notes[1]] and view.notes == ["no price for X"] and view.placement == PLACEMENT_NOTE


def test_orders_terms_resolve_in_the_glossary() -> None:
    ids = {e.id for e in Glossary.load(FINANCE_GLOSSARY_DIR).export().entries}
    assert set(ORDERS_TERMS.values()) <= ids
