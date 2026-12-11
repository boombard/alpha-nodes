"""Fundamentals calc nodes behind the AI lenses (top calculation layer).

`annual_fundamentals` picks the annual periods known on the run's reference day; the four
metric nodes read that frame through the adapters in `alpha_nodes.statements` and the kernels
in `alpha_nodes.kernels`, and return result models whose fields the lenses cite. They hold no
maths of their own, and declare what they call in `code_deps`. Conventions are pinned in
documentation/design/finance/fundamentals.md (Fundamentals: pinned conventions).

A line item missing from the periods gives a None field, never a failure; an empty frame gives
`periods=0` results. Like the price calc nodes, none is memoized (`memoize = False`): they cost
milliseconds and their outputs are stored for lineage anyway (Calculation layers).
"""

from collections.abc import Callable, Mapping
from datetime import date
from itertools import pairwise
from typing import ClassVar, cast

import numpy as np
import pandas as pd
from lensgraph.node import CalcNode, NodeContext, TransformNode

from alpha_nodes.conventions import MAX_ANNUAL_PERIODS, SPLIT_STEP_TOLERANCE
from alpha_nodes.kernels import (
    cagr,
    coefficient_of_variation,
    growth,
    guarded_ratio,
    guarded_sum_ratio,
    incremental_return,
    invested_capital,
    mean_std,
    owner_earnings,
    safe_ratio,
    split_factor,
)
from alpha_nodes.kernels.fundamentals import MIN_DENOMINATOR_SHARE
from alpha_nodes.metrics import (
    BalanceSheetResult,
    CapitalReturnsResult,
    CashGenerationResult,
    FundamentalTrendResult,
    PeriodWindow,
    ProfitabilityResult,
)
from alpha_nodes.reference import reference_day
from alpha_nodes.scalars import opt
from alpha_nodes.statements import (
    AnnualFundamentalsSchema,
    _split_events,
    _to_latest_split_basis,
    annual_periods,
    known_on,
    latest_complete,
    normalised_owner_earnings,
    period_window,
    values,
    years_between,
)

_WINDOW_DEPS = (values, period_window)
_MAX_STEP_YEARS = 1.5  # a "1y" step across more than 18 months is None; design/finance/fundamentals.md, Fundamentals pinned conventions (Growth)
_BASE_TOLERANCE_DAYS = 183  # the 3y base may sit up to 6 months off three years back; design/finance/fundamentals.md, Fundamentals pinned conventions (Growth)
_OE_COLUMNS = ("net_income", "depreciation_amortization", "capex")
_TREND_YEARS = 3  # revenue_cagr_3y base: the period about 3 years before the latest
_LONG_BASE_YEARS = 5  # incremental ROIC prefers a base this far back, else _TREND_YEARS


def _widest(*windows: PeriodWindow) -> PeriodWindow:
    """The window with the most periods (the first of equals): the one reported for a multi-field result."""
    return max(windows, key=lambda w: w.periods)


def _thin(window: PeriodWindow, depths: dict[str, int], fields: Mapping[str, object]) -> dict[str, int]:
    """`field_depth` for a result: fields that have a value but rest on fewer periods than `window` reports.

    `depths` maps a field to the number of periods it was computed over; `fields` holds the values
    about to be reported (a None field is not marked: nothing to weigh).
    """
    return {n: d for n, d in depths.items() if fields[n] is not None and d < window.periods}


def _span(annual: pd.DataFrame, *windows: PeriodWindow) -> PeriodWindow:
    """The window from the earliest start among `windows` (ignoring empty ones) to the latest period of `annual`.

    Same convention as `BalanceSheet` and `FundamentalTrend`: from the oldest row any field used
    to the latest period. An empty `annual` gives the empty window.
    """
    if annual.empty:
        return period_window(annual)
    last = annual["period_end"].iloc[-1]
    starts = [pd.Timestamp(w.first_period_end) for w in windows if w.periods and w.first_period_end]
    first = min(starts, default=last)
    return period_window(
        cast(pd.DataFrame, annual[(annual["period_end"] >= first) & (annual["period_end"] <= last)])
    )


