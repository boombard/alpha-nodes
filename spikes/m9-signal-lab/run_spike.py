# pyright: reportMissingImports=false, reportAttributeAccessIssue=false, reportCallIssue=false, reportArgumentType=false
"""M9.1 spike: US large-cap 12-1 momentum 1995-01..2008-12, with the two cross-checks.

    uv run --with statsmodels==0.15.0 python spikes/m9-signal-lab/run_spike.py \
        [--french spikes/m9-signal-lab/.spike_state/french_size_mom.csv]

Prints a plain-text report (also saved to .spike_state/spike_report.txt).
"""

import sys
from pathlib import Path

import lab
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

STATE = Path(__file__).parent / ".spike_state"
lines: list[str] = []


def say(msg: str = "") -> None:
    print(msg)
    lines.append(msg)


def main() -> None:
    panel = lab.load_tr_panel()
    all_dates = lab.month_ends(panel)
    dates = lab.formation_window(all_dates)
    # compute signal over all month-ends then restrict, so the 252-bar lookback uses pre-1995 bars
    sig = lab.momentum_12_1(panel, dates)
    f1, f3 = (
        lab.forward_returns(panel, all_dates, 1).loc[dates],
        lab.forward_returns(panel, all_dates, 3).loc[dates],
    )
    n = sig.notna().sum(axis=1)
    say(
        f"panel: {panel.shape[1]} tickers, {len(dates)} formation months {dates[0].date()}..{dates[-1].date()}"
    )
    say(
        f"names ranked per month: min {n.min()}, median {int(n.median())}, max {n.max()}  (survivorship-biased: current members only)"
    )

    lags1 = lab.nw_lag(len(dates), 1)
    lags3 = lab.nw_lag(len(dates), 3)
    # ---- 1-month horizon
    ic1 = lab.rank_ic(sig, f1)
    sp1 = lab.quartile_spread(sig, f1)
    m, t_nw = lab.newey_west_t(ic1, lags1)
    say(
        f"\n[1m] rank IC: mean {m:.4f}  t_naive {lab.naive_t(ic1):.2f}  t_NW(lag {lags1}) {t_nw:.2f}  (T={ic1.notna().sum()})"
    )
    m, t_nw = lab.newey_west_t(sp1, lags1)
    say(
        f"[1m] top-minus-bottom quartile spread/month: mean {m * 100:.3f}%  t_naive {lab.naive_t(sp1):.2f}  t_NW(lag {lags1}) {t_nw:.2f}"
    )

    # ---- 3-month horizon (monthly formation, overlapping returns)
    ic3 = lab.rank_ic(sig, f3)
    sp3 = lab.quartile_spread(sig, f3)
    say(
        f"\n[3m, overlapping] rank IC: mean {ic3.mean():.4f}  t_naive {lab.naive_t(ic3):.2f}  t_NW(lag {lags3}) {lab.newey_west_t(ic3, lags3)[1]:.2f}"
    )
    say(
        f"[3m, overlapping] quartile spread per 3m: mean {sp3.mean() * 100:.3f}%  t_naive {lab.naive_t(sp3):.2f}  t_NW(lag {lags3}) {lab.newey_west_t(sp3, lags3)[1]:.2f}"
    )
    say(
        "sensitivity of the 3m IC t_NW to lag: "
        + ", ".join(f"L={k}: {lab.newey_west_t(ic3, k)[1]:.2f}" for k in (2, 3, 4, 6, 8))
    )

    # ---- cross-check (a): scipy.stats.spearmanr per date vs the vectorised kernel
    sc = pd.Series(
        {
            d: spearmanr(sig.loc[d][ok], f1.loc[d][ok])[0]
            for d in dates
            if (ok := sig.loc[d].notna() & f1.loc[d].notna()).sum() >= 20
        }
    )
    diff = (ic1.dropna() - sc).abs().max()
    say(
        f"\n[check a] max |IC_kernel - spearmanr| over {len(sc)} dates = {diff:.2e} (target < 1e-9)"
    )
    say(
        f"[check a] NW t numpy (headline) vs statsmodels: {lab.newey_west_t(ic1, lags1)[1]:.10f} vs {lab.newey_west_t_statsmodels(ic1, lags1):.10f}"
    )
    try:  # optional third implementation: alphalens-reloaded (run with --with alphalens-reloaded==0.5.1)
        import alphalens.performance as ap
        import alphalens.utils as au

        px = panel.reindex(all_dates, method="ffill", tolerance=pd.Timedelta(days=5))
        px.index = px.index.tz_localize("UTC")
        fac = sig.stack().rename("factor")
        fac.index = fac.index.set_levels(fac.index.levels[0].tz_localize("UTC"), level=0)
        fd = au.get_clean_factor_and_forward_returns(
            fac, px, quantiles=4, periods=(1,), max_loss=1.0, filter_zscore=None
        )
        aic = ap.factor_information_coefficient(fd).iloc[:, 0]
        aic.index = aic.index.tz_localize(None)
        both = pd.concat([ic1, aic], axis=1).dropna()
        say(
            f"[check a] alphalens IC vs kernel on {len(both)} dates: max abs diff {(both.iloc[:, 0] - both.iloc[:, 1]).abs().max():.2e}; alphalens naive t {lab.naive_t(aic):.2f}"
        )
    except Exception as exc:  # noqa: BLE001
        say(f"[check a] alphalens comparison skipped: {type(exc).__name__}: {str(exc)[:100]}")

    try:  # optional fourth implementation: ml4t-diagnostic (run with --with ml4t-diagnostic==0.2.1)
        from ml4t.diagnostic.metrics import compute_ic_hac_stats

        for name, series, h, lg in (("1m IC", ic1, 1, lags1), ("3m IC", ic3, 3, lags3)):
            ours = lab.newey_west_t(series, lg)[1]
            off = compute_ic_hac_stats(series, maxlags=lg, use_correction=False)["t_stat"]
            on = compute_ic_hac_stats(series, maxlags=lg, use_correction=True)["t_stat"]
            auto = compute_ic_hac_stats(series, label_horizon=h)
            n = int(series.notna().sum())
            say(
                f"[check a] ml4t {name}: ours {ours:.6f} | ml4t use_correction=False {off:.6f} (diff {abs(ours - off):.1e}) "
                f"| True {on:.6f} (ratio to ours {on / ours:.5f}, sqrt((n-1)/n) = {((n - 1) / n) ** 0.5:.5f}) "
                f"| auto lag with label_horizon={h}: {auto['effective_lags']} -> t {auto['t_stat']:.4f}"
            )
    except Exception as exc:  # noqa: BLE001
        say(f"[check a] ml4t comparison skipped: {type(exc).__name__}: {str(exc)[:100]}")

    # ---- cross-check (b): Ken French Big High minus Big Low
    args = sys.argv[1:]
    if "--french" in args:
        fr = pd.read_csv(args[args.index("--french") + 1], index_col=0)
        fr.index = pd.PeriodIndex(fr.index.astype(str), freq="M")
        cols = {c.upper(): c for c in fr.columns}
        hi = next(c for u, c in cols.items() if u.startswith("BIG") and "HI" in u)
        lo = next(c for u, c in cols.items() if u.startswith("BIG") and "LO" in u)
        ff = (fr[hi] - fr[lo]).rename("french")
        ours = sp1.copy()
        ours.index = (
            ours.index.to_period("M") + 1
        )  # formation month-end t earns the return of month t+1
        j = pd.concat([ours.rename("ours"), ff], axis=1).dropna()
        say(
            f"\n[check b] French {hi!r} minus {lo!r} vs our quartile spread, return months {j.index[0]}..{j.index[-1]} (n={len(j)})"
        )
        say(
            f"  mean/month: ours {j.ours.mean() * 100:.3f}%  French {j.french.mean() * 100:.3f}%   sign: ours {np.sign(j.ours.mean()):+.0f}, French {np.sign(j.french.mean()):+.0f}"
        )
        say(
            f"  t_NW(lag {lags1}): ours {lab.newey_west_t(j.ours, lags1)[1]:.2f}  French {lab.newey_west_t(j.french, lags1)[1]:.2f}"
        )
        say(f"  correlation of the monthly series: {j.ours.corr(j.french):.3f}")
        say(
            "  sub-period means (ours/French %): "
            + "; ".join(
                f"{a}-{b}: {j.ours[str(a) : str(b)].mean() * 100:.2f}/{j.french[str(a) : str(b)].mean() * 100:.2f}"
                for a, b in ((1995, 1999), (2000, 2002), (2003, 2007), (2008, 2009))
            )
        )
    (STATE / "spike_report.txt").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
