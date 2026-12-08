# pyright: reportMissingImports=false, reportAttributeAccessIssue=false, reportCallIssue=false, reportArgumentType=false
"""M9.1 speed benchmark: is our own numpy/pandas lab fast enough at market scale?

    uv run python spikes/m9-signal-lab/bench.py all            # four configs, each in its own process
    uv run python spikes/m9-signal-lab/bench.py one 3000 monthly   # one config: tickers, rebalance
    uv run --with ml4t-diagnostic==<ver> python spikes/m9-signal-lab/bench.py ml4t 500   # its equivalent

Synthetic panel: random-walk total-return index, 30 years of daily bars, staggered listings and
delistings, 11 sectors. 5 signals (12-1 and 6-1 momentum, 1-month reversal, 63-day volatility,
price vs 200-bar mean), 4 horizons (1, 3, 6, 12 months), each ranked market-wide and within sector.
Stages are timed one by one; peak memory is the process's max RSS. The panel is built by a separate
process and loaded from `.spike_state/`, so the peak excludes the generator's temporaries.
"""

import resource
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import lab
import numpy as np
import pandas as pd

BARS_PER_MONTH, YEARS, N_SECTORS = 21, 30, 11
HORIZONS = (1, 3, 6, 12)  # months
SIGNALS = ("mom_12_1", "mom_6_1", "reversal_1m", "vol_63", "ma_200")
stages: dict[str, float] = {}


@contextmanager
def stage(name: str):
    t0 = time.perf_counter()
    yield
    stages[name] = stages.get(name, 0.0) + time.perf_counter() - t0


