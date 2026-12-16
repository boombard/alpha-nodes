"""Tests of `build_portfolio` and `build_and_save` on a toy store: a fake finished campaign, seeded prices and fx.

The fixtures here (`toy_sources`, `make_campaign`, `build_spec`) are reused by the CLI tests.
"""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from alpha_nodes.geography import countries
from alpha_nodes.kernels.portfolio import ledoit_wolf, ledoit_wolf_single_index, pca_covariance
from alpha_nodes.portfolio.build import (
    build_and_save,
    build_portfolio,
    expected_returns,
    monthly_covariance,
    render_summary,
)
from alpha_nodes.portfolio.config import compose_spec, load_block
from alpha_nodes.portfolio.models import (
    EvidenceAfterFormation,
    Holding,
    PortfolioError,
    PortfolioResult,
    PortfolioSpec,
    SignalScores,
)
from alpha_nodes.portfolio.pg_store import PortfolioStore
from lensgraph.sources import PostgresSourceStore
from lensgraph.store.location import StoreLocation
from pg_fixtures import fetch_rows

from .conftest import CAMPAIGN, FORMATION, SYMBOLS, location_of, seed_feed, toy_snapshot


async def build(root: Path, spec: PortfolioSpec, sources: PostgresSourceStore, **kw: object) -> PortfolioResult:
    return await build_portfolio(CAMPAIGN, spec, store=location_of(root), sources=sources, **kw)  # pyright: ignore[reportArgumentType]


