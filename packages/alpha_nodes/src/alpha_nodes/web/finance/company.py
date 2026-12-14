"""The finance `CompanyView` builder: one company of one campaign as plain data.

See documentation/design/frontend.md, Views (`CompanyView`). It reads only through `CampaignReader`,
`RunReader`, the blob store and a read-only open of the source store, and never fetches, so it works
on running, aborted and finished campaigns alike. Node outputs come from `merged_results` (a node
stage's run is partial); the dossier, review and verdict strip come from the company's last run only
(F13). Section statuses come from `section_status`.
"""

import re
from collections.abc import Mapping, Sequence
from datetime import UTC
from functools import cache
from typing import Any

import pandas as pd
from lensgraph.campaign.models import CampaignSpec, CandidateDecision, PopulationSnapshot
from lensgraph.glossary import GlossaryExport
from lensgraph.plan import NodeResult
from lensgraph.registry import NodeRegistry
from lensgraph.sources import SourcesConfig
from lensgraph.store.base import BlobStore, CampaignReader, RunReader
from lensgraph.store.location import StoreLocation
from lensgraph.verdict import Dossier

from ...datasets import DATASETS
from ...metrics import PeriodWindow, ValuationResult
from ..views.cited import json_safe
from ..views.glossary import field_names, field_terms
from ..views.models import CitedView, SourceNote
from ..views.run import candidate_view
from .models import (
    CompanyHeader,
    CompanyView,
    DataSection,
    DatasetProvenance,
    Fact,
    LensStance,
    ReviewSection,
    SectionStatus,
    VerdictsSection,
    VerdictStrip,
)
from .price import (
    DERIVED_NODES,
    PEER_FACT_NODES,
    TOTAL_RETURN,
    VALUATION_FACT_NODES,
    derived_names,
    price_section,
)
from .profile import read_profile
from .sections import company_run, merged_results, section_status
from .statements import financials_section, statement_line_keys
from .table import ATTRS, COLUMNS, cell_raw, column_source, display_value, stored_output

FETCH_NODES = ("prices", "profile", "fundamentals", "news", "fx")
"""The fetch nodes, in the order the Data section lists them; a dataset has its node's name."""
FUNDAMENTAL_CALCS = (
    "profitability", "balance_sheet", "cash_generation", "fundamental_trend", "capital_returns",
    "valuation", "valuation_change",
)
"""Calc nodes whose results carry the `field_periods` / `field_depth` caveats shown on statements."""
VALUATION_SOURCES = ("prices", "fundamentals", "fx")
"""The fetch nodes the valuation history is recomputed from; the valuation section needs them too."""
PROFILE_FACTS = ("exchange", "country", "trading_currency", "reporting_currency", "sector", "industry")
"""Profile columns shown as header facts (the name and business summary have their own places)."""
PROFILE_LABELS = {"country": "Company country"}
"""Header labels that differ from the humanised column name: the profile's country is the company's, not the listing's."""

_CITE = re.compile(r"^(?P<name>[^.\[\]]+)(?:\.(?P<field>.+))?")
_STAGE = re.compile(r"^stage\[(\d+)\]$")
_OK = SectionStatus(state="ok")


def cite_anchors(
    cited: Mapping[str, CitedView],
    line_keys: Sequence[str],
    price_keys: Sequence[str],
    metric_keys: Sequence[str],
) -> dict[str, str]:
    """`CitedView.id` -> "<tab>#<anchor>" of where that cited value is also shown on the page.

    A statement line cite (`annual_fundamentals.<line>`) -> `financials#<line key>`; a price or
    valuation fact (`<node>.<field>`) -> `price#<fact key>`; a header key metric ->
    `overview#<fact key>`, in that order of preference; anything else -> `verdicts#<cited id>`.
    """
    anchors: dict[str, str] = {}
    for view_id, view in cited.items():
        match = _CITE.match(view.cite)
        name, field = (match["name"], match["field"]) if match else (view.cite, None)
        key = f"{name}.{field}"
        if name == "annual_fundamentals" and field in line_keys:
            anchors[view_id] = f"financials#{field}"
        elif key in price_keys:
            anchors[view_id] = f"price#{key}"
        elif key in metric_keys:
            anchors[view_id] = f"overview#{key}"
        else:
            anchors[view_id] = f"verdicts#{view_id}"
    return anchors


