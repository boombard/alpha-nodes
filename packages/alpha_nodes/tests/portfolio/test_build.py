"""Tests of `build_portfolio` and the portfolio store on a toy store: a fake finished campaign, seeded prices and fx.

The fixtures here (`toy_sources`, `make_campaign`, `build_spec`) are reused by the CLI tests.
"""

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest
from alpha_nodes.portfolio.build import build_portfolio
from alpha_nodes.portfolio.models import (
    EvidenceAfterFormation,
    PortfolioError,
    PortfolioResult,
    PortfolioSpec,
    SignalScores,
)
from alpha_nodes.portfolio.store import latest_portfolio, list_portfolios, save_portfolio
from lensgraph.sources import DuckDBSourceStore

from .conftest import CAMPAIGN, FORMATION, SYMBOLS, seed_feed


async def build(root: Path, spec: PortfolioSpec, sources: DuckDBSourceStore, **kw: object) -> PortfolioResult:
    return await build_portfolio(CAMPAIGN, spec, store_root=root, sources=sources, **kw)  # pyright: ignore[reportArgumentType]


async def test_build_end_to_end_toy_campaign(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., DuckDBSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores)
    result = await build(root, build_spec, toy_sources(seed_feed()))
    assert result.campaign_id == CAMPAIGN
    assert set(result.expected.symbols) == set(SYMBOLS) - {"HHH"}
    assert result.target.policy == "mean_variance" and result.target.solver_status == "optimal"
    assert sum(result.target.weights.values()) + result.target.cash == pytest.approx(1.0)
    assert result.trades.trades and all(t.side == "buy" for t in result.trades.trades)
    assert any("Survivorship" in n for n in result.notes)
    assert any(n.startswith("prior used: earnings_yield in GB") for n in result.notes)
    assert result.expected.scale > 0


async def test_formation_date_is_scores_effective_date(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., DuckDBSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    result = await build(make_campaign(signal_scores), build_spec, toy_sources(seed_feed()))
    assert result.formation_date == result.scores_effective_date == signal_scores.effective_date == FORMATION
    assert result.expected.formation_date == result.target.formation_date == FORMATION


async def test_evidence_after_formation_raises(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., DuckDBSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    late = [e.model_copy(update={"window_end": FORMATION}) for e in signal_scores.evidence]
    root = make_campaign(signal_scores.model_copy(update={"evidence": late}))
    with pytest.raises(EvidenceAfterFormation, match="mom_12_1"):
        await build(root, build_spec, toy_sources(seed_feed()))


async def test_campaign_without_draw_run_refused(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., DuckDBSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores, draw=False)
    with pytest.raises(PortfolioError, match=r"draw: \{node: signal_scores\}"):
        await build(root, build_spec, toy_sources(seed_feed()))


async def test_unknown_campaign_refused(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., DuckDBSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores)
    with pytest.raises(PortfolioError, match="unknown campaign"):
        await build_portfolio("nope", build_spec, store_root=root, sources=toy_sources(seed_feed()))


async def test_accepted_without_composite_or_returns_dropped_with_note(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., DuckDBSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores)
    result = await build(root, build_spec, toy_sources(seed_feed(skip=("DDD.L",))))
    assert "HHH" not in result.expected.symbols and "DDD.L" not in result.expected.symbols
    assert "dropped HHH: no composite score" in result.notes
    assert any(n.startswith("dropped DDD.L:") for n in result.notes)


async def test_policy_swaps_by_config_in_build(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., DuckDBSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    spec = build_spec.model_copy(update={"policy": "top_n_equal", "max_names": 3})
    result = await build(make_campaign(signal_scores), spec, toy_sources(seed_feed()))
    assert result.target.policy == "top_n_equal" and len(result.target.weights) == 3


async def test_same_inputs_same_portfolio_id(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., DuckDBSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores)
    a = await build(root, build_spec, toy_sources(seed_feed()))
    b = await build(root, build_spec, toy_sources(seed_feed()))
    c = await build(root, build_spec.model_copy(update={"risk_aversion": 2.0}), toy_sources(seed_feed()))
    assert a.portfolio_id == b.portfolio_id != c.portfolio_id
    assert save_portfolio(root, a) == save_portfolio(root, b)
    assert len(list_portfolios(root, CAMPAIGN)) == 1


async def test_saved_json_roundtrip_and_latest(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., DuckDBSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores)
    assert latest_portfolio(root, CAMPAIGN) is None
    first = await build(root, build_spec, toy_sources(seed_feed()))
    path = save_portfolio(root, first)
    assert path == root / "portfolios" / CAMPAIGN / f"{first.portfolio_id}.json"
    assert list_portfolios(root, CAMPAIGN) == [first]
    second = (await build(root, build_spec.model_copy(update={"risk_aversion": 3.0}), toy_sources(seed_feed()))).model_copy(
        update={"created_at": first.created_at + timedelta(seconds=5)}
    )
    save_portfolio(root, second)
    assert latest_portfolio(root, CAMPAIGN) == second
    assert [r.portfolio_id for r in list_portfolios(root, CAMPAIGN)] == [first.portfolio_id, second.portfolio_id]


async def test_build_reads_nothing_after_formation_date(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., DuckDBSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores)
    plain = await build(root, build_spec, toy_sources(seed_feed()))
    later = await build(root, build_spec, toy_sources(seed_feed(with_later=True)))
    assert later.model_dump(exclude={"created_at"}) == plain.model_dump(exclude={"created_at"})


async def test_holdings_become_current_weights_and_sells(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., DuckDBSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    from alpha_nodes.portfolio.models import Holding

    root = make_campaign(signal_scores)
    spec = build_spec.model_copy(update={"policy": "top_n_equal", "max_names": 2})
    result = await build(root, spec, toy_sources(seed_feed()), holdings=[Holding(symbol="BBB.L", shares=100)])
    assert any(t.symbol == "BBB.L" and t.side == "sell" for t in result.trades.trades)