def _col(frame: pd.DataFrame, name: str) -> np.ndarray:
    """A column as a float64 array."""
    return frame[name].to_numpy(float)


def _scale(frame: pd.DataFrame) -> np.ndarray:
    """Revenue per row as the ratio guard's scale; 0 (guard off, only `den > 0` needed) where revenue is missing."""
    return frame["revenue"].fillna(0.0).to_numpy(float) if len(frame) else np.array([])


def _excluded(den_name: str, den: np.ndarray, scale: np.ndarray) -> str:
    """Why periods were left out of a ratio, `den_name` being its denominator; "" if none were.

    Negative denominators (real information: negative equity, negative invested capital) are
    counted apart from ones that are zero or below `MIN_DENOMINATOR_SHARE` of revenue, which are
    only too small to give a meaningful ratio. Mirrors the test in `guarded_ratio`.
    """
    negative = den < 0
    small = ~negative & ((den == 0) | (den < MIN_DENOMINATOR_SHARE * np.abs(scale)))
    parts = []
    if negative.any():
        parts.append(f"{int(negative.sum())} with {den_name} negative (lowest {den.min():g})")
    if small.any():
        parts.append(f"{int(small.sum())} with {den_name} zero or below 1% of revenue")
    return f"of {len(den)} periods excluded: " + "; ".join(parts) if parts else ""


def _fcf(frame: pd.DataFrame) -> np.ndarray:
    """Free cash flow per row, `operating_cash_flow - capex` (design/finance/fundamentals.md, Fundamentals pinned conventions); `nan` where either is missing."""
    return _col(frame, "operating_cash_flow") - _col(frame, "capex")


def _ratio_on(row: pd.DataFrame, num: str, den: str, guard: bool = False) -> float:
    """`num / den` on a single-row frame via `safe_ratio`; `nan` when `row` is empty or `den <= 0`.

    With `guard` a `den` below 1% of the row's revenue is `nan` too (`guarded_ratio`).
    """
    if not len(row):
        return float("nan")
    if guard:
        return float(guarded_ratio(_col(row, num), _col(row, den), _scale(row))[0])
    return float(safe_ratio(_col(row, num), _col(row, den))[0])


def _latest_point(
    annual: pd.DataFrame, fields: dict[str, tuple[str, ...]]
) -> tuple[dict[str, pd.DataFrame], dict[str, date], PeriodWindow]:
    """Per field, its `latest_complete` row; plus `field_periods` for the older ones and the window.

    `fields` maps a result field to the columns it needs. The window spans from the oldest row
    used (or the latest period if none qualified) to the latest period.
    """
    rows = {name: latest_complete(annual, *cols) for name, cols in fields.items()}
    if annual.empty:
        return rows, {}, period_window(annual)
    last_end = annual["period_end"].iloc[-1]
    used = [r["period_end"].iloc[0] for r in rows.values() if len(r)]
    oldest = min(used, default=last_end)
    stale = {n: r["period_end"].iloc[0].date() for n, r in rows.items() if len(r) and r["period_end"].iloc[0] < last_end}
    return rows, stale, period_window(cast(pd.DataFrame, annual[annual["period_end"] >= oldest]))


class AnnualFundamentals(TransformNode):
    """The annual periods of the `fundamentals` frame known on the run's reference day.

    Attributes:
        max_periods: most periods kept (the latest).
    """

    name: ClassVar[str] = "annual_fundamentals"
    memoize: ClassVar[bool] = False  # see module docstring
    inputs: ClassVar[dict[str, str]] = {"fundamentals": "fundamentals"}
    output: ClassVar = AnnualFundamentalsSchema
    code_deps: ClassVar = (
        annual_periods,
        known_on,
        reference_day,
        _split_events,
        _to_latest_split_basis,
        split_factor,
    )
    max_periods: int = MAX_ANNUAL_PERIODS

    def run(self, ctx: NodeContext, fundamentals: pd.DataFrame) -> pd.DataFrame:
        """Return the `AnnualFundamentalsSchema` frame as known on `reference_day(ctx)`."""
        return annual_periods(fundamentals, reference_day(ctx), self.max_periods)


