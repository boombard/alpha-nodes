"""The walk-forward rebalance loop on the synthetic two-market panel: no look-ahead, candidates, costs, drift, benchmarks."""

from datetime import date
from typing import cast

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.backtest import loop
from alpha_nodes.backtest.inputs import BacktestPanel
from alpha_nodes.backtest.loop import benchmark_series, run_arm
from alpha_nodes.backtest.models import (
    ArmSeries,
    ArmSpec,
    BacktestMarket,
    BacktestSpec,
    CandidateSpec,
    EvidenceSpec,
)
from alpha_nodes.kernels.portfolio import ledoit_wolf
from alpha_nodes.portfolio.models import (
    BlendSpec,
    CostModel,
    InfeasibleConstraints,
    OptimiserFailed,
    PortfolioSpec,
    SignalSpec,
    TargetWeights,
    TurnoverControl,
)
from alpha_nodes.portfolio.policies import Listing
from alpha_nodes.portfolio.trades import MissingCostEntry

COST = CostModel(
    buy_bps={"GB": 50.0, "US": 5.0},
    sell_bps={"GB": 10.0, "US": 5.0},
    flat_fee={"GB": 5.0, "US": 8.0},
    fx_bps=30.0,
    source="test",
)
LISTINGS = {
    "AAA.L": Listing(country="GB", currency="GBP"),
    "USA": Listing(country="US", currency="USD"),
}


def make_spec(arms: list[ArmSpec] | None = None, **portfolio) -> BacktestSpec:
    """A small backtest of the synthetic panel (formation 2023-06 on, 26-week covariance)."""
    settings = {
        "base_currency": "GBP", "account_value": 50_000, "max_weight": 0.3, "max_names": 8,
        "sector_cap": None, "cov_window": 26, "min_trade_value": 100.0, "cost": COST, **portfolio,
    }  # fmt: skip
    return BacktestSpec(
        markets=[
            BacktestMarket(name="GB", calendar_mic="XLON", symbols=["x.L"]),
            BacktestMarket(name="US", calendar_mic="XNYS", symbols=["x"]),
        ],
        history_start=date(2021, 1, 1),
        start=date(2023, 6, 1),
        signals=[
            SignalSpec(signal_id="mom", source="peer_distribution", field="mom_12_1"),
            SignalSpec(signal_id="season", source="peer_distribution", field="season_1y"),
        ],
        min_peers=5,
        evidence=EvidenceSpec(min_months=3),
        blend=BlendSpec(),
        candidates=CandidateSpec(mode="quota", per_region={"Europe": 3, "Americas": 3}),
        portfolio=PortfolioSpec(**settings),
        arms=arms or [ArmSpec(name="base")],
        cash_rate_annual=0.06,
    )


@pytest.fixture(scope="module")
def spec() -> BacktestSpec:
    return make_spec()


@pytest.fixture(scope="module")
def base_run(synthetic_backtest_panel: BacktestPanel, spec: BacktestSpec) -> ArmSeries:
    """The mean-variance base arm, run once and read by many tests."""
    return run_arm(synthetic_backtest_panel, spec, spec.arms[0])


def level(panel: BacktestPanel, symbol: str, day: date) -> float:
    return float(panel.base_tr.loc[pd.Timestamp(day), symbol])


def month_return(panel: BacktestPanel, symbol: str, d0: date, d1: date) -> float:
    return level(panel, symbol, d1) / level(panel, symbol, d0) - 1.0


def next_date(panel: BacktestPanel, d: date) -> date:
    days = [x.date() for x in panel.formation]
    return days[days.index(d) + 1]


def test_run_arm_months_follow_formation_dates(
    synthetic_backtest_panel: BacktestPanel, spec: BacktestSpec, base_run: ArmSeries
) -> None:
    days = [d.date() for d in synthetic_backtest_panel.formation]
    expected = [d for d in days[:-1] if d >= spec.start]
    assert [m.formation_date for m in base_run.months] == expected
    blend, candidates, portfolio = spec.resolved(spec.arms[0])
    assert (base_run.blend, base_run.candidates, base_run.portfolio) == (
        blend,
        candidates,
        portfolio,
    )
    held = [m for m in base_run.months if m.weights]
    assert held, "the mean-variance policy should hold something"
    for m in held:
        assert m.cash == pytest.approx(1 - sum(m.weights.values()))
        assert m.solver_status is not None
        assert m.net_return == pytest.approx(m.gross_return - m.cost)


