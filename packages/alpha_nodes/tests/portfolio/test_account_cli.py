"""`alpha-nodes account ...`, driven in-process with `CliRunner` over a throwaway run-index database."""

from pathlib import Path
from typing import Any

import pytest
import yaml
from alpha_nodes.cli import main
from alpha_nodes.portfolio.models import CostModel, ExecutionSpec
from alpha_nodes.portfolio.pg_store import PortfolioStore
from click.testing import CliRunner
from lensgraph.store.location import StoreLocation


@pytest.fixture
def invoke(store_env: StoreLocation, tmp_path: Path):
    """`invoke("account", "list")` runs the CLI against the test database."""

    def run(*args: str, **kw: Any) -> Any:
        return CliRunner().invoke(main, [*args, "--store", str(tmp_path)], **kw)

    return run


@pytest.fixture
def old_config(tmp_path: Path, cost_model: CostModel) -> Path:
    """A campaign YAML with an old-style `portfolio:` block (broker-side fields inline)."""
    path = tmp_path / "old.yaml"
    block = {
        "base_currency": "EUR", "min_trade_value": 250.0, "cost": cost_model.model_dump(), "max_names": 5,
        "execution": {"range_mult": 0.9}, "holdings": "held.yaml",
    }  # fmt: skip
    path.write_text(yaml.safe_dump({"portfolio": block}))
    return path


def test_account_create_from_config(invoke: Any, old_config: Path, portfolio_store: PortfolioStore, cost_model: CostModel) -> None:
    result = invoke("account", "create", "isa", "--broker", "ig", "--from-config", str(old_config))
    assert result.exit_code == 0, result.output
    account = portfolio_store.get_account("isa")
    assert account.broker == "ig"
    assert (account.settings.base_currency, account.settings.min_trade_value) == ("EUR", 250.0)
    assert account.settings.cost == cost_model and account.settings.execution == ExecutionSpec(range_mult=0.9)
    again = invoke("account", "create", "isa", "--broker", "ig", "--from-config", str(old_config))
    assert again.exit_code != 0 and "isa" in again.output


def test_account_create_needs_a_cost_model(invoke: Any, tmp_path: Path) -> None:
    empty = tmp_path / "e.yaml"
    empty.write_text(yaml.safe_dump({"portfolio": {"max_names": 3}}))
    for extra in ([], ["--from-config", str(empty)]):
        result = invoke("account", "create", "isa", "--broker", "ig", *extra)
        assert result.exit_code != 0 and "cost" in result.output


def test_account_set_updates_settings_and_updated_at(
    invoke: Any, old_config: Path, portfolio_store: PortfolioStore, cost_model: CostModel, tmp_path: Path
) -> None:
    invoke("account", "create", "isa", "--broker", "ig", "--from-config", str(old_config))
    before = portfolio_store.get_account("isa")
    cost_file, exec_file = tmp_path / "cost.yaml", tmp_path / "exec.yaml"
    cost_file.write_text(yaml.safe_dump(cost_model.model_copy(update={"fx_bps": 99.0}).model_dump()))
    exec_file.write_text(yaml.safe_dump({"range_window": 5}))
    result = invoke(
        "account", "set", "isa", "--base-currency", "USD", "--min-trade-value", "1000",
        "--cost-file", str(cost_file), "--execution-file", str(exec_file),
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    after = portfolio_store.get_account("isa")
    assert (after.settings.base_currency, after.settings.min_trade_value) == ("USD", 1000.0)
    assert after.settings.cost.fx_bps == 99.0 and after.settings.execution.range_window == 5
    assert after.updated_at > before.updated_at and after.created_at == before.created_at
    assert invoke("account", "set", "isa").exit_code != 0  # nothing to change
    assert invoke("account", "set", "nope", "--base-currency", "USD").exit_code != 0


def test_account_list_and_show(invoke: Any, old_config: Path) -> None:
    assert "no accounts" in invoke("account", "list").output
    invoke("account", "create", "sipp", "--broker", "hl", "--from-config", str(old_config))
    invoke("account", "create", "isa", "--broker", "ig", "--from-config", str(old_config))
    listing = invoke("account", "list").output.splitlines()
    assert [line.split()[0] for line in listing] == ["isa", "sipp"] and "ig" in listing[0] and "EUR" in listing[0]
    shown = invoke("account", "show", "isa")
    assert shown.exit_code == 0 and "fx_bps" in shown.output and "broker: ig" in shown.output
    assert invoke("account", "show").exit_code != 0  # two accounts: name one
    assert invoke("account", "show", "nope").exit_code != 0


def test_account_show_without_name_when_only_one(invoke: Any, old_config: Path) -> None:
    invoke("account", "create", "isa", "--broker", "ig", "--from-config", str(old_config))
    assert "broker: ig" in invoke("account", "show").output


def test_account_alias(invoke: Any, old_config: Path, portfolio_store: PortfolioStore) -> None:
    invoke("account", "create", "isa", "--broker", "ig", "--from-config", str(old_config))
    account = portfolio_store.get_account("isa")
    assert invoke("account", "alias", "isa", "Shell PLC", "SHEL.L").exit_code == 0
    assert invoke("account", "alias", "isa", "Shell PLC", "SHEL.AS").exit_code == 0  # upsert
    assert portfolio_store.aliases(account.account_id) == {"Shell PLC": "SHEL.AS"}
    assert invoke("account", "alias", "nope", "A", "B").exit_code != 0
    assert "Shell PLC" in invoke("account", "show", "isa").output


def test_account_create_from_cost_file(invoke: Any, tmp_path: Path, portfolio_store: PortfolioStore, cost_model: CostModel) -> None:
    cost_file = tmp_path / "cost.yaml"
    cost_file.write_text(yaml.safe_dump(cost_model.model_dump()))
    assert invoke("account", "create", "isa", "--broker", "ig", "--cost-file", str(cost_file)).exit_code == 0
    account = portfolio_store.get_account("isa")
    assert account.settings.cost == cost_model and account.settings.base_currency == "GBP"



def test_account_create_notes_ignored_old_block_keys(invoke: Any, tmp_path: Path, cost_model: CostModel) -> None:
    path = tmp_path / "old2.yaml"
    path.write_text(yaml.safe_dump({"portfolio": {"cost": cost_model.model_dump(), "account_value": 5000, "holdings": "h.yaml"}}))
    result = invoke("account", "create", "isa", "--broker", "ig", "--from-config", str(path))
    assert result.exit_code == 0, result.output
    assert "account_value is not an account setting" in result.output and "holdings is not an account setting" in result.output


def test_account_create_no_note_without_ignored_keys(invoke: Any, old_config: Path) -> None:
    result = invoke("account", "create", "isa", "--broker", "ig", "--from-config", str(old_config))
    assert "note:" in result.output  # old_config has a holdings path
    assert "account_value" not in result.output
