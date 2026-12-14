"""Holdings import: the guard-railed screenshot read, name matching, the value cross-check and saving."""

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import pytest
from alpha_nodes.portfolio.accounts import Account
from alpha_nodes.portfolio.holdings_import import (
    NO_ACCOUNT_VALUE_NOTE,
    HoldingsDraft,
    HoldingsImportError,
    ScreenPosition,
    ScreenshotPositions,
    account_value_of,
    apply_edits,
    confirm,
    cross_check,
    match_positions,
    read_aliases,
    read_positions,
    save_import,
)
from alpha_nodes.portfolio.models import Holding, Quote
from alpha_nodes.portfolio.pg_store import PortfolioStore
from lensgraph.ai import AICallFailed
from lensgraph.llm import LLMProfile, ProfileRegistry
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

PNG = b"\x89PNG\r\n\x1a\nsynthetic-image-bytes"


def row(name: str = "Barclays PLC", quantity: float = 100, value: float | None = 1000.0, text: str | None = None) -> dict[str, Any]:
    """One payload row as the model would return it."""
    return {
        "name_shown": name, "quantity": quantity, "value": value, "currency": "GBP",
        "row_text": text if text is not None else f"{name} {quantity:g} {value}",
    }  # fmt: skip


def payload(*rows: dict[str, Any], cash: float | None = None, account_value: float | None = None) -> dict[str, Any]:
    return {"positions": list(rows), "cash": cash, "account_value": account_value, "cash_currency": "GBP" if cash else None}


@pytest.fixture
def scripted() -> Callable[..., tuple[ProfileRegistry, list[Any]]]:
    """Factory: a registry whose `dev` profile answers call i with payload i (the last repeats); also the seen requests."""

    def make(*payloads: dict[str, Any]) -> tuple[ProfileRegistry, list[Any]]:
        calls: list[Any] = []

        def answer(messages: list[Any], info: AgentInfo) -> ModelResponse:
            calls.append(messages)
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, payloads[min(len(calls), len(payloads)) - 1])])

        profile = LLMProfile(name="dev", model="test")
        return ProfileRegistry({"dev": profile}, model_overrides={"dev": FunctionModel(answer)}), calls

    return make


async def test_read_positions_transcribes_and_records(scripted: Callable[..., Any]) -> None:
    registry, calls = scripted(payload(row(), cash=50.0, account_value=1050.0))
    screen, meta = await read_positions([(PNG, "image/png")], registry=registry)
    assert screen.positions[0].name_shown == "Barclays PLC" and screen.cash == 50.0
    assert meta["attempts"] == 1 and len(calls) == 1


async def test_quantity_not_in_row_text_retried(scripted: Callable[..., Any]) -> None:
    registry, _ = scripted(payload(row(text="Barclays PLC 120 1000")), payload(row()))
    screen, meta = await read_positions([(PNG, "image/png")], registry=registry)
    assert meta["attempts"] == 2 and meta["rejections"]
    assert "quantity" in json.dumps(meta["rejections"])
    assert screen.positions[0].quantity == 100


async def test_quantity_with_thousands_separator_accepted(scripted: Callable[..., Any]) -> None:
    registry, _ = scripted(payload(row(quantity=1500, text="Barclays PLC 1,500 £2,100")))
    _, meta = await read_positions([(PNG, "image/png")], registry=registry)
    assert meta["attempts"] == 1


async def test_duplicate_name_retried(scripted: Callable[..., Any]) -> None:
    registry, _ = scripted(payload(row(), row()), payload(row()))
    _, meta = await read_positions([(PNG, "image/png")], registry=registry)
    assert meta["attempts"] == 2 and "duplicate" in json.dumps(meta["rejections"])


async def test_non_positive_quantity_retried(scripted: Callable[..., Any]) -> None:
    registry, _ = scripted(payload(row(quantity=0, text="Barclays PLC 0")), payload(row()))
    _, meta = await read_positions([(PNG, "image/png")], registry=registry)
    assert meta["attempts"] == 2


