"""The Financials section of the company page: the annual statements pivoted to lines x periods.

See documentation/design/frontend.md, Views (`CompanyView`, financials). Pure over the frames and
result models it is given; `company.build_company_view` loads them from the run's outputs.
"""

from collections.abc import Mapping
from datetime import date
from typing import Any

import pandas as pd
from lensgraph.glossary import GlossaryExport
from lensgraph.units import format_value, unit_of
from pydantic import BaseModel

from ...datasets import FundamentalsSchema
from ...metrics import PeriodWindow
from ...statements import AnnualFundamentalsSchema
from .models import FinancialsSection, SectionStatus, StatementLine

SCALE = "millions"
"""The scale statement values are shown in (`FinancialsSection.scale`)."""
_DIVISOR = 1e6

_NOT_LINES = {"period_type", "period_end", "filed_at", "currency", "suspect"}


def statement_line_keys() -> list[str]:
    """The statement line items in `AnnualFundamentalsSchema` column order: its columns with a unit.

    Canonical columns only (no fact meta columns like `quality_reasons`), and neither the period,
    filing and currency columns nor the `suspect` flag.
    """
    return [
        c
        for c in AnnualFundamentalsSchema.to_schema().columns
        if c not in _NOT_LINES and unit_of(FundamentalsSchema, c) is not None
    ]


def _suspect_reasons(fetched: pd.DataFrame | None, period_end: pd.Timestamp) -> list[str]:
    """Distinct `quality_reasons` of the suspect rows of `period_end` in the fetch frame, in order."""
    if fetched is None or "quality" not in fetched or "quality_reasons" not in fetched:
        return []
    rows = fetched[(fetched["period_end"] == period_end) & (fetched["quality"] == "suspect")]
    return list(dict.fromkeys(r for reasons in rows["quality_reasons"] for r in reasons))


def _suspect_caveats(reasons: list[str] | None) -> list[str]:
    """Caveats of one period's cell: None = not suspect; no reasons recorded = a bare "suspect row"."""
    if reasons is None:
        return []
    return [f"suspect row: {r}" for r in reasons] or ["suspect row"]


def _result_caveats(
    results: Mapping[str, BaseModel], periods: list[date]
) -> dict[int, list[str]]:
    """Period index -> caveats from the calc results' `field_periods` and `field_depth`.

    A field that fell back to an older period (`field_periods`) marks that period; a field that
    rests on fewer periods than its window (`field_depth`) marks every period of the window.
    Both name the result field as `<node>.<field>`.
    """
    out: dict[int, list[str]] = {}
    for node, result in sorted(results.items()):
        if not isinstance(result, PeriodWindow):
            continue
        for field, period in sorted(result.field_periods.items()):
            if period in periods:
                out.setdefault(periods.index(period), []).append(
                    f"{node}.{field} uses this older period"
                )
        if not result.field_depth:
            continue
        window = [
            i
            for i, p in enumerate(periods)
            if result.first_period_end is not None
            and result.last_period_end is not None
            and result.first_period_end <= p <= result.last_period_end
        ]
        for field, depth in sorted(result.field_depth.items()):
            for i in window:
                out.setdefault(i, []).append(
                    f"{node}.{field} rests on {depth} of {result.periods} periods"
                )
    return out


def _line_label(key: str, term: str | None, glossary: GlossaryExport | None) -> str:
    """The glossary entry name of `term` if there is one, else the humanised column name."""
    names = {e.id: e.name for e in glossary.entries} if glossary else {}
    return names.get(term or "", key.replace("_", " ").capitalize())


def financials_section(
    annual: pd.DataFrame | None,
    fetched: pd.DataFrame | None,
    results: Mapping[str, BaseModel],
    status: SectionStatus,
    terms: Mapping[str, str],
    glossary: GlossaryExport | None,
) -> FinancialsSection:
    """The statements as line items x fiscal period ends, in the reporting currency, in millions.

    Values are the frame's amounts divided by one million (`SCALE`); `display` is each unscaled
    amount formatted by its unit (`format_value`, so "USD 189bn"), the one formatter. Periods are
    ascending. Line labels and terms come from the glossary (`FundamentalsSchema.<column>`).

    Each cell carries caveats: the `quality_reasons` of suspect fetch rows of its period, and, from
    `results` (calc result models by node name), a note naming the result field wherever a field
    fell back to an older period (`field_periods`) or rests on thin history (`field_depth`).

    Args:
        annual: the `annual_fundamentals` output; None when the node did not run.
        fetched: the `fundamentals` fetch frame, for the provider and the suspect reasons.
        results: calc results over the same periods, keyed by node name.
        status: the section's status; anything but `ok` gives an empty section carrying it.
        terms: `<Model>.<field>` -> glossary term id.
        glossary: names the lines; None keeps the humanised column names.
    """
    if annual is None or status.state != "ok":
        return FinancialsSection(
            status=status, currency=None, scale=None, provider=None, periods=[], lines=[], notes=[]
        )
    stamps = list(annual["period_end"])
    periods = [p.date() for p in stamps]
    currencies = list(dict.fromkeys(annual["currency"].dropna()))
    currency = currencies[0] if currencies else None
    providers = list(dict.fromkeys(fetched["provider"])) if fetched is not None and "provider" in fetched else []
    notes: list[str] = []  # currency and scale are on the section, not repeated as a note
    if len(currencies) > 1:
        notes.append(f"reporting currency changed across periods: {', '.join(currencies)}")
    if not periods:
        notes.append("no annual periods known on the run's reference day")
    suspect = [
        _suspect_reasons(fetched, stamp) if bool(flag) else None
        for stamp, flag in zip(stamps, annual["suspect"], strict=True)
    ]
    from_results = _result_caveats(results, periods)
    lines: list[StatementLine] = []
    for key in statement_line_keys() if periods else []:
        unit = unit_of(FundamentalsSchema, key)
        assert unit is not None  # statement_line_keys only returns columns with a unit
        term = terms.get(f"FundamentalsSchema.{key}")
        raw = [None if pd.isna(v) else float(v) for v in annual[key]]
        caveats = [
            [*_suspect_caveats(suspect[i]), *from_results.get(i, [])] if v is not None else []
            for i, v in enumerate(raw)
        ]
        row_context: list[Mapping[str, Any]] = [{"currency": currency} for _ in raw]
        lines.append(
            StatementLine(
                key=key,
                label=_line_label(key, term, glossary),
                term=term,
                values=[None if v is None else v / _DIVISOR for v in raw],
                display=[format_value(v, unit, ctx) for v, ctx in zip(raw, row_context, strict=True)],
                caveats=caveats,
            )
        )
    return FinancialsSection(
        status=status,
        currency=currency,
        scale=SCALE,
        provider=providers[0] if len(providers) == 1 else (" + ".join(providers) or None),
        periods=periods,
        lines=lines,
        notes=notes,
    )
