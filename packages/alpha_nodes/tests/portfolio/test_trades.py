"""Tests for trade sizing from target weights (design/finance/portfolio.md, Trade list)."""

from datetime import date
from pathlib import Path

import pytest
from alpha_nodes.portfolio.models import Holding, PortfolioSpec, Quote, TargetWeights
from alpha_nodes.portfolio.trades import (
    FRACTION_DP,
    MissingCostEntry,
    cash_left,
    load_holdings,
    trade_list,
)

D = date(2026, 11, 30)


def _q(symbol: str, price: float, country: str = "US", fx: float = 1.0, ccy: str = "GBP") -> Quote:
    return Quote(
        symbol=symbol, price=price, currency=ccy, fx_to_base=fx, listing_country=country, as_of=D
    )


def _target(weights: dict[str, float]) -> TargetWeights:
    return TargetWeights(
        formation_date=D, policy="t", weights=weights, cash=1 - sum(weights.values()),
        solver_status=None, ex_ante_vol=None, binding=[],
    )  # fmt: skip


@pytest.fixture
def spec(portfolio_spec: PortfolioSpec) -> PortfolioSpec:
    return portfolio_spec.model_copy(update={"account_value": 10_000.0, "min_trade_value": 500.0})


def test_fresh_account_buys_whole_shares(spec: PortfolioSpec) -> None:
    result = trade_list(_target({"A": 0.25}), [], {"A": _q("A", 30.0)}, spec)
    (t,) = result.trades
    assert (t.side, t.shares, t.value_base) == ("buy", 83, 83 * 30.0)  # 2500 / 30 = 83.3


def test_sells_before_buys_and_full_exit(spec: PortfolioSpec) -> None:
    quotes = {"A": _q("A", 10.0), "B": _q("B", 10.0), "C": _q("C", 10.0)}
    holdings = [Holding(symbol="A", shares=300), Holding(symbol="C", shares=100)]
    result = trade_list(_target({"A": 0.20, "B": 0.30}), holdings, quotes, spec)
    assert [(t.symbol, t.side, t.shares) for t in result.trades] == [
        ("A", "sell", 100),
        ("C", "sell", 100),
        ("B", "buy", 300),
    ]


def test_min_trade_skipped_with_reason(spec: PortfolioSpec) -> None:
    holdings = [Holding(symbol="A", shares=100)]  # worth 1000, target 1300: delta 300 < 500
    result = trade_list(_target({"A": 0.13}), holdings, {"A": _q("A", 10.0)}, spec)
    assert result.trades == []
    assert [(s.symbol, s.reason) for s in result.skipped] == [("A", "below minimum trade")]


def test_one_share_exceeds_target_skipped(spec: PortfolioSpec) -> None:
    result = trade_list(_target({"A": 0.05}), [], {"A": _q("A", 800.0)}, spec)  # target 500 < 800
    assert [(s.symbol, s.reason) for s in result.skipped] == [("A", "one share exceeds target")]


def test_costs_flat_fee_bps_stamp_duty_fx(spec: PortfolioSpec) -> None:
    # toy costs: GB buy 50 bps, GB sell 10, US 10/10, flat 5, fx 50 bps on non-GBP listings
    quotes = {
        "GB1": _q("GB1", 10.0, "GB"),
        "US1": _q("US1", 10.0, "US", fx=0.8, ccy="USD"),
        "GB2": _q("GB2", 10.0, "GB"),
    }
    holdings = [Holding(symbol="GB2", shares=100)]
    result = trade_list(_target({"GB1": 0.10, "US1": 0.10}), holdings, quotes, spec)
    by_symbol = {t.symbol: t for t in result.trades}
    assert by_symbol["GB1"].cost_base == pytest.approx(5 + 1000 * 50 / 1e4)
    assert by_symbol["US1"].cost_base == pytest.approx(5 + 1000 * 10 / 1e4 + 1000 * 50 / 1e4)
    assert by_symbol["GB2"].cost_base == pytest.approx(5 + 1000 * 10 / 1e4)
    assert result.total_cost_base == pytest.approx(sum(t.cost_base for t in result.trades))


def test_turnover_and_cash_left(spec: PortfolioSpec) -> None:
    quotes = {"A": _q("A", 30.0)}
    result = trade_list(_target({"A": 0.25}), [], quotes, spec)
    assert result.turnover == pytest.approx(2490 / (2 * 10_000))
    assert cash_left(result, [], quotes, spec) == pytest.approx(
        10_000 - 2490 - result.total_cost_base
    )