async def test_retries_exhausted_fails_import(scripted: Callable[..., Any]) -> None:
    registry, _ = scripted(payload(row(text="Barclays PLC 120")))
    with pytest.raises(AICallFailed, match="quantity"):
        await read_positions([(PNG, "image/png")], registry=registry)


def screen_of(*names: str) -> ScreenshotPositions:
    return ScreenshotPositions(positions=[
        ScreenPosition(name_shown=n, quantity=10, value=None, currency=None, row_text=f"{n} 10") for n in names
    ])  # fmt: skip


NAMES = {"BARC.L": "Barclays PLC", "AAPL": "Apple Inc", "SAP.DE": "SAP SE", "BP.L": "BP p.l.c.", "BP": "BP Group"}


def test_match_exact_after_normalising() -> None:
    draft = match_positions(screen_of("BARCLAYS", "Apple Inc.", "SAP"), NAMES, [], {})
    assert [(r.symbol, r.status) for r in draft.rows] == [("BARC.L", "ok"), ("AAPL", "ok"), ("SAP.DE", "ok")]


def test_match_alias_first() -> None:
    draft = match_positions(screen_of("Barclays PLC"), NAMES, [], {"Barclays PLC": "ZZZ.L"})
    assert draft.rows[0].symbol == "ZZZ.L" and draft.rows[0].matched_by == "alias"


def test_match_previous_holding_symbol() -> None:
    draft = match_positions(screen_of("XYZ"), NAMES, [Holding(symbol="XYZ", shares=3)], {})
    assert draft.rows[0].symbol == "XYZ" and draft.rows[0].status == "ok"


def test_ambiguous_name_unmatched() -> None:
    draft = match_positions(screen_of("BP"), NAMES, [], {})  # "BP p.l.c." and "BP Group" both normalise to "bp"
    assert draft.rows[0].symbol is None and draft.rows[0].status == "unmatched"
    assert "BP.L" in (draft.rows[0].note or "") and "BP" in (draft.rows[0].note or "")


def test_unknown_name_unmatched_never_guessed() -> None:
    draft = match_positions(screen_of("Barclays Bank Holdings"), NAMES, [], {})
    assert draft.rows[0].status == "unmatched"


def quote(symbol: str, price: float = 100.0, fx: float = 1.0, currency: str = "GBP") -> Quote:
    return Quote(symbol=symbol, price=price, currency=currency, fx_to_base=fx, listing_country="GB", as_of=date(2026, 12, 11))


def matched(value: float | None, currency: str | None = "GBP") -> HoldingsDraft:
    screen = ScreenshotPositions(positions=[
        ScreenPosition(name_shown="Barclays PLC", quantity=10, value=value, currency=currency, row_text="Barclays PLC 10"),
    ])  # fmt: skip
    return match_positions(screen, NAMES, [], {})


def test_value_mismatch_flagged() -> None:
    checked = cross_check(matched(1200.0), {"BARC.L": quote("BARC.L")}, 0.05)
    assert checked.rows[0].status == "value_mismatch" and checked.rows[0].gap == pytest.approx(0.2)
    assert cross_check(matched(1020.0), {"BARC.L": quote("BARC.L")}, 0.05).rows[0].status == "ok"


def test_value_in_base_currency_uses_fx() -> None:
    usd = {"AAPL": quote("AAPL", price=100.0, fx=0.8, currency="USD")}
    screen = ScreenshotPositions(positions=[ScreenPosition(name_shown="Apple Inc", quantity=10, value=800.0, currency="GBP", row_text="Apple Inc 10")])
    assert cross_check(match_positions(screen, NAMES, [], {}), usd, 0.05, base_currency="GBP").rows[0].status == "ok"


def test_no_quote_flagged() -> None:
    assert cross_check(matched(1000.0), {}, 0.05).rows[0].status == "no_quote"
    assert cross_check(matched(None), {}, 0.05).rows[0].status == "no_quote"


def test_row_without_value_is_ok_with_a_quote() -> None:
    assert cross_check(matched(None), {"BARC.L": quote("BARC.L")}, 0.05).rows[0].status == "ok"