class Profitability(CalcNode):
    """ROE, operating margin and earnings stability across the window.

    The reported window is the widest of the ROE, margin and net-income period sets.
    """

    name: ClassVar[str] = "profitability"
    version: ClassVar[str] = "2"
    memoize: ClassVar[bool] = False  # see module docstring
    inputs: ClassVar[dict[str, str]] = {"annual": "annual_fundamentals"}
    output: ClassVar = ProfitabilityResult
    code_deps: ClassVar = (
        guarded_ratio,
        safe_ratio,
        mean_std,
        coefficient_of_variation,
        opt,
        _thin,
        _scale,
        _excluded,
        *_WINDOW_DEPS,
    )

    def run(self, ctx: NodeContext, annual: pd.DataFrame) -> ProfitabilityResult:
        """Compute the profitability fields over `annual`."""
        roe_rows, roe_win = values(annual, "net_income", "common_equity")
        mgn_rows, mgn_win = values(annual, "operating_income", "revenue")
        ni_rows, ni_win = values(annual, "net_income")
        roe = guarded_ratio(_col(roe_rows, "net_income"), _col(roe_rows, "common_equity"), _scale(roe_rows))
        roe_note = _excluded("common_equity", _col(roe_rows, "common_equity"), _scale(roe_rows))
        roe = roe[~np.isnan(roe)]  # non-positive or near-zero equity periods have no ROE
        margin = safe_ratio(_col(mgn_rows, "operating_income"), _col(mgn_rows, "revenue"))
        margin = margin[~np.isnan(margin)]
        roe_mean, roe_std = mean_std(roe)
        mgn_mean, mgn_std = mean_std(margin)
        net_income = _col(ni_rows, "net_income")
        window = _widest(roe_win, mgn_win, ni_win)
        fields: dict[str, float | int | None] = {
            "roe_mean": opt(roe_mean),
            "roe_min": float(roe.min()) if roe.size else None,
            "roe_std": opt(roe_std),
            "op_margin_mean": opt(mgn_mean),
            "op_margin_std": opt(mgn_std),
            "net_income_cv": opt(coefficient_of_variation(net_income)) if net_income.size else None,
            "loss_years": int((net_income < 0).sum()) if net_income.size else None,
        }
        depths = {
            **dict.fromkeys(("roe_mean", "roe_min", "roe_std"), int(roe.size)),
            **dict.fromkeys(("op_margin_mean", "op_margin_std"), int(margin.size)),
            **dict.fromkeys(("net_income_cv", "loss_years"), int(net_income.size)),
        }
        return ProfitabilityResult(
            **window.model_dump(exclude={"field_depth", "field_notes"}),
            field_depth=_thin(window, depths, fields),
            field_notes=dict.fromkeys(("roe_mean", "roe_min", "roe_std"), roe_note) if roe_note else {},
            roe_mean=fields["roe_mean"],
            roe_min=fields["roe_min"],
            roe_std=fields["roe_std"],
            op_margin_mean=fields["op_margin_mean"],
            op_margin_std=fields["op_margin_std"],
            net_income_cv=fields["net_income_cv"],
            loss_years=cast(int | None, fields["loss_years"]),
        )