def test_missing_quote_skipped_with_reason(spec: PortfolioSpec) -> None:
    holdings = [Holding(symbol="OLD", shares=10)]
    result = trade_list(_target({"A": 0.25}), holdings, {}, spec)
    assert result.trades == []
    assert sorted((s.symbol, s.reason) for s in result.skipped) == [
        ("A", "missing quote"),
        ("OLD", "missing quote"),
    ]


def test_load_holdings_yaml(tmp_path: Path) -> None:
    path = tmp_path / "holdings.yaml"
    path.write_text("- {symbol: AAA.L, shares: 12}\n- {symbol: BBB, shares: 3.5}\n")
    assert load_holdings(path) == [
        Holding(symbol="AAA.L", shares=12),
        Holding(symbol="BBB", shares=3.5),
    ]


def test_buys_funded_from_cash_never_overspend(spec: PortfolioSpec) -> None:
    quotes = {s: _q(s, 7.0 + i, "GB") for i, s in enumerate("ABCD")}
    result = trade_list(_target(dict.fromkeys("ABCD", 0.25)), [], quotes, spec)
    assert cash_left(result, [], quotes, spec) >= 0
    assert result.trades


def test_last_buy_cut_or_skipped_for_cash(spec: PortfolioSpec) -> None:
    quotes = {"A": _q("A", 10.0), "B": _q("B", 10.0)}
    result = trade_list(_target({"A": 0.95, "B": 0.05}), [], quotes, spec)
    (a,) = result.trades
    assert a.symbol == "A" and cash_left(result, [], quotes, spec) >= 0
    assert [(s.symbol, s.reason) for s in result.skipped] == [("B", "insufficient cash")]


def test_fractional_holding_never_oversold(spec: PortfolioSpec) -> None:
    quotes = {"A": _q("A", 100.0), "B": _q("B", 100.0)}
    holdings = [Holding(symbol="A", shares=3.5), Holding(symbol="B", shares=10.6)]
    result = trade_list(_target({"B": 0.0001}), holdings, quotes, spec)
    sells = {t.symbol: t.shares for t in result.trades if t.side == "sell"}
    assert sells["A"] == 3  # full exit: whole shares only
    assert sells["B"] == 10  # round(10.59) = 11, clamped to floor(10.6)


def test_full_exit_bypasses_min_trade(spec: PortfolioSpec) -> None:
    result = trade_list(_target({}), [Holding(symbol="A", shares=10)], {"A": _q("A", 10.0)}, spec)
    assert [(t.symbol, t.side, t.shares) for t in result.trades] == [("A", "sell", 10)]  # 100 < 500
    assert result.skipped == []


def test_missing_cost_entry_names_country_and_symbol(spec: PortfolioSpec) -> None:
    with pytest.raises(MissingCostEntry, match=r"'JP'.*A"):
        trade_list(_target({"A": 0.25}), [], {"A": _q("A", 10.0, "JP")}, spec)


def test_sell_costs_fx_on_non_base_listing_and_no_stamp_duty_on_gb(spec: PortfolioSpec) -> None:
    quotes = {"US1": _q("US1", 10.0, "US", fx=0.8, ccy="USD"), "GB1": _q("GB1", 10.0, "GB")}
    holdings = [Holding(symbol="US1", shares=250), Holding(symbol="GB1", shares=100)]
    result = trade_list(_target({}), holdings, quotes, spec)
    by_symbol = {t.symbol: t for t in result.trades}
    assert by_symbol["US1"].cost_base == pytest.approx(5 + 2000 * 10 / 1e4 + 2000 * 50 / 1e4)
    assert by_symbol["GB1"].cost_base == pytest.approx(5 + 1000 * 10 / 1e4)  # sell bps only


def test_under_minimum_buy_with_too_little_cash_is_below_minimum(spec: PortfolioSpec) -> None:
    quotes = {"A": _q("A", 10.0), "B": _q("B", 10.0)}
    result = trade_list(
        _target({"A": 0.96, "B": 0.04}), [], quotes, spec
    )  # B wants 400 < 500; cash left ~385
    assert [(s.symbol, s.reason) for s in result.skipped] == [("B", "below minimum trade")]