def _shaken(panel: BacktestPanel, after: pd.Timestamp, seed: int = 0) -> BacktestPanel:
    """`panel` with every level dated after `after` multiplied by random noise (the future changes, the past does not)."""
    rng = np.random.default_rng(seed)

    def shake(frame: pd.DataFrame) -> pd.DataFrame:
        noise = rng.uniform(0.5, 2.0, size=frame.shape)
        later = np.asarray(frame.index > after)[:, None]
        return frame * np.where(later, noise, 1.0)

    return panel.model_copy(
        update={
            "base_tr": shake(panel.base_tr),
            "panels": {
                n: p.model_copy(update={"tr": shake(p.tr), "close": shake(p.close)})
                for n, p in panel.panels.items()
            },
        }
    )


def _mid_week_pivot(panel: BacktestPanel) -> int:
    """A formation index late in the run whose date is not a Friday, so the current covariance week is partial."""
    for t in range(len(panel.formation) - 9, 0, -1):
        if cast(pd.Timestamp, panel.formation[t]).weekday() != 4:
            return t
    raise AssertionError("no non-Friday formation date")


@pytest.mark.parametrize("policy", ["top_n_equal", "mean_variance"])
def test_no_lookahead(synthetic_backtest_panel: BacktestPanel, policy: str) -> None:
    """Weights, candidates, evidence, covariance and dispersion at t ignore every level after t.

    The mean-variance arm exercises the covariance and dispersion; the pivot is a non-Friday so the partial
    current week of the weekly sampling is cut at t.
    """
    spec = make_spec()
    arm = ArmSpec(name=policy, portfolio_overrides={"policy": policy, "max_names": 4})
    panel = synthetic_backtest_panel
    pivot = _mid_week_pivot(panel)
    cut_ts = cast(pd.Timestamp, panel.formation[pivot])
    perturbed = _shaken(panel, cut_ts)
    a, b = run_arm(panel, spec, arm), run_arm(perturbed, spec, arm)
    upto = [i for i, m in enumerate(a.months) if m.formation_date <= cut_ts.date()]
    assert len(upto) > 3
    for i in upto:
        assert a.months[i].weights == b.months[i].weights
        assert a.months[i].candidates == b.months[i].candidates
        assert a.months[i].previous_weights == b.months[i].previous_weights
        if a.months[i].formation_date < cut_ts.date():  # its return ends at or before the cut
            assert a.months[i] == b.months[i]
    pa, pb = loop._prepare(panel, spec), loop._prepare(perturbed, spec)
    sa, sb = loop._scores_at(pa, pivot, spec.blend), loop._scores_at(pb, pivot, spec.blend)
    assert sa.evidence == sb.evidence
    assert sa.composite == sb.composite
    portfolio = spec.portfolio
    assert loop._dispersion_at(pa, pivot, portfolio) == loop._dispersion_at(pb, pivot, portfolio)
    symbols = list(panel.base_tr.columns)
    ka, cova, _, _ = loop._covariance_at(pa, pivot, symbols, portfolio)
    kb, covb, _, _ = loop._covariance_at(pb, pivot, symbols, portfolio)
    assert ka == kb and len(ka) == len(symbols)
    np.testing.assert_array_equal(cova, covb)


def test_quota_candidates_per_region(
    base_run: ArmSeries, synthetic_backtest_panel: BacktestPanel
) -> None:
    quota = {"Europe": 3, "Americas": 3}
    scored = [m for m in base_run.months if m.candidates]
    assert scored
    for m in scored:
        by_region: dict[str | None, int] = {}
        for s in m.candidates:
            region = synthetic_backtest_panel.region[s]
            by_region[region] = by_region.get(region, 0) + 1
        assert set(by_region) <= set(quota)
        assert all(n <= quota[r] for r, n in by_region.items() if r)
        assert m.n_candidates == len(m.candidates)


def test_quota_picks_top_by_composite_ties_by_symbol_and_takes_all_in_small_region() -> None:
    composite = {"B": 0.5, "A": 0.5, "C": 0.9, "D": -1.0, "E": 0.1, "F": 0.2}
    region = {"A": "Europe", "B": "Europe", "C": "Europe", "D": "Europe", "E": "Asia", "F": None}
    quota = CandidateSpec(mode="quota", per_region={"Europe": 3, "Asia": 5})
    assert loop._candidates(composite, region, quota) == {"C": 0.9, "A": 0.5, "B": 0.5, "E": 0.1}