class BalanceSheet(CalcNode):
    """Leverage and coverage at the latest period, each field falling back to an older one if needed.

    Each field comes from the newest of the last `MAX_STALE_PERIODS + 1` periods holding all of
    its inputs (one row per field, so a ratio never mixes periods); a field from an older period
    is listed in `field_periods`. The window spans from the oldest row used to the latest period,
    as in `FundamentalTrend`.
    """

    name: ClassVar[str] = "balance_sheet"
    version: ClassVar[str] = "2"
    memoize: ClassVar[bool] = False  # see module docstring
    inputs: ClassVar[dict[str, str]] = {"annual": "annual_fundamentals"}
    output: ClassVar = BalanceSheetResult
    code_deps: ClassVar = (
        safe_ratio,
        guarded_ratio,
        _ratio_on,
        _scale,
        _latest_point,
        latest_complete,
        opt,
        *_WINDOW_DEPS,
    )

    def run(self, ctx: NodeContext, annual: pd.DataFrame) -> BalanceSheetResult:
        """Compute debt-to-equity, interest cover and net debt from their newest complete periods."""
        rows, stale, window = _latest_point(
            annual,
            {
                "debt_to_equity": ("total_debt", "common_equity"),
                "interest_cover": ("operating_income", "interest_expense"),
                "net_debt": ("total_debt", "cash"),
            },
        )
        debt = rows["net_debt"]
        debt_to_equity = opt(_ratio_on(rows["debt_to_equity"], "total_debt", "common_equity", guard=True))
        notes = {}
        equity_row = rows["debt_to_equity"]
        if len(equity_row) and debt_to_equity is None:
            equity = float(_col(equity_row, "common_equity")[0])
            notes["debt_to_equity"] = (
                f"common_equity negative ({equity:g}): ratio not meaningful"
                if equity < 0
                else "common_equity zero or below 1% of revenue: ratio not meaningful"
            )
        return BalanceSheetResult(
            **window.model_dump(exclude={"field_periods", "field_notes"}),
            field_notes=notes,
            debt_to_equity=debt_to_equity,
            interest_cover=opt(
                _ratio_on(rows["interest_cover"], "operating_income", "interest_expense")
            ),
            net_debt=float(_col(debt, "total_debt")[0] - _col(debt, "cash")[0]) if len(debt) else None,
            field_periods=stale,
        )


_OUTSTANDING_NOTE = "basis: shares_outstanding (period-end count); shares_diluted not reported"


def _share_basis(annual: pd.DataFrame) -> tuple[pd.DataFrame, PeriodWindow, str, str]:
    """Rows, window, column and note for the share-count trend: one basis for the whole window.

    `shares_diluted` when it has 2 or more periods (no note: the default); otherwise
    `shares_outstanding` over its own periods, with the note saying so. Never mixes the two columns.
    """
    rows, win = values(annual, "shares_diluted")
    if len(rows) >= 2:
        return rows, win, "shares_diluted", ""
    out_rows, out_win = values(annual, "shares_outstanding")
    if len(out_rows) >= 2:
        return out_rows, out_win, "shares_outstanding", _OUTSTANDING_NOTE
    return rows, win, "shares_diluted", ""


