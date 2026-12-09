"""Synthetic price panels for the signal lab's tests and speed benchmark.

Lab code: the app never imports it. A random-walk total-return index with staggered listings
and delistings, so the lab can be exercised at 3,000 symbols x 30 years without a network and
with a known answer (planted persistent winners give 12-1 momentum a positive rank IC).
See documentation/design/finance/evaluation.md, Evaluation, "Signal lab" (speed budget: scripts/lab_bench.py).
"""

from datetime import date

import numpy as np
import pandas as pd

from alpha_nodes.conventions import BARS_PER_YEAR
from alpha_nodes.evaluation.models import PANEL_SCHEMA, PanelCoverage, PricePanel

_END = date(2024, 12, 31)
_ANNUAL_VOL = 0.30
_DELIST_SHARE = 0.1  # delistings per late listing: expected delisted share = this x listing_spread


def synthetic_panel(
    n_symbols: int,
    years: int,
    *,
    seed: int = 0,
    sectors: int = 11,
    drift_dispersion: float = 0.0,
    listing_spread: float = 0.2,
) -> PricePanel:
    """A synthetic wide panel on business days from 1 January of the first year to 2024-12-31.

    Each symbol's log total-return index is a random walk with a constant annual drift drawn
    from `N(0, drift_dispersion)` (above zero it plants persistent winners and losers, so
    momentum has a positive IC) and annual volatility 30%. `listing_spread` is the share of
    symbols that start later than the first date; independently, a tenth as many
    symbols (on average) stop early (delisted), whether or not they listed late. `close` equals `tr` (no dividends). Sectors are `sector_0 .. sector_{n-1}`;
    formation dates are the last business day of each month.
    """
    rng = np.random.default_rng(seed)
    index = pd.bdate_range(date(_END.year - years + 1, 1, 1), _END)
    t = len(index)
    drift = rng.normal(0.0, drift_dispersion, n_symbols) if drift_dispersion > 0 else np.zeros(n_symbols)
    steps = rng.normal(0.0, _ANNUAL_VOL / np.sqrt(BARS_PER_YEAR), (t, n_symbols))
    steps += drift / BARS_PER_YEAR
    levels = 100.0 * np.exp(np.cumsum(steps, axis=0))
    del steps

    late = rng.random(n_symbols) < listing_spread
    start = np.where(late, rng.integers(1, max(t // 2, 2), n_symbols), 0)
    ended = rng.random(n_symbols) < _DELIST_SHARE * listing_spread  # independent of `late`
    end = np.where(ended, rng.integers(t // 2, t, n_symbols), t)
    pos = np.arange(t)[:, None]
    levels[(pos < start) | (pos >= end)] = np.nan

    columns = [f"S{i:05d}" for i in range(n_symbols)]
    tr = pd.DataFrame(levels, index=index, columns=columns)
    PANEL_SCHEMA.validate(tr)
    formation = pd.DatetimeIndex(tr.groupby([index.year, index.month]).tail(1).index)
    return PricePanel(
        market="SYN",
        tr=tr,
        close=tr,
        sectors={c: f"sector_{i % sectors}" for i, c in enumerate(columns)},
        formation=formation,
        coverage=PanelCoverage(
            market="SYN",
            members=n_symbols,
            with_prices=n_symbols,
            exclusions=[],
            late_start=[],
            suspect_bars=0,
            suspect_reasons={},
        ),
    )
