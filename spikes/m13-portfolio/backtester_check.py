# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Reproduce portfolio (b) (equal-weight top 20 by 12-1 momentum, gross) in an off-the-shelf backtester.

`uv run --with vectorbt==1.2.2 python spikes/m13-portfolio/backtester_check.py vectorbt`
`uv run --with bt==1.4.1 python spikes/m13-portfolio/backtester_check.py bt`
`uv run python spikes/m13-portfolio/backtester_check.py own`  (our loop, the reference)
Prints the wall time, peak RSS and the max relative difference of the daily NAV against our loop, to test
whether the library can express "weights at the close, `exec_delay` sessions after formation" without surprises.
"""

import resource
import sys
import time

import numpy as np
import pandas as pd
from common import SpikeConfig, prepare, run_backtest
from portfolios import make_weight_fn


def targets(prep, cfg) -> pd.DataFrame:
    """Target weights of portfolio (b) at each execution close (NaN rows elsewhere)."""
    fn = make_weight_fn("b", prep, cfg)
    rows = prep.formation_rows
    out = pd.DataFrame(np.nan, index=prep.ret.index, columns=prep.ret.columns)
    for r in rows:
        e = r + cfg.exec_delay
        if e < len(out):
            out.iloc[e] = fn(r, prep.has_history.iloc[r].to_numpy(), np.zeros(out.shape[1]))
    return out


def run_vectorbt(prep, tgt) -> pd.Series:
    """vectorbt `Portfolio.from_orders` with `targetpercent` sizes on one shared cash group."""
    import vectorbt as vbt

    held = tgt.columns[(tgt.fillna(0) > 0).any()]  # vectorbt rejects a close that is ~0 (a name at 3e-17 here)
    pf = vbt.Portfolio.from_orders(
        close=prep.level[held], size=tgt[held], size_type="targetpercent", group_by=True, cash_sharing=True,
        init_cash=1.0, fees=0.0, call_seq="auto", freq="D",
    )
    return pf.value()


def run_bt(prep, tgt) -> pd.Series:
    """bt: `RunOnDate` + `SelectAll` + `WeighTarget` + `Rebalance` on the cleaned level panel."""
    import bt

    dates = tgt.dropna(how="all").index
    strat = bt.Strategy(
        "b", [bt.algos.RunOnDate(*dates), bt.algos.SelectAll(), bt.algos.WeighTarget(tgt.dropna(how="all")), bt.algos.Rebalance()]
    )
    test = bt.Backtest(strat, prep.level, initial_capital=1.0, integer_positions=False, commissions=lambda q, p: 0.0)
    res = bt.run(test)
    return res.prices["b"]


def main() -> None:
    """Run the named library and compare its NAV with ours."""
    which = sys.argv[1]
    cfg = SpikeConfig()
    prep = prepare(cfg)
    own = run_backtest(prep, cfg, make_weight_fn("b", prep, cfg), costs=False).nav
    t0 = time.perf_counter()
    if which == "own":
        nav = own
    else:
        tgt = targets(prep, cfg)
        nav = {"vectorbt": run_vectorbt, "bt": run_bt}[which](prep, tgt)
    secs = time.perf_counter() - t0
    nav = nav.reindex(own.index)
    first = pd.Timestamp(own.index[0])
    ours = own / own.loc[first]
    theirs = nav / nav.loc[first]
    rel = ((theirs / ours) - 1.0).abs()
    print(
        f"{which}: {secs:.2f}s (excl. data prep), peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.0f} MB, "
        f"NAV rebased at {first.date()}: final ours {ours.iloc[-1]:.6f} theirs {theirs.iloc[-1]:.6f}, max|rel diff| {rel.max():.2e}"
    )


if __name__ == "__main__":
    main()
