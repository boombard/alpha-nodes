"""The Backtests view: stored `BacktestReport`s as the app shows them (design/frontend.md, Views, `BacktestView`).

Read-only: it lists and loads stored reports through `backtest.storage` and builds the page from the report's
frames; it never runs a backtest. Imports only `backtest.models` and `backtest.storage` (a boundary test pins
this), so the server needs neither `cvxpy` nor the lab.
"""

from datetime import date
from pathlib import Path
from typing import Any, cast

import pandas as pd

from ...backtest.models import BacktestReport, report_biases
from ...backtest.storage import list_backtests, load_backtest
from .models import (
    BacktestListItem,
    BacktestListView,
    BacktestView,
    HoldingsMonth,
    HoldingsPosition,
)


def build_backtest_list(root: Path) -> BacktestListView:
    """The stored reports under the store `root`, newest first."""
    return BacktestListView(
        items=[
            BacktestListItem(
                id=i.id, config_name=i.config_name, created_at=i.created_at, arms=i.arms, start=i.start, end=i.end
            )
            for i in list_backtests(root)
        ]
    )


def _series_by_name(frame: pd.DataFrame, column: str) -> dict[str, list[tuple[date, float]]]:
    """`column` of the returns frame as series name -> (date, value) pairs, in date order."""
    return {
        str(name): [(d, float(v)) for d, v in zip(group["date"], group[column], strict=True)]
        for name, group in frame.groupby("series", sort=False)
    }


def _holdings(frame: pd.DataFrame) -> dict[str, list[HoldingsMonth]]:
    """The weights frame as arm -> months of positions (None for the frame's missing region or sector)."""

    def text(value: Any) -> str | None:
        return None if pd.isna(value) else str(value)

    result: dict[str, list[HoldingsMonth]] = {}
    for key, rows in frame.groupby(["arm", "date"], sort=True):
        arm, month = cast(tuple[str, date], key)
        positions = [
            HoldingsPosition(
                symbol=str(r["symbol"]), weight=float(r["weight"]), trade=float(r["trade"]),
                region=text(r["region"]), sector=text(r["sector"]),
            )
            for r in rows.sort_values(["weight", "symbol"], ascending=[False, True]).to_dict("records")
        ]  # fmt: skip
        result.setdefault(str(arm), []).append(HoldingsMonth(date=month, positions=positions))
    return result


def build_backtest_view(report: BacktestReport) -> BacktestView:
    """The page's view of `report`: NAV and drawdown per series from `returns_frame`, holdings from `weights_frame`."""
    returns = report.returns_frame()
    returns["drawdown"] = returns["nav"] / returns.groupby("series", sort=False)["nav"].cummax() - 1.0
    dates = [m.formation_date for a in report.arms for m in a.months]
    return BacktestView(
        id=report.id,
        config_name=report.config_name,
        created_at=report.created_at,
        start=min(dates, default=report.spec.start),
        end=max(dates, default=report.spec.end or report.spec.start),
        performance=report.rows,
        nav=_series_by_name(returns, "nav"),
        drawdown=_series_by_name(returns, "drawdown"),
        holdings=_holdings(report.weights_frame()),
        notes=report.notes,
        biases=report_biases(report),
    )


def load_backtest_view(root: Path, backtest_id: str) -> BacktestView:
    """The view of the stored report `backtest_id`.

    Raises:
        KeyError: no stored report has this id.
    """
    return build_backtest_view(load_backtest(root, backtest_id))
