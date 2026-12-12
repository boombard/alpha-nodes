"""Volatility-managed long-only momentum (expected-returns.md section 7 correction; throwaway research code).

Takes the spike's saved NAVs (.spike_state/nav_<tag>.parquet from run_backtest.py) and scales each day's return by
`target / trailing realised volatility` of the portfolio itself (Barroso and Santa-Clara style, window in sessions,
weight capped at 1 (no leverage), the rest in cash at 0 %), using only data before the day. Reports Sharpe (risk-free 0) and maximum
drawdown, unmanaged against managed. No costs are charged for the scaling: it is an upper bound on what an
exposure overlay could add, and with monthly hand trading the scaling is only usable at monthly steps (second table).

Run: uv run python spikes/m13-portfolio/vol_managed_check.py b c
"""
import math
import sys
from pathlib import Path

import pandas as pd

STATE = Path(__file__).resolve().parent / ".spike_state"


def stats(r: pd.Series) -> tuple[float, float, float]:
    """Annualised arithmetic return, volatility and Sharpe of daily returns."""
    ann, vol = r.mean() * 252, r.std(ddof=1) * math.sqrt(252)
    ann, vol = float(ann), float(vol)  # type: ignore[arg-type]
    return ann, vol, ann / vol


def mdd(r: pd.Series) -> float:
    """Maximum drawdown of the compounded series."""
    nav = (1 + r).cumprod()
    return float((nav / nav.cummax() - 1).min())


def managed(r: pd.Series, window: int, cap: float, monthly: bool) -> pd.Series:
    """Daily (or month-start) scaling by target/lagged realised vol; target = the full-sample vol (a mild look-ahead)."""
    sigma = r.rolling(window).std(ddof=1).shift(1)
    scale = (r.std(ddof=1) / sigma).clip(upper=cap)
    if monthly:
        idx = pd.DatetimeIndex(scale.index)
        scale = scale.groupby([idx.year, idx.month]).transform("first")
    return (r * scale).dropna()


def main() -> None:
    for tag in sys.argv[1:]:
        nav = pd.read_parquet(STATE / f"nav_{tag}.parquet").iloc[:, 0]
        r = nav.pct_change().dropna()
        for window in (63, 126):
            for monthly in (False, True):
                m = managed(r, window, 1.0, monthly)
                base = r.loc[m.index]
                b, s = stats(base), stats(m)
                print(
                    f"{tag} window {window} {'monthly' if monthly else 'daily  '}: unmanaged ret {b[0]:.3f} vol {b[1]:.3f} "
                    f"Sharpe {b[2]:.2f} mdd {mdd(base):.3f} | managed ret {s[0]:.3f} vol {s[1]:.3f} Sharpe {s[2]:.2f} mdd {mdd(m):.3f}"
                )


if __name__ == "__main__":
    main()
