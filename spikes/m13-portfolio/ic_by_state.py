"""Momentum IC by market state (expected-returns.md section 7, correction 2026-12-12; throwaway research code).

Per formation date: the equal-weight market's trailing 126-session realised volatility (annualised) and its trailing
504-session return; the rank IC of 12-1 momentum with next-month returns is then averaged within terciles of each
state variable (terciles over the whole sample: a mild look-ahead, descriptive only). GB panel as in the spike.

Run: uv run python spikes/m13-portfolio/ic_by_state.py
"""
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import MONTH, SpikeConfig, momentum, prepare


def main() -> None:
    cfg = SpikeConfig()
    prep = prepare(cfg)
    ret = prep.ret.to_numpy()
    lv = prep.level.to_numpy()
    rows = []
    for r in prep.formation_rows:
        if r + MONTH >= lv.shape[0] or r < 504:
            continue
        el = prep.has_history.to_numpy()[r] & (np.abs(ret[r - 251 : r + 1]).sum(0) > 0)
        m = ret[r - 125 : r + 1][:, el].mean(1)
        m504 = (1 + ret[r - 503 : r + 1][:, el].mean(1)).prod() - 1
        idx = np.flatnonzero(el)
        fwd = lv[r + MONTH, idx] / lv[r, idx] - 1
        rows.append(
            {
                "mvol": m.std(ddof=1) * math.sqrt(252),
                "m24": m504,
                "ic": spearmanr(momentum(prep, r, cfg)[idx], fwd)[0],
                "mkt_fwd": float(fwd.mean()),
            }
        )
    df = pd.DataFrame(rows)
    print(f"{len(df)} dates; mean IC {df.ic.mean():.4f}")
    for col in ("mvol", "m24"):
        df["bin"] = pd.qcut(df[col], 3, labels=["low", "mid", "high"])
        g = df.groupby("bin", observed=True).agg(ic=("ic", "mean"), n=("ic", "size"), mkt_fwd=("mkt_fwd", "mean"), sd=("ic", "std"))
        g["t_naive"] = g.ic / (g.sd / np.sqrt(g.n))
        print(col, "\n", g.round(4))


if __name__ == "__main__":
    main()