def test_buy_cut_by_flat_fee_alone(spec: PortfolioSpec) -> None:
    free = spec.cost.model_copy(
        update={"buy_bps": {"US": 0.0}, "sell_bps": {"US": 0.0}, "fx_bps": 0.0}
    )
    spec = spec.model_copy(update={"cost": free})
    quotes = {"A": _q("A", 10.0)}
    result = trade_list(
        _target({"A": 1.0}), [], quotes, spec
    )  # 1000 shares = 10000 fits; + flat 5 does not
    (t,) = result.trades
    assert t.shares == 999
    assert cash_left(result, [], quotes, spec) >= 0


@pytest.fixture
def gb_fractional(spec: PortfolioSpec) -> PortfolioSpec:
    """The spec with GB listings fractional, everything else whole-share."""
    cost = spec.cost.model_copy(update={"fractional": {"GB": True, "US": False}})
    return spec.model_copy(update={"cost": cost})


def test_fractional_default_is_whole_shares(spec: PortfolioSpec) -> None:
    assert spec.cost.fractional == {}
    result = trade_list(_target({"A": 0.05}), [], {"A": _q("A", 800.0, "GB")}, spec)
    assert result.trades == []
    assert [s.reason for s in result.skipped] == ["one share exceeds target"]


def test_fractional_country_buys_by_value(gb_fractional: PortfolioSpec) -> None:
    result = trade_list(_target({"A": 0.10}), [], {"A": _q("A", 2000.0, "GB")}, gb_fractional)
    (t,) = result.trades
    assert (t.side, t.shares) == ("buy", 0.5)  # target 1000 / 2000 per share
    assert t.value_base == pytest.approx(1000.0)
    assert result.skipped == []


def test_whole_share_country_unchanged_with_fractional_config(gb_fractional: PortfolioSpec) -> None:
    quotes = {"G": _q("G", 2000.0, "GB"), "U": _q("U", 800.0, "US"), "V": _q("V", 30.0, "US")}
    result = trade_list(_target({"G": 0.10, "U": 0.05, "V": 0.25}), [], quotes, gb_fractional)
    by_symbol = {t.symbol: t.shares for t in result.trades}
    assert by_symbol == {"G": 0.5, "V": 83}  # V whole: 2500 / 30 = 83.3
    assert [(s.symbol, s.reason) for s in result.skipped] == [("U", "one share exceeds target")]


def test_fractional_full_exit_sells_whole_holding(gb_fractional: PortfolioSpec) -> None:
    holdings = [Holding(symbol="A", shares=3.5), Holding(symbol="B", shares=3.5)]
    quotes = {"A": _q("A", 100.0, "GB"), "B": _q("B", 100.0, "US")}
    result = trade_list(_target({}), holdings, quotes, gb_fractional)
    assert {t.symbol: t.shares for t in result.trades} == {"A": 3.5, "B": 3}  # US keeps its stub


def test_fractional_partial_sell_is_fractional(gb_fractional: PortfolioSpec) -> None:
    holdings = [Holding(symbol="A", shares=20.0)]  # worth 2000, target 1000 -> sell 10.0 of 100
    result = trade_list(_target({"A": 0.10}), holdings, {"A": _q("A", 100.0, "GB")}, gb_fractional)
    (t,) = result.trades
    assert (t.side, t.shares) == ("sell", 10.0)
    holdings = [Holding(symbol="A", shares=20.0)]
    result = trade_list(_target({"A": 0.1015}), holdings, {"A": _q("A", 99.0, "GB")}, gb_fractional)
    (t,) = result.trades
    assert t.shares == 9.7474  # 965 / 99 = 9.74747..., floored to 4 dp: 9.7474


def test_fractional_cut_to_fit_uses_fractions(gb_fractional: PortfolioSpec) -> None:
    quotes = {"A": _q("A", 1700.0, "GB"), "B": _q("B", 1700.0, "GB")}
    result = trade_list(_target({"A": 0.50, "B": 0.50}), [], quotes, gb_fractional)
    a, b = result.trades
    assert a.shares == pytest.approx(5000 / 1700, abs=1e-4)
    assert 0 < b.shares < 5000 / 1700  # cut: the first buy's cost leaves a little less
    assert b.shares != int(b.shares)
    left = cash_left(result, [], quotes, gb_fractional)
    assert 0 <= left < 1700 * 1e-4 * 2  # cash used up to one fraction step


def test_fraction_rounds_down_to_fraction_dp(gb_fractional: PortfolioSpec) -> None:
    result = trade_list(_target({"A": 0.10}), [], {"A": _q("A", 3000.0, "GB")}, gb_fractional)
    (t,) = result.trades
    assert t.shares == 0.3333  # 1000 / 3000 = 0.33333..., never rounded up
    assert FRACTION_DP == 4
