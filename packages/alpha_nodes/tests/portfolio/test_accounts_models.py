"""The account-side models round-trip through JSON and reject unknown fields."""

from datetime import UTC, date, datetime

import pytest
from alpha_nodes.portfolio.accounts import (
    Account,
    AccountSettings,
    HoldingsSnapshot,
    ImportProvenance,
    Notice,
)
from alpha_nodes.portfolio.holdings_import import DraftRow, HoldingsDraft
from alpha_nodes.portfolio.models import CostModel, Holding
from pydantic import ValidationError

NOW = datetime(2026, 12, 14, 9, tzinfo=UTC)


def _provenance() -> ImportProvenance:
    row = DraftRow(name_shown="BP PLC", quantity=10, row_text="BP PLC 10", symbol="BP.L", status="ok", matched_by="alias")
    return ImportProvenance(
        draft=HoldingsDraft(rows=[row], cash=12.5), edits={"BP PLC": "BP.L", "Junk": None}, quantities={"BP.L": 10.0},
        confirmed=[Holding(symbol="BP.L", shares=10)], image_sha256=["ab" * 32], meta={"model": "test", "n": 1},
    )  # fmt: skip


def test_models_roundtrip_json(cost_model: CostModel) -> None:
    settings = AccountSettings(cost=cost_model)
    snapshot = HoldingsSnapshot(
        snapshot_id="s1", account_id="a1", as_of=date(2026, 12, 1), created_at=NOW, holdings=[Holding(symbol="BP.L", shares=10)],
        account_value=1234.5, source="import", provenance=_provenance(),
    )  # fmt: skip
    models = [
        settings,
        Account(account_id="a1", name="isa", broker="ig", settings=settings, created_at=NOW, updated_at=NOW),
        snapshot,
        Notice(seq=3, campaign_id="c", kind="ticket_saved", at=NOW, fields={"ticket_id": "t"}),
    ]
    for model in models:
        assert type(model).model_validate_json(model.model_dump_json()) == model


def test_settings_defaults(cost_model: CostModel) -> None:
    settings = AccountSettings(cost=cost_model)
    assert (settings.base_currency, settings.min_trade_value) == ("GBP", 500.0)
    assert settings.execution.expiry == "day"


def test_models_reject_unknown_fields(cost_model: CostModel) -> None:
    with pytest.raises(ValidationError):
        AccountSettings(cost=cost_model, nonsense=1)  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        HoldingsSnapshot(snapshot_id="s", account_id="a", as_of=date(2026, 1, 1), created_at=NOW, holdings=[], source="other")  # type: ignore[arg-type]


def test_models_reject_naive_datetime(cost_model: CostModel) -> None:
    naive = datetime(2026, 12, 14, 9)
    settings = AccountSettings(cost=cost_model)
    with pytest.raises(ValidationError):
        Account(account_id="a", name="n", broker="b", settings=settings, created_at=naive, updated_at=NOW)
    with pytest.raises(ValidationError):
        HoldingsSnapshot(snapshot_id="s", account_id="a", as_of=date(2026, 1, 1), created_at=naive, holdings=[], source="manual")
    with pytest.raises(ValidationError):
        Notice(seq=1, campaign_id="c", kind="k", at=naive)


def test_snapshot_rejects_duplicate_symbols() -> None:
    with pytest.raises(ValidationError, match="BP.L"):
        HoldingsSnapshot(
            snapshot_id="s", account_id="a", as_of=date(2026, 1, 1), created_at=NOW, source="manual",
            holdings=[Holding(symbol="BP.L", shares=1), Holding(symbol="BP.L", shares=2)],
        )  # fmt: skip
