"""Run one spike portfolio (a, b, c or d) and write its metrics and NAV under `.spike_state/`.

`uv run --with skfolio==1.15.13 python spikes/m13-portfolio/run_backtest.py c [--risk-aversion X] [--tag T]`
One process per portfolio, so the peak RSS reported is that portfolio's alone.
"""

import argparse
import resource
import sys
import time

from common import STATE, SpikeConfig, prepare, run_backtest, summarise
from portfolios import make_weight_fn, patch_scipy_cholesky


def main() -> None:
    """Backtest one portfolio net and gross and save `result_<tag>.json` and `nav_<tag>.parquet`."""
    ap = argparse.ArgumentParser()
    ap.add_argument("portfolio", choices=["a", "b", "c", "d", "e"])
    ap.add_argument("--risk-aversion", type=float, default=SpikeConfig().risk_aversion)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--no-patch", action="store_true", help="skip the scipy #26388 workaround (the buggy default here)")
    args = ap.parse_args()
    if not args.no_patch:
        patch_scipy_cholesky()
    cfg = SpikeConfig(risk_aversion=args.risk_aversion, max_turnover=0.25 if args.portfolio == "e" else None)
    tag = args.tag or args.portfolio
    t0 = time.perf_counter()
    prep = prepare(cfg)
    fn = make_weight_fn(args.portfolio, prep, cfg)
    fee = args.portfolio != "a"  # the benchmark is an index: bps costs only, no flat fee on ~240 trades
    net = run_backtest(prep, cfg, fn, costs=True, flat_fee=fee)
    gross = run_backtest(prep, cfg, fn, costs=False)  # weights come from the cache: no second solve
    seconds = time.perf_counter() - t0
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6  # bytes on macOS
    m = summarise(tag, net, gross).model_copy(update={"seconds": seconds, "peak_rss_mb": rss})
    STATE.mkdir(exist_ok=True)
    (STATE / f"result_{tag}.json").write_text(m.model_dump_json(indent=1))
    net.nav.to_frame().to_parquet(STATE / f"nav_{tag}.parquet")
    print(
        f"window {prep.formation_rows and prep.ret.index[prep.formation_rows[0]].date()} .. "
        f"{prep.ret.index[prep.formation_rows[-1]].date()}, {len(prep.formation_rows)} formations, "
        f"{prep.glitches} glitch returns zeroed, {prep.dropped_rows} junk index rows dropped",
        file=sys.stderr,
    )
    print(m.model_dump_json(indent=1))


if __name__ == "__main__":
    main()
