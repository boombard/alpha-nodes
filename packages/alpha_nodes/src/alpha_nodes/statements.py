"""Fundamentals frame adapters: the middle calculation layer for annual statements.

Thin pandas glue between the `fundamentals` fetch frame and the calc nodes in
`alpha_nodes.nodes.fundamental_calcs`: choose the periods known on a day, merge each period's
filings field by field, and describe a window of periods. All maths lives in `alpha_nodes.kernels`.
See documentation/design/finance/lenses.md, Calculation layers and Fundamentals: pinned conventions.
"""

from datetime import date, timedelta
from typing import cast

import numpy as np
import pandas as pd
import pandera.pandas as pa
from pandera.typing.pandas import Series

from alpha_nodes.conventions import FILING_LAG_DAYS, MAX_ANNUAL_PERIODS, MAX_STALE_PERIODS
from alpha_nodes.datasets import FundamentalsSchema
from alpha_nodes.kernels import median_tail, owner_earnings, split_factor
from alpha_nodes.metrics import PeriodWindow, SkippedPeriod
from alpha_nodes.money import require_same_currency


class AnnualFundamentalsSchema(FundamentalsSchema):
    """One row per annual period, ascending by unique `period_end`: output of `annual_fundamentals`.

    The columns of `FundamentalsSchema` plus `suspect`; input of every fundamentals calc node.
    """

    suspect: Series[bool]  # the source row was labelled `suspect`

    @pa.dataframe_check(name="period_end_unique_ascending")
    @classmethod
    def _period_end_ascending(cls, frame: pd.DataFrame) -> bool:
        """Periods are unique and in ascending order."""
        return bool(frame["period_end"].is_monotonic_increasing and frame["period_end"].is_unique)


def known_on(frame: pd.DataFrame, day: date) -> pd.DataFrame:
    """Rows known on `day`: `filed_at <= day`, or `filed_at` null and `period_end + FILING_LAG_DAYS <= day`."""
    cutoff = pd.Timestamp(day)
    filed = frame["filed_at"].notna()
    lagged = frame["period_end"] + pd.Timedelta(days=FILING_LAG_DAYS)
    mask = (filed & (frame["filed_at"] <= cutoff)) | (~filed & (lagged <= cutoff))
    return cast(pd.DataFrame, frame[mask])


def period_known_dates(frame: pd.DataFrame) -> list[tuple[date, date]]:
    """(period_end, known date) per annual period, ascending: the first day `known_on` admits it.

    The known date is the earliest `filed_at` among the period's non-rejected annual filings, else
    `period_end + FILING_LAG_DAYS`. Defined here so the point-in-time rule lives beside `known_on`
    (see documentation/design/finance/fundamentals.md, Fundamentals: pinned conventions).
    """
    rows = cast(pd.DataFrame, frame)
    if "quality" in rows:
        rows = cast(pd.DataFrame, rows[rows["quality"] != "rejected"])
    if "period_type" in rows:
        rows = cast(pd.DataFrame, rows[rows["period_type"] == "annual"])
    filed: dict[date, date] = {}  # period_end -> earliest filing date
    ends: set[date] = set()
    for end, filed_at in zip(rows["period_end"].tolist(), rows["filed_at"].tolist(), strict=True):
        ends.add(end.date())
        if not pd.isna(filed_at):
            filed[end.date()] = min(filed_at.date(), filed.get(end.date(), filed_at.date()))
    lag = timedelta(days=FILING_LAG_DAYS)
    return sorted((end, filed.get(end, end + lag)) for end in ends)


_COUNT_COLUMNS = ("shares_diluted", "shares_outstanding")


def split_events(rows: pd.DataFrame) -> dict[pd.Timestamp, float]:
    """Splits visible in `rows`: later filing date -> nominal factor, inferred from re-filed periods.

    Two filings of one period whose `shares_diluted` differ by a split-sized ratio mean the later
    filing restated the period for a split, so the split was known from that filing's date.
    Public because the signal lab's numpy mirror of `annual_periods` (`evaluation.signals`) infers the same events.
    """
    events: dict[pd.Timestamp, float] = {}
    for _, group in rows.dropna(subset=["shares_diluted", "filed_at"]).groupby("period_end"):
        ordered = group.sort_values("filed_at")
        counts, filed = ordered["shares_diluted"].to_numpy(), ordered["filed_at"].tolist()
        for i in range(1, len(counts)):
            factor = split_factor(float(counts[i] / counts[i - 1]))
            if factor is not None:
                events.setdefault(filed[i], factor)
    return events


