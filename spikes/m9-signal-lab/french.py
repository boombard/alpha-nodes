"""Ken French "6 Portfolios Formed on Size and Momentum (2 x 3)": monthly value-weighted returns.

    uv run python spikes/m9-signal-lab/french.py [--start 1995-01]

Downloads the zip from the Ken French Data Library (network), parses the first monthly table
(average value-weighted returns, published in percent) and writes decimal returns to
`.spike_state/french_size_mom.csv`, the file `run_spike.py --french` reads.
"""

import io
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

URL = (
    "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/6_Portfolios_ME_Prior_12_2_CSV.zip"
)
OUT = Path(__file__).parent / ".spike_state" / "french_size_mom.csv"
MONTH_ROW = re.compile(r"^\s*(\d{6})\s*,(.*)$")
MISSING = (-99.99, -999.0)  # the library's missing-value codes


def parse_first_monthly_table(text: str) -> pd.DataFrame:
    """The first monthly table of a library file as decimal returns, indexed by month-end date."""
    lines = text.replace("\r", "").split("\n")
    header = next(
        i for i, line in enumerate(lines) if line.startswith(",") and MONTH_ROW.match(lines[i + 1])
    )
    rows = []
    for line in lines[header + 1 :]:
        m = MONTH_ROW.match(line)
        if not m:
            break
        rows.append((m.group(1), [float(v) for v in m.group(2).split(",")]))
    columns = [c.strip() for c in lines[header].split(",")[1:]]
    frame = pd.DataFrame([values for _, values in rows], columns=columns)
    frame.index = pd.DatetimeIndex(
        pd.to_datetime([month for month, _ in rows], format="%Y%m") + pd.offsets.MonthEnd(0),
        name="date",
    )
    return (frame.mask(frame.isin(MISSING)) / 100.0).round(6)


def main() -> None:
    start = sys.argv[sys.argv.index("--start") + 1] if "--start" in sys.argv else "1995-01"
    request = urllib.request.Request(URL, headers={"User-Agent": "alpha-nodes-spike"})
    with urllib.request.urlopen(request, timeout=60) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    frame = parse_first_monthly_table(archive.read(archive.namelist()[0]).decode("latin-1"))
    OUT.parent.mkdir(exist_ok=True)
    frame.loc[start:].to_csv(OUT)
    print(
        f"wrote {OUT} ({len(frame.loc[start:])} months, {frame.loc[start:].index[0].date()}..{frame.index[-1].date()})"
    )


if __name__ == "__main__":
    main()
