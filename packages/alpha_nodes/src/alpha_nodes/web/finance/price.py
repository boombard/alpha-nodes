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
from lensgraph.node import CalcNode, NodeContext
from lensgraph.types import CandidateRef
from lensgraph.units import NUMBER, Unit, format_value, unit_of
from pydantic import BaseModel

from ...metrics import PeriodWindow, PriceWindow, ValuationResult
from ...nodes.price_calcs import Drawdown, Trend, Volatility
from ...statements import period_known_dates
from ...valuation import valuation_on
from ..views.cited import json_safe
from .models import Fact, PriceSection, SectionStatus

PRICE_NODES = ("price_chart", "total_return", "momentum")
"""The nodes that must have run for the price section to be `ok`; trend, volatility and drawdown are derived."""
DERIVED_NODES: dict[str, type[CalcNode]] = {"trend": Trend, "volatility": Volatility, "drawdown": Drawdown}
"""Nodes the section runs itself on the stored `total_return`.

No campaign stage runs them since TASK-165/170 (price_behaviour takes the ranked momentum and risk
instead), so the view computes them; a stored output wins. See design/frontend.md, Views (price).
"""
FACT_NODES = ("momentum", "trend", "volatility", "drawdown")
PEER_FACT_NODES = ("momentum_rank", "risk_profile")
"""Peer-rank nodes (design/finance/lenses.md, Peer ranking) whose fields are price facts when the run has them.

Not in `PRICE_NODES`: a run without them still has an `ok` price section.
"""
PEER_FACT_PREFIX = {"momentum_rank": "Momentum", "risk_profile": "Risk"}
"""Group name put in front of each peer node's fact labels.

The glossary is keyed by model field, and `PeerRankResult` serves every rank (momentum, volatility,
drawdown, later fundamentals), so its entries stay generic; the price section names the group
(`group_label`).
"""
PEER_SKIP = {"field", "note"}
"""`PeerRankResult` fields that are not facts: the ranked field's name and the free-text note."""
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


def group_label(prefix: str, label: str) -> str:
    """`label` with the group `prefix` in front ("Peer count" -> "Momentum peer count"); unchanged if it already starts with it."""
    if label.startswith(prefix):
        return label
    return f"{prefix} {label[:1].lower()}{label[1:]}"


