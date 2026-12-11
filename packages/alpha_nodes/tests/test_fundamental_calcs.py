"""Tests for the fundamentals calc nodes (`alpha_nodes.nodes.fundamental_calcs`); values are hand-computed."""

import statistics
from collections.abc import Callable
from datetime import date

import pandas as pd
import pytest
from alpha_nodes import statements
from alpha_nodes.kernels import (
    cagr,
    coefficient_of_variation,
    growth,
    guarded_sum_ratio,
    incremental_return,
    invested_capital,
    mean_std,
    owner_earnings,
    safe_ratio,
)
from alpha_nodes.metrics import PeriodWindow, ProfitabilityResult
from alpha_nodes.nodes.fundamental_calcs import (
    AnnualFundamentals,
    BalanceSheet,
    CapitalReturns,
    CashGeneration,
    FundamentalTrend,
    Profitability,
)
from lensgraph.node import NodeContext
from lensgraph.types import CandidateRef

Rows = Callable[..., pd.DataFrame]
DAY = date(2030, 1, 1)
NODES = (AnnualFundamentals, Profitability, BalanceSheet, CashGeneration, FundamentalTrend, CapitalReturns)


@pytest.fixture
def ctx() -> NodeContext:
    return NodeContext(run_id="r", candidate=CandidateRef(id="BP.L"), as_of=DAY)


@pytest.fixture
def annual(fundamentals_rows: Rows) -> Callable[..., pd.DataFrame]:
    """Factory: `annual(*rows)` is the `annual_fundamentals` frame; row `i` is the year-end of 2020 + i."""

    def make(*rows: dict) -> pd.DataFrame:
        full = [{"period_end": f"{2020 + i}-12-31", **row} for i, row in enumerate(rows)]
        return statements.annual_periods(fundamentals_rows(*full), DAY)

    return make


def test_annual_fundamentals_node_uses_reference_day(
    ctx: NodeContext, fundamentals_rows: Rows
) -> None:
    frame = fundamentals_rows(
        {"period_end": "2020-12-31"}, {"period_end": "2029-12-31"}
    )  # 2nd known 2030-03-30
    out = AnnualFundamentals().run(ctx, fundamentals=frame)
    assert [d.year for d in out["period_end"]] == [2020]
    assert (
        len(
            AnnualFundamentals(max_periods=1).run(
                ctx,
                fundamentals=fundamentals_rows(
                    {"period_end": "2020-12-31"}, {"period_end": "2021-12-31"}
                ),
            )
        )
        == 1
    )


def test_profitability_hand_values(ctx: NodeContext, annual: Callable[..., pd.DataFrame]) -> None:
    # ROE .10 .12 .10 .10 ; margin .10 .12 .10 .15 ; net income 10 12 15 20
    frame = annual(
        {"net_income": 10.0, "common_equity": 100.0, "revenue": 100.0, "operating_income": 10.0},
        {"net_income": 12.0, "common_equity": 100.0, "revenue": 100.0, "operating_income": 12.0},
        {"net_income": 15.0, "common_equity": 150.0, "revenue": 100.0, "operating_income": 10.0},
        {"net_income": 20.0, "common_equity": 200.0, "revenue": 100.0, "operating_income": 15.0},
    )
    out = Profitability().run(ctx, annual=frame)
    assert out.roe_mean == pytest.approx(0.105)
    assert out.roe_min == pytest.approx(0.10)
    assert out.roe_std == pytest.approx(0.01)  # sqrt(3e-4 / 3)
    assert out.op_margin_mean == pytest.approx(0.1175)
    assert out.op_margin_std == pytest.approx(statistics.stdev([0.10, 0.12, 0.10, 0.15]))
    assert out.net_income_cv == pytest.approx(statistics.stdev([10, 12, 15, 20]) / 14.25)
    assert out.loss_years == 0
    assert (out.periods, out.currency, out.last_period_end) == (4, "GBP", date(2023, 12, 31))

    lossy = annual({"net_income": 10.0}, {"net_income": -5.0}, {"net_income": 15.0})
    out = Profitability().run(ctx, annual=lossy)
    assert out.loss_years == 1
    assert out.net_income_cv == pytest.approx(statistics.stdev([10, -5, 15]) / (20 / 3))