class CashGeneration(CalcNode):
    """Owner earnings and FCF at the latest period, FCF conversion and share-count trend over the window.

    Owner earnings and FCF each fall back to the newest of the last `MAX_STALE_PERIODS + 1`
    periods holding all their inputs and are listed in `field_periods` when older. The reported
    window spans from the oldest row any field used (FCF conversion, share count, owner earnings,
    FCF) to the latest period, like `BalanceSheet`.

    `share_count_cagr` rests on one share basis per window: `shares_diluted` when it has 2 or more
    periods, else `shares_outstanding` over its own periods, with the basis stated in `field_notes`
    (design/finance/fundamentals.md, Share-count trend). `quality_value` reads it; there is no separate
    dilution component.
    """

    name: ClassVar[str] = "cash_generation"
    version: ClassVar[str] = "3"
    memoize: ClassVar[bool] = False  # see module docstring
    inputs: ClassVar[dict[str, str]] = {"annual": "annual_fundamentals"}
    output: ClassVar = CashGenerationResult
    code_deps: ClassVar = (
        owner_earnings,
        normalised_owner_earnings,
        guarded_sum_ratio,
        _scale,
        cagr,
        _fcf,
        years_between,
        split_factor,
        _latest_point,
        latest_complete,
        _span,
        _share_basis,
        opt,
        *_WINDOW_DEPS,
    )

    def run(self, ctx: NodeContext, annual: pd.DataFrame) -> CashGenerationResult:
        """Compute the cash-generation fields over `annual`."""
        rows, stale, latest_win = _latest_point(
            annual, {"owner_earnings": _OE_COLUMNS, "fcf": ("operating_cash_flow", "capex")}
        )
        fcf_rows = rows["fcf"]
        conv_rows, conv_win = values(annual, "operating_cash_flow", "capex", "net_income")
        share_rows, share_win, share_col, share_note = _share_basis(annual)
        oe, _, oe_note = normalised_owner_earnings(annual)
        fcf = opt(float(_fcf(fcf_rows)[0])) if len(fcf_rows) else None
        conversion = (
            guarded_sum_ratio(_fcf(conv_rows), _col(conv_rows, "net_income"), _scale(conv_rows))
            if len(conv_rows)
            else float("nan")
        )
        share_cagr = float("nan")
        if len(share_rows) >= 2:
            ends = share_rows["period_end"]
            years = years_between(ends.iloc[0], ends.iloc[-1])
            shares = _col(share_rows, share_col)
            # a split-sized step between neighbours is a mixed split basis, not dilution: no CAGR
            if not any(split_factor(float(b / a), SPLIT_STEP_TOLERANCE) for a, b in pairwise(shares)):
                share_cagr = cagr(float(shares[0]), float(shares[-1]), years)
        window = _span(annual, conv_win, share_win, latest_win)
        # safeguard: list only fields older than the reported window's end (drops nothing now)
        older = {n: d for n, d in stale.items() if window.last_period_end and d < window.last_period_end}
        notes: dict[str, str] = (
            {"fcf_conversion": "summed net_income is non-positive or below 1% of summed revenue: ratio not meaningful"}
            if len(conv_rows) and np.isnan(conversion)
            else {}
        )
        if oe_note:
            notes["owner_earnings"] = oe_note
        if share_note and len(share_rows) >= 2:
            notes["share_count_cagr"] = share_note
        return CashGenerationResult(
            **window.model_dump(exclude={"field_periods", "field_notes"}),
            field_notes=notes,
            owner_earnings=oe,
            fcf=fcf,
            fcf_conversion=opt(conversion),
            share_count_cagr=opt(share_cagr),
            field_periods=older,
        )


def _base_years_back(annual: pd.DataFrame, years: int = _TREND_YEARS) -> int | None:
    """Position of the earlier period closest to `years` (default three, the trend base) before the latest, or None if none within 6 months."""
    if len(annual) < 2:
        return None
    ends = annual["period_end"]
    target = ends.iloc[-1] - pd.DateOffset(years=years)
    gaps = (ends.iloc[:-1] - target).abs()
    best = int(gaps.to_numpy().argmin())
    return best if gaps.iloc[best].days <= _BASE_TOLERANCE_DAYS else None


class FundamentalTrend(CalcNode):
    """Year-on-year and 3-year growth and margin change, measured on actual period dates.

    The "1y" fields compare the latest period with the one before and are None when their
    `period_end`s are more than 18 months apart (a provider gap or fiscal-year change), so a
    missing year never silently stretches the span. `revenue_cagr_3y` compares the latest
    period with the period whose `period_end` is closest to three years earlier (within 6
    months; else None) and compounds over the actual years between the two `period_end`s,
    the same span helper (`years_between`) `share_count_cagr` uses. The window is the periods
    from the earliest one used to the latest.
    """

    name: ClassVar[str] = "fundamental_trend"
    memoize: ClassVar[bool] = False  # see module docstring
    inputs: ClassVar[dict[str, str]] = {"annual": "annual_fundamentals"}
    output: ClassVar = FundamentalTrendResult
    code_deps: ClassVar = (growth, cagr, safe_ratio, _fcf, years_between, _base_years_back, opt, *_WINDOW_DEPS)

    def run(self, ctx: NodeContext, annual: pd.DataFrame) -> FundamentalTrendResult:
        """Compute growth fields from the latest period against the previous one and the one ~3 years back."""
        prev = len(annual) - 2 if len(annual) >= 2 else None
        base3 = _base_years_back(annual)
        earliest = min((i for i in (prev, base3) if i is not None), default=len(annual) - 1)
        revenue = _series(annual, "revenue")
        fcf = _fcf(annual) if len(annual) else np.array([])
        one_year = {"annual": annual, "base": prev, "max_years": _MAX_STEP_YEARS}
        return FundamentalTrendResult(
            **period_window(annual.iloc[max(earliest, 0) :]).model_dump(),
            revenue_growth_1y=_change(series=revenue, fn=lambda a, b, y: growth(a, b), **one_year),
            revenue_cagr_3y=_change(annual, revenue, base3, cagr),
            op_margin_change_1y=_change(
                series=_margin(annual), fn=lambda a, b, y: b - a, **one_year
            ),
            eps_growth_1y=_change(series=_eps(annual), fn=lambda a, b, y: growth(a, b), **one_year),
            fcf_growth_1y=_change(series=fcf, fn=lambda a, b, y: growth(a, b), **one_year),
        )


