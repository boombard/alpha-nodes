# pyright: reportMissingImports=false, reportAttributeAccessIssue=false, reportCallIssue=false, reportArgumentType=false
"""Spike signal-lab pieces: panel loader, 12-1 signal, forward returns, rank IC, quartile spread, Newey-West.

Throwaway; the leading option per component is "write our own on numpy/scipy" except the HAC
t-stat, which is our own numpy Newey-West (`newey_west_t`); statsmodels HAC is only the cross-check
(run with `uv run --with statsmodels==0.15.0`).
"""

import numpy as np
import pandas as pd
from alpha_nodes.conventions import BARS_PER_MONTH, BARS_PER_YEAR
from alpha_nodes.kernels.returns import skip_return
from alpha_nodes.series import total_return
from fetch import INTERVAL, open_store
from lensgraph.sources.models import DateInterval
from universe import TICKERS

FIRST, LAST = "1995-01", "2008-12"  # formation months


def load_tr_panel() -> pd.DataFrame:
    """Total-return index per ticker (columns), daily rows, from the spike store (read-only, offline)."""
    store = open_store(read_only=True, offline=True)
    cols = {}
    for t in TICKERS:
        sl = store.query("prices", t, DateInterval(start=INTERVAL.start, end=INTERVAL.end))
        if sl.empty:
            continue
        tr = total_return(sl.frame)
        cols[t] = pd.Series(tr["tr_index"].to_numpy(), index=pd.DatetimeIndex(tr["date"]))
    return pd.DataFrame(cols).sort_index()


def month_ends(panel: pd.DataFrame) -> pd.DatetimeIndex:
    """Last panel date of each calendar month."""
    return panel.index.to_series().groupby(panel.index.to_period("M")).max().pipe(pd.DatetimeIndex)


def momentum_12_1(panel: pd.DataFrame, dates: pd.DatetimeIndex) -> pd.DataFrame:
    """`skip_return(tr_index up to date, 252, 21)` per ticker and formation date (NaN: short history or no bar)."""
    out = pd.DataFrame(np.nan, index=dates, columns=panel.columns)
    for t in panel.columns:
        s = panel[t].dropna()
        for d in dates:
            x = s.loc[:d]
            if (
                len(x) and (d - x.index[-1]).days <= 5
            ):  # require a bar within 5 days of the formation date
                out.at[d, t] = skip_return(x.to_numpy(), BARS_PER_YEAR, BARS_PER_MONTH)
    return out


def forward_returns(panel: pd.DataFrame, dates: pd.DatetimeIndex, h: int) -> pd.DataFrame:
    """Total return from each formation date to the one `h` month-ends later (NaN if either bar is missing)."""
    level = panel.reindex(dates, method="ffill", tolerance=pd.Timedelta(days=5))
    return level.shift(-h) / level - 1.0


def rank_ic(signal: pd.DataFrame, fwd: pd.DataFrame, min_n: int = 20) -> pd.Series:
    """Per-date Spearman rank IC, vectorised as the Pearson correlation of cross-sectional ranks."""
    ok = signal.notna() & fwd.notna()
    s, f = signal.where(ok), fwd.where(ok)
    rs, rf = s.rank(axis=1), f.rank(axis=1)
    rs, rf = rs.sub(rs.mean(axis=1), axis=0), rf.sub(rf.mean(axis=1), axis=0)
    ic = (rs * rf).sum(axis=1) / np.sqrt((rs**2).sum(axis=1) * (rf**2).sum(axis=1))
    return ic.where(ok.sum(axis=1) >= min_n)


def quartile_spread(signal: pd.DataFrame, fwd: pd.DataFrame, min_n: int = 20) -> pd.Series:
    """Per-date equal-weight mean forward return of the top signal quartile minus the bottom quartile."""
    out = {}
    for d in signal.index:
        ok = signal.loc[d].notna() & fwd.loc[d].notna()
        if ok.sum() < min_n:
            out[d] = np.nan
            continue
        s, f = signal.loc[d][ok], fwd.loc[d][ok]
        q = pd.qcut(s.rank(method="first"), 4, labels=False)
        out[d] = f[q == 3].mean() - f[q == 0].mean()
    return pd.Series(out)


def nw_lag(n: int, h: int = 1) -> int:
    """Newey-West lag: floor(4 (n/100)^(2/9)), at least h-1 (an h-step overlap is MA(h-1)), within [1, n//2]."""
    return max(1, min(max(int(4 * (n / 100) ** (2 / 9)), h - 1), n // 2))


def newey_west_t(x: pd.Series, lags: int) -> tuple[float, float]:
    """(mean, t-stat of the mean): Bartlett Newey-West in numpy, no small-sample correction (the headline path)."""
    u = x.dropna().to_numpy()
    n = len(u)
    d = u - u.mean()
    s = d @ d / n
    for k in range(1, lags + 1):
        s += 2 * (1 - k / (lags + 1)) * (d[k:] @ d[:-k]) / n
    return float(u.mean()), float(u.mean() / np.sqrt(s / n))


def newey_west_t_statsmodels(x: pd.Series, lags: int) -> float:
    """The same t-stat via statsmodels HAC on a constant (the cross-check)."""
    import statsmodels.api as sm

    x = x.dropna()
    res = sm.OLS(x.to_numpy(), np.ones(len(x))).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    return float(res.tvalues[0])


def naive_t(x: pd.Series) -> float:
    """Plain one-sample t-stat of the mean."""
    x = x.dropna()
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))))


def formation_window(dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Month-ends in FIRST..LAST."""
    p = dates.to_period("M")
    return dates[(p >= pd.Period(FIRST)) & (p <= pd.Period(LAST))]