def test_screen_mode_takes_all_scored(synthetic_backtest_panel: BacktestPanel) -> None:
    screen = CandidateSpec(mode="screen")
    composite = {"A": 0.3, "B": -0.2}
    assert loop._candidates(composite, {"A": "Europe", "B": None}, screen) == composite
    spec = make_spec(
        [ArmSpec(name="screen", candidates=screen, portfolio_overrides={"policy": "top_n_equal"})]
    )
    series = run_arm(synthetic_backtest_panel, spec, spec.arms[0])
    last = series.months[-1]
    assert last.n_candidates == 12  # every name has a composite by the end
    assert set(last.candidates) == set(synthetic_backtest_panel.base_tr.columns)


def test_cost_formula() -> None:
    """Sell 0.10 of a GB name (stamp-style 10 bps sell), buy 0.20 of a US name (5 bps + 30 bps fx), NAV 100 000."""
    portfolio = PortfolioSpec(account_value=50_000, min_trade_value=100.0, cost=COST)
    trading = loop._apply_trades(
        {"AAA.L": 0.10}, {"USA": 0.20}, nav=100_000.0, portfolio=portfolio, listings=LISTINGS
    )
    expected = (
        0.10 * 10 / 1e4  # sell GB
        + 0.20 * (5 + 30) / 1e4  # buy US with fx
        + (5.0 + 8.0) / 100_000.0  # one flat fee per trade
    )
    assert trading.cost == pytest.approx(expected)
    assert trading.weights == {"USA": 0.20}
    assert trading.buy_turnover == pytest.approx(0.20)
    assert trading.sell_turnover == pytest.approx(0.10)
    buy_gb = loop._apply_trades(
        {}, {"AAA.L": 0.1}, nav=100_000.0, portfolio=portfolio, listings=LISTINGS
    )
    assert buy_gb.cost == pytest.approx(
        0.1 * 50 / 1e4 + 5.0 / 100_000.0
    )  # GB in the base currency: no fx


def test_min_trade_skipped_but_full_exit_made() -> None:
    portfolio = PortfolioSpec(min_trade_value=500.0, cost=COST)  # 1 % of a 50 000 NAV
    listings = {s: Listing(country="GB", currency="GBP") for s in ("A", "B", "C", "D")}
    trading = loop._apply_trades(
        {"A": 0.200, "B": 0.004, "C": 0.100},
        {"A": 0.205, "B": 0.0, "C": 0.150, "D": 0.003},
        nav=50_000.0, portfolio=portfolio, listings=listings,
    )  # fmt: skip
    assert trading.weights["A"] == pytest.approx(
        0.200
    )  # +0.5 % (250) skipped: the drifted weight stays
    assert "B" not in trading.weights  # the 200 exit is made although it is below the minimum
    assert trading.weights["C"] == pytest.approx(0.150)  # +5 % made
    assert "D" not in trading.weights  # 150 buy skipped
    assert any("A" in n and "policy weight" in n for n in trading.notes)
    flat = 2 * 5.0 / 50_000.0
    assert trading.cost == pytest.approx(0.004 * 10 / 1e4 + 0.05 * 50 / 1e4 + flat)


def test_skipped_sells_scale_the_buys_so_cash_stays_non_negative() -> None:
    """The skipped 0.5 % sell leaves 100.5 % invested, so the 10.5 % buy is scaled back to 10 % (factor 0.952)."""
    portfolio = PortfolioSpec(min_trade_value=500.0, cost=COST)  # 1 % of a 50 000 NAV
    listings = {s: Listing(country="GB", currency="GBP") for s in ("A", "B")}
    trading = loop._apply_trades(
        {"A": 0.60, "B": 0.30},
        {"A": 0.595, "B": 0.405},
        nav=50_000.0,
        portfolio=portfolio,
        listings=listings,
    )
    assert trading.weights["A"] == pytest.approx(0.60)  # the 0.5 % sell is below the minimum
    assert trading.weights["B"] == pytest.approx(0.30 + 0.105 * (0.105 - 0.005) / 0.105)  # = 0.40
    assert sum(trading.weights.values()) == pytest.approx(1.0)
    assert any("buys scaled by 0.952" in n for n in trading.notes)
    assert trading.buy_turnover == pytest.approx(0.10)
    assert trading.cost == pytest.approx(0.10 * 50 / 1e4 + 5.0 / 50_000.0)


