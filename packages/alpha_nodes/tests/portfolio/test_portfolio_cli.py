"""Tests of `alpha-nodes portfolio`, driven in-process with `CliRunner` over the toy campaign of `test_build.py`."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from alpha_nodes.cli import main
from alpha_nodes.portfolio.models import Holding, SignalScores
from alpha_nodes.portfolio.pg_store import PortfolioStore
from click.testing import CliRunner

from .conftest import CAMPAIGN, toy_snapshot


def run(root: Path, config: Path, *extra: str) -> Any:
    return CliRunner().invoke(main, ["portfolio", str(config), "--campaign", CAMPAIGN, "--store", str(root), *extra])


def test_cli_prints_summary_and_stored_id(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    portfolio_store: PortfolioStore,
) -> None:
    root = make_campaign(signal_scores)
    result = run(root, config_file())
    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    stored = portfolio_store.latest_portfolio(CAMPAIGN)
    assert stored is not None
    assert lines[-1] == f"Stored portfolio {stored.portfolio_id} (campaign {CAMPAIGN}, account toy)"
    for needle in ("names:", "ex-ante volatility", "trades:", "total cost:", "notes:", "Energy", "Survivorship"):
        assert needle in result.stdout


def test_cli_portfolio_error_exit_2(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    portfolio_store: PortfolioStore,
) -> None:
    root = make_campaign(signal_scores, draw=False)
    result = run(root, config_file())
    assert result.exit_code == 2
    assert "no draw run" in result.output
    assert portfolio_store.latest_portfolio(CAMPAIGN) is None


def test_cli_config_without_block_exit_2(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path]
) -> None:
    result = run(make_campaign(signal_scores), config_file(portfolio=False))
    assert result.exit_code == 2 and "no `portfolio:` block" in result.output


def test_latest_snapshot_changes_the_portfolio_id(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    portfolio_store: PortfolioStore,
) -> None:
    """The account's latest snapshot feeds the trade list: the sells follow it, and its contents change the id."""
    root = make_campaign(signal_scores)
    config = config_file(policy="top_n_equal", max_names=2)
    account = portfolio_store.get_account("toy")

    def sells(symbol: str) -> tuple[set[str], str]:
        portfolio_store.save_holdings(toy_snapshot(account, [Holding(symbol=symbol, shares=100)]))
        result = run(root, config)
        assert result.exit_code == 0, result.output
        stored = portfolio_store.latest_portfolio(CAMPAIGN)
        assert stored is not None
        return {t.symbol for t in stored.trades.trades if t.side == "sell"}, stored.portfolio_id

    (b_sells, b_id), (c_sells, c_id) = sells("BBB.L"), sells("CCC.L")
    assert b_sells == {"BBB.L"} and c_sells == {"CCC.L"}
    assert b_id != c_id


def test_holdings_flag_is_gone(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path], tmp_path: Path
) -> None:
    result = run(make_campaign(signal_scores), config_file(), "--holdings", str(tmp_path / "held.yaml"))
    assert result.exit_code == 2 and "No such option" in result.output


def test_unknown_account_exit_2_names_the_create_command(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path]
) -> None:
    config = config_file(account="nobody")
    result = run(make_campaign(signal_scores), config)
    assert result.exit_code == 2 and "alpha-nodes account create" in result.output
