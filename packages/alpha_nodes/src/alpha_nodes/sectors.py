"""The canonical, provider-neutral sector list.

Finance owns it; every provider maps its own taxonomy onto it in its adapter (yfinance:
`providers/yfinance/profile.py`). Quotas, strata and `exclude_sectors` therefore never change
with the provider. See documentation/design/finance.md, Sector taxonomy.
"""

SECTORS: tuple[str, ...] = (
    "Communication Services",
    "Consumer Discretionary",
    "Consumer Staples",
    "Energy",
    "Financials",
    "Health Care",
    "Industrials",
    "Information Technology",
    "Materials",
    "Real Estate",
    "Utilities",
)
"""The 11 GICS-style sector names; `ProfileSchema.sector` is one of these or null."""