def _to_latest_split_basis(rows: pd.DataFrame) -> pd.DataFrame:
    """Scale each filing's share counts to the latest split basis known in `rows`.

    Done per filing, before any per-period choice or merge, so a count taken from an older
    filing is scaled once by exactly the splits that filing predates (a null filing date is oldest).
    """
    events = split_events(rows)
    if not events:
        return rows
    rows = rows.copy()
    scale = pd.Series(1.0, index=rows.index)
    for filed_at, factor in events.items():
        scale[rows["filed_at"].isna() | (rows["filed_at"] < filed_at)] *= factor
    for column in _COUNT_COLUMNS:
        rows[column] = rows[column] * scale
    return rows


def annual_periods(
    frame: pd.DataFrame, day: date, max_periods: int = MAX_ANNUAL_PERIODS
) -> pd.DataFrame:
    """The `AnnualFundamentalsSchema` frame for `frame` as known on `day`.

    Keeps annual rows known on `day`. Share counts are first put on one basis, the latest split
    known on `day`: a split is inferred from a later filing restating a period by a split-sized
    ratio, and every filing's counts (`shares_diluted`, `shares_outstanding`) are scaled to it,
    per filing and before the merge. Splits filed after `day` are not known and not applied.
    Then each `period_end`'s filings are merged field by field: per
    column the latest filing with a non-null value wins (a null filing date counts as the oldest),
    so a restatement beats the original but a later filing that omits a field (a 10-K whose
    balance sheet no longer shows an old year) does not erase it. `filed_at` is the latest
    filing merged into the period. Then the last `max_periods` periods in ascending order.
    Rows labelled `rejected` are never periods (see `skipped_periods`). `suspect` is true if any filing merged into the period has `quality == "suspect"` (False
    without a quality column). An empty input gives an empty frame with the schema's columns.

    Raises:
        CurrencyMismatch: when any filing merged into the kept periods differs in currency.
    """
    schema_columns = AnnualFundamentalsSchema.to_schema().columns
    columns = list(schema_columns)
    rows = known_on(frame, day)
    if "period_type" in rows:
        rows = rows[rows["period_type"] == "annual"]
    quality = rows["quality"] if "quality" in rows else pd.Series("ok", index=rows.index)
    kept = (quality != "rejected").to_numpy()  # a rejected row is not a period
    rows = cast(pd.DataFrame, rows[kept]).assign(suspect=(quality[kept] == "suspect").astype(bool))
    rows = rows.sort_values(["period_end", "filed_at"], kind="stable", na_position="first")
    rows = _to_latest_split_basis(rows)  # per filing, before the field-by-field merge below
    sorted_filings = rows
    grouped = rows.groupby("period_end", sort=True)
    # `last` takes, per column, the latest non-null value: a later filing never erases an earlier field
    merged = grouped.last()
    merged["suspect"] = grouped["suspect"].any()
    rows = merged.reset_index().tail(max_periods)
    if len(rows):
        # every merged filing counts, not just the merged row: a field may come from an older filing
        kept = rows["period_end"]
        require_same_currency(*sorted_filings[sorted_filings["period_end"].isin(kept)]["currency"])
    out = rows.reindex(columns=columns).reset_index(drop=True)
    # an empty frame has no values to infer dtypes from: take the schema's, so the node output still validates
    if out.empty:
        out = out.astype({name: col.dtype.type for name, col in schema_columns.items()})
    return out


def skipped_periods(
    frame: pd.DataFrame, day: date, max_periods: int = MAX_ANNUAL_PERIODS
) -> list[SkippedPeriod]:
    """Annual periods known on `day` whose every filing is `rejected`, newest last, with the reason.

    These are the periods `annual_periods` leaves out. Reporting them keeps a gap visible: a
    valuation that falls back to the year before a rejected one says so instead of silently
    pricing today's share price against old earnings. The reason is `rejected:` plus the
    latest filing's `quality_reasons` (when the frame has them). At most the last `max_periods`.
    """
    rows = known_on(frame, day)
    if "period_type" in rows:
        rows = rows[rows["period_type"] == "annual"]
    if "quality" not in rows:
        return []
    rows = cast(pd.DataFrame, rows)
    usable = rows.loc[rows["quality"] != "rejected", "period_end"].tolist()
    rejected = cast(pd.DataFrame, rows[(rows["quality"] == "rejected") & ~rows["period_end"].isin(usable)])
    rejected = rejected.sort_values(by=["period_end", "filed_at"], na_position="first")
    out: list[SkippedPeriod] = []
    for end, group in rejected.groupby("period_end"):
        reasons = group["quality_reasons"].iloc[-1] if "quality_reasons" in group else None
        listed = list(reasons) if isinstance(reasons, list | tuple | np.ndarray) else []
        text = ", ".join(map(str, listed)) or "no reason recorded"
        out.append(SkippedPeriod(period_end=cast(pd.Timestamp, pd.Timestamp(str(end))).date(), reason=f"rejected: {text}"))
    return out[-max_periods:]


