"""The finance campaign table: one row per drawn company, columns declared once in `COLUMNS`.

See documentation/design/frontend.md, Views (`CampaignTable`). The builder reads only through
`CampaignReader`, `RunReader` and the blob store, like the generic view builders, so it works on
running, aborted and finished campaigns alike.
"""

from collections.abc import Mapping
from typing import Any

from lensgraph.campaign.models import CampaignSpec, CandidateDecision, PopulationSnapshot
from lensgraph.glossary import GlossaryExport, contract_model, model_fields
from lensgraph.plan import NodeResult
from lensgraph.registry import NodeRegistry
from lensgraph.store.base import BlobStore, CampaignReader, RunReader
from lensgraph.units import NUMBER, Unit, format_value, unit_of
from lensgraph.verdict import Dossier
from pydantic import BaseModel

from ...units import MONEY
from ..views.models import SourceNote
from .models import CampaignRow, CampaignTable, Cell, Column, SectionState
from .sections import company_run, merged_results, scoped_results, section_status

ATTRS = "attrs."


def _node_column(source: str) -> Column:
    """A column over a result model field, `source` "<node>.<field>"; label humanised, term unset."""
    field = source.partition(".")[2]
    return Column(key=source, label=field.replace("_", " ").capitalize(), term=None, numeric=True, source=source)


def _attr_column(key: str, label: str, *, numeric: bool = False) -> Column:
    """A column over a snapshot attr (`CandidateRef.attrs[key]`) the listing screen fills."""
    return Column(key=key, label=label, term=None, numeric=numeric, source=ATTRS + key)


COLUMNS: tuple[Column, ...] = (
    _attr_column("name", "Name"),
    _attr_column("sector", "Sector"),
    _attr_column("listing_country", "Listing country"),
    _attr_column("company_country", "Company country"),
    _attr_column("exchange", "Exchange"),
    _attr_column("mcap_usd", "Market cap (USD)", numeric=True),
    _attr_column("adv_usd", "ADV (USD)", numeric=True),
    *map(
        _node_column,
        (
            "momentum.total_return",
            "volatility.annualised",
            "drawdown.max_drawdown",
            "profitability.roe_mean",
            "capital_returns.roic_pretax_mean",
            "balance_sheet.debt_to_equity",
            "cash_generation.fcf_conversion",
            "fundamental_trend.revenue_cagr_3y",
            "valuation.pe",
            "valuation.earnings_yield",
        ),
    ),
)
"""Every campaign table column, in display order: snapshot attrs, then result model fields.

A node column's label and term come from the glossary at build time (`build_campaign_table`); the
label here is the fallback. The only place the column set is chosen (column choice UI: later).
"""

ATTR_UNITS: Mapping[str, Unit] = {"mcap_usd": MONEY, "adv_usd": MONEY}
"""Snapshot attrs that are USD amounts, shown with `MONEY` and a "USD" prefix."""


def _raw(value: Any) -> str | float | int | None:
    """`value` as a cell's sortable `raw`: numbers and strings as they are, anything else as text."""
    if value is None or isinstance(value, str | float | int):
        return value
    return str(value)


def _display(value: Any, unit: Unit | None, row: Mapping[str, Any] | None) -> str | None:
    """`value` formatted by its unit (via `format_value`, the only formatter); text as it is."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, float | int):
        return str(value)
    return format_value(value, unit or NUMBER, row)


def _empty(state: SectionState) -> Cell:
    return Cell(raw=None, display=None, status=state)


def _attr_cell(attrs: Mapping[str, Any], key: str) -> Cell:
    """A snapshot attr cell; an attr the snapshot lacks is `not_fetched`."""
    value = attrs.get(key)
    if value is None:
        return _empty("not_fetched")
    unit = ATTR_UNITS.get(key)
    return Cell(raw=_raw(value), display=_display(value, unit, {"currency": "USD"}), status="ok")


def _output(result: NodeResult, blobs: BlobStore) -> Any:
    """The stored output of an ok or recovered `result`; raises if it has none or its blob is gone.

    A store that lost an output it recorded is a problem to surface, not a gap to paper over.
    """
    if result.output_hash is None:
        raise LookupError(f"{result.key} is {result.status} but recorded no output")
    try:
        return blobs.get(result.output_hash)
    except KeyError as exc:
        raise LookupError(f"output blob of {result.key} is missing ({result.output_hash})") from exc


class _Source(BaseModel):
    """Where a node column's values live: the node, its result model field and the field's unit."""

    model_config = {"frozen": True, "arbitrary_types_allowed": True}

    node: str
    field: str
    model: type
    unit: Unit | None


def _source(column: Column, registry: NodeRegistry) -> _Source:
    """Resolve a node column's source against the registry: its output model and field unit."""
    node, _, field = column.source.partition(".")
    model = contract_model(registry.get(node).output)
    if model is None:
        raise ValueError(f"column {column.key!r}: node {node!r} has no result model")
    if field not in model_fields(model):
        raise ValueError(f"column {column.key!r}: {model.__name__} has no field {field!r}")
    return _Source(node=node, field=field, model=model, unit=unit_of(model, field))