def make_panel(n: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """(T x n total-return index with NaN outside each ticker's life, sector id per ticker)."""
    rng = np.random.default_rng(seed)
    t = YEARS * 252
    ret = rng.normal(0.0003, 0.02, size=(t, n))
    level = np.exp(np.cumsum(ret, axis=0))
    start = (rng.random(n) < 0.5) * rng.integers(0, t - 600, n)  # half listed late
    end = np.where(rng.random(n) < 0.2, rng.integers(600, t, n), t)  # a fifth delist
    end = np.maximum(end, start + 400)
    rows = np.arange(t)[:, None]
    level[(rows < start) | (rows >= end)] = np.nan
    return level, rng.integers(0, N_SECTORS, n)


def load_panel(n: int) -> tuple[np.ndarray, np.ndarray]:
    """The synthetic panel, built once by a child process and cached as .npy (keeps build temporaries out of max RSS)."""
    path = Path(__file__).parent / ".spike_state" / f"bench_panel_{n}.npz"
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        subprocess.run([sys.executable, __file__, "make", str(n), str(path)], check=True)
    with np.load(path) as z:
        return z["level"], z["sector"]


def formation_rows(t: int, rebal: str) -> np.ndarray:
    """Row positions of formation dates: every 21st bar (monthly) or every bar (daily)."""
    step = BARS_PER_MONTH if rebal == "monthly" else 1
    return np.arange(252, t - 252 * 1 - 1, step)


def signal_frame(name: str, level: np.ndarray, filled: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """One signal at the formation rows (the vectorised form of the kernels' windows)."""
    m = BARS_PER_MONTH
    if name == "mom_12_1":
        return level[rows - m] / level[rows - 252] - 1
    if name == "mom_6_1":
        return level[rows - m] / level[rows - 126] - 1
    if name == "reversal_1m":
        return -(level[rows] / level[rows - m] - 1)
    if name == "vol_63":
        lr = np.diff(np.log(filled), axis=0, prepend=np.nan)
        s1, s2 = np.nancumsum(lr, axis=0), np.nancumsum(lr**2, axis=0)
        mean = (s1[rows] - s1[rows - 63]) / 63
        return -np.sqrt(np.maximum((s2[rows] - s2[rows - 63]) / 63 - mean**2, 0)) * np.where(
            np.isnan(level[rows - 63]) | np.isnan(level[rows]), np.nan, 1
        )
    if name == "ma_200":
        c = np.cumsum(filled, axis=0)
        return level[rows] / ((c[rows] - c[rows - 200]) / 200) - 1
    raise ValueError(name)


def peer_percentile(sig: pd.DataFrame, sector: np.ndarray) -> pd.DataFrame:
    """Per-date percentile rank within each sector (the peer-rank kernel's job)."""
    out = pd.DataFrame(np.nan, index=sig.index, columns=sig.columns)
    for s in range(N_SECTORS):
        cols = np.flatnonzero(sector == s)
        out.iloc[:, cols] = sig.iloc[:, cols].rank(axis=1, pct=True).to_numpy()
    return out


def top_turnover(pct: pd.DataFrame) -> float:
    """Mean share of the top quartile that is new since the previous formation date."""
    top = (pct >= 0.75).to_numpy()
    new = top[1:] & ~top[:-1]
    return float((new.sum(axis=1) / np.maximum(top[1:].sum(axis=1), 1)).mean())


def run_one(n: int, rebal: str) -> dict:
    with stage("0 load panel (not counted)"):
        level, sector = load_panel(n)
    t = level.shape[0]
    rows = formation_rows(t, rebal)
    idx = pd.RangeIndex(len(rows))
    with stage("1 total return + 5 signals"):
        filled = np.where(np.isnan(level), 1.0, level)
        sigs = {s: pd.DataFrame(signal_frame(s, level, filled, rows), index=idx) for s in SIGNALS}
    with stage("2 forward returns (4 horizons)"):
        step = BARS_PER_MONTH
        fwd = {h: pd.DataFrame(_fwd(level, rows, h * step), index=idx) for h in HORIZONS}
    ics, spreads, turns = {}, {}, {}
    ranked: dict[str, pd.DataFrame] = {}
    for s in SIGNALS:
        with stage("3 per-date rank (market + sector)"):
            ranked[s + "/market"] = sigs[s].rank(axis=1, pct=True)
            ranked[s + "/sector"] = peer_percentile(sigs[s], sector)
        with stage("7 turnover (top quartile)"):
            for mode in ("market", "sector"):
                turns[(s, mode)] = top_turnover(ranked[f"{s}/{mode}"])
        for mode in ("market", "sector"):
            for h in HORIZONS:
                with stage("4 rank IC"):
                    ics[(s, mode, h)] = lab.rank_ic(ranked[f"{s}/{mode}"], fwd[h])
                with stage("6 quartile spreads"):
                    spreads[(s, mode, h)] = lab.quartile_spread(ranked[f"{s}/{mode}"], fwd[h])
    with stage("5 Newey-West t (IC and spread)"):
        step_bars = 1 if rebal == "daily" else BARS_PER_MONTH
        for (s, mode, h), ic in ics.items():
            lag = lab.nw_lag(ic.notna().sum(), max(h * BARS_PER_MONTH // step_bars, 1))
            lab.newey_west_t(ic, lag)
            lab.newey_west_t(spreads[(s, mode, h)], lag)
    stages.pop("0 load panel (not counted)")
    peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        1024 * 1024 if sys.platform == "darwin" else 1024
    )
    return {
        "tickers": n,
        "rebalance": rebal,
        "dates": len(rows),
        "total_s": sum(stages.values()),
        "peak_mb": peak_mb,
        "stages": dict(sorted(stages.items())),
    }


def _fwd(level: np.ndarray, rows: np.ndarray, bars: int) -> np.ndarray:
    nxt = np.where(rows + bars < level.shape[0], rows + bars, -1)
    out = level[np.clip(nxt, 0, None)] / level[rows] - 1
    out[nxt < 0] = np.nan
    return out


def show(r: dict) -> None:
    print(
        f"\n{r['tickers']} tickers x {YEARS}y daily, {r['rebalance']} formation ({r['dates']} dates): {r['total_s']:.1f} s, peak {r['peak_mb']:.0f} MB"
    )
    for k, v in r["stages"].items():
        print(f"  {k:<36}{v:8.2f} s  {v / r['total_s'] * 100:5.1f}%")


def run_ml4t(n: int) -> dict:
    """ML4T Diagnostic's equivalent on the same synthetic panel, monthly formation, market-wide only.

    `analyze_signal` has no sector option, so the sector-peer variant is not timed. Long-format pandas
    input (date, asset, factor / price); periods are rows, i.e. months on a month-end price panel.
    """
    from ml4t.diagnostic.metrics import compute_ic_hac_stats
    from ml4t.diagnostic.signal import analyze_signal

    level, _ = load_panel(n)
    rows = formation_rows(level.shape[0], "monthly")
    dates = pd.bdate_range("1995-01-02", periods=len(rows))
    px = level[rows]
    prices = pd.DataFrame(
        {
            "date": np.repeat(dates, n),
            "asset": np.tile(np.arange(n), len(rows)),
            "price": px.ravel(),
        }
    ).dropna()
    filled = np.where(np.isnan(level), 1.0, level)
    for sname in SIGNALS:
        with stage("ml4t analyze_signal (4 horizons) + HAC"):
            f = signal_frame(sname, level, filled, rows)
            factor = pd.DataFrame(
                {
                    "date": np.repeat(dates, n),
                    "asset": np.tile(np.arange(n), len(rows)),
                    "factor": f.ravel(),
                }
            ).dropna()
            res = analyze_signal(factor, prices, periods=HORIZONS, quantiles=4, filter_zscore=None)
            for h in HORIZONS:
                compute_ic_hac_stats(pd.Series(np.asarray(res.ic_series[f"{h}D"])), label_horizon=h)
    peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        1024 * 1024 if sys.platform == "darwin" else 1024
    )
    return {
        "tickers": n,
        "rebalance": "monthly (ml4t)",
        "dates": len(rows),
        "total_s": sum(stages.values()),
        "peak_mb": peak_mb,
        "stages": dict(stages),
    }


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd == "make":
        level, sector = make_panel(int(sys.argv[2]))
        np.savez(sys.argv[3], level=level, sector=sector)
    elif cmd == "one":
        show(run_one(int(sys.argv[2]), sys.argv[3]))
    elif cmd == "ml4t":
        show(run_ml4t(int(sys.argv[2])))
    elif cmd == "all":
        for n, rebal in ((500, "monthly"), (3000, "monthly"), (500, "daily"), (3000, "daily")):
            subprocess.run([sys.executable, __file__, "one", str(n), rebal], check=True)


if __name__ == "__main__":
    main()
