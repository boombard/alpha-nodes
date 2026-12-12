"""Feasibility check for research/factor-regression.md, section 5 (residual momentum), no forward returns.

Throwaway research code. The deferral rule of research/signal-lab-candidates.md (section 5) asks for the median per-date
Spearman rank correlation of residual 11-1 momentum with `mom_12_1` on the GB panel, against a real market series, with
a threshold of 0.8. Here the factor series are the Ken French **Europe** monthly factors (this repo has no UK index
stored; Europe includes the UK), fetched into a temporary directory and never stored in the repo:

  A. residuals of a 36-month rolling CAPM (market only) on the French Europe market,
  B. residuals of a 36-month rolling Fama-French 3-factor model (Europe, as Blitz, Huij and Martens 2011),
  C. residuals of the CAPM on the panel's own equal-weight mean (the candidates note's proxy), for comparison.

For each month-end `m` (2000-01 onward, as in the candidates note) the signal is the sum of the 11 monthly residuals
of months m-11 .. m-1 (the 12-1 window, months), divided by the standard deviation of the 36 residuals
(Blitz et al.'s scaling), and the comparison is the raw return over the same 11 months. No forward return is used.

Run: uv run python spikes/m13-portfolio/residual_momentum_check.py   (needs .spike_state/gb_tr.parquet and network)
"""

# pyright: reportArgumentType=false, reportCallIssue=false
# (pandas and scipy stubs are loose with Timestamp and rank arguments; throwaway script)

import io
import tempfile
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
from scipy import stats

STATE = Path(__file__).resolve().parent / ".spike_state"
URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Europe_3_Factors_CSV.zip"
WINDOW, SIGNAL_MONTHS = 36, 11


def french_europe_3() -> pd.DataFrame:
    """Monthly Mkt-RF, SMB, HML, RF as decimals, indexed by month-end (parsed from the French CSV)."""
    raw = urlopen(Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(io.BytesIO(raw)) as z:
        z.extractall(tmp)
        text = next(Path(tmp).glob("*.csv")).read_text()
    rows = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 5 and len(parts[0]) == 6 and parts[0].isdigit():
            rows.append(parts)
        elif rows:
            break  # the annual block follows the monthly one
    df = pd.DataFrame(rows, columns=["ym", "mkt_rf", "smb", "hml", "rf"]).astype(float)
    df.index = pd.PeriodIndex(df.pop("ym").astype(int).astype(str), freq="M").to_timestamp("M")
    return df / 100.0


def monthly_returns() -> pd.DataFrame:
    """Month-end total-return index of the cached GB panel, as monthly simple returns."""
    tr = pd.read_parquet(STATE / "gb_tr.parquet")
    return tr.resample("ME").last().pct_change(fill_method=None)


def rolling_residuals(
    ret: pd.DataFrame, factors: pd.DataFrame, rf: pd.Series, m: int, intercept: bool = True
) -> np.ndarray | None:
    """Residuals of months m-36..m-1 per stock (NaN without a full window). The intercept (alpha) is not part of the residual."""
    idx = slice(m - WINDOW, m)
    y = ret.iloc[idx].sub(rf.iloc[idx], axis=0)
    x = (
        np.column_stack([np.ones(WINDOW), factors.iloc[idx].to_numpy()])
        if intercept
        else factors.iloc[idx].to_numpy()
    )
    ok = y.notna().all(axis=0).to_numpy() & np.isfinite(x).all()
    if not ok.any():
        return None
    out = np.full(y.shape, np.nan)
    coef = np.linalg.lstsq(x, y.to_numpy()[:, ok], rcond=None)[0]
    out[:, ok] = y.to_numpy()[:, ok] - x @ coef
    return out


def main() -> None:
    """Print the median and quartiles of the per-date rank correlation of each residual signal with raw 11-1 return."""
    ret = monthly_returns()
    fr = french_europe_3().reindex(ret.index)
    ew = ret.mean(axis=1)
    rf = pd.Series(fr["rf"])
    models = {
        "A: CAPM, French Europe market": (fr[["mkt_rf"]], True),
        "B: FF3, French Europe": (fr[["mkt_rf", "smb", "hml"]], True),
        "C: CAPM, panel equal-weight mean": ((ew - rf).to_frame("ew"), True),
        "D: as C but no intercept (the candidates note's proxy)": ((ew - rf).to_frame("ew"), False),
    }
    both = pd.concat([(ew - rf).rename("panel_ew"), fr["mkt_rf"]], axis=1).loc["2000-01":].dropna()
    print(
        f"panel equal-weight excess return against French Europe Mkt-RF, {both.index[0]:%Y-%m} to {both.index[-1]:%Y-%m}: "
        f"corr {both['panel_ew'].corr(both['mkt_rf']):.3f}, beta {np.polyfit(both['mkt_rf'], both['panel_ew'], 1)[0]:.3f}"
    )
    start = int(ret.index.searchsorted(pd.Timestamp("2000-01-31")))
    end = min(int(ret.index.searchsorted(pd.Timestamp(str(fr.index.max())))), len(ret) - 1)
    results: dict[str, list[float]] = {k: [] for k in models}
    for m in range(start, end + 1):
        raw = (1 + ret.iloc[m - SIGNAL_MONTHS : m]).prod(axis=0, min_count=SIGNAL_MONTHS) - 1
        for name, (fac, icpt) in models.items():
            if fac.iloc[m - WINDOW : m].isna().any().any() or rf.iloc[m - WINDOW : m].isna().any():
                continue
            res = rolling_residuals(ret, fac, rf, m, icpt)
            if res is None:
                continue
            sig = res[-SIGNAL_MONTHS:].sum(axis=0) / res.std(axis=0, ddof=1)
            both = np.isfinite(sig) & raw.notna().to_numpy()
            if both.sum() >= 40:
                results[name].append(
                    float(
                        np.corrcoef(
                            stats.rankdata(sig[both]), stats.rankdata(raw.to_numpy()[both])
                        )[0, 1]
                    )
                )
    print(
        "GB panel, formation months from 2000-01, signal = scaled sum of 11 residuals; threshold in the note: 0.8"
    )
    for name, vals in results.items():
        q = np.percentile(vals, [25, 50, 75])
        print(
            f"  {name}: n dates {len(vals)}, rank corr with raw 11-1 return, median {q[1]:.3f} (quartiles {q[0]:.3f} to {q[2]:.3f})"
        )


if __name__ == "__main__":
    main()