def _stage_index(stage: str, spec: CampaignSpec) -> int:
    """The index of a decision's stage label; "acceptance" and "review" come after every stage."""
    match = _STAGE.match(stage)
    return int(match[1]) if match else len(spec.stages)


def _lens_stage(spec: CampaignSpec, lens: str) -> str | None:
    """The stage that runs `lens` (the first lens stage listing it), as "stage[k]"; None if none does."""
    return next((f"stage[{k}]" for k, s in enumerate(spec.stages) if lens in s.lenses), None)


def _next_lens_stage(spec: CampaignSpec, after: int) -> str | None:
    """The first lens stage with an index above `after` (-1 = any), as "stage[k]"."""
    return next(
        (f"stage[{k}]" for k, s in enumerate(spec.stages) if k > after and s.lenses), None
    )


def _strip(
    spec: CampaignSpec, last: CandidateDecision | None, dossier: Dossier | None, review_flags: list[str]
) -> VerdictStrip:
    """The verdict strip: the last decision, the dossier's stance and each final-stage lens."""
    lenses: list[LensStance] = []
    for lens in spec.stage_lenses(len(spec.stages) - 1):
        verdict = next((v for v in dossier.verdicts if v.lens == lens), None) if dossier else None
        if verdict is None:
            lenses.append(
                LensStance(
                    lens=lens, status="not_run", stance=None, confidence=None,
                    not_run_stage=_lens_stage(spec, lens),
                )
            )
        else:
            lenses.append(
                LensStance(
                    lens=lens, status=verdict.status, stance=verdict.stance,
                    confidence=verdict.coverage, not_run_stage=None,
                )
            )
    return VerdictStrip(
        outcome=last.outcome if last else None,
        stopped_at=last.stage if last else None,
        rule=last.rule if last else None,
        reason=last.reason if last else None,
        overall_stance=dossier.overall_stance if dossier else None,
        lenses=lenses,
        review_flags=review_flags,
    )


def _aggregator(config: Mapping[str, Any]) -> str | None:
    """The panel's aggregator node named in a stored run config (its `dossier` output), if any."""
    panel = config.get("panel")
    return panel.get("aggregator", "dossier") if isinstance(panel, dict) else None


def _provenance(
    node: str, result: NodeResult, status: SectionStatus, blobs: BlobStore
) -> DatasetProvenance:
    """Provider, size, latest known-at and suspect rows of one fetch node's stored frame."""
    if status.state != "ok":
        return DatasetProvenance(
            dataset=node, node=node, status=status, provider=None, rows=0, known_at_max=None,
            suspect_rows=[],
        )
    frame = stored_output(result, blobs)
    assert isinstance(frame, pd.DataFrame)
    providers = list(dict.fromkeys(frame["provider"])) if "provider" in frame else []
    known = frame["known_at"].dropna() if "known_at" in frame else pd.Series(dtype="datetime64[ns, UTC]")
    keys = [c for c in (*DATASETS[node].key_columns, "entity") if c in frame]
    suspect = frame[frame["quality"] == "suspect"] if "quality" in frame else frame.iloc[0:0]
    return DatasetProvenance(
        dataset=node,
        node=node,
        status=status,
        provider=" + ".join(providers) or None,
        rows=len(frame),
        known_at_max=known.max().to_pydatetime() if len(known) else None,
        suspect_rows=[
            {**{k: json_safe(row[k]) for k in keys}, "reasons": list(row["quality_reasons"])}
            for _, row in suspect.iterrows()
        ],
    )


def _fx_notes(valuation: Any) -> list[str]:
    """Notes on the fx conversion behind the valuation: the rate applied, or that none was found."""
    if not isinstance(valuation, ValuationResult):
        return []
    trading, reporting, day = valuation.trading_currency, valuation.currency, valuation.price_date
    if not (trading and reporting and day):
        return []
    if valuation.fx_rate is None:
        return [
            f"no fx rate from {trading} to {reporting} on {day}: market cap and the fields built on it are not computed"
        ]
    if trading != reporting:
        return [f"{trading} converted to {reporting} at {valuation.fx_rate:.4g} on {day}"]
    return []