def _ratio_stats(
    num: np.ndarray, den: np.ndarray, scale: np.ndarray | None = None
) -> tuple[float | None, float | None, float | None, int]:
    """Mean, min, sample std (ddof=1, >= 3 periods) and count of `num / den` over periods with `den > 0`; stats None where empty.

    With `scale` (revenue) a `den` below 1% of it also drops the period (`guarded_ratio`).
    """
    ratio = safe_ratio(num, den) if scale is None else guarded_ratio(num, den, scale)
    ratio = ratio[~np.isnan(ratio)]
    mean, std = mean_std(ratio)
    return opt(mean), float(ratio.min()) if ratio.size else None, opt(std), int(ratio.size)


def _incremental(rows: pd.DataFrame, capital: np.ndarray) -> float | None:
    """Incremental ROIC of the latest row against its ~5y base (else ~3y); None without a base or capital growth."""
    for years in (_LONG_BASE_YEARS, _TREND_YEARS):
        base = _base_years_back(rows, years)
        if base is not None:
            op = _col(rows, "operating_income")
            return opt(incremental_return(op[base], op[-1], capital[base], capital[-1]))
    return None


class CapitalReturns(CalcNode):
    """Pre-tax returns on invested capital and the other measurable signatures of a durable advantage.

    ROIC is operating income over invested capital (debt + equity - cash) per period; periods with
    invested capital <= 0 are skipped, as `Profitability` skips non-positive equity. Incremental
    ROIC compares the latest period with the one closest to five years back (within 6 months,
    else the one closest to three years back); None when neither exists, the base's invested capital is not positive, or capital grew by less
    than `MIN_INCREMENTAL_CAPITAL_SHARE` of its starting level.
    Banks and insurers lack operating income and get None. The reported window is the widest of
    the fields' period sets, as in `Profitability`; a field computed over fewer periods is listed
    in `field_depth`. See documentation/design/finance/fundamentals.md.
    """

    name: ClassVar[str] = "capital_returns"
    version: ClassVar[str] = "2"
    memoize: ClassVar[bool] = False  # see module docstring
    inputs: ClassVar[dict[str, str]] = {"annual": "annual_fundamentals"}
    output: ClassVar = CapitalReturnsResult
    code_deps: ClassVar = (
        safe_ratio,
        guarded_ratio,
        _scale,
        _excluded,
        mean_std,
        invested_capital,
        incremental_return,
        _base_years_back,
        _incremental,
        _ratio_stats,
        _thin,
        opt,
        *_WINDOW_DEPS,
    )

    def run(self, ctx: NodeContext, annual: pd.DataFrame) -> CapitalReturnsResult:
        """Compute the capital-returns fields over `annual`."""
        cap_rows, cap_win = values(
            annual, "operating_income", "total_debt", "total_equity", "cash"
        )
        mgn_rows, mgn_win = values(annual, "operating_income", "revenue")
        rev_rows, rev_win = values(annual, "capex", "revenue")
        da_rows, da_win = values(annual, "capex", "depreciation_amortization")
        capital = invested_capital(
            _col(cap_rows, "total_debt"), _col(cap_rows, "total_equity"), _col(cap_rows, "cash")
        )
        roic_mean, roic_min, roic_std, roic_n = _ratio_stats(
            _col(cap_rows, "operating_income"), capital, _scale(cap_rows)
        )
        _, margin_min, _, margin_n = _ratio_stats(_col(mgn_rows, "operating_income"), _col(mgn_rows, "revenue"))
        capex_rev, _, _, rev_n = _ratio_stats(_col(rev_rows, "capex"), _col(rev_rows, "revenue"))
        capex_da, _, _, da_n = _ratio_stats(
            _col(da_rows, "capex"), _col(da_rows, "depreciation_amortization"), _scale(da_rows)
        )
        window = _widest(cap_win, mgn_win, rev_win, da_win)
        roic_note = _excluded("invested_capital", capital, _scale(cap_rows))
        notes = {
            **dict.fromkeys(("roic_pretax_mean", "roic_pretax_min", "roic_pretax_std"), roic_note),
            "capex_to_da_mean": _excluded(
                "depreciation_amortization", _col(da_rows, "depreciation_amortization"), _scale(da_rows)
            ),
        }
        fields: dict[str, float | None] = {
            "roic_pretax_mean": roic_mean,
            "roic_pretax_min": roic_min,
            "roic_pretax_std": roic_std,
            "incremental_roic_pretax": _incremental(cap_rows, capital),
            "op_margin_min": margin_min,
            "capex_to_revenue_mean": capex_rev,
            "capex_to_da_mean": capex_da,
        }
        depths = {  # incremental ROIC is two end points by design, so it is not marked
            **dict.fromkeys(("roic_pretax_mean", "roic_pretax_min", "roic_pretax_std"), roic_n),
            "op_margin_min": margin_n,
            "capex_to_revenue_mean": rev_n,
            "capex_to_da_mean": da_n,
        }
        return CapitalReturnsResult(
            **window.model_dump(exclude={"field_periods", "field_depth", "field_notes"}),
            field_depth=_thin(window, depths, fields),
            field_notes={n: t for n, t in notes.items() if t},
            roic_pretax_mean=fields["roic_pretax_mean"],
            roic_pretax_min=fields["roic_pretax_min"],
            roic_pretax_std=fields["roic_pretax_std"],
            incremental_roic_pretax=fields["incremental_roic_pretax"],
            op_margin_min=fields["op_margin_min"],
            capex_to_revenue_mean=fields["capex_to_revenue_mean"],
            capex_to_da_mean=fields["capex_to_da_mean"],
        )


