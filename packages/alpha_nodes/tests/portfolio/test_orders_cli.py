"""Tests of `alpha-nodes orders`, driven in-process with `CliRunner` over the toy campaign."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from alpha_nodes.cli import main
from alpha_nodes.portfolio.models import OrderTicket, PortfolioSpec, SignalScores
from alpha_nodes.portfolio.store import latest_portfolio, latest_ticket, save_portfolio
from click.testing import CliRunner

from .conftest import CAMPAIGN, location_of, seed_feed

AS_OF = "2026-11-30"


def run(root: Path, config: Path, *extra: str) -> Any:
    return CliRunner().invoke(
        main, ["orders", str(config), "--campaign", CAMPAIGN, "--store", str(root), "--as-of", AS_OF, *extra]
    )


@pytest.fixture
async def root(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, build_spec: PortfolioSpec, toy_sources: Callable[..., Any]
) -> Path:
    """A store with the toy campaign and its portfolio (no holdings), ready to trade."""
    from alpha_nodes.portfolio.build import build_portfolio

    path = make_campaign(signal_scores)
    save_portfolio(path, await build_portfolio(CAMPAIGN, build_spec, store=location_of(path), sources=toy_sources(seed_feed())))
    return path


@pytest.fixture
def holdings_file(tmp_path: Path) -> Path:
    path = tmp_path / "held.yaml"
    path.write_text(yaml.safe_dump([{"symbol": "FFF", "shares": 500}]))
    return path


def test_cli_prints_ticket_in_placement_order_json_path_last(
    root: Path, config_file: Callable[..., Path], holdings_file: Path
) -> None:
    result = run(root, config_file(), "--holdings", str(holdings_file))
    assert result.exit_code == 0, result.output
    out = result.stdout
    ticket = latest_ticket(root, CAMPAIGN)
    assert ticket is not None
    assert result.stdout.splitlines()[-1] == str(root / "portfolios" / CAMPAIGN / "orders" / f"{ticket.ticket_id}.json")
    assert "expiry Day (not All Sessions)" in out
    assert out.index("Place sells first") < out.index("orders:") < out.index("cash left") < out.index("worst-case cash")
    rows = [line for line in out.splitlines() if line.startswith(("  SELL", "  BUY"))]
    assert [r.split()[0] for r in rows] == [o.side.upper() for o in ticket.orders]
    assert rows[0].startswith("  SELL") and "Day" in rows[0] and " limit " in rows[0]


def test_cli_shows_pence_for_gb_and_trims_shares(root: Path, config_file: Callable[..., Path], tmp_path: Path) -> None:
    """A held GB name not in the target is sold, its limit shown in pence (GBp)."""
    held = tmp_path / "gb.yaml"
    held.write_text(yaml.safe_dump([{"symbol": "BBB.L", "shares": 100}]))
    result = run(root, config_file(), "--holdings", str(held))
    assert result.exit_code == 0, result.output
    ticket = latest_ticket(root, CAMPAIGN)
    assert isinstance(ticket, OrderTicket)
    gb = next(o for o in ticket.orders if o.symbol.endswith(".L"))
    assert gb.display_unit == "GBp" and gb.level_display == pytest.approx(gb.level * 100)
    assert f"{gb.level_display:,.2f} GBp" in result.stdout
    for o in ticket.orders:
        assert f"{o.level_display:,.2f} {o.display_unit}" in result.stdout
    assert ".0000" not in result.stdout


def test_cli_account_value_and_execution_block(root: Path, config_file: Callable[..., Path]) -> None:
    result = run(root, config_file(execution={"range_mult": 1.0}), "--account-value", "123456")
    assert result.exit_code == 0, result.output
    ticket = latest_ticket(root, CAMPAIGN)
    assert ticket is not None and ticket.account_value == 123456 and ticket.execution.range_mult == 1.0
    assert "account 123,456 GBP" in result.stdout
    stored = latest_portfolio(root, CAMPAIGN)
    assert stored is not None and stored.spec.account_value != 123456


def test_cli_missing_portfolio_exit_2(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path]
) -> None:
    result = run(make_campaign(signal_scores), config_file())
    assert result.exit_code == 2 and "no stored portfolio" in result.output


def test_cli_as_of_before_formation_exit_2(root: Path, config_file: Callable[..., Path]) -> None:
    result = CliRunner().invoke(
        main, ["orders", str(config_file()), "--campaign", CAMPAIGN, "--store", str(root), "--as-of", "2026-01-05"]
    )
    assert result.exit_code == 2 and "formation date" in result.output


def test_cli_config_without_block_exit_2(root: Path, config_file: Callable[..., Path]) -> None:
    result = run(root, config_file(portfolio=False))
    assert result.exit_code == 2 and "no `portfolio:` block" in result.output