def test_missing_cost_entry_still_raises(synthetic_backtest_panel: BacktestPanel) -> None:
    gb_only = CostModel(
        buy_bps={"GB": 50.0}, sell_bps={"GB": 10.0}, flat_fee={"GB": 5.0}, source="test"
    )
    spec = make_spec(
        [ArmSpec(name="top", portfolio_overrides={"policy": "top_n_equal", "max_names": 6})],
        cost=gb_only,
    )
    with pytest.raises(MissingCostEntry, match="'US'"):
        run_arm(synthetic_backtest_panel, spec, spec.arms[0])


class FixedPolicy:
    """A policy that always targets the given weights (no solver), so a month's arithmetic can be hand-checked."""

    name = "fixed"

    def __init__(self, weights: dict[str, float]) -> None:
        self.weights = weights

    def target_weights(self, inputs):
        return TargetWeights(
            formation_date=inputs.formation_date, policy="fixed", weights=self.weights,
            cash=1.0 - sum(self.weights.values()), solver_status="optimal", ex_ante_vol=None, binding=[],
        )  # fmt: skip


GB_NAME, US_NAME = "S00000.L", "S00000"


def run_fixed(
    panel: BacktestPanel, monkeypatch: pytest.MonkeyPatch, weights: dict[str, float], **portfolio
) -> ArmSeries:
    """Run the base arm with `FixedPolicy(weights)` in place of the optimiser (no minimum trade unless given)."""
    monkeypatch.setattr(loop, "policy_for", lambda spec, listings=None: FixedPolicy(weights))
    spec = make_spec(**{"min_trade_value": 0.0, **portfolio})
    return run_arm(panel, spec, spec.arms[0])


