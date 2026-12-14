"""Tests of `alpha-nodes portfolio`, driven in-process with `CliRunner` over the toy campaign of `test_build.py`."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from alpha_nodes.cli import main
from alpha_nodes.portfolio.models import SignalScores
from alpha_nodes.portfolio.store import latest_portfolio
from click.testing import CliRunner

from .conftest import CAMPAIGN


def run(root: Path, config: Path, *extra: str) -> Any:
    return CliRunner().invoke(main, ["portfolio", str(config), "--campaign", CAMPAIGN, "--store", str(root), *extra])


def test_cli_prints_summary_and_path(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path]
) -> None:
    root = make_campaign(signal_scores)
    result = run(root, config_file())
    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    stored = latest_portfolio(root, CAMPAIGN)
    assert stored is not None
    assert lines[-1] == str(root / "portfolios" / CAMPAIGN / f"{stored.portfolio_id}.json")
    for needle in ("names:", "ex-ante volatility", "trades:", "total cost:", "notes:", "Energy", "Survivorship"):
        assert needle in result.stdout


def test_cli_portfolio_error_exit_2(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path]
) -> None:
    root = make_campaign(signal_scores, draw=False)
    result = run(root, config_file())
    assert result.exit_code == 2
    assert "no draw run" in result.output
    assert latest_portfolio(root, CAMPAIGN) is None


def test_cli_config_without_block_exit_2(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path]
) -> None:
    result = run(make_campaign(signal_scores), config_file(portfolio=False))
    assert result.exit_code == 2 and "no `portfolio:` block" in result.output


def test_holdings_flag_changes_the_portfolio_id(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path], tmp_path: Path
) -> None:
    """`--holdings` feeds the trade list: the sells follow the file, and its contents change the id."""
    root = make_campaign(signal_scores)
    config = config_file(policy="top_n_equal", max_names=2)

    def sells(symbol: str) -> tuple[set[str], str]:
        held = tmp_path / f"{symbol}.yaml"
        held.write_text(yaml.safe_dump([{"symbol": symbol, "shares": 100}]))
        result = run(root, config, "--holdings", str(held))
        assert result.exit_code == 0, result.output
        stored = latest_portfolio(root, CAMPAIGN)
        assert stored is not None
        return {t.symbol for t in stored.trades.trades if t.side == "sell"}, stored.portfolio_id

    (b_sells, b_id), (c_sells, c_id) = sells("BBB.L"), sells("CCC.L")
    assert b_sells == {"BBB.L"} and c_sells == {"CCC.L"}
    assert b_id != c_id


@pytest.mark.parametrize("content", ["- [unclosed", "- {symbol: A}", "just a string"])
def test_bad_holdings_file_exit_2(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path], tmp_path: Path, content: str
) -> None:
    """A malformed or invalid holdings file is a one-line exit 2, not a traceback."""
    held = tmp_path / "held.yaml"
    held.write_text(content)
    result = run(make_campaign(signal_scores), config_file(), "--holdings", str(held))
    assert result.exit_code == 2 and "holdings" in result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)


def test_unknown_account_exit_2_names_the_create_command(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path]
) -> None:
    config = config_file(account="nobody")
    result = run(make_campaign(signal_scores), config)
    assert result.exit_code == 2 and "alpha-nodes account create" in result.output
