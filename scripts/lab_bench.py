"""Speed benchmark of the signal lab's `evaluate_panel` on synthetic panels.

Budget (documentation/research/library-evaluation-signal-lab.md, section 5): on a 30-year daily
panel with monthly formation, 5 signals x 4 horizons x (market + sector) ranking, 3,000 symbols
finish in under 33 s and 3 GB peak RSS, 500 symbols in under 15 s. Exits 1 when over budget.
Not a suite test: timing tests are flaky and 33 s is too long for every run.

    uv run python scripts/lab_bench.py [--symbols 500 --symbols 3000] [--years 30] [--band 0.5]

--band EXIT_PCT adds a holding band (LabSpec.band) so its extra kernels count against the same budget.
--fundamental adds the six fundamental value signals (TASK-292) and the two profitability signals (TASK-297) over synthetic annual statements (one filing a
year per symbol, 2 % restated later, USD statements on GBP-quoted names) so their step-series path counts too.
The fundamental run has its own budget: 15 s at 500 symbols x 30 years (`FUNDAMENTAL_BUDGETS`); other sizes are timed but not
budgeted, because the 3,000-symbol 33 s budget is the 5-signal figure (13 signals take about 73 s there).
"""

import argparse
import resource
import sys
import time
from datetime import date

import numpy as np
import pandas as pd
from alpha_nodes.datasets import FundamentalsSchema
from alpha_nodes.evaluation.models import LabSpec, PricePanel
from alpha_nodes.evaluation.run import StageTimer, evaluate_panel
from alpha_nodes.evaluation.synthetic import synthetic_panel

SIGNALS = ["mom_12_1", "mom_6_1", "rev_1m", "vol_252", "pct_above_ma_200"]
FUNDAMENTAL = ["earnings_yield", "owner_earnings_yield", "ebit_ev_yield", "book_to_market", "cf_yield", "earnings_yield_5y",
               "gross_profitability", "roic_pretax_mean"]
BUDGETS = {500: 15.0, 3000: 33.0}  # symbols -> seconds for evaluate_panel; 3000 re-baselined 2026-12-09 (TASK-160): main median 28.55 s of 3 runs + 15 %
FUNDAMENTAL_BUDGETS = {500: 15.0}  # --fundamental: 500 symbols x 30 years only (14.0 s measured 2026-12-23, TASK-297); other sizes are timed, not budgeted
RSS_BUDGET_GB = 3.0


def _peak_rss_gb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024**3 if sys.platform == "darwin" else 1024**2)  # bytes on macOS, KiB on Linux


def _with_fundamentals(panel: PricePanel, seed: int = 0) -> PricePanel:
    """Attach synthetic annual statements: per symbol one row a year (filed 15 March after the year end, 2 % re-filed in September)."""
    rng = np.random.default_rng(seed)
    items = [c for c in FundamentalsSchema.to_schema().columns if c not in ("period_type", "period_end", "filed_at", "currency")]
    years = range(panel.tr.index[0].year, panel.tr.index[-1].year + 1)
    frames = {}
    for symbol in panel.tr.columns:
        rows = []
        for year in years:
            base = {"period_type": "annual", "period_end": pd.Timestamp(year, 12, 31), "currency": "USD", "quality": "ok"}
            values = dict(zip(items, np.abs(rng.normal(100.0, 30.0, len(items))), strict=True))
            rows.append({**base, **values, "filed_at": pd.Timestamp(year + 1, 3, 15)})
            if rng.random() < 0.02:
                rows.append({**base, **values, "net_income": values["net_income"] * 1.1, "filed_at": pd.Timestamp(year + 1, 9, 15)})
        frames[symbol] = pd.DataFrame(rows)
    days = pd.bdate_range(panel.tr.index[0] - pd.Timedelta(days=10), panel.tr.index[-1])
    fx = pd.DataFrame({"entity": "GBP", "date": days, "usd_per_unit": 1.25})
    return panel.model_copy(update={"fundamentals": frames, "trading_currency": dict.fromkeys(panel.tr.columns, "GBP"), "fx": fx})


def _spec(band: float | None, fundamental: bool = False) -> LabSpec:
    return LabSpec.model_validate(
        {
            "markets": [
                {"name": "SYN", "calendar_mic": "XNYS", "symbols": ["x"], "cost": {"buy_bps": 10, "sell_bps": 10}}
            ],
            "signals": SIGNALS + (FUNDAMENTAL if fundamental else []),
            "horizons": [1, 3, 6, 12],
            "history_start": date(1995, 1, 1),
            "formation_start": date(1995, 1, 1),
            "band": None if band is None else {"exit_pct": band},
        }
    )


def run(symbols: int, years: int, band: float | None = None, fundamental: bool = False) -> bool:
    """Benchmark one size; print per-stage seconds and peak RSS; True when within budget."""
    spec = _spec(band, fundamental)
    t0 = time.perf_counter()
    panel = synthetic_panel(symbols, years, seed=0, drift_dispersion=0.3)
    if fundamental:
        panel = _with_fundamentals(panel)
    build = time.perf_counter() - t0
    timer = StageTimer()
    t0 = time.perf_counter()
    rows, profiles = evaluate_panel(spec, spec.markets[0], panel, timer)
    total = time.perf_counter() - t0
    rss = _peak_rss_gb()
    label = ("no band" if band is None else f"band exit {band}") + (", fundamental signals" if fundamental else "")
    print(f"{symbols} symbols x {years} years, {panel.tr.shape[0]} bars, {len(panel.formation)} formations, {label}")
    print(f"  panel build (not budgeted): {build:6.2f} s")
    for t in timer.timings:
        print(f"  {t.stage:<14}: {t.seconds:6.2f} s")
    budget = (FUNDAMENTAL_BUDGETS if fundamental else BUDGETS).get(symbols)
    print(f"  evaluate_panel: {total:6.2f} s ({len(rows)} rows, {len(profiles)} profiles)  peak RSS {rss:.2f} GB")
    ok = (budget is None or total < budget) and rss < RSS_BUDGET_GB
    if budget is not None:
        print(f"  budget {budget:.0f} s / {RSS_BUDGET_GB:.0f} GB: {'OK' if ok else 'OVER BUDGET'}")
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--symbols", type=int, action="append", help="panel size (repeatable); default 500 and 3000 (500 and 1000 with --fundamental)")
    parser.add_argument("--years", type=int, default=30)
    parser.add_argument("--band", type=float, default=None, help="exit percentile of a holding band (default: none)")
    parser.add_argument("--fundamental", action="store_true", help="add the eight fundamental signals")
    args = parser.parse_args()
    results = [run(n, args.years, args.band, args.fundamental) for n in args.symbols or ([500, 1000] if args.fundamental else [500, 3000])]
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
