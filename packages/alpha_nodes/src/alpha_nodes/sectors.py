"""The canonical, provider-neutral sector list.

Finance owns it; every provider maps its own taxonomy onto it in its adapter (yfinance:
`providers/yfinance/profile.py`). Quotas, strata and `exclude_sectors` therefore never change
with the provider. See documentation/design/finance/README.md, Sector taxonomy.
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

INDUSTRY_BANKS = "Banks"
INDUSTRY_INSURANCE = "Insurance"
INDUSTRY_INVESTMENT_FUNDS = "Investment Funds"

FINANCIAL_INDUSTRIES: tuple[str, ...] = (INDUSTRY_BANKS, INDUSTRY_INSURANCE, INDUSTRY_INVESTMENT_FUNDS)
"""The canonical financial industries: banks, insurers and closed-end or investment funds.

`ProfileSchema.industry` carries exactly these names for such companies (providers map onto them
in their adapters); any other industry keeps the provider's own label. See design/finance/README.md, Sector taxonomy.
"""