def test_unmatched_rows_stay_unmatched_through_cross_check() -> None:
    draft = match_positions(screen_of("Nobody Ltd"), NAMES, [], {})
    assert cross_check(draft, {}, 0.05).rows[0].status == "unmatched"


def test_confirm_applies_manual_mapping() -> None:
    draft = match_positions(screen_of("Barclays PLC", "Odd Name Ltd", "Skipped Co"), NAMES, [], {})
    held = confirm(draft, {"Odd Name Ltd": "ODD.L", "Skipped Co": None})
    assert [(h.symbol, h.shares) for h in held] == [("BARC.L", 10), ("ODD.L", 10)]


def test_confirm_refuses_unresolved_rows() -> None:
    draft = match_positions(screen_of("Odd Name Ltd"), NAMES, [], {})
    with pytest.raises(HoldingsImportError, match="Odd Name Ltd"):
        confirm(draft, {})


def test_confirm_sums_rows_of_one_symbol() -> None:
    draft = match_positions(screen_of("Barclays PLC", "BARCLAYS"), NAMES, [], {})
    assert confirm(draft, {}) == [Holding(symbol="BARC.L", shares=20)]


WHEN = datetime(2026, 12, 14, 9, 30, tzinfo=UTC)


def test_holdings_import_saves_snapshot_with_provenance(portfolio_store: PortfolioStore, account: Account) -> None:
    """The import becomes the account's latest `import` snapshot; provenance has the image hash, never the image."""
    digest = hashlib.sha256(PNG).hexdigest()
    draft = match_positions(screen_of("Barclays PLC"), NAMES, [], {})
    held = confirm(draft, {}, {"Barclays PLC": 3.0})
    saved = save_import(
        portfolio_store, account, draft=draft, edits={}, holdings=held, as_of=date(2026, 12, 14), image_hashes=[digest],
        meta={"model": "m", "input_tokens": 5, "rejections": []}, when=WHEN, account_value=1234.5,
        quantities={"Barclays PLC": 3.0},
    )  # fmt: skip
    latest = portfolio_store.latest_holdings(account.account_id)
    assert latest is not None and latest == saved and latest.source == "import" and latest.account_value == 1234.5
    assert [(h.symbol, h.shares) for h in latest.holdings] == [("BARC.L", 3.0)]
    prov = latest.provenance
    assert prov is not None and prov.image_sha256 == [digest] and prov.meta["model"] == "m"
    assert prov.quantities == {"Barclays PLC": 3.0} and prov.confirmed == held and prov.draft == draft
    assert PNG.hex() not in prov.model_dump_json() and "synthetic" not in prov.model_dump_json()


def test_holdings_import_appends_manual_aliases_to_account(portfolio_store: PortfolioStore, account: Account) -> None:
    """Typed mappings join the account's aliases (skipped rows add none) and the next import matches by them."""
    portfolio_store.set_aliases(account.account_id, {"Old Name": "OLD"})
    draft = match_positions(screen_of("Barclays PLC", "Odd Name Ltd", "Skipped Co"), NAMES, [], {})
    edits = {"Odd Name Ltd": "ODD.L", "Skipped Co": None}
    save_import(
        portfolio_store, account, draft=draft, edits=edits, holdings=confirm(draft, edits), as_of=date(2026, 12, 14),
        image_hashes=[], meta={}, when=WHEN,
    )  # fmt: skip
    aliases = read_aliases(portfolio_store, account)
    assert aliases == {"Old Name": "OLD", "Odd Name Ltd": "ODD.L"}
    again = match_positions(screen_of("Odd Name Ltd"), NAMES, [], aliases)
    assert [(r.symbol, r.matched_by) for r in again.rows] == [("ODD.L", "alias")]


def test_account_value_from_cash_and_closes() -> None:
    draft = HoldingsDraft(rows=[], cash=100.0, cash_currency="GBP")
    held = [Holding(symbol="AAPL", shares=10)]
    value, note = account_value_of(draft, held, {"AAPL": quote("AAPL", price=100.0, fx=0.8, currency="USD")}, "GBP")
    assert value == pytest.approx(900.0) and note is None


