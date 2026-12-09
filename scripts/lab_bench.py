"""Speed benchmark of the signal lab's `evaluate_panel` on synthetic panels.

Budget (documentation/research/library-evaluation-signal-lab.md, section 5): on a 30-year daily
panel with monthly formation, 5 signals x 4 horizons x (market + sector) ranking, 3,000 symbols
finish in under 33 s and 3 GB peak RSS, 500 symbols in under 15 s. Exits 1 when over budget.
Not a suite test: timing tests are flaky and 33 s is too long for every run.

    uv run python scripts/lab_bench.py [--symbols 500 --symbols 3000] [--years 30] [--band 0.5]

--band EXIT_PCT adds a holding band (LabSpec.band) so its extra kernels count against the same budget.
"""

import argparse
import resource
import sys
import time
from datetime import date

from alpha_nodes.evaluation.models import LabSpec
from alpha_nodes.evaluation.run import StageTimer, evaluate_panel
from alpha_nodes.evaluation.synthetic import synthetic_panel

SIGNALS = ["mom_12_1", "mom_6_1", "rev_1m", "vol_252", "pct_above_ma_200"]
BUDGETS = {500: 15.0, 3000: 33.0}  # symbols -> seconds for evaluate_panel; 3000 re-baselined 2026-12-09 (TASK-160): main median 28.55 s of 3 runs + 15 %
RSS_BUDGET_GB = 3.0


def _peak_rss_gb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024**3 if sys.platform == "darwin" else 1024**2)  # bytes on macOS, KiB on Linux


def _spec(band: float | None) -> LabSpec:
    return LabSpec.model_validate(
        {
            "markets": [
                {"name": "SYN", "calendar_mic": "XNYS", "symbols": ["x"], "cost": {"buy_bps": 10, "sell_bps": 10}}
            ],
            "signals": SIGNALS,
            "horizons": [1, 3, 6, 12],
            "history_start": date(1995, 1, 1),
            "formation_start": date(1995, 1, 1),
            "band": None if band is None else {"exit_pct": band},
        }
    )


def run(symbols: int, years: int, band: float | None = None) -> bool:
    """Benchmark one size; print per-stage seconds and peak RSS; True when within budget."""
    spec = _spec(band)
    t0 = time.perf_counter()
    panel = synthetic_panel(symbols, years, seed=0, drift_dispersion=0.3)
    build = time.perf_counter() - t0
    timer = StageTimer()
    t0 = time.perf_counter()
    rows, profiles = evaluate_panel(spec, spec.markets[0], panel, timer)
    total = time.perf_counter() - t0
    rss = _peak_rss_gb()
    label = "no band" if band is None else f"band exit {band}"
    print(f"{symbols} symbols x {years} years, {panel.tr.shape[0]} bars, {len(panel.formation)} formations, {label}")
    print(f"  panel build (not budgeted): {build:6.2f} s")
    for t in timer.timings:
        print(f"  {t.stage:<14}: {t.seconds:6.2f} s")
    budget = BUDGETS.get(symbols)
    print(f"  evaluate_panel: {total:6.2f} s ({len(rows)} rows, {len(profiles)} profiles)  peak RSS {rss:.2f} GB")
    ok = (budget is None or total < budget) and rss < RSS_BUDGET_GB
    if budget is not None:
        print(f"  budget {budget:.0f} s / {RSS_BUDGET_GB:.0f} GB: {'OK' if ok else 'OVER BUDGET'}")
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--symbols", type=int, action="append", help="panel size (repeatable); default 500 and 3000")
    parser.add_argument("--years", type=int, default=30)
    parser.add_argument("--band", type=float, default=None, help="exit percentile of a holding band (default: none)")
    args = parser.parse_args()
    results = [run(n, args.years, args.band) for n in args.symbols or [500, 3000]]
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