async def test_build_end_to_end_toy_campaign(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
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
    assert result.expected.scale == pytest.approx(result.expected.scale) and result.expected.scale > 0  # pyright: ignore[reportOperatorIssue]


async def test_formation_date_is_scores_effective_date(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    result = await build(make_campaign(signal_scores), build_spec, toy_sources(seed_feed()))
    assert result.formation_date == result.scores_effective_date == signal_scores.effective_date == FORMATION
    assert result.expected.formation_date == result.target.formation_date == FORMATION


async def test_evidence_after_formation_raises(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    late = [e.model_copy(update={"window_end": FORMATION}) for e in signal_scores.evidence]
    root = make_campaign(signal_scores.model_copy(update={"evidence": late}))
    with pytest.raises(EvidenceAfterFormation, match="mom_12_1"):
        await build(root, build_spec, toy_sources(seed_feed()))


async def test_campaign_without_draw_run_refused(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores, draw=False)
    with pytest.raises(PortfolioError, match=r"draw: \{node: signal_scores\}"):
        await build(root, build_spec, toy_sources(seed_feed()))


async def test_unknown_campaign_refused(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores)
    with pytest.raises(PortfolioError, match="unknown campaign"):
        await build_portfolio("nope", build_spec, store=location_of(root), sources=toy_sources(seed_feed()))


async def test_accepted_without_composite_or_returns_dropped_with_note(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores)
    result = await build(root, build_spec, toy_sources(seed_feed(skip=("DDD.L",))))
    assert "HHH" not in result.expected.symbols and "DDD.L" not in result.expected.symbols
    assert "dropped HHH: no composite score" in result.notes
    assert any(n.startswith("dropped DDD.L:") for n in result.notes)


async def test_policy_swaps_by_config_in_build(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    spec = build_spec.model_copy(update={"policy": "top_n_equal", "max_names": 3})
    result = await build(make_campaign(signal_scores), spec, toy_sources(seed_feed()))
    assert result.target.policy == "top_n_equal" and len(result.target.weights) == 3


async def test_same_inputs_same_portfolio_id(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores)
    a = await build(root, build_spec, toy_sources(seed_feed()))
    b = await build(root, build_spec, toy_sources(seed_feed()))
    c = await build(root, build_spec.model_copy(update={"risk_aversion": 2.0}), toy_sources(seed_feed()))
    assert a.portfolio_id == b.portfolio_id != c.portfolio_id


async def test_build_records_account_and_campaign_config(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    portfolio_store: PortfolioStore, _store_databases: StoreLocation,
) -> None:
    """`build_and_save` stores the portfolio with the account's id and the campaign's config from the index."""
    root = make_campaign(signal_scores)
    config = config_file()
    account = portfolio_store.get_account("toy")
    spec = compose_spec(load_block(config), account)
    saved = await build_and_save(config, CAMPAIGN, spec, account, portfolio_store, store=location_of(root), offline=False)
    assert portfolio_store.latest_portfolio(CAMPAIGN) == saved.result
    rows = fetch_rows(_store_databases.index_dsn, "SELECT account_id, campaign_config FROM portfolios")
    assert rows == [(account.account_id, {})]  # the toy campaign was stored with an empty config


async def test_build_and_save_starts_from_the_latest_snapshot(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    portfolio_store: PortfolioStore,
) -> None:
    """The account's latest holdings are the starting position: the id differs from a fresh account's."""
    root = make_campaign(signal_scores)
    config = config_file(policy="top_n_equal", max_names=2)
    account = portfolio_store.get_account("toy")
    spec = compose_spec(load_block(config), account)
    fresh = await build_and_save(config, CAMPAIGN, spec, account, portfolio_store, store=location_of(root), offline=False)
    portfolio_store.save_holdings(toy_snapshot(account, [Holding(symbol="BBB.L", shares=100)]))
    held = await build_and_save(config, CAMPAIGN, spec, account, portfolio_store, store=location_of(root), offline=False)
    assert fresh.result.portfolio_id != held.result.portfolio_id
    assert {t.symbol for t in held.result.trades.trades if t.side == "sell"} == {"BBB.L"}
    assert {r.portfolio_id for r in portfolio_store.list_portfolios(CAMPAIGN)} == {fresh.result.portfolio_id, held.result.portfolio_id}


async def test_build_sizes_from_latest_snapshot_value(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    portfolio_store: PortfolioStore,
) -> None:
    """The latest snapshot's `account_value` sizes the build; the portfolio id follows the spec."""
    root = make_campaign(signal_scores)
    config = config_file()
    account = portfolio_store.get_account("toy")
    spec = compose_spec(load_block(config), account)
    portfolio_store.save_holdings(toy_snapshot(account, [], account_value=40_000.0))
    saved = await build_and_save(config, CAMPAIGN, spec, account, portfolio_store, store=location_of(root), offline=False)
    assert saved.result.spec.account_value == 40_000.0
    assert saved.result.spec == spec.model_copy(update={"account_value": 40_000.0})
    assert f"account 40,000 {spec.base_currency}" in render_summary(saved)


async def test_build_without_snapshot_value_uses_spec_default(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, config_file: Callable[..., Path],
    portfolio_store: PortfolioStore,
) -> None:
    """No snapshot, or a snapshot without a value, leaves the `PortfolioSpec` default (50,000)."""
    root = make_campaign(signal_scores)
    config = config_file()
    account = portfolio_store.get_account("toy")
    spec = compose_spec(load_block(config), account)
    none = await build_and_save(config, CAMPAIGN, spec, account, portfolio_store, store=location_of(root), offline=False)
    portfolio_store.save_holdings(toy_snapshot(account, [], account_value=None))
    unvalued = await build_and_save(config, CAMPAIGN, spec, account, portfolio_store, store=location_of(root), offline=False)
    assert none.result.spec.account_value == unvalued.result.spec.account_value == 50_000.0


async def test_build_reads_nothing_after_formation_date(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    root = make_campaign(signal_scores)
    plain = await build(root, build_spec, toy_sources(seed_feed()))
    later = await build(root, build_spec, toy_sources(seed_feed(with_later=True)))
    assert later.model_dump(exclude={"created_at"}) == plain.model_dump(exclude={"created_at"})


async def test_holdings_become_current_weights_and_sells(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    from alpha_nodes.portfolio.models import Holding

    root = make_campaign(signal_scores)
    spec = build_spec.model_copy(update={"policy": "top_n_equal", "max_names": 2})
    result = await build(root, spec, toy_sources(seed_feed()), holdings=[Holding(symbol="BBB.L", shares=100)])
    assert any(t.symbol == "BBB.L" and t.side == "sell" for t in result.trades.trades)


async def test_build_region_cap_spreads_weights_across_regions(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    """US composites are far below GB's, so without the cap no weight goes to the US; `region_cap` 0.6 forces >= 40%."""
    composite = [0.5, 0.6, 0.7, 0.8, -0.2, -0.2, -0.2, None]
    scores = signal_scores.model_copy(update={"composite": composite})
    root = make_campaign(scores)
    sources = toy_sources(seed_feed())
    plain = await build(root, build_spec, sources)
    capped = await build(root, build_spec.model_copy(update={"region_cap": 0.6}), sources)

    def us_share(r: PortfolioResult) -> float:
        return sum(w for s, w in r.target.weights.items() if not s.endswith(".L"))

    assert us_share(plain) == pytest.approx(0.0, abs=1e-6)
    assert us_share(capped) >= 0.4 - 1e-6
    assert any("region_cap:Europe" in b for b in capped.target.binding)
    assert any("Region cap" in n and "60.0%" in n for n in capped.notes)
    assert not any("Region cap" in n for n in plain.notes)


def test_toy_markets_map_to_un_regions() -> None:
    assert countries()["GB"].un_region == "Europe" and countries()["US"].un_region == "Americas"


def test_region_level_subregion_maps_gb_and_de_apart() -> None:
    from alpha_nodes.portfolio.build import region_of

    assert region_of("GB") == region_of("DE") == "Europe"
    assert (region_of("GB", "un_subregion"), region_of("DE", "un_subregion")) == ("Northern Europe", "Western Europe")
    assert region_of("US", "un_subregion") == "Northern America"
    assert region_of("ZZ", "un_subregion") is None


async def test_region_caps_typo_raises(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    spec = build_spec.model_copy(update={"region_caps": {"Amercas": 0.5}})
    with pytest.raises(PortfolioError, match="'Amercas'.*un_region"):
        await build(make_campaign(signal_scores), spec, toy_sources(seed_feed()))


async def test_region_caps_level_mismatch_raises(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    spec = build_spec.model_copy(update={"region_level": "un_subregion", "region_caps": {"Europe": 0.5}})
    with pytest.raises(PortfolioError, match="'Europe'.*un_subregion"):
        await build(make_campaign(signal_scores), spec, toy_sources(seed_feed()))


async def test_region_caps_known_but_absent_region_is_noted(
    make_campaign: Callable[..., Path], toy_sources: Callable[..., PostgresSourceStore],
    signal_scores: SignalScores, build_spec: PortfolioSpec,
) -> None:
    spec = build_spec.model_copy(update={"region_caps": {"Asia": 0.3, "Europe": 0.9}})
    result = await build(make_campaign(signal_scores), spec, toy_sources(seed_feed()))
    assert any("'Asia'" in n and "no names" in n for n in result.notes)
    assert not any("'Europe'" in n and "no names" in n for n in result.notes)


@pytest.fixture
def window() -> np.ndarray:
    """A complete `(T=40, N=6)` weekly returns window."""
    return np.random.default_rng(3).standard_normal((40, 6)) * 0.02


def test_default_cov_estimator_unchanged(build_spec: PortfolioSpec, window: np.ndarray) -> None:
    assert build_spec.cov_estimator == "ledoit_wolf" and build_spec.mu_scale == "dispersion"
    cov, _ = monthly_covariance(window, build_spec)
    assert np.array_equal(cov, ledoit_wolf(window)[0] * 52 / 12)


def test_cov_estimator_switch_dispatches(build_spec: PortfolioSpec, window: np.ndarray) -> None:
    month = 52 / 12
    si = monthly_covariance(window, build_spec.model_copy(update={"cov_estimator": "single_index"}))[0]
    assert np.array_equal(si, ledoit_wolf_single_index(window, window.mean(axis=1))[0] * month)
    pca = build_spec.model_copy(update={"cov_estimator": "pca", "pca_factors": 2})
    assert np.array_equal(monthly_covariance(window, pca)[0], pca_covariance(window, 2) * month)
    capped = build_spec.model_copy(update={"cov_estimator": "pca", "pca_factors": 99})
    assert np.array_equal(monthly_covariance(window, capped)[0], pca_covariance(window, 6) * month)


def test_pca_factors_must_be_positive(build_spec: PortfolioSpec) -> None:
    with pytest.raises(ValueError):
        PortfolioSpec(**{**build_spec.model_dump(), "pca_factors": 0})


def test_own_vol_scale_per_name(signal_scores: SignalScores, build_spec: PortfolioSpec, window: np.ndarray) -> None:
    _, vol = monthly_covariance(window, build_spec)
    np.testing.assert_allclose(vol, window.std(axis=0, ddof=1) * np.sqrt(52 / 12))
    symbols = [s for s, c in zip(signal_scores.symbols, signal_scores.composite, strict=True) if c is not None][:3]
    flat = expected_returns(signal_scores, symbols, 0.05)
    own = expected_returns(signal_scores, symbols, list(vol[:3]))
    assert own.scale == list(vol[:3]) and flat.scale == 0.05
    np.testing.assert_allclose(own.mu, [v * c for v, c in zip(vol[:3], own.composite, strict=True)])
    for sid, parts in own.contributions.items():
        np.testing.assert_allclose(parts, [p * v / 0.05 for p, v in zip(flat.contributions[sid], vol[:3], strict=True)])
    with pytest.raises(ValueError, match="one scale per symbol"):
        expected_returns(signal_scores, symbols, [0.1])


def test_default_mu_scale_unchanged(signal_scores: SignalScores) -> None:
    symbols = [s for s, c in zip(signal_scores.symbols, signal_scores.composite, strict=True) if c is not None][:3]
    res = expected_returns(signal_scores, symbols, 0.04)
    assert res.scale == 0.04
    np.testing.assert_allclose(res.mu, [0.04 * c for c in res.composite])
