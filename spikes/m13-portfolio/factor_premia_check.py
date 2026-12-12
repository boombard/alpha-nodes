"""How well are factor premia known? Check for research/factor-regression.md, section 3 (betas x premia as mu).

Throwaway research code. Downloads the Ken French Europe 5-factor and momentum monthly files and the Northumbria UK
monthly factor file into a temporary directory (never into the repo) and prints, per factor, the annualised mean,
volatility, t-statistic and the half-width of a 95 % interval for the annual premium over the full sample and over the
last 10 years. mu = beta x premium, so a premium's standard error multiplies the beta spread across names.

Run: uv run python spikes/m13-portfolio/factor_premia_check.py   (network)
"""

# pyright: reportArgumentType=false
# (pandas stubs; throwaway script)

import io
import tempfile
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

FRENCH = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/{}_CSV.zip"
NORTHUMBRIA = "https://northumbria-cdn.azureedge.net/-/media/documents/responsible-business-dataset-2024/monthlyfactors_062025.zip"


def fetch_zip_text(url: str, suffix: str) -> str:
    """Download a zip, extract it to a temporary directory and return the text of its first file with `suffix`."""
    raw = urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(io.BytesIO(raw)) as z:
        z.extractall(tmp)
        return next(Path(tmp).glob(f"*{suffix}")).read_text()


def french_monthly(name: str) -> pd.DataFrame:
    """The monthly block of a French CSV as decimals, indexed by month-end."""
    rows, header = [], None
    for line in fetch_zip_text(FRENCH.format(name), ".csv").splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts[0]) == 6 and parts[0].isdigit():
            rows.append(parts)
        elif rows:
            break
        elif len(parts) > 1 and parts[0] == "":
            header = parts[1:]
    df = pd.DataFrame(rows).set_index(0).astype(float)
    df = df.set_axis(header, axis=1)
    df.index = pd.PeriodIndex(df.index.astype(int).astype(str), freq="M").to_timestamp("M")
    return df / 100.0


def northumbria_monthly() -> pd.DataFrame:
    """The Northumbria UK monthly factors (July 1980 to June 2025) as decimals."""
    df = pd.read_csv(io.StringIO(fetch_zip_text(NORTHUMBRIA, ".csv")))
    df.index = pd.PeriodIndex(df.pop("month").str.replace("m", "-"), freq="M").to_timestamp("M")
    return df


def report(label: str, df: pd.DataFrame, last_years: int = 10) -> None:
    """Annualised mean, volatility, t-stat and 95 % half-width for each column, full sample and last years."""
    for tag, part in (("full", df), (f"last {last_years}y", df.iloc[-12 * last_years :])):
        n = len(part)
        print(f"\n{label}, {tag}: {part.index[0]:%Y-%m} to {part.index[-1]:%Y-%m}, {n} months")
        print(
            f"  {'factor':8} {'mean %/yr':>10} {'vol %/yr':>9} {'t':>6} {'95% half-width %/yr':>20}"
        )
        for c in part.columns:
            x = part[c].dropna()
            mean, sd = x.mean() * 12, x.std() * np.sqrt(12)
            se = sd / np.sqrt(len(x) / 12)
            print(f"  {c:8} {100 * mean:10.2f} {100 * sd:9.2f} {mean / se:6.2f} {196 * se:20.2f}")


if __name__ == "__main__":
    eu5 = french_monthly("Europe_5_Factors").join(french_monthly("Europe_Mom_Factor"), how="inner")
    eu5 = eu5.drop(columns="RF")
    report("French Europe (5 factors + momentum)", eu5)
    uk = northumbria_monthly()
    report("Northumbria UK", uk[["rmrf", "smb", "hml", "cma", "rmw"]])
