"""Fundamentals kernels: ratios, growth, CAGR, dispersion, guarded ratios, owner earnings, median and mean of recent years, enterprise-value yield, invested capital, incremental return, capitalised value.

Pure numpy on 1-D float64 arrays and plain floats; non-finite input raises `ValueError`
and scalars that cannot be computed return `nan`. Pandas adapters and calc nodes build on
these; see documentation/design/finance/lenses.md, Calculation layers and Fundamentals: pinned
conventions.
"""

import math

import numpy as np

from alpha_nodes.conventions import MIN_INCREMENTAL_CAPITAL_SHARE
from alpha_nodes.kernels._validate import as_series, check_same_length


def _pair(num: np.ndarray, den: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Validate two equal-length finite arrays."""
    num = as_series(num, "num")
    den = as_series(den, "den")
    check_same_length(num, den, "den")
    return num, den


def safe_ratio(num: np.ndarray, den: np.ndarray) -> np.ndarray:
    """Elementwise `num / den`; `nan` where `den <= 0`. Equal lengths required."""
    num, den = _pair(num, den)
    out = np.full(num.shape, np.nan)
    ok = den > 0
    out[ok] = num[ok] / den[ok]
    return out


MIN_DENOMINATOR_SHARE = 0.01  # a denominator below this share of its scale makes a ratio meaningless


def guarded_ratio(
    num: np.ndarray, den: np.ndarray, scale: np.ndarray, min_share: float = MIN_DENOMINATOR_SHARE
) -> np.ndarray:
    """Elementwise `num / den`; `nan` where `den <= 0` or `den < min_share * |scale|`.

    Like `safe_ratio`, plus a near-zero guard: a denominator that is tiny next to `scale` (the
    size of the business, normally revenue) gives 891% ROEs and 2000x P/Es, which are noise.
    A `scale` of 0 turns the near-zero guard off. Equal lengths required.
    """
    num, den = _pair(num, den)
    scale = as_series(scale, "scale")
    check_same_length(num, scale, "scale")
    out = np.full(num.shape, np.nan)
    ok = (den > 0) & (den >= min_share * np.abs(scale))
    out[ok] = num[ok] / den[ok]
    return out


def revenue_scale(revenue: np.ndarray) -> np.ndarray:
    """Revenue as `guarded_ratio`'s scale: missing revenue (`nan`) becomes 0, which turns the near-zero guard off."""
    return np.nan_to_num(np.asarray(revenue, dtype=float), nan=0.0)


def ratio_stats(
    num: np.ndarray, den: np.ndarray, scale: np.ndarray | None = None
) -> tuple[float, float, float, int]:
    """Mean, min, sample std (ddof=1, >= 3 periods) and count of `num / den` over periods with `den > 0`.

    Stats are `nan` where no period qualifies. With `scale` (revenue, see `revenue_scale`) a `den` below
    `MIN_DENOMINATOR_SHARE` of it also drops the period (`guarded_ratio`). Backs `CapitalReturns` and the
    signal lab's `roic_pretax_mean`, so both rank on the same maths.
    """
    ratio = safe_ratio(num, den) if scale is None else guarded_ratio(num, den, scale)
    ratio = ratio[~np.isnan(ratio)]
    mean, std = mean_std(ratio)
    return mean, float(ratio.min()) if ratio.size else float("nan"), std, int(ratio.size)


def growth(prev: float, cur: float) -> float:
    """Relative change `(cur - prev) / |prev|`; `nan` when `prev == 0`.

    The absolute base keeps the sign meaningful when growing out of a loss.
    """
    if prev == 0:
        return float("nan")
    return float((cur - prev) / abs(prev))


def cagr(first: float, last: float, years: float) -> float:
    """Compound annual growth `(last / first) ** (1 / years) - 1`.

    `nan` unless `first > 0`, `last > 0` and `years > 0`.
    """
    if first <= 0 or last <= 0 or years <= 0:
        return float("nan")
    return float((last / first) ** (1.0 / years) - 1.0)


def mean_std(x: np.ndarray, min_n: int = 3) -> tuple[float, float]:
    """Sample mean and standard deviation (ddof=1).

    The mean is `nan` if `x` is empty; the std is `nan` if `len(x) < min_n` (or < 2).
    """
    x = as_series(x, "x")
    if x.size == 0:
        return float("nan"), float("nan")
    mean = float(x.mean())
    if x.size < max(min_n, 2):
        return mean, float("nan")
    return mean, float(x.std(ddof=1))


def coefficient_of_variation(x: np.ndarray, min_n: int = 3) -> float:
    """`std / mean` (ddof=1); `nan` when `mean <= 0` or `len(x) < min_n`."""
    mean, std = mean_std(x, min_n)
    if math.isnan(mean) or math.isnan(std) or mean <= 0:
        return float("nan")
    return std / mean


def owner_earnings(net_income: np.ndarray, dep_amort: np.ndarray, capex: np.ndarray) -> np.ndarray:
    """Owner earnings `net_income + dep_amort - maximum(capex, dep_amort)`: net income less any capex above D&A.

    Maintenance capex is approximated by D&A, floored at actual capex, so underinvestment
    (capex below D&A) never adds to earnings: it is `net_income`, not `net_income + (D&A - capex)`.
    Capex above D&A is deducted. Equal lengths. See documentation/design/finance/fundamentals.md, Valuation.
    """
    net_income, dep_amort = _pair(net_income, dep_amort)
    capex = as_series(capex, "capex")
    check_same_length(net_income, capex, "capex")
    return net_income + dep_amort - np.maximum(capex, dep_amort)


def median_tail(x: np.ndarray, n: int) -> float:
    """Median of the last `n` values of `x` (ordered oldest first); `nan` when `len(x) < n`.

    Normalises a lumpy yearly series (e.g. owner earnings hit by a one-off year).
    """
    x = as_series(x, "x")
    if n <= 0:
        raise ValueError(f"n must be > 0, got {n}")
    if x.size < n:
        return float("nan")
    return float(np.median(x[-n:]))


def mean_tail(x: np.ndarray, n: int) -> float:
    """Mean of the last `n` values of `x` (ordered oldest first); `nan` when `len(x) < n` (no partial mean).

    Smooths a lumpy yearly series for the lab's `earnings_yield_5y`.
    """
    x = as_series(x, "x")
    if n <= 0:
        raise ValueError(f"n must be > 0, got {n}")
    if x.size < n:
        return float("nan")
    return float(np.mean(x[-n:]))


def ev_yield(numerator: np.ndarray, market_cap: np.ndarray, debt: np.ndarray, cash: np.ndarray) -> np.ndarray:
    """Elementwise `numerator / (market_cap + debt - cash)`; `nan` where the enterprise value is `<= 0`.

    A negative numerator is kept (a loss-making firm ranks as most expensive). Equal lengths.
    """
    numerator, market_cap = _pair(numerator, market_cap)
    debt = as_series(debt, "debt")
    cash = as_series(cash, "cash")
    check_same_length(numerator, debt, "debt")
    check_same_length(numerator, cash, "cash")
    return safe_ratio(numerator, market_cap + debt - cash)


def sum_ratio(num: np.ndarray, den: np.ndarray) -> float:
    """`sum(num) / sum(den)`; `nan` when empty or `sum(den) <= 0`. Equal lengths."""
    num, den = _pair(num, den)
    if num.size == 0:
        return float("nan")
    total = float(den.sum())
    if total <= 0:
        return float("nan")
    return float(num.sum()) / total


def guarded_sum_ratio(
    num: np.ndarray, den: np.ndarray, scale: np.ndarray, min_share: float = MIN_DENOMINATOR_SHARE
) -> float:
    """`sum(num) / sum(den)`; `nan` when empty, `sum(den) <= 0` or `sum(den) < min_share * |sum(scale)|`.

    The pooled version of `guarded_ratio`, e.g. FCF conversion over several periods.
    """
    num, den = _pair(num, den)
    scale = as_series(scale, "scale")
    check_same_length(num, scale, "scale")
    if num.size == 0:
        return float("nan")
    total = float(den.sum())
    if total <= 0 or total < min_share * abs(float(scale.sum())):
        return float("nan")
    return float(num.sum()) / total


def capitalised_value(earnings: float, rate: float) -> float:
    """Capitalised value `earnings / rate`; `nan` when `earnings <= 0`.

    Raises `ValueError` when `rate <= 0`.
    """
    if rate <= 0:
        raise ValueError(f"rate must be > 0, got {rate}")
    if earnings <= 0:
        return float("nan")
    return float(earnings / rate)


def invested_capital(
    total_debt: np.ndarray, total_equity: np.ndarray, cash: np.ndarray
) -> np.ndarray:
    """Invested capital per period, `total_debt + total_equity - cash`. Equal lengths.

    May be zero or negative; callers (`safe_ratio`) treat those periods as having no return.
    """
    total_debt, total_equity = _pair(total_debt, total_equity)
    cash = as_series(cash, "cash")
    check_same_length(total_debt, cash, "cash")
    return total_debt + total_equity - cash


def incremental_return(
    op_income_start: float, op_income_end: float, capital_start: float, capital_end: float
) -> float:
    """Return on new capital `(op_end - op_start) / (cap_end - cap_start)`.

    `nan` when `capital_start <= 0` (a share of a non-positive base is meaningless) or the capital
    grew by less than `MIN_INCREMENTAL_CAPITAL_SHARE` of `capital_start` (including no growth): a near-flat denominator makes the ratio meaningless, e.g. buybacks
    offsetting reinvestment. Raises `ValueError` on non-finite input.
    """
    args = (op_income_start, op_income_end, capital_start, capital_end)
    if not all(math.isfinite(a) for a in args):
        raise ValueError(f"inputs must be finite, got {args}")
    change = capital_end - capital_start
    if capital_start <= 0 or change <= 0 or change < MIN_INCREMENTAL_CAPITAL_SHARE * capital_start:
        return float("nan")
    return float((op_income_end - op_income_start) / change)
