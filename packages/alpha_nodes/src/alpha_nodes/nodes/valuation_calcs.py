"""Valuation calc nodes behind the AI lenses (top calculation layer).

`Valuation` values the company on the run's reference day; `ValuationChange` compares that with
the same valuation one year of bars earlier. Both read the raw `prices`, `fundamentals` and `fx`
frames and call the adapter `alpha_nodes.valuation`, so each side sees only the filings known on its
own day (not later restatements, which `annual_fundamentals` would already include). They hold no
maths of their own and declare what they call in `code_deps`; like the other finance calc nodes
they are not memoized (`memoize = False`; see `alpha_nodes.nodes.price_calcs`). Conventions are
pinned in documentation/design/finance/fundamentals.md (Fundamentals: pinned conventions).
"""

from datetime import date
from typing import ClassVar, Self

import pandas as pd
from lensgraph.node import CalcNode, NodeContext
from pydantic import model_validator

from alpha_nodes.conventions import BARS_PER_YEAR
from alpha_nodes.kernels import (
    capitalised_value,
    guarded_ratio,
    median_tail,
    owner_earnings,
    safe_ratio,
)
from alpha_nodes.metrics import PeriodWindow, ValuationChangeResult, ValuationResult
from alpha_nodes.money import fx_factor
from alpha_nodes.reference import reference_day
from alpha_nodes.scalars import opt, ratio
from alpha_nodes.series import bars_back, close_on
from alpha_nodes.statements import (
    annual_periods,
    latest_complete,
    normalised_owner_earnings,
    period_window,
    skipped_periods,
)
from alpha_nodes.valuation import (
    DEFAULT_HURDLE_HIGH,
    DEFAULT_HURDLE_LOW,
    MAX_PERIOD_AGE_MONTHS,
    valuation_on,
)

_VALUATION_DEPS = (
    normalised_owner_earnings,
    median_tail,
    valuation_on,
    close_on,
    annual_periods,
    skipped_periods,
    latest_complete,
    period_window,
    fx_factor,
)
_KERNEL_DEPS = (capitalised_value, guarded_ratio, owner_earnings, safe_ratio, opt, ratio)


SAME_PERIOD_NOTE = "same fiscal period: price move only"


def _pe_period_end(result: ValuationResult) -> date | None:
    """The fiscal period end the P/E in `result` rests on: its stale `field_periods` entry, else the latest period."""
    return result.field_periods.get("pe", result.last_period_end)


class Valuation(CalcNode):
    """Market cap (fx-converted), earnings and owner-earnings yields, P/E and the intrinsic-value band.

    Attributes:
        hurdle_low: yield at the optimistic end of the band (gives `value_high`).
        hurdle_high: yield at the pessimistic end (gives `value_low`); must exceed `hurdle_low`.
        max_period_age_months: earnings-based fields are None, with a reason in `field_notes`, when
            the latest usable period ends more than this many months before the price date.
    """

    name: ClassVar[str] = "valuation"
    version: ClassVar[str] = "2"
    memoize: ClassVar[bool] = False  # see module docstring
    inputs: ClassVar[dict[str, str]] = {"prices": "prices", "fundamentals": "fundamentals", "fx": "fx"}
    output: ClassVar = ValuationResult
    code_deps: ClassVar = (reference_day, *_VALUATION_DEPS, *_KERNEL_DEPS)
    hurdle_low: float = DEFAULT_HURDLE_LOW
    hurdle_high: float = DEFAULT_HURDLE_HIGH
    max_period_age_months: int = MAX_PERIOD_AGE_MONTHS

    @model_validator(mode="after")
    def _check_hurdles(self) -> Self:
        """`0 < hurdle_low < hurdle_high`."""
        if not 0 < self.hurdle_low < self.hurdle_high:
            raise ValueError("hurdles must satisfy 0 < hurdle_low < hurdle_high")
        return self

    def run(
        self, ctx: NodeContext, prices: pd.DataFrame, fundamentals: pd.DataFrame, fx: pd.DataFrame
    ) -> ValuationResult:
        """Value the company on `reference_day(ctx)`."""
        return valuation_on(
            prices,
            fundamentals,
            fx,
            reference_day(ctx),
            self.hurdle_low,
            self.hurdle_high,
            self.max_period_age_months,
        )


class ValuationChange(CalcNode):
    """How P/E and earnings yield moved between `lookback_bars` sessions ago and now.

    `now` is the reference day; `then` is the bar `lookback_bars` before the last bar on or
    before it. Each side uses the periods known on its own day. With too little price history
    the `then` fields and `pe_change` are None. The reported window is the "now" side's.
    When no new filing falls between the two dates both P/Es use the same fiscal period, so
    `pe_change` would be price movement alone: it is None, with a note in `field_notes`, and the
    two P/Es and their `period_end_*` stay. See documentation/design/finance/fundamentals.md, Valuation.

    Attributes:
        lookback_bars: sessions between the two dates (252 = one year).
    """

    name: ClassVar[str] = "valuation_change"
    version: ClassVar[str] = "3"
    memoize: ClassVar[bool] = False  # see module docstring
    inputs: ClassVar[dict[str, str]] = {"prices": "prices", "fundamentals": "fundamentals", "fx": "fx"}
    output: ClassVar = ValuationChangeResult
    code_deps: ClassVar = (reference_day, bars_back, *_VALUATION_DEPS, *_KERNEL_DEPS)
    lookback_bars: int = BARS_PER_YEAR

    def run(
        self, ctx: NodeContext, prices: pd.DataFrame, fundamentals: pd.DataFrame, fx: pd.DataFrame
    ) -> ValuationChangeResult:
        """Value the company now and `lookback_bars` earlier and report the change in P/E."""
        today = reference_day(ctx)
        now = valuation_on(prices, fundamentals, fx, today)
        then_day = bars_back(prices, today, self.lookback_bars)
        then = None if then_day is None else valuation_on(prices, fundamentals, fx, then_day)
        pe_now, pe_then = now.pe, None if then is None else then.pe
        end_now = _pe_period_end(now) if pe_now is not None else None
        end_then = _pe_period_end(then) if then is not None and pe_then is not None else None
        same_period = end_now is not None and end_now == end_then
        change = None if pe_now is None or not pe_then or same_period else pe_now / pe_then - 1  # pe_then > 0 when set
        renamed = {"pe": "pe_now", "earnings_yield": "earnings_yield_now"}  # the "now" side's notes, under this result's names
        notes = {renamed[n]: t for n, t in now.field_notes.items() if n in renamed}
        if same_period:
            notes["pe_change"] = SAME_PERIOD_NOTE
        return ValuationChangeResult(
            **now.model_dump(include=set(PeriodWindow.model_fields) - {"field_notes", "field_periods"}),
            field_notes=notes,
            field_periods={renamed[n]: d for n, d in now.field_periods.items() if n in renamed},
            date_now=now.price_date,
            date_then=then_day,
            period_end_now=end_now,
            period_end_then=end_then,
            pe_now=pe_now,
            pe_then=pe_then,
            pe_change=change,
            earnings_yield_now=now.earnings_yield,
            earnings_yield_then=None if then is None else then.earnings_yield,
        )