def test_roe_none_for_nonpositive_equity_period(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    frame = annual(
        {"net_income": 10.0, "common_equity": 100.0},
        {"net_income": 5.0, "common_equity": -50.0},
        {"net_income": 30.0, "common_equity": 100.0},
    )
    out = Profitability().run(ctx, annual=frame)
    assert out.roe_mean == pytest.approx(0.2)  # the negative-equity period is skipped, not zeroed
    assert out.roe_min == pytest.approx(0.1)
    assert out.roe_std is None  # two usable periods < 3


def test_balance_sheet_hand_values(ctx: NodeContext, annual: Callable[..., pd.DataFrame]) -> None:
    frame = annual(
        {"total_debt": 999.0, "common_equity": 1.0},
        {
            "total_debt": 300.0,
            "common_equity": 200.0,
            "operating_income": 60.0,
            "interest_expense": 20.0,
            "cash": 50.0,
        },
    )
    out = BalanceSheet().run(ctx, annual=frame)
    assert out.debt_to_equity == pytest.approx(1.5)
    assert out.interest_cover == pytest.approx(3.0)
    assert out.net_debt == pytest.approx(250.0)
    assert out.periods == 1  # latest period only
    assert out.last_period_end == date(2021, 12, 31)


def test_interest_cover_none_without_interest(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    missing = annual({"operating_income": 60.0, "total_debt": 10.0, "common_equity": -5.0})
    out = BalanceSheet().run(ctx, annual=missing)
    assert (out.interest_cover, out.debt_to_equity, out.net_debt) == (None, None, None)
    zero = annual({"operating_income": 60.0, "interest_expense": 0.0})
    assert BalanceSheet().run(ctx, annual=zero).interest_cover is None


def test_cash_generation_hand_values(ctx: NodeContext, annual: Callable[..., pd.DataFrame]) -> None:
    base = {"depreciation_amortization": 5.0}
    frame = annual(
        {
            **base,
            "net_income": 10.0,
            "operating_cash_flow": 20.0,
            "capex": 4.0,
            "shares_diluted": 100.0,
        },
        {
            **base,
            "net_income": 30.0,
            "operating_cash_flow": 40.0,
            "capex": 8.0,
            "shares_diluted": 110.0,
        },
        {
            **base,
            "net_income": 20.0,
            "operating_cash_flow": 30.0,
            "capex": 3.0,
            "shares_diluted": 121.0,
        },
    )
    out = CashGeneration().run(ctx, annual=frame)
    assert out.owner_earnings == pytest.approx(20.0)  # capex 3 < D&A 5: no boost, net income only
    assert out.fcf == pytest.approx(27.0)
    assert out.fcf_conversion == pytest.approx((16 + 32 + 27) / 60)
    years = (date(2022, 12, 31) - date(2020, 12, 31)).days / 365.25
    assert out.share_count_cagr == pytest.approx(1.21 ** (1 / years) - 1)
    assert out.periods == 3

    above = annual({**base, "net_income": 20.0, "operating_cash_flow": 30.0, "capex": 8.0})
    assert CashGeneration().run(ctx, annual=above).owner_earnings == pytest.approx(
        17.0
    )  # capex 8 > D&A 5: 20 + 5 - 8


def test_cash_generation_none_without_items(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    out = CashGeneration().run(ctx, annual=annual({"net_income": 10.0}))
    assert (out.owner_earnings, out.fcf, out.fcf_conversion, out.share_count_cagr) == (
        None,
        None,
        None,
        None,
    )


def test_fundamental_trend_hand_values(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    frame = annual(
        {
            "revenue": 100.0,
            "operating_income": 10.0,
            "net_income": 8.0,
            "shares_diluted": 10.0,
            "operating_cash_flow": 5.0,
            "capex": 15.0,
        },
        {
            "revenue": 110.0,
            "operating_income": 11.0,
            "net_income": 9.0,
            "shares_diluted": 10.0,
            "operating_cash_flow": 5.0,
            "capex": 5.0,
        },
        {
            "revenue": 120.0,
            "operating_income": 12.0,
            "net_income": 10.0,
            "shares_diluted": 10.0,
            "operating_cash_flow": 10.0,
            "capex": 5.0,
        },
        {
            "revenue": 133.1,
            "operating_income": 20.0,
            "net_income": 12.0,
            "shares_diluted": 8.0,
            "operating_cash_flow": 15.0,
            "capex": 5.0,
        },
    )
    out = FundamentalTrend().run(ctx, annual=frame)
    assert out.revenue_growth_1y == pytest.approx(133.1 / 120 - 1)
    assert out.revenue_cagr_3y == pytest.approx(
        1.331 ** (365.25 / 1095) - 1
    )  # actual span: 1095 days
    assert out.op_margin_change_1y == pytest.approx(20 / 133.1 - 0.1)
    assert out.eps_growth_1y == pytest.approx(1.5 / 1.0 - 1)  # EPS 1.0 -> 1.5
    assert out.fcf_growth_1y == pytest.approx(1.0)  # FCF 5 -> 10
    assert out.periods == 4


def test_fcf_growth_from_negative_base(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    frame = annual(
        {"operating_cash_flow": 0.0, "capex": 10.0},  # FCF -10
        {"operating_cash_flow": 15.0, "capex": 10.0},  # FCF +5
    )
    assert FundamentalTrend().run(ctx, annual=frame).fcf_growth_1y == pytest.approx(
        1.5
    )  # (5 + 10) / |-10|


def test_trend_none_with_one_period(ctx: NodeContext, annual: Callable[..., pd.DataFrame]) -> None:
    out = FundamentalTrend().run(ctx, annual=annual({"revenue": 100.0, "operating_income": 10.0}))
    assert out.periods == 1
    assert out.model_dump(
        exclude={"periods", "first_period_end", "last_period_end", "suspect_periods", "currency", "field_periods", "field_depth", "field_notes", "skipped_periods"}
    ) == {
        "revenue_growth_1y": None,
        "revenue_cagr_3y": None,
        "op_margin_change_1y": None,
        "eps_growth_1y": None,
        "fcf_growth_1y": None,
    }


def test_bank_without_operating_items_gives_none_margins(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    frame = annual(*({"net_income": 10.0 + i, "common_equity": 100.0} for i in range(3)))
    prof = Profitability().run(ctx, annual=frame)
    assert (prof.op_margin_mean, prof.op_margin_std) == (None, None)
    assert prof.roe_mean is not None
    assert FundamentalTrend().run(ctx, annual=frame).op_margin_change_1y is None


def test_empty_fundamentals_give_zero_period_results(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    empty = annual()
    for node in (Profitability, BalanceSheet, CashGeneration, FundamentalTrend):
        out = node().run(ctx, annual=empty)
        assert (out.periods, out.first_period_end, out.last_period_end, out.currency) == (
            0,
            None,
            None,
            None,
        )
        fields = out.model_dump(
            exclude={
                "periods",
                "first_period_end",
                "last_period_end",
                "suspect_periods",
                "currency",
                "field_periods",
                "field_depth",
                "field_notes",
                "skipped_periods",
            }
        )
        assert all(v is None for v in fields.values())
    assert isinstance(Profitability().run(ctx, annual=empty), ProfitabilityResult)


def test_calc_nodes_declare_their_kernels() -> None:
    assert {safe_ratio, mean_std, coefficient_of_variation, statements.values} <= set(
        Profitability.code_deps
    )
    assert {safe_ratio, statements.values} <= set(BalanceSheet.code_deps)
    assert {owner_earnings, guarded_sum_ratio, cagr, statements.values} <= set(CashGeneration.code_deps)
    assert {growth, cagr, statements.values} <= set(FundamentalTrend.code_deps)
    assert {statements.annual_periods, statements.known_on} <= set(AnnualFundamentals.code_deps)


def test_fundamental_calc_nodes_are_not_memoized() -> None:
    assert [n.memoize for n in NODES] == [False] * 6


def _trend_rows(fundamentals_rows: Rows, years: list[int]) -> pd.DataFrame:
    """Annual frame for the given fiscal years: revenue 100, 110, ... and FCF 10 + 10 * i."""
    rows = [
        {
            "period_end": f"{y}-12-31",
            "revenue": 100.0 + 10 * i,
            "operating_income": 10.0 + i,
            "net_income": 5.0 + i,
            "shares_diluted": 10.0,
            "operating_cash_flow": 20.0 + 10 * i,
            "capex": 10.0,
        }
        for i, y in enumerate(years)
    ]
    return statements.annual_periods(fundamentals_rows(*rows), DAY)


def test_trend_handles_missing_fiscal_year(ctx: NodeContext, fundamentals_rows: Rows) -> None:
    frame = _trend_rows(fundamentals_rows, [2019, 2020, 2022, 2023])  # revenue 100 110 120 130
    out = FundamentalTrend().run(ctx, annual=frame)
    assert out.revenue_growth_1y == pytest.approx(130 / 120 - 1)  # 2022 -> 2023
    assert out.fcf_growth_1y == pytest.approx(40 / 30 - 1)  # FCF 30 -> 40
    assert out.eps_growth_1y == pytest.approx((8 / 10) / (7 / 10) - 1)
    assert out.op_margin_change_1y == pytest.approx(13 / 130 - 12 / 120)
    years = (date(2023, 12, 31) - date(2020, 12, 31)).days / 365.25
    assert out.revenue_cagr_3y == pytest.approx(
        (130 / 110) ** (1 / years) - 1
    )  # 2020 base, not 2019
    assert out.first_period_end == date(2020, 12, 31)
    assert out.periods == 3


def test_trend_one_year_steps_none_when_latest_periods_two_years_apart(
    ctx: NodeContext, fundamentals_rows: Rows
) -> None:
    frame = _trend_rows(fundamentals_rows, [2020, 2021, 2023])
    out = FundamentalTrend().run(ctx, annual=frame)
    assert out.revenue_growth_1y is None
    assert out.op_margin_change_1y is None
    assert out.eps_growth_1y is None
    assert out.fcf_growth_1y is None
    assert out.revenue_cagr_3y is not None  # 2020 -> 2023 is still a 3-year span


def test_trend_cagr_none_without_period_near_three_years_back(
    ctx: NodeContext, fundamentals_rows: Rows
) -> None:
    frame = _trend_rows(
        fundamentals_rows, [2018, 2021, 2023]
    )  # 2020 is 3y back: 2021 is 12 months off
    out = FundamentalTrend().run(ctx, annual=frame)
    assert out.revenue_cagr_3y is None
    assert out.revenue_growth_1y is None  # 2021 -> 2023 is two years


FULL = {
    "total_debt": 300.0, "common_equity": 200.0, "operating_income": 60.0,
    "interest_expense": 20.0, "cash": 50.0,
}


def test_balance_sheet_falls_back_to_older_period_and_records_it(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    latest = {k: v for k, v in FULL.items() if k != "interest_expense"}
    out = BalanceSheet().run(ctx, annual=annual(FULL, latest))
    assert out.interest_cover == pytest.approx(3.0)
    assert out.debt_to_equity == pytest.approx(1.5)
    assert out.field_periods == {"interest_cover": date(2020, 12, 31)}


def test_ratio_inputs_from_one_period(ctx: NodeContext, annual: Callable[..., pd.DataFrame]) -> None:
    out = BalanceSheet().run(
        ctx,
        annual=annual(
            {"total_debt": 100.0, "common_equity": 50.0},
            {"common_equity": 80.0},
            {"total_debt": 300.0},
        ),
    )
    assert out.debt_to_equity == pytest.approx(2.0)  # 2020 row only; never 300 / 80
    assert out.field_periods == {"debt_to_equity": date(2020, 12, 31)}


def test_fallback_beyond_max_stale_is_none(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    gap = {k: v for k, v in FULL.items() if k != "interest_expense"}
    out = BalanceSheet().run(ctx, annual=annual(FULL, gap, gap, gap))
    assert out.interest_cover is None
    assert "interest_cover" not in out.field_periods


def test_cash_generation_owner_earnings_fallback(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    older = {"net_income": 100.0, "depreciation_amortization": 20.0, "capex": 30.0,
             "operating_cash_flow": 80.0}
    latest = {"net_income": 120.0, "operating_cash_flow": 90.0, "capex": 40.0}
    out = CashGeneration().run(ctx, annual=annual(older, latest))
    assert out.owner_earnings == pytest.approx(100.0 + 20.0 - 30.0)  # capex above D&A is deducted
    assert out.fcf == pytest.approx(50.0)
    assert out.field_periods == {"owner_earnings": date(2020, 12, 31)}


def test_window_spans_oldest_used_row(ctx: NodeContext, annual: Callable[..., pd.DataFrame]) -> None:
    gap = {k: v for k, v in FULL.items() if k != "interest_expense"}
    out = BalanceSheet().run(ctx, annual=annual(FULL, FULL, gap))
    assert out.first_period_end == date(2021, 12, 31)
    assert out.last_period_end == date(2022, 12, 31)
    assert out.periods == 2


CASH_ROW = {
    "net_income": 100.0, "depreciation_amortization": 20.0, "capex": 30.0,
    "operating_cash_flow": 80.0, "shares_diluted": 10.0,
}


def test_cash_generation_field_periods_consistent_with_reported_window(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    out = CashGeneration().run(ctx, annual=annual(CASH_ROW, CASH_ROW, CASH_ROW, CASH_ROW, {"revenue": 1.0}))
    assert out.last_period_end == date(2024, 12, 31)  # the frame's latest row, though it has no inputs
    assert out.fcf == pytest.approx(50.0)
    assert out.field_periods == {"fcf": date(2023, 12, 31), "owner_earnings": date(2023, 12, 31)}


def test_cash_generation_window_spans_first_to_latest_when_only_fcf_stale(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    latest = {k: v for k, v in CASH_ROW.items() if k != "operating_cash_flow"}
    out = CashGeneration().run(ctx, annual=annual(CASH_ROW, CASH_ROW, latest))
    assert (out.first_period_end, out.last_period_end, out.periods) == (
        date(2020, 12, 31),
        date(2022, 12, 31),
        3,
    )
    assert out.field_periods == {"fcf": date(2021, 12, 31)}


def _cr_row(op: float, equity: float, rev: float = 100.0, capex: float = 5.0, da: float = 5.0) -> dict:
    """A row with debt 50 and cash 10, so invested capital is `equity + 40`."""
    return {
        "operating_income": op,
        "total_debt": 50.0,
        "total_equity": equity,
        "cash": 10.0,
        "revenue": rev,
        "capex": capex,
        "depreciation_amortization": da,
    }


def test_capital_returns_hand_values(ctx: NodeContext, annual: Callable[..., pd.DataFrame]) -> None:
    # invested capital 100 110 120 130 140 150; op income 10 12 14 18 19 21; the 5y base is 2020, the 3y base 2022
    op = [10.0, 12.0, 14.0, 18.0, 19.0, 21.0]
    capex = [4.0, 5.0, 6.0, 7.0, 8.0, 9.0]
    frame = annual(
        *(
            _cr_row(o, 60.0 + 10 * i, rev=100.0, capex=c, da=5.0)
            for i, (o, c) in enumerate(zip(op, capex, strict=True))
        )
    )
    out = CapitalReturns().run(ctx, annual=frame)
    roic = [o / (100.0 + 10 * i) for i, o in enumerate(op)]
    assert out.roic_pretax_mean == pytest.approx(statistics.mean(roic))
    assert out.roic_pretax_min == pytest.approx(0.10)
    assert out.roic_pretax_std == pytest.approx(statistics.stdev(roic))
    assert out.incremental_roic_pretax == pytest.approx((21 - 10) / (150 - 100))  # not the 3y (21-18)/(150-130)
    assert out.op_margin_min == pytest.approx(0.10)
    assert out.capex_to_revenue_mean == pytest.approx(0.065)
    assert out.capex_to_da_mean == pytest.approx(statistics.mean(c / 5.0 for c in capex))
    assert (out.periods, out.currency, out.last_period_end) == (6, "GBP", date(2025, 12, 31))


def test_incremental_falls_back_to_3y_base(ctx: NodeContext, annual: Callable[..., pd.DataFrame]) -> None:
    frame = annual(*(_cr_row(10.0 + 2 * i, 60.0 + 10 * i) for i in range(4)))  # 2020..2023: no 5y base
    out = CapitalReturns().run(ctx, annual=frame)
    assert out.incremental_roic_pretax == pytest.approx((16 - 10) / (130 - 100))
    short = annual(*(_cr_row(10.0 + 2 * i, 60.0 + 10 * i) for i in range(3)))  # no base within 6 months of 3y
    assert CapitalReturns().run(ctx, annual=short).incremental_roic_pretax is None


def test_incremental_none_when_capital_did_not_grow(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    frame = annual(*(_cr_row(10.0 + i, 100.0 - 10 * i) for i in range(4)))
    out = CapitalReturns().run(ctx, annual=frame)
    assert out.incremental_roic_pretax is None
    assert out.roic_pretax_mean is not None


def test_roic_none_when_invested_capital_nonpositive(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    negative = annual(*(_cr_row(10.0, -60.0) for _ in range(3)))  # invested capital -10
    out = CapitalReturns().run(ctx, annual=negative)
    assert (out.roic_pretax_mean, out.roic_pretax_min, out.roic_pretax_std) == (None, None, None)
    assert out.incremental_roic_pretax is None
    assert out.op_margin_min == pytest.approx(0.10)  # the margin does not need capital
    mixed = annual(_cr_row(10.0, 60.0), _cr_row(10.0, -60.0), _cr_row(30.0, 160.0))  # IC 100, -10, 200
    out = CapitalReturns().run(ctx, annual=mixed)
    assert out.roic_pretax_mean == pytest.approx(0.125)  # the non-positive period is skipped, not zeroed
    assert out.roic_pretax_min == pytest.approx(0.1)
    assert out.roic_pretax_std is None  # two usable periods < 3


def test_bank_without_operating_income_gives_none(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    frame = annual(
        *({"net_income": 10.0, "total_debt": 50.0, "total_equity": 100.0, "cash": 10.0} for _ in range(4))
    )
    out = CapitalReturns().run(ctx, annual=frame)
    assert all(
        getattr(out, f) is None
        for f in CapitalReturns.output.model_fields
        if f not in PeriodWindow.model_fields
    )


def test_capital_returns_empty_gives_zero_periods(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    out = CapitalReturns().run(ctx, annual=annual())
    assert (out.periods, out.first_period_end, out.last_period_end, out.currency) == (0, None, None, None)
    assert all(
        getattr(out, f) is None
        for f in CapitalReturns.output.model_fields
        if f not in PeriodWindow.model_fields
    )


def test_capital_returns_declares_kernels_and_not_memoized() -> None:
    assert {safe_ratio, mean_std, invested_capital, incremental_return, statements.values} <= set(
        CapitalReturns.code_deps
    )
    assert CapitalReturns.memoize is False
    assert CapitalReturns.name == "capital_returns"
    assert CapitalReturns.inputs == {"annual": "annual_fundamentals"}


def test_share_count_cagr_none_on_split_sized_jump(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    """A 4x step between consecutive periods is a mixed split basis, not dilution."""
    frame = annual(
        {"shares_diluted": 5.0},
        {"shares_diluted": 20.0},
        {"shares_diluted": 19.0},
    )
    assert CashGeneration().run(ctx, annual=frame).share_count_cagr is None


def test_share_count_cagr_none_on_reverse_split_sized_jump(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    frame = annual({"shares_diluted": 200.0}, {"shares_diluted": 20.5})
    assert CashGeneration().run(ctx, annual=frame).share_count_cagr is None


_NO_CAPITAL = ("total_debt", "total_equity", "cash")


def _without(row: dict, *keys: str) -> dict:
    """`row` minus the given inputs, as a period where a provider lacks them."""
    return {k: v for k, v in row.items() if k not in keys}


def test_capital_returns_marks_roic_with_fewer_periods(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    rows = [_without(_cr_row(10.0 + i, 60.0 + 10 * i), *_NO_CAPITAL) for i in range(4)]
    rows += [_cr_row(14.0 + i, 100.0 + 10 * i) for i in range(4)]  # capital only in the last 4 of 8
    out = CapitalReturns().run(ctx, annual=annual(*rows))
    assert out.periods == 8
    assert out.field_depth == {"roic_pretax_mean": 4, "roic_pretax_min": 4, "roic_pretax_std": 4}


def test_profitability_marks_roe_with_fewer_periods(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    full = {"net_income": 10.0, "common_equity": 100.0, "revenue": 100.0, "operating_income": 10.0}
    frame = annual(_without(full, "common_equity"), _without(full, "common_equity"), full, full, full)
    out = Profitability().run(ctx, annual=frame)
    assert out.periods == 5
    assert out.field_depth == {"roe_mean": 3, "roe_min": 3, "roe_std": 3}


def test_no_marker_when_all_fields_share_the_window(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    out = CapitalReturns().run(ctx, annual=annual(*(_cr_row(10.0 + i, 60.0 + 10 * i) for i in range(6))))
    assert out.field_depth == {}
    full = {"net_income": 10.0, "common_equity": 100.0, "revenue": 100.0, "operating_income": 10.0}
    assert Profitability().run(ctx, annual=annual(full, full, full)).field_depth == {}


def test_field_depth_rejects_unknown_field_and_full_depth() -> None:
    base = {"periods": 4, "first_period_end": date(2020, 12, 31), "last_period_end": date(2023, 12, 31),
            "suspect_periods": 0, "currency": "GBP"}
    with pytest.raises(ValueError, match="unknown"):
        PeriodWindow(**base, field_depth={"nope": 2})
    with pytest.raises(ValueError, match="fewer"):
        PeriodWindow(**base, field_depth={"periods": 4})


def test_incremental_none_when_capital_barely_grew(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    # invested capital 100 -> 105 over the base: 5% of starting capital, below the minimum share
    frame = annual(*(_cr_row(10.0 + 5 * i, 60.0 + i) for i in range(4)))
    out = CapitalReturns().run(ctx, annual=frame)
    assert out.incremental_roic_pretax is None
    assert out.roic_pretax_mean is not None


def test_roe_guard_drops_near_zero_equity_with_a_note(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    base = {"revenue": 1000.0, "net_income": 50.0}
    frame = annual(
        {**base, "common_equity": 250.0},
        {**base, "common_equity": 5.0},  # 0.5% of revenue: ROE would be 1000%
        {**base, "common_equity": 250.0},
    )
    out = Profitability().run(ctx, annual=frame)
    assert out.roe_mean == pytest.approx(0.2)
    assert out.roe_min == pytest.approx(0.2)
    assert "below 1% of revenue" in out.field_notes["roe_mean"]
    assert out.field_depth["roe_mean"] == 2


def test_roe_none_with_note_when_every_period_is_guarded(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    out = Profitability().run(
        ctx, annual=annual({"revenue": 1000.0, "net_income": 50.0, "common_equity": 5.0})
    )
    assert out.roe_mean is None
    assert "roe_mean" in out.field_notes


def test_fcf_conversion_none_for_near_zero_net_income(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    row = {"revenue": 1000.0, "net_income": 1.0, "operating_cash_flow": 90.0, "capex": 10.0}  # 80x
    out = CashGeneration().run(ctx, annual=annual(row))
    assert out.fcf_conversion is None
    assert "net_income" in out.field_notes["fcf_conversion"]
    ok = CashGeneration().run(ctx, annual=annual({**row, "net_income": 40.0}))
    assert ok.fcf_conversion == pytest.approx(2.0)
    assert "fcf_conversion" not in ok.field_notes


def test_roic_guard_skips_near_zero_invested_capital(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    base = {"revenue": 1000.0, "operating_income": 100.0, "total_debt": 0.0, "cash": 0.0}
    frame = annual({**base, "total_equity": 500.0}, {**base, "total_equity": 2.0})
    out = CapitalReturns().run(ctx, annual=frame)
    assert out.roic_pretax_mean == pytest.approx(0.2)
    assert "roic_pretax_mean" in out.field_notes


def test_owner_earnings_is_the_median_of_the_last_three_years(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    base = {"depreciation_amortization": 20.0, "capex": 30.0}  # capex above D&A: 10 deducted each year
    frame = annual(
        {**base, "net_income": 500.0},  # too old to count
        {**base, "net_income": 110.0},  # 100
        {**base, "net_income": 20.0},  # 10: the one-off year
        {**base, "net_income": 50.0},  # 40
    )
    out = CashGeneration().run(ctx, annual=frame)
    assert out.owner_earnings == pytest.approx(40.0)  # median(100, 10, 40)
    assert out.field_notes["owner_earnings"] == "owner earnings: median of 3 years, 2021-12-31 to 2023-12-31"


def test_owner_earnings_falls_back_to_the_latest_year_with_a_note(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    base = {"depreciation_amortization": 20.0, "capex": 30.0}
    out = CashGeneration().run(
        ctx, annual=annual({**base, "net_income": 110.0}, {**base, "net_income": 50.0})
    )
    assert out.owner_earnings == pytest.approx(40.0)  # latest year alone
    assert "latest year only" in out.field_notes["owner_earnings"]


def test_rejected_rows_are_not_periods_but_are_reported_as_skipped(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2028-12-31", "net_income": 1.0},
        {"period_end": "2029-12-31", "filed_at": "2029-12-31", "net_income": 2.0, "quality": "rejected", "quality_reasons": ["sparse_period"]},
    )
    frame = frame.assign(quality_reasons=[[], ["sparse_period"]])
    assert list(statements.annual_periods(frame, DAY)["period_end"].dt.year) == [2028]
    skipped = statements.skipped_periods(frame, DAY)
    assert [(s.period_end, s.reason) for s in skipped] == [(date(2029, 12, 31), "rejected: sparse_period")]


def test_period_with_a_usable_refiling_is_not_skipped(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2028-12-31", "filed_at": "2029-03-01", "quality": "rejected"},
        {"period_end": "2028-12-31", "filed_at": "2029-06-01", "net_income": 1.0},
    )
    assert statements.skipped_periods(frame, DAY) == []


def test_owner_earnings_median_not_taken_across_a_gap(
    ctx: NodeContext, fundamentals_rows: Rows
) -> None:
    base = {"depreciation_amortization": 20.0, "capex": 30.0}
    rows = fundamentals_rows(  # 2019, 2021, 2022: three complete rows, but not three years
        {**base, "period_end": "2019-12-31", "net_income": 510.0},
        {**base, "period_end": "2021-12-31", "net_income": 20.0},
        {**base, "period_end": "2022-12-31", "net_income": 50.0},
    )
    out = CashGeneration().run(ctx, annual=statements.annual_periods(rows, DAY))
    assert out.owner_earnings == pytest.approx(40.0)  # latest year only
    note = out.field_notes["owner_earnings"]
    assert "latest year only (2022-12-31)" in note and "2019-12-31 to 2022-12-31" in note and "not consecutive" in note


def test_negative_equity_is_reported_apart_from_tiny_equity(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    base = {"revenue": 1000.0, "net_income": 50.0}
    frame = annual(
        {**base, "common_equity": 250.0},
        {**base, "common_equity": -80.0},
        {**base, "common_equity": 5.0},
    )
    note = Profitability().run(ctx, annual=frame).field_notes["roe_mean"]
    assert note == (
        "of 3 periods excluded: 1 with common_equity negative (lowest -80); "
        "1 with common_equity zero or below 1% of revenue"
    )


def test_debt_to_equity_note_says_negative_equity(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    out = BalanceSheet().run(
        ctx, annual=annual({"revenue": 1000.0, "total_debt": 100.0, "common_equity": -40.0})
    )
    assert out.debt_to_equity is None
    assert out.field_notes["debt_to_equity"] == "common_equity negative (-40): ratio not meaningful"


_OUTSTANDING_NOTE = "basis: shares_outstanding (period-end count); shares_diluted not reported"


def test_share_count_cagr_uses_diluted_when_two_periods_and_no_note(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    frame = annual(
        {"shares_diluted": 100.0, "shares_outstanding": 50.0},
        {"shares_diluted": 110.0, "shares_outstanding": 80.0},
    )
    out = CashGeneration().run(ctx, annual=frame)
    assert out.share_count_cagr == pytest.approx(0.1, rel=1e-3)
    assert "share_count_cagr" not in out.field_notes


def test_share_count_cagr_falls_back_to_outstanding_with_note(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    frame = annual({"shares_outstanding": 100.0}, {"shares_outstanding": 105.0}, {"shares_outstanding": 121.0})
    out = CashGeneration().run(ctx, annual=frame)
    years = (date(2022, 12, 31) - date(2020, 12, 31)).days / 365.25
    assert out.share_count_cagr == pytest.approx(1.21 ** (1 / years) - 1)
    assert out.field_notes["share_count_cagr"] == _OUTSTANDING_NOTE
    assert out.periods == 3  # window span follows the outstanding periods


def test_share_count_cagr_never_mixes_bases(ctx: NodeContext, annual: Callable[..., pd.DataFrame]) -> None:
    """One diluted period is not a CAGR: use outstanding over all of its own 4 periods."""
    frame = annual(
        {"shares_outstanding": 100.0},
        {"shares_outstanding": 100.0},
        {"shares_outstanding": 100.0},
        {"shares_outstanding": 110.0, "shares_diluted": 500.0},
    )
    out = CashGeneration().run(ctx, annual=frame)
    years = (date(2023, 12, 31) - date(2020, 12, 31)).days / 365.25
    assert out.share_count_cagr == pytest.approx(1.1 ** (1 / years) - 1)
    assert out.field_notes["share_count_cagr"] == _OUTSTANDING_NOTE
    assert out.periods == 4


def test_share_count_cagr_none_on_split_sized_step_on_outstanding_basis(
    ctx: NodeContext, annual: Callable[..., pd.DataFrame]
) -> None:
    frame = annual({"shares_outstanding": 5.0}, {"shares_outstanding": 20.0}, {"shares_outstanding": 19.0})
    assert CashGeneration().run(ctx, annual=frame).share_count_cagr is None


def test_share_count_cagr_none_without_either_column(ctx: NodeContext, annual: Callable[..., pd.DataFrame]) -> None:
    out = CashGeneration().run(ctx, annual=annual({"net_income": 1.0}, {"net_income": 2.0}))
    assert out.share_count_cagr is None
    assert "share_count_cagr" not in out.field_notes