def _aggregator(config: Mapping[str, Any]) -> str | None:
    """The panel's aggregator node named in a stored run config (its `dossier` output), if any."""
    panel = config.get("panel")
    return panel.get("aggregator", "dossier") if isinstance(panel, dict) else None


def build_campaign_table(
    campaign_id: str,
    reader: CampaignReader,
    runs: RunReader,
    blobs: BlobStore,
    registry: NodeRegistry,
    terms: Mapping[str, str],
    glossary: GlossaryExport | None,
    *,
    source: SourceNote,
) -> CampaignTable:
    """The campaign table: every drawn company in draw order, with the `COLUMNS` cells.

    Name and stratum come from the snapshot members' attrs and draws; outcome, stage, rule and
    reason from the company's last decision; `overall_stance` from its run's dossier when that run
    has one. A node cell takes its value from the output blob of the company's runs (the deepest run
    that has the node; see the comment below), formatted by the field's unit, or says why it is empty
    (`section_status`). Cells of an undecided company are the snapshot attrs and `not_fetched` nodes.

    Args:
        terms: `<ResultModel>.<field>` -> glossary term id (TASK-97's `field_terms`); a snapshot attr
            column looks up its `source` ("attrs.<key>").
        glossary: its entry names label the columns that have a term; None keeps the declared labels.
    """
    record = reader.campaign_record(campaign_id)
    spec = CampaignSpec.model_validate(record.config["campaign"])
    snapshot = blobs.get(record.snapshot_hash)
    assert isinstance(snapshot, PopulationSnapshot)
    attrs_of = {m.id: m.attrs for m in snapshot.members}
    decisions = reader.campaign_decisions(campaign_id)
    last: dict[str, CandidateDecision] = {d.candidate: d for d in decisions}
    names = {e.id: e.name for e in glossary.entries} if glossary else {}

    sources = {c.key: _source(c, registry) for c in COLUMNS if not c.source.startswith(ATTRS)}
    columns: list[Column] = []
    for column in COLUMNS:
        found = sources.get(column.key)
        term = terms.get(f"{found.model.__name__}.{found.field}" if found else column.source)
        columns.append(column.model_copy(update={"term": term, "label": names.get(term or "", column.label)}))

    rows: list[CampaignRow] = []
    for draw in reader.campaign_draws(campaign_id):
        candidate = draw.candidate
        attrs = attrs_of.get(candidate, {})
        decision = last.get(candidate)
        run_id = company_run(decisions, candidate)
        output = merged_results(decisions, candidate, runs)  # node-stage runs are partial
        mine = list(output.values())
        dossier = None
        if run_id is not None:  # the overall stance is the last run's own dossier, if it has one
            aggregator = _aggregator(runs.run_config(run_id))
            found_dossier = scoped_results(runs.node_results(run_id), candidate).get(aggregator or "")
            if found_dossier is not None and found_dossier.status in ("ok", "recovered"):
                dossier = _output(found_dossier, blobs)
                if not isinstance(dossier, Dossier):
                    raise TypeError(
                        f"{found_dossier.key} output is {type(dossier).__name__}, not Dossier"
                    )
        cells: dict[str, Cell] = {}
        for column in COLUMNS:
            found = sources.get(column.key)
            if found is None:
                cells[column.key] = _attr_cell(attrs, column.key)
                continue
            status = section_status([found.node], mine, candidate, spec, registry)
            if status.state != "ok":
                cells[column.key] = _empty(status.state)
                continue
            model = _output(output[found.node], blobs)
            if not isinstance(model, found.model):
                raise TypeError(
                    f"{found.node} output for {candidate} is {type(model).__name__}, "
                    f"not {found.model.__name__}"
                )
            value, row = getattr(model, found.field), model.model_dump()
            cells[column.key] = Cell(raw=_raw(value), display=_display(value, found.unit, row), status="ok")
        rows.append(
            CampaignRow(
                candidate=candidate,
                name=str(attrs["name"]) if attrs.get("name") is not None else None,
                stratum=draw.stratum,
                batch=draw.batch,
                outcome=decision.outcome if decision else None,
                stage=decision.stage if decision else None,
                rule=decision.rule if decision else None,
                reason=decision.reason if decision else None,
                overall_stance=dossier.overall_stance if dossier is not None else None,
                run_id=run_id,
                cells=cells,
            )
        )
    return CampaignTable(campaign_id=campaign_id, columns=columns, rows=rows, source=source)
