"""The Financials section builder on small frames; see frontend.md, Views (`CompanyView`, financials)."""

from datetime import date

import pandas as pd
import pytest
from alpha_nodes.metrics import CashGenerationResult
from alpha_nodes.statements import AnnualFundamentalsSchema
from alpha_nodes.web.finance.models import SectionStatus
from alpha_nodes.web.finance.statements import financials_section, statement_line_keys

OK = SectionStatus(state="ok")
PERIODS = [date(2022, 12, 31), date(2023, 12, 31), date(2024, 12, 31)]


def annual_frame(**columns: list[float | None]) -> pd.DataFrame:
    """An annual frame over `PERIODS` with the schema's columns; unnamed columns are all null."""
    frame = pd.DataFrame(
        {c: [None] * len(PERIODS) for c in AnnualFundamentalsSchema.to_schema().columns}
    )
    frame["period_type"] = "annual"
    frame["period_end"] = pd.to_datetime(PERIODS)
    frame["currency"] = "USD"
    frame["suspect"] = False
    for name, values in columns.items():
        frame[name] = pd.Series(values, dtype=float)
    return frame


def fetch_frame(**extra: list) -> pd.DataFrame:
    """A `fundamentals` fetch frame with one row per period of `PERIODS`, from provider "yfinance"."""
    return pd.DataFrame(
        {
            "period_end": pd.to_datetime(PERIODS),
            "provider": "yfinance",
            "quality": ["ok"] * len(PERIODS),
            "quality_reasons": [[] for _ in PERIODS],
        }
        | extra
    )


def cash_generation(field_periods: dict[str, date], field_depth: dict[str, int]) -> CashGenerationResult:
    """A cash-generation result over `PERIODS` with the given window fields."""
    return CashGenerationResult(
        periods=3, first_period_end=PERIODS[0], last_period_end=PERIODS[-1], suspect_periods=0,
        currency="USD", owner_earnings=None, fcf=None, fcf_conversion=None, share_count_cagr=None,
        field_periods=field_periods, field_depth=field_depth,
    )  # fmt: skip


def test_statements_pivot_and_scale() -> None:
    annual = annual_frame(
        revenue=[1_500_000_000.0, 2_000_000_000.0, 189_185_000_000.0],
        net_income=[None, 5e6, -2.5e6],
        shares_diluted=[1e9, 1e9, 9.5e8],
    )
    section = financials_section(annual, fetch_frame(), {}, OK, {"FundamentalsSchema.revenue": "revenue"}, None)

    assert section.status == OK
    assert (section.currency, section.scale, section.provider) == ("USD", "millions", "yfinance")
    assert section.periods == PERIODS  # ascending fiscal period ends
    keys = [line.key for line in section.lines]
    assert keys == statement_line_keys()
    assert keys[:3] == ["revenue", "gross_profit", "operating_income"]  # schema column order
    assert not {"period_end", "currency", "suspect", "quality_reasons", "provider"} & set(keys)
    revenue = next(line for line in section.lines if line.key == "revenue")
    assert revenue.values == [1500.0, 2000.0, 189185.0]  # millions
    assert revenue.display == ["USD 1.5bn", "USD 2bn", "USD 189bn"]  # format_value of the amount
    assert revenue.term == "revenue"
    net_income = next(line for line in section.lines if line.key == "net_income")
    assert net_income.values == [None, 5.0, -2.5]
    assert net_income.display[0] is None
    shares = next(line for line in section.lines if line.key == "shares_diluted")
    assert shares.display[0] == "1bn shares"


def test_statements_not_ok_section_is_empty_and_carries_status() -> None:
    status = SectionStatus(state="not_fetched", stage="stage[1]", lenses=["capital_returns"])
    section = financials_section(None, None, {}, status, {}, None)
    assert section.status == status
    assert (section.periods, section.lines, section.provider) == ([], [], None)


def test_statement_caveats_from_field_periods_and_suspect_rows() -> None:
    annual = annual_frame(revenue=[1e9, 2e9, None])
    annual["suspect"] = [False, True, False]
    fetched = fetch_frame(
        quality=["ok", "suspect", "ok"], quality_reasons=[[], ["revenue_jump", "sparse_period"], []]
    )
    results = {
        "cash_generation": cash_generation({"fcf": PERIODS[1]}, {"share_count_cagr": 2}),
    }

    section = financials_section(annual, fetched, results, OK, {}, None)

    revenue = next(line for line in section.lines if line.key == "revenue")
    assert revenue.caveats[0] == ["cash_generation.share_count_cagr rests on 2 of 3 periods"]
    assert revenue.caveats[1] == [
        "suspect row: revenue_jump",
        "suspect row: sparse_period",
        "cash_generation.fcf uses this older period",
        "cash_generation.share_count_cagr rests on 2 of 3 periods",
    ]
    assert revenue.caveats[2] == []  # a cell with no value has nothing to caveat


@pytest.mark.parametrize("flag", [False, True])
def test_suspect_period_without_reasons_gets_a_bare_caveat(flag: bool) -> None:
    annual = annual_frame(revenue=[1e9, 1e9, 1e9])
    annual["suspect"] = [False, flag, False]
    section = financials_section(annual, None, {}, OK, {}, None)
    revenue = next(line for line in section.lines if line.key == "revenue")
    assert revenue.caveats[1] == (["suspect row"] if flag else [])
    assert section.provider is None  # no fetch frame to read it from
