"""The Price section of the company page: price charts, price facts and the valuation history.

See documentation/design/frontend.md, Views (`CompanyView`, price). Built from the run's node
outputs only (no fetch, no benchmark: no benchmark series exists in the outputs), so it works on
the same records as every other finance view.
"""

from collections.abc import Mapping
from datetime import date
from typing import Any

import pandas as pd
from lensgraph.charts import LineChart
from lensgraph.units import NUMBER, Unit, format_value, unit_of
from pydantic import BaseModel

from ...metrics import PeriodWindow, PriceWindow
from ...valuation import valuation_on
from ..views.cited import json_safe
from .models import Fact, PriceSection, SectionStatus

PRICE_NODES = ("price_chart", "total_return", "momentum", "trend", "volatility", "drawdown")
"""The nodes the price charts and facts come from; a section is `ok` when all ran."""
FACT_NODES = ("momentum", "trend", "volatility", "drawdown")
VALUATION_FACT_NODES = ("valuation", "valuation_change")
"""Nodes whose result fields are the valuation facts (`valuation_change` only when it ran)."""
OK = SectionStatus(state="ok")


_ACRONYMS = {"ma": "MA", "pe": "P/E", "fx": "FX", "pct": "%"}
"""Words of a field name that are abbreviations, for the fallback label."""


def field_label(field: str, claim: str, labels: Mapping[str, str]) -> str:
    """A fact's label: the glossary name for `claim` ("<Model>.<field>") when it has one, else the field name humanised."""
    if claim in labels:
        return labels[claim]
    words = [_ACRONYMS.get(w, w) for w in field.split("_")]
    text = " ".join(words)
    return text[:1].upper() + text[1:]


def result_facts(
    node: str,
    result: BaseModel,
    skip: set[str],
    terms: Mapping[str, str],
    labels: Mapping[str, str] | None = None,
) -> list[Fact]:
    """One `Fact` per scalar field of `result` outside `skip`, keyed `<node>.<field>`.

    `display` formats numbers by the field's unit (`format_value`, the sibling field giving a
    currency prefix) and dates as ISO text; `term` is `terms["<Model>.<field>"]` when there is one and
    `label` is `labels["<Model>.<field>"]` (a glossary name) when there is one, else the field humanised.
    Fields that hold a dict or list (window notes, depths) are not facts.
    """
    model, row = type(result), result.model_dump()
    facts: list[Fact] = []
    for field in model.model_fields:
        value = getattr(result, field)
        if field in skip or isinstance(value, dict | list):
            continue
        unit: Unit = unit_of(model, field) or NUMBER
        if isinstance(value, bool) or not isinstance(value, int | float):
            display = None if value is None else (value.isoformat() if isinstance(value, date) else str(value))
        else:
            display = format_value(value, unit, row)
        facts.append(
            Fact(
                key=f"{node}.{field}",
                label=field_label(field, f"{model.__name__}.{field}", labels or {}),
                term=terms.get(f"{model.__name__}.{field}"),
                raw=json_safe(value),
                display=display,
                status=OK,
            )
        )
    return facts


def _total_return_chart(total_return: pd.DataFrame) -> LineChart:
    """The cumulative total return over the whole price history, one point per bar."""
    return LineChart(
        title="Cumulative total return",
        x=[d.date() for d in total_return["date"]],
        series={"total_return": [float(v) - 1.0 for v in total_return["tr_index"]]},
        y_label="cumulative total return (fraction)",
    )


def _period_ends(fundamentals: pd.DataFrame) -> list[date]:
    """The distinct fiscal period ends of the annual fundamentals, ascending, rejected rows left out."""
    rows = fundamentals
    if "quality" in rows:
        rows = rows[rows["quality"] != "rejected"]
    if "period_type" in rows:
        rows = rows[rows["period_type"] == "annual"]
    return sorted({p.date() for p in rows["period_end"]})


def valuation_history(
    prices: pd.DataFrame, fundamentals: pd.DataFrame, fx: pd.DataFrame
) -> list[LineChart]:
    """P/E and earnings yield at each fiscal period end, each point `valuation_on` on that day.

    Two charts (a multiple and a percentage do not share an axis) over the same dates. A point is
    None where `valuation_on` cannot value that day (no price yet, no usable period). Empty when
    the company has no fiscal period.
    """
    days = _period_ends(fundamentals)
    if not days:
        return []
    results = [valuation_on(prices, fundamentals, fx, day) for day in days]
    return [
        LineChart(title="P/E at each fiscal year end", x=days, series={"pe": [r.pe for r in results]}, y_label="P/E (x)"),
        LineChart(
            title="Earnings yield at each fiscal year end",
            x=days,
            series={"earnings_yield": [r.earnings_yield for r in results]},
            y_label="earnings yield (fraction)",
        ),
    ]  # fmt: skip


def price_section(
    outputs: Mapping[str, Any],
    status: SectionStatus,
    valuation_status: SectionStatus,
    terms: Mapping[str, str],
    labels: Mapping[str, str] | None = None,
) -> PriceSection:
    """The price charts and facts, and (own status) the valuation facts and history.

    Args:
        outputs: node name -> stored output of the nodes that ran: `price_chart` (a `LineChart`),
            `total_return` (frame) and the `momentum`, `trend`, `volatility` and `drawdown` results;
            when valuation ran also `valuation` (and `valuation_change` if present) and the
            `prices`, `fundamentals` and `fx` frames the history is computed from.
        status: price section status; not `ok` leaves the charts and facts empty.
        valuation_status: valuation status; not `ok` leaves the valuation charts and facts empty.
        terms: `<Model>.<field>` -> glossary term id.
        labels: `<Model>.<field>` -> glossary name, for fields whose entry covers only that field.
    """
    charts: list[LineChart] = []
    facts: list[Fact] = []
    if status.state == "ok":
        charts = [outputs["price_chart"], _total_return_chart(outputs["total_return"])]
        for node in FACT_NODES:
            facts += result_facts(node, outputs[node], set(PriceWindow.model_fields), terms, labels)
    valuation_charts: list[LineChart] = []
    valuation_facts: list[Fact] = []
    if valuation_status.state == "ok":
        for node in VALUATION_FACT_NODES:
            if node in outputs:
                valuation_facts += result_facts(node, outputs[node], set(PeriodWindow.model_fields), terms, labels)
        valuation_charts = valuation_history(outputs["prices"], outputs["fundamentals"], outputs["fx"])
    return PriceSection(
        status=status,
        charts=charts,
        facts=facts,
        valuation_status=valuation_status,
        valuation_charts=valuation_charts,
        valuation_facts=valuation_facts,
    )