def test_printed_account_value_used_when_in_base_currency() -> None:
    assert account_value_of(HoldingsDraft(rows=[], account_value=5000.0), [], {}, "GBP") == (5000.0, None)


def test_account_value_none_with_note_when_currency_not_base() -> None:
    draft = HoldingsDraft(rows=[], cash=100.0, account_value=5000.0, cash_currency="USD")
    value, note = account_value_of(draft, [], {}, "GBP")
    assert value is None and "USD" in (note or "") and "GBP" in (note or "")


def test_account_value_none_when_screens_show_no_cash_or_value() -> None:
    """No cash and no printed value: the holdings total would silently count cash as 0, so no value is worked out."""
    held = [Holding(symbol="AAPL", shares=10)]
    value, note = account_value_of(HoldingsDraft(rows=[]), held, {"AAPL": quote("AAPL", price=100.0, fx=0.8, currency="USD")}, "GBP")
    assert value is None and note == NO_ACCOUNT_VALUE_NOTE


def test_account_value_none_with_note_when_close_missing() -> None:
    value, note = account_value_of(HoldingsDraft(rows=[], cash=1.0), [Holding(symbol="X", shares=1)], {}, "GBP")
    assert value is None and "X" in (note or "")


def test_pence_value_compared_in_pence() -> None:
    screen = ScreenshotPositions(positions=[ScreenPosition(name_shown="Barclays PLC", quantity=10, value=100000.0, currency="GBp", row_text="Barclays PLC 10")])
    assert cross_check(match_positions(screen, NAMES, [], {}), {"BARC.L": quote("BARC.L")}, 0.05).rows[0].status == "ok"


def test_currency_tag_stripped_in_normalising() -> None:
    names = {"NUE": "Nucor Corporation", "AU": "AngloGold Ashanti plc"}
    draft = match_positions(screen_of("Nucor (USD)", "Anglogold Ashanti (USD)"), names, [], {})
    assert [(r.symbol, r.status) for r in draft.rows] == [("NUE", "ok"), ("AU", "ok")]


def test_cross_check_records_value_at_close() -> None:
    pence = ScreenshotPositions(positions=[ScreenPosition(name_shown="Barclays PLC", quantity=10, value=100000.0, currency="GBp", row_text="Barclays PLC 10")])
    row = cross_check(match_positions(pence, NAMES, [], {}), {"BARC.L": quote("BARC.L")}, 0.05).rows[0]
    assert row.value_at_close == pytest.approx(10 * quote("BARC.L").price * 100)  # in the row's own unit: pence
    assert cross_check(matched(None), {"BARC.L": quote("BARC.L")}, 0.05).rows[0].value_at_close is None
    assert cross_check(matched(1000.0), {}, 0.05).rows[0].value_at_close is None
    unmatched = match_positions(screen_of("Nobody Ltd"), NAMES, [], {})
    assert cross_check(unmatched, {}, 0.05).rows[0].value_at_close is None


def test_apply_edits_overrides_quantity() -> None:
    draft = match_positions(screen_of("Barclays PLC", "Apple Inc"), NAMES, [], {})
    out = apply_edits(draft, {}, {"Barclays PLC": 25.0})
    barc, apple = out.rows
    assert (barc.quantity, barc.note) == (25.0, "quantity corrected from 10") and apple == draft.rows[1]


def test_confirm_sums_corrected_quantities_per_symbol() -> None:
    draft = match_positions(screen_of("Barclays PLC", "BARCLAYS"), NAMES, [], {})
    assert confirm(draft, {}, {"BARCLAYS": 5.0}) == [Holding(symbol="BARC.L", shares=15)]


def test_confirm_rejects_quantity_for_unknown_or_skipped_rows() -> None:
    draft = match_positions(screen_of("Barclays PLC", "Odd Name Ltd"), NAMES, [], {})
    with pytest.raises(HoldingsImportError, match="does not have"):
        confirm(draft, {"Odd Name Ltd": None}, {"Nope": 1.0})
    with pytest.raises(HoldingsImportError, match="skipped"):
        confirm(draft, {"Odd Name Ltd": None}, {"Odd Name Ltd": 1.0})