def test_weights_drift_with_returns_and_costs(
    synthetic_backtest_panel: BacktestPanel, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hold 0.4 of a GB name and 0.2 of a US name (cash 0.4, 6 % a year): month 1 and the drift into month 2."""
    panel = synthetic_backtest_panel
    series = run_fixed(panel, monkeypatch, {GB_NAME: 0.4, US_NAME: 0.2})
    m1, m2 = series.months[:2]
    d0 = m1.formation_date
    d1 = next_date(panel, d0)
    r_gb, r_us = month_return(panel, GB_NAME, d0, d1), month_return(panel, US_NAME, d0, d1)
    cost1 = (
        0.4 * 50e-4 + 0.2 * (5 + 30) * 1e-4 + (5.0 + 8.0) / 50_000
    )  # buys, US with fx bps, two flat fees
    gross = 0.4 * r_gb + 0.2 * r_us + 0.4 * 0.005  # cash earns 6 % / 12
    assert m1.cost == pytest.approx(cost1) and cost1 == pytest.approx(0.00296)
    assert m1.gross_return == pytest.approx(gross)
    assert m1.net_return == pytest.approx(gross - cost1)
    assert m1.buy_turnover == pytest.approx(0.6) and m1.sell_turnover == 0.0
    # Drift divides by 1 + gross (not 1 + net): the cost shortfall sits in cash.
    assert m2.previous_weights[GB_NAME] == pytest.approx(0.4 * (1 + r_gb) / (1 + gross))
    assert m2.previous_weights[US_NAME] == pytest.approx(0.2 * (1 + r_us) / (1 + gross))
    # Month 2 retargets 0.4 / 0.2 and its flat fees are scaled by the NAV after month 1.
    nav2 = 50_000 * (1 + m1.net_return)
    buy_gb = 0.4 - m2.previous_weights[GB_NAME]
    buy_us = 0.2 - m2.previous_weights[US_NAME]
    cost2 = (
        abs(buy_gb) * (50e-4 if buy_gb > 0 else 10e-4)  # GB buy 50 bps, sell 10 bps
        + abs(buy_us) * 35e-4  # US 5 bps either way plus 30 bps fx
        + 13.0 / nav2
    )
    assert m2.cost == pytest.approx(cost2)


@pytest.fixture
def stopping_at(synthetic_backtest_panel: BacktestPanel):
    """Factory: the panel with `symbol`'s base levels removed after `day` (a delisting or a halt)."""

    def make(symbol: str, day: pd.Timestamp) -> BacktestPanel:
        base = synthetic_backtest_panel.base_tr.copy()
        base.loc[base.index > day, symbol] = np.nan
        return synthetic_backtest_panel.model_copy(update={"base_tr": base})

    return make


def test_name_without_next_bar_exits_at_its_last_bar(
    synthetic_backtest_panel: BacktestPanel, stopping_at, monkeypatch: pytest.MonkeyPatch
) -> None:
    panel = synthetic_backtest_panel
    base = run_fixed(panel, monkeypatch, {GB_NAME: 0.4, US_NAME: 0.2})
    k = 2
    d0 = base.months[k].formation_date
    stopped = stopping_at(GB_NAME, pd.Timestamp(d0))  # last bar is the formation date itself
    series = run_fixed(stopped, monkeypatch, {GB_NAME: 0.4, US_NAME: 0.2})
    m, nxt = series.months[k], series.months[k + 1]
    d1 = next_date(panel, d0)
    r_us = month_return(panel, US_NAME, d0, d1)
    assert any(GB_NAME in n and "exited at its last bar" in n for n in m.notes)
    assert m.gross_return == pytest.approx(
        0.4 * 0.0 + 0.2 * r_us + m.cash * 0.005
    )  # zero move after the last bar
    assert GB_NAME not in nxt.previous_weights  # dropped from the drifted weights...
    assert nxt.previous_weights[US_NAME] == pytest.approx(0.2 * (1 + r_us) / (1 + m.gross_return))
    assert 1 - sum(nxt.previous_weights.values()) > 0.7  # ...its proceeds are cash


def test_name_without_a_fresh_level_exits_at_once(
    synthetic_backtest_panel: BacktestPanel, stopping_at, monkeypatch: pytest.MonkeyPatch
) -> None:
    panel = synthetic_backtest_panel
    base = run_fixed(panel, monkeypatch, {GB_NAME: 0.4, US_NAME: 0.2})
    k = 3
    d0, before = base.months[k].formation_date, base.months[k - 1].formation_date
    stopped = stopping_at(GB_NAME, pd.Timestamp(before))  # the last bar is a month old at `d0`
    series = run_fixed(stopped, monkeypatch, {GB_NAME: 0.4, US_NAME: 0.2})
    m, nxt = series.months[k], series.months[k + 1]
    r_us = month_return(panel, US_NAME, d0, next_date(panel, d0))
    assert any(GB_NAME in n and "no fresh level" in n for n in m.notes)
    assert m.gross_return == pytest.approx(0.2 * r_us + m.cash * 0.005)  # booked at zero
    assert GB_NAME not in nxt.previous_weights


@pytest.mark.parametrize(
    ("case", "note", "status"),
    [
        ("candidates", "no candidates", None),
        ("dispersion", "return dispersion undefined", None),
        ("covariance", "full covariance window", None),
        ("infeasible", "infeasible solve", "infeasible"),
        ("failed", "solver stalled", "failed"),
    ],
)
def test_month_the_policy_cannot_run_keeps_drifted_weights(
    synthetic_backtest_panel: BacktestPanel,
    monkeypatch: pytest.MonkeyPatch,
    case: str,
    note: str,
    status: str | None,
) -> None:
    """After two normal months, each failure mode keeps the drifted weights, trades nothing and records why."""
    calls = {"n": 0}

    def after_two(real, bad):
        def wrapper(*args, **kwargs):
            calls["n"] += 1
            return real(*args, **kwargs) if calls["n"] <= 2 else bad(*args, **kwargs)

        return wrapper

    class Raising:
        name = "mean_variance"

        def __init__(self, exc: Exception) -> None:
            self.exc = exc

        def target_weights(self, inputs):
            raise self.exc

    if case == "candidates":
        monkeypatch.setattr(loop, "_candidates", after_two(loop._candidates, lambda *a, **k: {}))
    elif case == "dispersion":
        monkeypatch.setattr(
            loop, "_dispersion_at", after_two(loop._dispersion_at, lambda *a, **k: float("nan"))
        )
    elif case == "covariance":
        empty = lambda *a, **k: ([], np.zeros((0, 0)), np.zeros(0), [])
        monkeypatch.setattr(loop, "_covariance_at", after_two(loop._covariance_at, empty))
    else:
        exc = (
            InfeasibleConstraints("no portfolio")
            if case == "infeasible"
            else OptimiserFailed("solver stalled")
        )
        monkeypatch.setattr(
            loop, "policy_for", after_two(loop.policy_for, lambda *a, **k: Raising(exc))
        )
    spec = make_spec()
    series = run_arm(synthetic_backtest_panel, spec, spec.arms[0])
    assert series.months[1].weights, "an earlier month held something to keep"
    for m in series.months[2:]:
        assert m.weights == m.previous_weights
        assert m.cost == 0.0 and m.buy_turnover == 0.0 and m.sell_turnover == 0.0
        assert m.solver_status == status
        assert any(note in n for n in m.notes)


def _weekly_oracle(
    panel: BacktestPanel, symbols: list[str], day: pd.Timestamp, window: int
) -> np.ndarray:
    """Monthly Ledoit-Wolf covariance from plain pandas: W-FRI last bars up to `day` (the partial week ends at `day`)."""
    weekly = panel.base_tr.loc[:day, symbols].resample("W-FRI").last()
    returns = weekly.pct_change().iloc[1:].tail(window)
    return ledoit_wolf(returns.to_numpy(float))[0] * 52 / 12


def test_weekly_covariance_matches_plain_resample_with_partial_current_week(
    synthetic_backtest_panel: BacktestPanel,
) -> None:
    panel, spec = synthetic_backtest_panel, make_spec()
    t = _mid_week_pivot(panel)
    day = cast(pd.Timestamp, panel.formation[t])
    symbols = list(panel.base_tr.columns)
    kept, cov, _, notes = loop._covariance_at(
        loop._prepare(panel, spec), t, symbols, spec.portfolio
    )
    assert kept == symbols and not notes
    np.testing.assert_allclose(cov, _weekly_oracle(panel, symbols, day, spec.portfolio.cov_window))


def test_closed_market_week_is_zero_filled_but_a_longer_gap_drops_the_name(
    synthetic_backtest_panel: BacktestPanel,
) -> None:
    """The live holiday rule: a one-week closure is filled with a zero return, a two-week gap drops the name."""
    panel, spec = synthetic_backtest_panel, make_spec()
    t = _mid_week_pivot(panel)
    day = cast(pd.Timestamp, panel.formation[t])
    weeks = pd.DatetimeIndex(panel.base_tr.index).to_period("W-FRI")
    first = cast(pd.Timestamp, day - pd.Timedelta(days=14)).to_period("W-FRI")

    def closed(n_weeks: int) -> tuple[list[str], list[str]]:
        base = panel.base_tr.copy()
        base.loc[(weeks >= first) & (weeks < first + n_weeks), GB_NAME] = np.nan
        prep = loop._prepare(panel.model_copy(update={"base_tr": base}), spec)
        kept, _, _, notes = loop._covariance_at(prep, t, list(base.columns), spec.portfolio)
        return kept, notes

    kept, notes = closed(1)
    assert GB_NAME in kept and not notes
    kept, notes = closed(2)
    assert GB_NAME not in kept
    assert any(GB_NAME in n and "gaps" in n for n in notes)


def test_top_n_equal_policy_runs(synthetic_backtest_panel: BacktestPanel) -> None:
    spec = make_spec(
        [ArmSpec(name="top", portfolio_overrides={"policy": "top_n_equal", "max_names": 4})]
    )
    series = run_arm(synthetic_backtest_panel, spec, spec.arms[0])
    assert series.portfolio.policy == "top_n_equal"
    last = series.months[-1]
    assert len(last.weights) == 4
    assert set(last.weights.values()) == {0.25}


def test_benchmark_screen_equal(
    synthetic_backtest_panel: BacktestPanel, spec: BacktestSpec
) -> None:
    panel = synthetic_backtest_panel
    bench = benchmark_series(panel, spec, "screen_equal")
    days = [d.date() for d in panel.formation]
    assert bench.name == "screen_equal"
    assert bench.dates == [d for d in days[:-1] if d >= spec.start]
    d0, d1 = bench.dates[0], next_date(panel, bench.dates[0])
    expected = np.mean([month_return(panel, s, d0, d1) for s in panel.base_tr.columns])
    assert bench.returns[0] == pytest.approx(expected)


def test_benchmark_candidates_equal(
    synthetic_backtest_panel: BacktestPanel, spec: BacktestSpec, base_run: ArmSeries
) -> None:
    panel = synthetic_backtest_panel
    bench = benchmark_series(panel, spec, "candidates_equal")
    assert bench.dates == [m.formation_date for m in base_run.months]
    month = next(m for m in base_run.months if m.candidates)
    i = bench.dates.index(month.formation_date)
    d1 = next_date(panel, month.formation_date)
    expected = np.mean([month_return(panel, s, month.formation_date, d1) for s in month.candidates])
    assert bench.returns[i] == pytest.approx(expected)
    with pytest.raises(ValueError, match="unknown benchmark"):
        benchmark_series(panel, spec, "nope")


def test_default_cov_estimator_and_mu_scale_unchanged(
    synthetic_backtest_panel: BacktestPanel,
) -> None:
    """Naming the defaults explicitly changes nothing: same months, weights and returns as the base run."""
    default = run_arm(synthetic_backtest_panel, make_spec(), ArmSpec(name="base"))
    explicit = make_spec(cov_estimator="ledoit_wolf", mu_scale="dispersion", pca_factors=3)
    named = run_arm(synthetic_backtest_panel, explicit, ArmSpec(name="base"))
    assert [m.weights for m in named.months] == [m.weights for m in default.months]
    assert [m.net_return for m in named.months] == [m.net_return for m in default.months]


@pytest.mark.parametrize("estimator", ["single_index", "pca"])
def test_cov_estimator_switch_changes_loop_covariance(
    synthetic_backtest_panel: BacktestPanel, estimator: str
) -> None:
    panel = synthetic_backtest_panel
    base, other = make_spec(), make_spec(cov_estimator=estimator, pca_factors=2)
    t = _mid_week_pivot(panel)
    symbols = list(panel.base_tr.columns)
    _, cov_lw, _, _ = loop._covariance_at(loop._prepare(panel, base), t, symbols, base.portfolio)
    _, cov, _, _ = loop._covariance_at(loop._prepare(panel, other), t, symbols, other.portfolio)
    assert cov.shape == cov_lw.shape and not np.allclose(cov, cov_lw)
    assert np.linalg.eigvalsh(cov).min() > 0


def test_loop_own_vol_scale_uses_trailing_volatility(
    synthetic_backtest_panel: BacktestPanel,
) -> None:
    panel, spec = synthetic_backtest_panel, make_spec()
    t = _mid_week_pivot(panel)
    day = cast(pd.Timestamp, panel.formation[t])
    symbols = list(panel.base_tr.columns)
    _, _, vol, _ = loop._covariance_at(loop._prepare(panel, spec), t, symbols, spec.portfolio)
    weekly = (
        panel.base_tr.loc[:day, symbols]
        .resample("W-FRI")
        .last()
        .pct_change()
        .iloc[1:]
        .tail(spec.portfolio.cov_window)
    )
    np.testing.assert_allclose(vol, weekly.std(ddof=1).to_numpy() * np.sqrt(52 / 12))


def test_loop_passes_the_mu_scale_the_spec_names(
    synthetic_backtest_panel: BacktestPanel, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`own_vol` hands the policy one scale per name; the default hands it the single dispersion."""

    def scales(**portfolio) -> list:
        seen: list = []
        real = loop.expected_returns

        def spy(scores, symbols, scale):
            seen.append((len(symbols), scale))
            return real(scores, symbols, scale)

        monkeypatch.setattr(loop, "expected_returns", spy)
        spec = make_spec(**portfolio)
        run_arm(synthetic_backtest_panel, spec, spec.arms[0])
        return seen

    for n, scale in scales(mu_scale="own_vol"):
        assert len(scale) == n and all(v > 0 for v in scale)
    assert all(isinstance(scale, float) for _, scale in scales())


def test_ridge_arm_runs(synthetic_backtest_panel: BacktestPanel, base_run: ArmSeries) -> None:
    """A ridge blend runs through the loop on walk-forward score correlations."""
    spec = make_spec([ArmSpec(name="ridge", blend=BlendSpec(weighting="ridge", ridge_lambda=1.0))])
    series = run_arm(synthetic_backtest_panel, spec, spec.arms[0])
    assert series.blend.weighting == "ridge"
    assert len(series.months) == len(base_run.months)
    assert all(np.isfinite(m.net_return) for m in series.months)


def test_arm_evidence_override_reaches_the_scoring_step(
    synthetic_backtest_panel: BacktestPanel, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An arm's evidence window replaces the spec's for that arm only; other arms keep the spec's."""
    seen: list[EvidenceSpec] = []
    real = loop.walk_forward_evidence

    def spy(series, formation, t, name, evidence):
        seen.append(evidence)
        return real(series, formation, t, name, evidence)

    monkeypatch.setattr(loop, "walk_forward_evidence", spy)
    rolling = EvidenceSpec(window="rolling", window_months=4, min_months=3)
    spec = make_spec([ArmSpec(name="rolling", evidence=rolling)])
    run_arm(synthetic_backtest_panel, spec, spec.arms[0])
    assert seen and all(e == rolling for e in seen)
    seen.clear()
    run_arm(synthetic_backtest_panel, spec, ArmSpec(name="base"))
    assert seen and all(e == spec.evidence for e in seen)


def _control_trades(**turnover) -> loop._Trading:
    """A fixed drifted -> target move under the turnover settings `turnover` (min trade 0, GB names)."""
    spec = PortfolioSpec(min_trade_value=0.0, cost=COST)
    listings = {s: Listing(country="GB", currency="GBP") for s in ("A", "B", "C", "D")}
    return loop._apply_trades(
        {"A": 0.20, "B": 0.10, "D": 0.05}, {"A": 0.205, "B": 0.14, "C": 0.10},
        nav=50_000.0, portfolio=spec, listings=listings, turnover=TurnoverControl(**turnover),
    )  # fmt: skip


def test_turnover_control_defaults_change_nothing() -> None:
    plain = _control_trades()
    named = _control_trades(band=0.0, fraction=1.0)
    assert named == plain
    assert plain.weights == {"A": 0.205, "B": 0.14, "C": 0.10}


def test_band_skips_small_gaps_but_not_full_exits() -> None:
    trading = _control_trades(band=0.02)
    assert trading.weights["A"] == pytest.approx(0.20)  # gap 0.005 < band: no trade
    assert trading.weights["B"] == pytest.approx(0.14)  # gap 0.04 >= band: full move
    assert trading.weights["C"] == pytest.approx(0.10)
    assert "D" not in trading.weights  # D is exited in full
    small_exit = loop._apply_trades(
        {"D": 0.01}, {}, nav=50_000.0,
        portfolio=PortfolioSpec(min_trade_value=0.0, cost=COST), turnover=TurnoverControl(band=0.02),
        listings={"D": Listing(country="GB", currency="GBP")},
    )  # fmt: skip
    assert small_exit.weights == {}  # a full exit is never held back by the band


def test_partial_rebalance_moves_a_fraction_of_the_way() -> None:
    trading = _control_trades(fraction=0.5)
    assert trading.weights["A"] == pytest.approx(0.2025)
    assert trading.weights["B"] == pytest.approx(0.12)
    assert trading.weights["C"] == pytest.approx(0.05)
    assert "D" not in trading.weights  # an exit is made in full, not halved (no tail of residual positions)
    assert trading.buy_turnover == pytest.approx(0.0025 + 0.02 + 0.05)
    assert trading.sell_turnover == pytest.approx(0.05)


def test_band_and_fraction_combine_band_first() -> None:
    trading = _control_trades(band=0.02, fraction=0.5)
    assert trading.weights["A"] == pytest.approx(0.20)  # the band is judged on the full gap
    assert trading.weights["B"] == pytest.approx(0.12)


def test_turnover_control_lowers_turnover_in_a_run(synthetic_backtest_panel: BacktestPanel) -> None:
    def turnover(**control) -> float:
        spec = make_spec().model_copy(update={"turnover": TurnoverControl(**control)})
        series = run_arm(synthetic_backtest_panel, spec, ArmSpec(name="base"))
        return sum(m.buy_turnover + m.sell_turnover for m in series.months)

    assert turnover(fraction=0.5) < turnover()


def test_turnover_arm_override_reaches_the_loop(synthetic_backtest_panel: BacktestPanel) -> None:
    arm = ArmSpec(name="partial", turnover=TurnoverControl(fraction=0.5))
    spec = make_spec(arms=[ArmSpec(name="base"), arm])
    via_arm = run_arm(synthetic_backtest_panel, spec, arm)
    direct_spec = make_spec().model_copy(update={"turnover": TurnoverControl(fraction=0.5)})
    direct = run_arm(synthetic_backtest_panel, direct_spec, ArmSpec(name="partial"))
    assert [m.weights for m in via_arm.months] == [m.weights for m in direct.months]
    assert via_arm.turnover == TurnoverControl(fraction=0.5)


def test_explicit_turnover_defaults_reproduce_the_base_run(
    synthetic_backtest_panel: BacktestPanel, base_run: ArmSeries
) -> None:
    named = run_arm(
        synthetic_backtest_panel,
        make_spec().model_copy(update={"turnover": TurnoverControl(band=0.0, fraction=1.0)}),
        ArmSpec(name="base"),
    )
    assert [m.model_dump() for m in named.months] == [m.model_dump() for m in base_run.months]