def result_facts(
    node: str,
    result: BaseModel,
    skip: set[str],
    terms: Mapping[str, str],
    labels: Mapping[str, str] | None = None,
    prefix: str = "",
) -> list[Fact]:
    """One `Fact` per scalar field of `result` outside `skip`, keyed `<node>.<field>`.

    `display` formats numbers by the field's unit (`format_value`, the sibling field giving a
    currency prefix) and dates as ISO text; `term` is `terms["<Model>.<field>"]` when there is one and
    `label` is `labels["<Model>.<field>"]` (a glossary name) when there is one, else the field humanised.
    A non-empty `prefix` names the fact group in every label (`group_label`).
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
        label = field_label(field, f"{model.__name__}.{field}", labels or {})
        facts.append(
            Fact(
                key=f"{node}.{field}",
                label=group_label(prefix, label) if prefix else label,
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


def _point_note(result: ValuationResult, field: str, day: date) -> str | None:
    """Why a valuation point for `field` on `day` is missing or caveated; None when there is nothing to say.

    The result's own `field_notes` text wins; otherwise a missing value gets the plain reason
    (no price, no usable period, no FX rate) and a value from an older period says so.
    """
    if field in result.field_notes:
        return result.field_notes[field]
    if getattr(result, field) is None:
        if result.price_date is None:
            return f"no price on or before {day}"
        if result.periods == 0:
            return f"no usable period known on {day}"
        if result.fx_rate is None:
            return f"no FX rate {result.trading_currency}->{result.currency} on {day}"
        return f"no usable {field.replace('_', ' ')} on {day}"
    if field in result.field_periods:
        return f"uses the older period ending {result.field_periods[field]}"
    return None


def _history_chart(title: str, field: str, y_label: str, days: list[date], results: list[ValuationResult]) -> LineChart:
    """One valuation-history chart: `field` of each result, with a note for each missing or caveated point."""
    return LineChart(
        title=title,
        x=days,
        series={field: [getattr(r, field) for r in results]},
        y_label=y_label,
        notes={field: [_point_note(r, field, d) for r, d in zip(results, days, strict=True)]},
    )


def valuation_history(prices: pd.DataFrame, fundamentals: pd.DataFrame, fx: pd.DataFrame) -> list[LineChart]:
    """P/E and earnings yield on the day each annual report became known, each point `valuation_on` that day.

    The x axis is `period_known_dates` (earliest filing date, else period end + `FILING_LAG_DAYS`), so
    each point uses its own year's earnings and stays point-in-time. Two charts (a multiple and a
    percentage do not share an axis) over the same dates. A point is None where `valuation_on`
    cannot value that day; its `notes` entry says why (see `_point_note`). Empty when the company
    has no fiscal period. See documentation/design/frontend.md, Views (price).
    """
    days = sorted({known for _, known in period_known_dates(fundamentals)})
    if not days:
        return []
    results = [valuation_on(prices, fundamentals, fx, day) for day in days]
    return [
        _history_chart("P/E when each annual report became known", "pe", "P/E (x)", days, results),
        _history_chart(
            "Earnings yield when each annual report became known",
            "earnings_yield",
            "earnings yield (fraction)",
            days,
            results,
        ),
    ]


def derived_results(
    tr: pd.DataFrame,
    outputs: Mapping[str, Any],
    node_params: Mapping[str, Mapping[str, Any]],
    candidate: str,
) -> dict[str, BaseModel]:
    """Result of each `DERIVED_NODES` node: the stored `outputs[name]` when present, else run on `tr`.

    Args:
        tr: the stored `total_return` frame.
        outputs: stored node outputs (a run that stored a node's output keeps it, so dossier citations match).
        node_params: the campaign's run-config params per node name; defaults when a node is absent.
        candidate: candidate id for the throwaway `NodeContext`.
    """
    ctx = NodeContext(run_id="view", candidate=CandidateRef(id=candidate))
    return {
        name: outputs[name]
        if name in outputs
        else cls.model_validate(node_params.get(name, {})).run(ctx, tr)  # type: ignore[attr-defined]
        for name, cls in DERIVED_NODES.items()
    }


def price_section(
    outputs: Mapping[str, Any],
    status: SectionStatus,
    valuation_status: SectionStatus,
    terms: Mapping[str, str],
    labels: Mapping[str, str] | None = None,
    *,
    node_params: Mapping[str, Mapping[str, Any]] | None = None,
    candidate: str = "",
) -> PriceSection:
    """The price charts and facts, and (own status) the valuation facts and history.

    Args:
        outputs: node name -> stored output of the nodes that ran: `price_chart` (a `LineChart`),
            `total_return` (frame) and the `momentum` result; any stored `trend`, `volatility`
            and `drawdown` results (else computed, see `derived_results`); `momentum_rank` and `risk_profile` when the run had them;
            when valuation ran also `valuation` (and `valuation_change` if present) and the
            `prices`, `fundamentals` and `fx` frames the history is computed from.
        status: price section status; not `ok` leaves the charts and facts empty.
        valuation_status: valuation status; not `ok` leaves the valuation charts and facts empty.
        terms: `<Model>.<field>` -> glossary term id.
        labels: `<Model>.<field>` -> glossary name, for fields whose entry covers only that field.
        node_params: the run config's per-node params, for the derived nodes.
        candidate: the company id.
    """
    charts: list[LineChart] = []
    facts: list[Fact] = []
    if status.state == "ok":
        charts = [outputs["price_chart"], _total_return_chart(outputs["total_return"])]
        results = {"momentum": outputs["momentum"]} | derived_results(
            outputs["total_return"], outputs, node_params or {}, candidate
        )
        for node in FACT_NODES:
            facts += result_facts(node, results[node], set(PriceWindow.model_fields), terms, labels)
        for node in PEER_FACT_NODES:
            if node in outputs:
                facts += result_facts(node, outputs[node], PEER_SKIP, terms, labels, PEER_FACT_PREFIX[node])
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
