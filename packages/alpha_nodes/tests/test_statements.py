"""Tests for the fundamentals frame adapters (`alpha_nodes.statements`)."""

from collections.abc import Callable
from datetime import date, timedelta

import pandas as pd
import pytest
from alpha_nodes.conventions import MAX_ANNUAL_PERIODS
from alpha_nodes.money import CurrencyMismatch
from alpha_nodes.statements import (
    AnnualFundamentalsSchema,
    annual_periods,
    known_on,
    latest_complete,
    period_known_dates,
    period_window,
    values,
)

Rows = Callable[..., pd.DataFrame]


def test_known_on_uses_filed_at(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2022-12-31", "filed_at": "2023-03-01"},
        {"period_end": "2023-12-31", "filed_at": "2024-03-01"},
    )
    assert known_on(frame, date(2023, 6, 1))["period_end"].tolist() == [pd.Timestamp("2022-12-31")]
    assert len(known_on(frame, date(2024, 3, 1))) == 2  # filed on the day counts


def test_known_on_applies_filing_lag_without_filed_at(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows({"period_end": "2023-12-31"})  # +90 days = 2024-03-30
    assert known_on(frame, date(2024, 3, 29)).empty
    assert len(known_on(frame, date(2024, 3, 30))) == 1


def test_annual_periods_takes_latest_filing_known_then(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2023-12-31", "filed_at": "2024-03-01", "revenue": 100.0},
        {"period_end": "2023-12-31", "filed_at": "2025-03-01", "revenue": 120.0},  # restatement
    )
    assert annual_periods(frame, date(2024, 6, 1))["revenue"].tolist() == [100.0]
    assert annual_periods(frame, date(2025, 3, 1))["revenue"].tolist() == [120.0]


def test_later_filing_without_field_keeps_earlier_value(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2017-09-30", "filed_at": "2017-11-03", "total_debt": 115.0, "revenue": 10.0},
        {"period_end": "2017-09-30", "filed_at": "2019-10-31", "revenue": 11.0},  # no balance sheet
    )
    out = annual_periods(frame, date(2020, 1, 1))
    assert out["total_debt"].tolist() == [115.0]
    assert out["revenue"].tolist() == [11.0]
    assert out["filed_at"].tolist() == [pd.Timestamp("2019-10-31")]


def test_restatement_still_wins_per_field(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2022-12-31", "filed_at": "2023-03-01", "total_debt": 50.0, "total_assets": 200.0},
        {"period_end": "2022-12-31", "filed_at": "2024-03-01", "total_debt": 55.0},
    )
    out = annual_periods(frame, date(2025, 1, 1))
    assert out["total_debt"].tolist() == [55.0]
    assert out["total_assets"].tolist() == [200.0]


def test_field_merge_respects_as_of_day(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2022-12-31", "filed_at": "2023-03-01", "revenue": 100.0},
        {"period_end": "2022-12-31", "filed_at": "2024-03-01", "revenue": 120.0, "total_debt": 9.0},
    )
    out = annual_periods(frame, date(2023, 6, 1))
    assert out["revenue"].tolist() == [100.0]
    assert out["total_debt"].isna().tolist() == [True]
    assert out["filed_at"].tolist() == [pd.Timestamp("2023-03-01")]


def test_suspect_if_any_contributing_filing_suspect(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2022-12-31", "filed_at": "2023-03-01", "quality": "suspect"},
        {"period_end": "2022-12-31", "filed_at": "2024-03-01", "quality": "ok"},
    )
    assert annual_periods(frame, date(2025, 1, 1))["suspect"].tolist() == [True]
    assert annual_periods(frame, date(2023, 6, 1))["suspect"].tolist() == [True]


def test_field_merge_rejects_mixed_currency_within_period(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2022-12-31", "filed_at": "2023-03-01", "currency": "GBP", "total_debt": 50.0},
        {"period_end": "2022-12-31", "filed_at": "2024-03-01", "currency": "USD", "revenue": 1.0},
    )
    with pytest.raises(CurrencyMismatch):
        annual_periods(frame, date(2025, 1, 1))


def test_annual_periods_treats_null_filed_at_as_oldest(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2022-12-31", "revenue": 1.0},
        {"period_end": "2022-12-31", "filed_at": "2023-03-01", "revenue": 2.0},
    )
    assert annual_periods(frame, date(2024, 1, 1))["revenue"].tolist() == [2.0]


def test_annual_periods_caps_and_sorts(fundamentals_rows: Rows) -> None:
    years = [
        2030,
        2012,
        2025,
        2015,
        2020,
        2013,
        2014,
        2016,
        2017,
        2018,
        2019,
        2021,
        2022,
        2023,
        2024,
    ]
    frame = fundamentals_rows(*({"period_end": f"{y}-12-31"} for y in years))
    out = annual_periods(frame, date(2031, 12, 31))
    assert [d.year for d in out["period_end"]] == [*range(2017, 2026), 2030]
    assert len(out) == MAX_ANNUAL_PERIODS
    three = annual_periods(frame, date(2031, 12, 31), max_periods=3)
    assert [d.year for d in three["period_end"]] == [2024, 2025, 2030]
    AnnualFundamentalsSchema.validate(out)


def test_currency_change_raises(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2021-12-31", "currency": "GBP"},
        {"period_end": "2022-12-31", "currency": "USD"},
    )
    with pytest.raises(CurrencyMismatch):
        annual_periods(frame, date(2024, 1, 1))


def test_suspect_from_quality(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2021-12-31", "quality": "ok"},
        {"period_end": "2022-12-31", "quality": "suspect"},
    )
    assert annual_periods(frame, date(2024, 1, 1))["suspect"].tolist() == [False, True]


def test_empty_frame_keeps_columns(fundamentals_rows: Rows) -> None:
    out = annual_periods(fundamentals_rows(), date(2024, 1, 1))
    assert out.empty
    assert list(out.columns) == list(AnnualFundamentalsSchema.to_schema().columns)
    AnnualFundamentalsSchema.validate(out)
    assert period_window(out).periods == 0


def test_values_drops_periods_missing_a_column(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2020-12-31", "revenue": 1.0, "net_income": 1.0},
        {"period_end": "2021-12-31", "revenue": 2.0},
        {"period_end": "2022-12-31", "revenue": 3.0, "net_income": 3.0, "quality": "suspect"},
    )
    used, window = values(annual_periods(frame, date(2024, 1, 1)), "revenue", "net_income")
    assert used["revenue"].tolist() == [1.0, 3.0]
    assert (window.periods, window.suspect_periods, window.currency) == (2, 1, "GBP")
    assert (window.first_period_end, window.last_period_end) == (
        date(2020, 12, 31),
        date(2022, 12, 31),
    )


def _three_years(fundamentals_rows: Rows) -> pd.DataFrame:
    return annual_periods(
        fundamentals_rows(
            {"period_end": "2020-12-31", "revenue": 1.0, "net_income": 1.0},
            {"period_end": "2021-12-31", "revenue": 2.0, "net_income": 2.0},
            {"period_end": "2022-12-31", "revenue": 3.0},
        ),
        date(2024, 1, 1),
    )


def test_latest_complete_takes_newest_row_with_all_columns(fundamentals_rows: Rows) -> None:
    out = latest_complete(_three_years(fundamentals_rows), "revenue", "net_income")
    assert len(out) == 1
    assert out["period_end"].iloc[0].date() == date(2021, 12, 31)
    assert len(latest_complete(_three_years(fundamentals_rows), "revenue")) == 1


def test_latest_complete_respects_max_stale(fundamentals_rows: Rows) -> None:
    annual = _three_years(fundamentals_rows).assign(net_income=[1.0, None, None])
    assert latest_complete(annual, "net_income")["period_end"].iloc[0].date() == date(2020, 12, 31)
    assert latest_complete(annual, "net_income", max_stale=1).empty
    assert latest_complete(annual, "revenue", max_stale=0)["period_end"].iloc[0].date() == date(
        2022, 12, 31
    )


def test_latest_complete_empty_frame(fundamentals_rows: Rows) -> None:
    out = latest_complete(annual_periods(fundamentals_rows(), date(2024, 1, 1)), "revenue")
    assert out.empty


def _aapl_filings(fundamentals_rows: Rows) -> pd.DataFrame:
    """AAPL shape: FY2017-19 filed unadjusted (5.25/5.0/4.65bn), then FY2019 restated 4:1 in 2020."""
    return fundamentals_rows(
        {"period_end": "2017-09-30", "filed_at": "2019-10-31", "shares_diluted": 5.25e9, "shares_outstanding": 5.2e9},
        {"period_end": "2018-09-30", "filed_at": "2019-10-31", "shares_diluted": 5.0e9, "shares_outstanding": 4.9e9},
        {"period_end": "2019-09-30", "filed_at": "2019-10-31", "shares_diluted": 4.65e9, "shares_outstanding": 4.6e9},
        {"period_end": "2019-09-30", "filed_at": "2020-10-30", "shares_diluted": 18.6e9, "shares_outstanding": 18.4e9},
        {"period_end": "2020-09-30", "filed_at": "2020-10-30", "shares_diluted": 17.5e9, "shares_outstanding": 17.0e9},
    )


def test_split_restated_in_later_filing_rescales_older_counts(fundamentals_rows: Rows) -> None:
    out = annual_periods(_aapl_filings(fundamentals_rows), date(2021, 1, 1))
    assert out["shares_diluted"].tolist() == pytest.approx([21.0e9, 20.0e9, 18.6e9, 17.5e9])
    assert out["shares_outstanding"].tolist() == pytest.approx([20.8e9, 19.6e9, 18.4e9, 17.0e9])


def test_split_after_as_of_day_not_applied(fundamentals_rows: Rows) -> None:
    out = annual_periods(_aapl_filings(fundamentals_rows), date(2020, 6, 1))
    assert out["shares_diluted"].tolist() == pytest.approx([5.25e9, 5.0e9, 4.65e9])


def test_ordinary_restatement_is_not_a_split(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2021-12-31", "filed_at": "2022-03-01", "shares_diluted": 100.0},
        {"period_end": "2021-12-31", "filed_at": "2023-03-01", "shares_diluted": 103.0},
        {"period_end": "2020-12-31", "filed_at": "2021-03-01", "shares_diluted": 100.0},
    )
    assert annual_periods(frame, date(2024, 1, 1))["shares_diluted"].tolist() == [100.0, 103.0]


def test_reverse_split_restated_in_later_filing_scales_older_counts_down(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2019-12-31", "filed_at": "2020-03-01", "shares_diluted": 400.0},
        {"period_end": "2019-12-31", "filed_at": "2021-03-01", "shares_diluted": 40.0},  # 1:10 reverse split
        {"period_end": "2018-12-31", "filed_at": "2019-03-01", "shares_diluted": 420.0},
    )
    assert annual_periods(frame, date(2022, 1, 1))["shares_diluted"].tolist() == pytest.approx([42.0, 40.0])


def test_split_rescale_applies_to_count_from_older_filing(fundamentals_rows: Rows) -> None:
    """P's share count comes from its old pre-split filing (the newer one omits it): still scaled by 4."""
    frame = fundamentals_rows(
        {"period_end": "2018-12-31", "filed_at": "2019-03-01", "shares_diluted": 40.0, "revenue": 1.0},
        {"period_end": "2018-12-31", "filed_at": "2020-03-01", "revenue": 2.0},  # no share count
        {"period_end": "2019-12-31", "filed_at": "2020-03-01", "shares_diluted": 38.0},
        {"period_end": "2019-12-31", "filed_at": "2021-03-01", "shares_diluted": 152.0},  # 4:1 restatement
    )
    out = annual_periods(frame, date(2022, 1, 1))
    assert out["shares_diluted"].tolist() == pytest.approx([160.0, 152.0])
    assert out["revenue"].tolist()[0] == 2.0


def test_period_known_dates_uses_earliest_non_rejected_filing(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows(
        {"period_end": "2022-12-31", "filed_at": "2023-03-01"},
        {"period_end": "2022-12-31", "filed_at": "2023-02-01"},
        {"period_end": "2022-12-31", "filed_at": "2023-01-01", "quality": "rejected"},
        {"period_end": "2023-12-31"},  # no filing date: period_end + 90 days
    )
    assert period_known_dates(frame) == [
        (date(2022, 12, 31), date(2023, 2, 1)),
        (date(2023, 12, 31), date(2024, 3, 30)),
    ]


def test_period_known_dates_agree_with_known_on(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows({"period_end": "2022-12-31", "filed_at": "2023-03-01"}, {"period_end": "2023-12-31"})
    for end, known in period_known_dates(frame):
        assert pd.Timestamp(end) in known_on(frame, known)["period_end"].tolist()
        assert pd.Timestamp(end) not in known_on(frame, known - timedelta(days=1))["period_end"].tolist()


def test_period_known_dates_skips_non_annual_rows(fundamentals_rows: Rows) -> None:
    frame = fundamentals_rows({"period_end": "2023-06-30", "period_type": "quarterly"})
    assert period_known_dates(frame) == []
