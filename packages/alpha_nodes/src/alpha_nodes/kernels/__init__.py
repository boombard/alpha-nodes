"""Atomic numpy kernels for finance calculations (bottom calculation layer).

Pure functions on 1-D float64 arrays (the cross-section kernels are the 2-D exception:
`(dates, assets)` panels with NaN = absent): no pandas, dates or nodes. Frame adapters and calc
nodes build on them; see documentation/design/finance.md, Calculation layers.
"""

from alpha_nodes.kernels.cross_section import (
    banded_members,
    bucket_means,
    bucket_of,
    bucket_turnover,
    forward_returns,
    member_mean,
    member_turnover,
    peer_percentile,
    present_mean,
    rank_ic,
)
from alpha_nodes.kernels.fundamentals import (
    cagr,
    capitalised_value,
    coefficient_of_variation,
    growth,
    guarded_ratio,
    guarded_sum_ratio,
    incremental_return,
    invested_capital,
    mean_std,
    median_tail,
    owner_earnings,
    safe_ratio,
    sum_ratio,
)
from alpha_nodes.kernels.inference import naive_t, newey_west_t, nw_lag
from alpha_nodes.kernels.returns import (
    log_returns,
    rolling_skip_return,
    simple_returns,
    skip_return,
    total_return_index,
)
from alpha_nodes.kernels.risk import (
    drawdown,
    drawdown_extent,
    max_drawdown,
    max_drawdown_at,
    realised_volatility,
    rolling_volatility,
)
from alpha_nodes.kernels.rolling import linreg_slope, ma_log_slope, pct_above_ma, rolling_std, sma
from alpha_nodes.kernels.splits import split_factor

__all__ = [
    "banded_members",
    "bucket_means",
    "bucket_of",
    "bucket_turnover",
    "cagr",
    "capitalised_value",
    "coefficient_of_variation",
    "drawdown",
    "drawdown_extent",
    "forward_returns",
    "growth",
    "guarded_ratio",
    "guarded_sum_ratio",
    "incremental_return",
    "invested_capital",
    "linreg_slope",
    "log_returns",
    "ma_log_slope",
    "max_drawdown",
    "max_drawdown_at",
    "mean_std",
    "median_tail",
    "member_mean",
    "member_turnover",
    "naive_t",
    "newey_west_t",
    "nw_lag",
    "owner_earnings",
    "pct_above_ma",
    "peer_percentile",
    "present_mean",
    "rank_ic",
    "realised_volatility",
    "rolling_skip_return",
    "rolling_std",
    "rolling_volatility",
    "safe_ratio",
    "simple_returns",
    "skip_return",
    "sma",
    "split_factor",
    "sum_ratio",
    "total_return_index",
]
