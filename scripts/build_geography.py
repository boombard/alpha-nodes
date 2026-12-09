"""One-off regenerator for the geography reference data (TASK-84).

Downloads three public sources and writes the committed CSVs in
`packages/alpha_nodes/src/alpha_nodes/reference/`: `countries.csv` (UN M49), `mics.csv`
(ISO 10383, active MICs) and `eu.csv` (EU member states). `country_overrides.csv` is
hand-maintained and is not touched. This is the only network use sanctioned for the geography
reference; tests never run it. See documentation/design/finance/README.md, Geography.

Usage: `uv run python scripts/build_geography.py`
"""

import csv
import html
import io
import re
import urllib.request
from datetime import date
from pathlib import Path

M49_URL = "https://unstats.un.org/unsd/methodology/m49/overview/"
MIC_URL = "https://www.iso20022.org/sites/default/files/ISO10383_MIC/ISO10383_MIC.csv"
EU_URL = "https://european-union.europa.eu/principles-countries-history/eu-countries_en"
EU_PAGES = 2
REFERENCE_DIR = (
    Path(__file__).resolve().parents[1] / "packages/alpha_nodes/src/alpha_nodes/reference"
)

# The EU site's display names that differ from the M49 English names.
EU_NAME_ALIASES = {"the Netherlands": "Netherlands (Kingdom of the)"}


def fetch(url: str) -> bytes:
    """Download `url` and return the body."""
    with urllib.request.urlopen(url, timeout=60) as resp:
        return resp.read()


def parse_m49(page: str) -> list[dict[str, str]]:
    """Extract the English M49 table: one row per country with UN region and sub-region."""
    table = page[page.index('id = "downloadTableEN"') :]
    table = table[: table.index("</table>")]
    out = []
    for row in re.findall(r"<tr>(.*?)</tr>", table[table.index("<tbody>") :], re.DOTALL):
        cells = [
            html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
            for c in re.findall(r"<td>(.*?)</td>", row, re.DOTALL)
        ]
        if len(cells) < 12 or not cells[10]:
            continue
        out.append(
            {
                "code": cells[10],
                "alpha3": cells[11],
                "name": cells[8],
                "un_region": cells[3],
                "un_subregion": cells[5],
                "un_intermediate_region": cells[7],
            }
        )
    return sorted(out, key=lambda r: r["code"])


def parse_mics(raw: bytes) -> list[dict[str, str]]:
    """Keep MIC, operating MIC, country and market name for the ACTIVE ISO 10383 rows."""
    reader = csv.DictReader(io.StringIO(raw.decode("latin-1")))
    out = [
        {
            "mic": r["MIC"],
            "operating_mic": r["OPERATING MIC"],
            "country": r["ISO COUNTRY CODE (ISO 3166)"],
            "name": r["MARKET NAME-INSTITUTION DESCRIPTION"],
        }
        for r in reader
        if r["STATUS"] == "ACTIVE"
    ]
    return sorted(out, key=lambda r: r["mic"])


def parse_eu(pages: list[str], countries: list[dict[str, str]]) -> list[dict[str, str]]:
    """EU member names from the member-states listing, mapped to ISO codes via M49 names."""
    by_name = {c["name"]: c["code"] for c in countries}
    names: list[str] = [n for p in pages for n in re.findall(r'alt="Flag of ([^"]+)"', p)]
    codes = [by_name[EU_NAME_ALIASES.get(n) or n] for n in names]
    if len(codes) != 27:
        raise SystemExit(f"expected 27 EU members, found {len(codes)}: {names}")
    return [{"code": c} for c in sorted(codes)]


def write_csv(name: str, rows: list[dict[str, str]]) -> None:
    """Write `rows` to the reference directory as `name`, header from the first row."""
    with (REFERENCE_DIR / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


def main() -> None:
    """Fetch all sources and rewrite the committed CSVs."""
    countries = parse_m49(fetch(M49_URL).decode("utf-8"))
    write_csv("countries.csv", countries)
    write_csv("mics.csv", parse_mics(fetch(MIC_URL)))
    pages = [
        fetch(EU_URL if i == 0 else f"{EU_URL}?page={i}").decode("utf-8") for i in range(EU_PAGES)
    ]
    write_csv("eu.csv", parse_eu(pages, countries))
    print(f"retrieved {date.today().isoformat()}")


if __name__ == "__main__":
    main()
