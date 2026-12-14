"""Tests of `alpha-nodes orders`, driven in-process with `CliRunner` over the toy campaign."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from alpha_nodes.cli import main
from alpha_nodes.portfolio.accounts import Account
from alpha_nodes.portfolio.models import Holding, OrderTicket, PortfolioSpec, SignalScores
from alpha_nodes.portfolio.pg_store import PortfolioStore
from click.testing import CliRunner

from .conftest import CAMPAIGN, location_of, seed_feed, toy_snapshot

AS_OF = "2026-11-30"


def run(root: Path, config: Path, *extra: str) -> Any:
    return CliRunner().invoke(
        main, ["orders", str(config), "--campaign", CAMPAIGN, "--store", str(root), "--as-of", AS_OF, *extra]
    )


@pytest.fixture
async def root(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, build_spec: PortfolioSpec, toy_sources: Callable[..., Any],
    portfolio_store: PortfolioStore, account: Account,
) -> Path:
    """A store with the toy campaign and its portfolio (built for the account `isa`), ready to trade."""
    from alpha_nodes.portfolio.build import build_portfolio

    path = make_campaign(signal_scores)
    result = await build_portfolio(CAMPAIGN, build_spec, store=location_of(path), sources=toy_sources(seed_feed()))
    portfolio_store.save_portfolio(result, account.account_id, {})
    return path


@pytest.fixture
def hold(portfolio_store: PortfolioStore) -> Callable[..., None]:
    """`hold(holdings, value=50_000)`: record a snapshot for the account `toy` (which `config_file()` creates)."""

    def record(holdings: list[Holding], value: float | None = 50_000.0, account: str = "toy") -> None:
        portfolio_store.save_holdings(toy_snapshot(portfolio_store.get_account(account), holdings, account_value=value))

    return record


def test_cli_prints_ticket_in_placement_order_and_stores_it(
    root: Path, config_file: Callable[..., Path], hold: Callable[..., None], portfolio_store: PortfolioStore
) -> None:
    config = config_file()
    hold([Holding(symbol="FFF", shares=500)])
    result = run(root, config)
    assert result.exit_code == 0, result.output
    out = result.stdout
    ticket = portfolio_store.latest_ticket(CAMPAIGN)
    assert ticket is not None
    assert result.stdout.splitlines()[-1].startswith(f"Stored ticket {ticket.ticket_id} (portfolio {ticket.portfolio_id}, account toy")
    assert "expiry Day (not All Sessions)" in out
    assert out.index("Place sells first") < out.index("orders:") < out.index("cash left") < out.index("worst-case cash")
    rows = [line for line in out.splitlines() if line.startswith(("  SELL", "  BUY"))]
    assert [r.split()[0] for r in rows] == [o.side.upper() for o in ticket.orders]
    assert rows[0].startswith("  SELL") and "Day" in rows[0] and " limit " in rows[0]


def test_cli_shows_pence_for_gb_and_trims_shares(
    root: Path, config_file: Callable[..., Path], hold: Callable[..., None], portfolio_store: PortfolioStore
) -> None:
    """A held GB name not in the target is sold, its limit shown in pence (GBp)."""
    config = config_file()
    hold([Holding(symbol="BBB.L", shares=100)])
    result = run(root, config)
    assert result.exit_code == 0, result.output
    ticket = portfolio_store.latest_ticket(CAMPAIGN)
    assert isinstance(ticket, OrderTicket)
    gb = next(o for o in ticket.orders if o.symbol.endswith(".L"))
    assert gb.display_unit == "GBp" and gb.level_display == pytest.approx(gb.level * 100)
    assert f"{gb.level_display:,.2f} GBp" in result.stdout
    for o in ticket.orders:
        assert f"{o.level_display:,.2f} {o.display_unit}" in result.stdout
    assert ".0000" not in result.stdout


def test_cli_account_value_and_execution_block(
    root: Path, config_file: Callable[..., Path], hold: Callable[..., None], portfolio_store: PortfolioStore
) -> None:
    config = config_file(execution={"range_mult": 1.0})
    hold([], value=70_000.0)
    result = run(root, config, "--account-value", "123456")
    assert result.exit_code == 0, result.output
    ticket = portfolio_store.latest_ticket(CAMPAIGN)
    assert ticket is not None and ticket.account_value == 123456 and ticket.execution.range_mult == 1.0
    assert "account 123,456 GBP" in result.stdout
    stored = portfolio_store.latest_portfolio(CAMPAIGN)
    assert stored is not None and stored.spec.account_value != 123456
    again = run(root, config)  # without the flag: the snapshot's value
    assert again.exit_code == 0 and "account 70,000 GBP" in again.stdout


def test_cli_account_option_picks_the_account(
    root: Path, config_file: Callable[..., Path], hold: Callable[..., None], portfolio_store: PortfolioStore, account: Account
) -> None:
    """`--account` overrides the block's account: holdings come from that account's snapshot."""
    config = config_file()
    hold([Holding(symbol="FFF", shares=500)])
    hold([], account="isa")
    result = run(root, config, "--account", "isa")
    assert result.exit_code == 0, result.output
    ticket = portfolio_store.latest_ticket(CAMPAIGN)
    assert ticket is not None and all(o.side == "buy" for o in ticket.orders)  # `isa` holds nothing to sell
    assert "account isa" in result.stdout.splitlines()[-1]


def test_cli_without_holdings_exit_2_names_the_commands(root: Path, config_file: Callable[..., Path]) -> None:
    result = run(root, config_file())
    assert result.exit_code == 2 and "holdings import" in result.output and "holdings load" in result.output


def test_cli_without_any_account_value_exit_2(root: Path, config_file: Callable[..., Path], hold: Callable[..., None]) -> None:
    config = config_file()
    hold([], value=None)
    result = run(root, config)
    assert result.exit_code == 2 and "no account value" in result.output


def test_cli_missing_portfolio_exit_2(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path], hold: Callable[..., None]
) -> None:
    config = config_file()
    hold([])
    result = run(make_campaign(signal_scores), config)
    assert result.exit_code == 2 and "no stored portfolio" in result.output


def test_cli_as_of_before_formation_exit_2(root: Path, config_file: Callable[..., Path], hold: Callable[..., None]) -> None:
    config = config_file()
    hold([])
    result = CliRunner().invoke(
        main, ["orders", str(config), "--campaign", CAMPAIGN, "--store", str(root), "--as-of", "2026-01-05"]
    )
    assert result.exit_code == 2 and "formation date" in result.output


def test_cli_config_without_block_exit_2(root: Path, config_file: Callable[..., Path]) -> None:
    result = run(root, config_file(portfolio=False))
    assert result.exit_code == 2 and "no `portfolio:` block" in result.output


def test_cli_holdings_and_out_flags_are_gone(root: Path, config_file: Callable[..., Path]) -> None:
    result = run(root, config_file(), "--holdings", "x.yaml")
    assert result.exit_code == 2 and "No such option" in result.output