def _series(annual: pd.DataFrame, column: str) -> np.ndarray:
    """`column` per period as a float array, `nan` for missing periods (positions stay aligned)."""
    return annual[column].to_numpy(float)


def _margin(annual: pd.DataFrame) -> np.ndarray:
    """Operating margin per period, `nan` where an input is missing or revenue <= 0."""
    return _paired(annual, "operating_income", "revenue", safe_ratio)


def _eps(annual: pd.DataFrame) -> np.ndarray:
    """EPS (`net_income / shares_diluted`) per period; `nan` where an input is missing."""
    return _paired(annual, "net_income", "shares_diluted", safe_ratio)


def _paired(
    annual: pd.DataFrame, num: str, den: str, fn: Callable[[np.ndarray, np.ndarray], np.ndarray]
) -> np.ndarray:
    """Apply the kernel `fn(num, den)` on periods with both present; `nan` elsewhere."""
    out = np.full(len(annual), np.nan)
    ok = annual[num].notna().to_numpy() & annual[den].notna().to_numpy()
    if ok.any():
        out[ok] = fn(
            _col(cast(pd.DataFrame, annual[ok]), num), _col(cast(pd.DataFrame, annual[ok]), den)
        )
    return out


def _change(
    annual: pd.DataFrame,
    series: np.ndarray,
    base: int | None,
    fn: Callable[[float, float, float], float],
    max_years: float | None = None,
) -> float | None:
    """`fn(value at base, latest value, years between their period_ends)`.

    None when there is no base period, either value is missing, or the span exceeds `max_years`.
    """
    if base is None:
        return None
    ends = annual["period_end"]
    years = years_between(ends.iloc[base], ends.iloc[-1])
    prev, cur = series[base], series[-1]
    if (max_years is not None and years > max_years) or np.isnan(prev) or np.isnan(cur):
        return None
    return opt(fn(float(prev), float(cur), years))
