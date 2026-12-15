"""In-memory inputs of a backtest run (design/finance/evaluation.md, Portfolio backtest).

`BacktestPanel` holds the lab's price panels and the per-symbol facts the loop joins on. It is never
serialised, and only the loop imports it: the web app and `backtest.models` must not.
"""

import pandas as pd
from pydantic import BaseModel, ConfigDict

from alpha_nodes.evaluation.models import PanelCoverage, PricePanel


class BacktestPanel(BaseModel):
    """Everything the walk-forward loop reads, built once per run from the lab's panels and the reference data.

    `region` is at the spec's region level; `base_tr` holds daily base-currency total-return levels
    (dates x symbols, NaN where there is no bar); `formation` has one date per calendar month.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True, extra="forbid")

    panels: dict[str, PricePanel]  # by market name
    listing_country: dict[str, str]
    region: dict[str, str | None]
    sector: dict[str, str | None]
    currency: dict[str, str]
    base_tr: pd.DataFrame
    formation: pd.DatetimeIndex
    coverage: dict[str, PanelCoverage]  # by market name
