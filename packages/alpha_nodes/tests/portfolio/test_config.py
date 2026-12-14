"""The `portfolio:` block names an account; `compose_spec` joins it with the account's broker-side settings."""

from datetime import UTC, datetime
from typing import Any

import pytest
from alpha_nodes.portfolio.accounts import Account, AccountSettings
from alpha_nodes.portfolio.build import _portfolio_id  # pyright: ignore[reportPrivateUsage]
from alpha_nodes.portfolio.config import (
    PortfolioBlock,
    PortfolioConfigError,
    compose_spec,
    parse_block,
)
from alpha_nodes.portfolio.models import CostModel, ExecutionSpec, PortfolioSpec, SignalScores

BROKER_FIELDS = {"base_currency", "cost", "min_trade_value", "execution", "holdings", "account_value"}


def make_account(cost: CostModel, **settings: Any) -> Account:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    return Account(
        account_id="a1", name="isa", broker="ig", settings=AccountSettings(cost=cost, **settings), created_at=now, updated_at=now
    )


def test_block_requires_account() -> None:
    with pytest.raises(PortfolioConfigError, match="account"):
        parse_block({"portfolio": {"max_names": 5}})


@pytest.mark.parametrize("field", sorted(BROKER_FIELDS - {"account_value"}))
def test_block_rejects_broker_fields_with_hint(field: str, cost_model: CostModel) -> None:
    raw: dict[str, Any] = {"account": "isa", field: cost_model.model_dump() if field == "cost" else "x"}
    with pytest.raises(PortfolioConfigError, match=r"alpha-nodes account create --from-config"):
        parse_block({"portfolio": raw})


def test_block_fields_are_the_spec_minus_broker_side() -> None:
    """Guards drift: a field added to `PortfolioSpec` must be a block field or an account setting."""
    assert set(PortfolioBlock.model_fields) == set(PortfolioSpec.model_fields) - BROKER_FIELDS | {"account"}


def test_compose_spec_takes_account_settings(cost_model: CostModel) -> None:
    block = PortfolioBlock(account="isa", max_names=7, policy="top_n_equal")
    execution = ExecutionSpec(range_mult=0.9)
    account = make_account(cost_model, base_currency="EUR", min_trade_value=250.0, execution=execution)
    spec = compose_spec(block, account)
    assert (spec.max_names, spec.policy) == (7, "top_n_equal")
    assert (spec.base_currency, spec.min_trade_value, spec.cost) == ("EUR", 250.0, cost_model)
    assert spec.account_value == PortfolioSpec.model_fields["account_value"].default


def test_portfolio_id_changes_when_account_cost_changes(cost_model: CostModel, signal_scores: SignalScores) -> None:
    block = PortfolioBlock(account="isa")
    dearer = cost_model.model_copy(update={"fx_bps": cost_model.fx_bps + 10})
    a = _portfolio_id("c", compose_spec(block, make_account(cost_model)), signal_scores, [])
    b = _portfolio_id("c", compose_spec(block, make_account(dearer)), signal_scores, [])
    assert a != b
    assert a == _portfolio_id("c", compose_spec(block, make_account(cost_model)), signal_scores, [])