def build_company_view(
    campaign_id: str,
    candidate: str,
    reader: CampaignReader,
    runs: RunReader,
    blobs: BlobStore,
    registry: NodeRegistry,
    *,
    store: StoreLocation,
    glossary: GlossaryExport | None,
    source: SourceNote,
) -> CompanyView:
    """The `CompanyView` of `candidate` in `campaign_id`, from what the campaign gathered.

    Node outputs are merged across the company's decision runs (`merged_results`, deepest run
    winning); the dossier, its review and the verdict strip come from the last run only. A section
    whose nodes did not run says why through `section_status`; a company drawn but not decided has
    the header from its snapshot attrs and `not_fetched` everywhere else. The profile is read from
    the source store (`read_profile`); a store that cannot be opened gives
    `profile_status` `unavailable` and leaves the snapshot attrs showing. Nothing is fetched.

    Args:
        store: where the source database lives (the profile is read from it).
        glossary: names metrics and statement lines and gives them term ids; None leaves both bare.
        source: where `reader` and `runs` got their data from, passed on as `CompanyView.source`.

    Raises:
        KeyError: `candidate` was not drawn by the campaign.
    """
    record = reader.campaign_record(campaign_id)
    spec = CampaignSpec.model_validate(record.config["campaign"])
    if candidate not in {d.candidate for d in reader.campaign_draws(campaign_id)}:
        raise KeyError(candidate)
    snapshot = blobs.get(record.snapshot_hash)
    assert isinstance(snapshot, PopulationSnapshot)
    attrs = next((m.attrs for m in snapshot.members if m.id == candidate), {})
    decisions = reader.campaign_decisions(campaign_id)
    last = next((d for d in reversed(decisions) if d.candidate == candidate), None)
    run_id = company_run(decisions, candidate)
    merged = merged_results(decisions, candidate, runs)  # node-stage runs are partial
    results = list(merged.values())
    terms = field_terms(glossary) if glossary else {}
    names = {e.id: e.name for e in glossary.entries} if glossary else {}

    def status_of(*nodes: str) -> SectionStatus:
        return section_status(nodes, results, candidate, spec, registry)

    @cache
    def stored(node: str) -> Any:
        """The output of `node` for this company, or None when it did not run ok."""
        found = merged.get(node)
        return stored_output(found, blobs) if found is not None and found.status in ("ok", "recovered") else None

    # data (first: the header's data date comes from it)
    datasets = [
        _provenance(n, merged[n], status_of(n), blobs) for n in FETCH_NODES if n in merged
    ]
    ok_data = next((d.status for d in datasets if d.status.state == "ok"), None)
    data_status = ok_data or next((d.status for d in datasets), None) or status_of("prices")
    data = DataSection(status=data_status, datasets=datasets, fx_notes=_fx_notes(stored("valuation")))
    known = [d.known_at_max for d in datasets if d.known_at_max is not None]

    # financials
    financials_status = status_of("annual_fundamentals", "fundamentals")
    calcs = {n: m for n in FUNDAMENTAL_CALCS if isinstance(m := stored(n), PeriodWindow)}
    financials = financials_section(
        stored("annual_fundamentals"), stored("fundamentals"), calcs, financials_status, terms, glossary
    )

    # price
    def price_status() -> SectionStatus:
        """`failed` if a price node ran and failed; `ok` (with the nodes the viewer computes) if the
        total-return frame is stored or derivable from the stored prices; else the prices' status."""
        for node in (TOTAL_RETURN, *DERIVED_NODES):
            if (status := status_of(node)).state == "failed":
                return status
        if stored(TOTAL_RETURN) is None and stored("prices") is None:
            return status_of("prices")
        return SectionStatus(state="ok", derived=derived_names({n for n in (TOTAL_RETURN, *DERIVED_NODES) if stored(n) is not None}))

    wanted = (TOTAL_RETURN, *DERIVED_NODES, *PEER_FACT_NODES, *VALUATION_FACT_NODES, *VALUATION_SOURCES)
    price = price_section(
        {n: out for n in wanted if (out := stored(n)) is not None},
        price_status(),
        status_of("valuation", *VALUATION_SOURCES),
        terms,
        field_names(glossary) if glossary else {},
        node_params=record.config.get("nodes", {}),
        candidate=candidate,
    )

    # header
    profile, profile_status = read_profile(
        store,
        SourcesConfig.model_validate(record.config["sources"]) if record.config.get("sources") else None,
        candidate,
        record.started_at.astimezone(UTC).date(),  # the store's as_of cutoff is the end of a UTC day
    )
    profile = profile or {}
    name = profile.get("name") or attrs.get("name")
    metrics: list[Fact] = []
    for column in (c for c in COLUMNS if not c.source.startswith(ATTRS)):
        found = column_source(column, registry)
        status = status_of(found.node)
        value, display = None, None
        derived = next((f for f in price.facts if f.key == column.key), None)
        if found.node in DERIVED_NODES and status.state == "not_fetched":
            if derived is not None:
                metrics.append(derived.model_copy(update={"label": names.get(derived.term or "", column.label)}))
                continue
            if price.status.state == "failed":  # header and Price tab say the same thing
                status = price.status
        if status.state == "ok":
            model = stored(found.node)
            if not isinstance(model, found.model):
                raise TypeError(f"{found.node} output for {candidate} is not {found.model.__name__}")
            value = getattr(model, found.field)
            display = display_value(value, found.unit, model.model_dump())
        term = terms.get(f"{found.model.__name__}.{found.field}")
        metrics.append(
            Fact(
                key=column.key, label=names.get(term or "", column.label), term=term,
                raw=cell_raw(value), display=display, status=status,
            )
        )
    header = CompanyHeader(
        candidate=candidate,
        name=None if name is None else str(name),
        attrs={k: json_safe(v) for k, v in attrs.items()},
        profile=[
            Fact(
                key=f"profile.{c}", label=PROFILE_LABELS.get(c, c.replace("_", " ").capitalize()),
                term=terms.get(f"ProfileSchema.{c}"), raw=profile[c],
                display=None if profile[c] is None else str(profile[c]), status=profile_status,
            )
            for c in PROFILE_FACTS
            if c in profile
        ],
        profile_status=profile_status,
        business_summary=profile.get("business_summary"),
        key_metrics=metrics,
        data_date=max(known).date() if known else None,
    )

    # verdicts, review and the strip (the last run only)
    found_view = candidate_view(run_id, candidate, runs, blobs, field_terms=terms) if run_id else None
    candidate_model, cited = found_view if found_view is not None else (None, {})
    verdicts_status = _OK
    if candidate_model is None:
        dossier_status = SectionStatus(state="not_fetched")
        aggregator = _aggregator(runs.run_config(run_id)) if run_id is not None else None
        if run_id is not None and aggregator is not None:
            dossier_status = section_status(
                [aggregator], runs.node_results(run_id), candidate, spec, registry
            )
        verdicts_status = (
            dossier_status
            if dossier_status.state == "failed"
            else SectionStatus(
                state="not_fetched",
                stage=_next_lens_stage(spec, _stage_index(last.stage, spec) if last else -1),
            )
        )
    review_status = status_of("review")
    if review_status.state == "not_fetched":
        review_status = SectionStatus(state="not_fetched", stage="review" if spec.review else None)
    dossier_record = candidate_model.record if candidate_model else None
    review = dossier_record.review if dossier_record else None
    strip = _strip(
        spec, last, dossier_record.dossier if dossier_record else None, [f.code for f in review.flags] if review else []
    )
    verdicts = VerdictsSection(
        status=verdicts_status,
        candidate=candidate_model,
        cited=cited,
        anchors=cite_anchors(
            cited,
            [line.key for line in financials.lines] or statement_line_keys(),
            [f.key for f in (*price.facts, *price.valuation_facts)],
            [m.key for m in metrics],
        ),
    )
    return CompanyView(
        campaign_id=campaign_id,
        candidate=candidate,
        run_id=run_id,
        header=header,
        verdict=strip,
        financials=financials,
        price=price,
        verdicts=verdicts,
        review=ReviewSection(status=review_status, review=review),
        data=data,
        source=source,
    )
