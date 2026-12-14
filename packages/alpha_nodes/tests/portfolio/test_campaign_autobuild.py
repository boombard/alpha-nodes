"""Tests of the portfolio auto-build in `alpha-nodes campaign`; the campaign itself is a fake `execute_campaign`."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import click
import pytest
import yaml
from alpha_nodes.cli import FinanceObserver, main
from alpha_nodes.portfolio.models import Holding, SignalScores
from alpha_nodes.portfolio.pg_store import PortfolioStore
from click.testing import CliRunner
from lensgraph.store.pg_index import PostgresRunIndex

from .conftest import CAMPAIGN, location_of, toy_snapshot


@pytest.fixture
def fake_campaign(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replace `execute_campaign` with one that "finishes" the stored toy campaign; the list records the YAML it was given."""
    seen: list[dict[str, Any]] = []

    def execute(config: Path, *, store: Path, observer: FinanceObserver, **_: Any) -> int:
        seen.append(yaml.safe_load(config.read_text()))
        index = PostgresRunIndex.open(location_of(store).index_dsn)
        try:
            observer.campaign_started(index.campaign_record(CAMPAIGN))
        finally:
            index.close()
        click.echo("campaign output")
        return 0

    monkeypatch.setattr("alpha_nodes.cli.execute_campaign", execute)
    return seen


def run(root: Path, config: Path, *extra: str) -> Any:
    return CliRunner().invoke(main, ["campaign", str(config), "--store", str(root), *extra])


def test_campaign_command_builds_portfolio_when_block_present(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    fake_campaign: list[dict[str, Any]], portfolio_store: PortfolioStore,
) -> None:
    root = make_campaign(signal_scores)
    result = run(root, config_file())
    assert result.exit_code == 0, result.output
    stored = portfolio_store.latest_portfolio(CAMPAIGN)
    assert stored is not None
    out = result.stdout
    assert out.index("campaign output") < out.index("names:") < out.index(f"Stored portfolio {stored.portfolio_id}")
    assert "portfolio" not in fake_campaign[0]  # lensgraph got the file without the block


def test_campaign_command_no_portfolio_flag_skips(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    fake_campaign: list[dict[str, Any]], portfolio_store: PortfolioStore,
) -> None:
    root = make_campaign(signal_scores)
    result = run(root, config_file(), "--no-portfolio")
    assert result.exit_code == 0, result.output
    assert portfolio_store.latest_portfolio(CAMPAIGN) is None and "names:" not in result.stdout
    assert "portfolio" not in fake_campaign[0]


def test_campaign_without_portfolio_block_builds_nothing(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    fake_campaign: list[dict[str, Any]], portfolio_store: PortfolioStore,
) -> None:
    root = make_campaign(signal_scores)
    result = run(root, config_file(portfolio=False))
    assert result.exit_code == 0, result.output
    assert portfolio_store.latest_portfolio(CAMPAIGN) is None and "names:" not in result.stdout


def test_portfolio_block_without_draw_rejected_before_run(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    fake_campaign: list[dict[str, Any]],
) -> None:
    root = make_campaign(signal_scores)
    for draw in (None, "other_node"):
        result = run(root, config_file(draw=draw))
        assert result.exit_code == 2
        assert "campaign.draw" in result.output
    assert fake_campaign == []  # execute_campaign never ran


def test_auto_build_error_keeps_campaign_and_prints_rebuild_command(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    fake_campaign: list[dict[str, Any]],
) -> None:
    late = [e.model_copy(update={"window_end": signal_scores.effective_date}) for e in signal_scores.evidence]
    root = make_campaign(signal_scores.model_copy(update={"evidence": late}))
    config = config_file()
    result = run(root, config, "--offline")
    assert result.exit_code == 2
    assert "evidence window" in result.output
    assert f"alpha-nodes portfolio {config} --campaign {CAMPAIGN} --store {root} --offline" in result.output
    assert "campaign output" in result.stdout
    index = PostgresRunIndex.open(location_of(root).index_dsn)
    try:
        assert index.campaign_record(CAMPAIGN).status == "ok"
    finally:
        index.close()


def test_unknown_account_rejected_before_run(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    fake_campaign: list[dict[str, Any]],
) -> None:
    result = run(make_campaign(signal_scores), config_file(account="nobody"))
    assert result.exit_code == 2 and "alpha-nodes account create" in result.output
    assert fake_campaign == []  # execute_campaign never ran


def test_lensgraph_gets_the_same_campaign_without_the_block(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    fake_campaign: list[dict[str, Any]],
) -> None:
    """The temp copy handed to lensgraph validates to exactly the original file minus `portfolio:`."""
    from lensgraph.campaign.config import CampaignConfig

    config = config_file()
    run(make_campaign(signal_scores), config)
    original = yaml.safe_load(config.read_text())
    assert "portfolio" in original
    expected = CampaignConfig.model_validate({k: v for k, v in original.items() if k != "portfolio"})
    assert CampaignConfig.model_validate(fake_campaign[0]) == expected


def test_auto_build_uses_the_accounts_latest_snapshot(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    fake_campaign: list[dict[str, Any]], portfolio_store: PortfolioStore,
) -> None:
    root = make_campaign(signal_scores)
    config = config_file(policy="top_n_equal", max_names=2)
    portfolio_store.save_holdings(toy_snapshot(portfolio_store.get_account("toy"), [Holding(symbol="BBB.L", shares=100)]))
    assert run(root, config).exit_code == 0
    stored = portfolio_store.latest_portfolio(CAMPAIGN)
    assert stored is not None and {t.symbol for t in stored.trades.trades if t.side == "sell"} == {"BBB.L"}