def period_window(annual: pd.DataFrame) -> PeriodWindow:
    """Describe `annual` as a window: period count, first and last `period_end`, suspect count, currency."""
    if annual.empty:
        return PeriodWindow(
            periods=0, first_period_end=None, last_period_end=None, suspect_periods=0, currency=None
        )
    return PeriodWindow(
        periods=len(annual),
        first_period_end=annual["period_end"].iloc[0].date(),
        last_period_end=annual["period_end"].iloc[-1].date(),
        suspect_periods=int(annual["suspect"].to_numpy().sum()),
        currency=str(annual["currency"].iloc[-1]),
    )


def values(annual: pd.DataFrame, *columns: str) -> tuple[pd.DataFrame, PeriodWindow]:
    """The rows of `annual` where every named column is non-null (the periods a metric can use), and their window."""
    used = annual.dropna(subset=list(columns))
    return used, period_window(used)


def latest_complete(
    annual: pd.DataFrame, *columns: str, max_stale: int = MAX_STALE_PERIODS
) -> pd.DataFrame:
    """The newest single row of `annual` among the last `max_stale + 1` periods where every named column is non-null.

    Backs the older-period fallback of latest-point fundamentals fields (design/finance/fundamentals.md, Fundamentals
    pinned conventions); the whole field is computed from this one row, so periods never mix.
    Empty when no row qualifies.
    """
    recent = annual.tail(max_stale + 1)
    complete = recent.dropna(subset=list(columns))
    return complete.tail(1)


OWNER_EARNINGS_YEARS = 3  # owner earnings are the median of this many recent years
OWNER_EARNINGS_MAX_SPAN_DAYS = 2 * 366 + 183  # three consecutive fiscal years end about two years apart, plus 6 months of slack
OWNER_EARNINGS_COLUMNS = ("net_income", "depreciation_amortization", "capex")


def normalised_owner_earnings(annual: pd.DataFrame) -> tuple[float | None, pd.DataFrame, str | None]:
    """Owner earnings at the latest complete period, normalised over the last `OWNER_EARNINGS_YEARS` such periods.

    Returns `(value, row, note)`. `row` is the single-row frame of the latest period (among the
    last `MAX_STALE_PERIODS + 1`) with all `OWNER_EARNINGS_COLUMNS`, the period the value is dated
    by (empty, with value None and no note, when none qualifies). The value is the median of the
    `owner_earnings` kernel over the last `OWNER_EARNINGS_YEARS` complete periods ending at `row`,
    used only when their period ends fall within about that many consecutive fiscal years
    (`OWNER_EARNINGS_MAX_SPAN_DAYS` from first to last): a gap such as 2019, 2021, 2022 is not three
    years. Otherwise, or with fewer complete periods, it is the latest year's alone. `note` always
    records the span used (first and last `period_end`) and, for the fallback, why. Backs
    `CashGeneration.owner_earnings` and the valuation band (design/finance/fundamentals.md, Valuation).
    """
    row = latest_complete(annual, *OWNER_EARNINGS_COLUMNS)
    if row.empty:
        return None, row, None
    complete = annual.dropna(subset=list(OWNER_EARNINGS_COLUMNS))
    upto = cast(pd.DataFrame, complete[complete["period_end"] <= row["period_end"].iloc[0]])
    recent = cast(pd.DataFrame, upto.tail(OWNER_EARNINGS_YEARS))
    oe = owner_earnings(*(recent[c].to_numpy(float) for c in OWNER_EARNINGS_COLUMNS))
    first, last = recent["period_end"].iloc[0], recent["period_end"].iloc[-1]
    if len(recent) < OWNER_EARNINGS_YEARS:
        why = f"{len(recent)} complete period(s), {OWNER_EARNINGS_YEARS} needed to take the median"
    elif (last - first).days > OWNER_EARNINGS_MAX_SPAN_DAYS:
        why = f"the last {OWNER_EARNINGS_YEARS} complete periods ({first.date()} to {last.date()}) are not consecutive years"
    else:
        median = median_tail(oe, OWNER_EARNINGS_YEARS)
        return float(median), row, f"owner earnings: median of {OWNER_EARNINGS_YEARS} years, {first.date()} to {last.date()}"
    return float(oe[-1]), row, f"owner earnings of the latest year only ({last.date()}): {why}"


def years_between(start: pd.Timestamp, end: pd.Timestamp) -> float:
    """Years from `start` to `end` as `days / 365.25`: the span used for CAGRs and the "1y" step check."""
    return (end - start).days / 365.25
