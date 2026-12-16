"""M8.2 contracts: view/event/finance models, schema and hash, routes, toy stores."""

import json
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

import pytest
from alpha_nodes.portfolio.models import CostModel, ExecutionSpec
from alpha_nodes.web import routes
from alpha_nodes.web.events.models import (
    CampaignEvent,
    CampaignFinished,
    CampaignStarted,
    ChangeNotice,
    DecisionsRecorded,
    DrawsRecorded,
    NodeFinished,
    RunEvent,
    RunFinished,
    RunLinked,
    RunStarted,
)
from alpha_nodes.web.finance import CONTRACT_MODELS, contract_schema, schema_hash
from alpha_nodes.web.finance.models import (
    AccountUpdate,
    AccountView,
    BacktestListView,
    BacktestView,
    CampaignTable,
    CompanyHeader,
    CompanyView,
    DataSection,
    FinancialsSection,
    HoldingsConfirmRequest,
    HoldingsDraftView,
    OrderTicketPage,
    OrderTicketView,
    PortfolioEmpty,
    PortfolioSummary,
    PortfolioView,
    PriceSection,
    ReviewSection,
    SectionStatus,
    Shown,
    SymbolOption,
    VerdictsSection,
    VerdictStrip,
)
from alpha_nodes.web.schema import GENERIC_MODELS
from alpha_nodes.web.schema import schema_hash as generic_hash
from alpha_nodes.web.views.models import (
    CampaignListItem,
    CampaignView,
    CitedView,
    RunListItem,
    RunSummary,
    RunView,
    SourceNote,
)
from lensgraph.campaign.models import (
    CampaignRecord,
    CampaignRunLink,
    CandidateDecision,
    DrawRecord,
)
from lensgraph.glossary import GlossaryExport
from lensgraph.plan import NodeKey, NodeResult
from lensgraph.plangraph import PlanGraph
from lensgraph.records import LLMCall, RunInfo
from lensgraph.store.pg_index import PostgresRunIndex
from pydantic import BaseModel, TypeAdapter, ValidationError

if TYPE_CHECKING:
    from ..conftest import ToyStore

NOW = datetime(2026, 1, 1, tzinfo=UTC)
SOURCE = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)
OK = SectionStatus(state="ok")
INFO = RunInfo(run_id="r1", status="ok", started_at=NOW, finished_at=NOW)
RECORD = CampaignRecord(campaign_id="c1", config={}, snapshot_hash="s", started_at=NOW,
                        finished_at=None, status="running", result_hash=None)
COST = CostModel(buy_bps={"GB": 50.0}, sell_bps={"GB": 5.0}, flat_fee={"GB": 3.0}, source="test")
DRAW = DrawRecord(batch=0, stratum="s", candidate="a")
DECISION = CandidateDecision(candidate="a", stratum="s", batch=0, stage="stage[0]", outcome="reject",
                             rule="r", reason="x", run_id="r1")
RESULT = NodeResult(key=NodeKey(name="n", candidate="a"), status="ok", output_hash="h", cache_hit=False)


def _company_view() -> CompanyView:
    return CompanyView(
        campaign_id="c1", candidate="a", run_id=None,
        header=CompanyHeader(candidate="a", name=None, attrs={}, profile=[], profile_status=OK,
                             business_summary=None, key_metrics=[], data_date=date(2026, 1, 1)),
        verdict=VerdictStrip(outcome=None, stopped_at=None, rule=None, reason=None,
                             overall_stance=None, lenses=[], review_flags=[]),
        financials=FinancialsSection(status=OK, currency=None, scale=None, provider=None,
                                     periods=[], lines=[], notes=[]),
        price=PriceSection(status=OK, charts=[], facts=[], valuation_status=OK,
                           valuation_charts=[], valuation_facts=[]),
        verdicts=VerdictsSection(status=OK, candidate=None, cited={}, anchors={}),
        review=ReviewSection(status=OK, review=None),
        data=DataSection(status=OK, datasets=[], fx_notes=[]),
        source=SOURCE,
    )


MINIMAL: dict[type[BaseModel], Callable[[], BaseModel]] = {
    RunView: lambda: RunView(
        summary=RunSummary(run_id="r1", status="ok", started_at=NOW, finished_at=NOW, config={},
                           node_counts={"ok": 1}, cache_hits=0, llm_input_tokens=0,
                           llm_output_tokens=0, llm_cost_usd=None),
        plan=PlanGraph(nodes=[], edges=[]), candidates=[], cited={}, llm_calls=[], source=SOURCE),
    RunListItem: lambda: RunListItem(run_id="r1", status="ok", started_at=NOW, finished_at=None,
                                     campaign_id=None, candidates=2, llm_cost_usd=None, source=SOURCE),
    CampaignListItem: lambda: CampaignListItem(
        campaign_id="c1", status="ok", started_at=NOW, finished_at=None, brief=None, strata_attr=None,
        strata=["a"], target_total=None, accepted=0, evaluated=0, llm_cost_usd=None, source=SOURCE),
    CampaignView: lambda: CampaignView(
        campaign_id="c1", status="ok", started_at=NOW, finished_at=None, config={}, brief=None,
        strata_attr=None, snapshot_hash=None, members=0, excluded=0, snapshot_notes=[], funnel=[],
        strata=[], shortfall=[], stop_reason=None, draws=[DRAW], decisions=[DECISION], runs=[],
        evaluated=0, accepted=[], llm_cost_usd=None, source=SOURCE),
    CampaignTable: lambda: CampaignTable(campaign_id="c1", columns=[], rows=[], source=SOURCE),
    CompanyView: _company_view,
    HoldingsDraftView: lambda: HoldingsDraftView(
        draft_id="d1", campaign_id="c1", rows=[], cash=Shown(raw=None, display=None), cash_currency=None,
        account_value=Shown(raw=None, display=None), suggested_account_value=Shown(raw=None, display=None),
        account_value_note=None, base_currency="GBP", all_ok=True, expires_at=NOW, members=[]),
    HoldingsConfirmRequest: lambda: HoldingsConfirmRequest(draft_id="d1", edits={"Odd Name": None}, account_value=1.0),
    OrderTicketView: lambda: OrderTicketView(
        ticket_id="t", campaign_id="c1", portfolio_id="p", as_of=date(2026, 1, 1), base_currency="GBP",
        account_value=Shown(raw=1.0, display="1.00 GBP"), placement="sells first", orders=[], skipped=[],
        cash_left=Shown(raw=1.0, display="1.00 GBP"), worst_case_cash=Shown(raw=1.0, display="1.00 GBP"),
        total_cost=Shown(raw=0.0, display="0.00 GBP"), turnover=Shown(raw=0.0, display="0.0%"), shortfall=[], notes=[]),
    OrderTicketPage: lambda: OrderTicketPage(
        campaign_id="c1", ticket=None, account=None, commands=[], import_enabled=True, import_note=None, max_images=5, max_image_mb=10, terms={}),
    SymbolOption: lambda: SymbolOption(symbol="A", name="Alpha"),
    AccountView: lambda: AccountView(
        account_id="a1", name="toy", broker="ig", base_currency="GBP", min_trade_value=500.0, cost=COST,
        execution=ExecutionSpec(), created_at=NOW, updated_at=NOW),
    AccountUpdate: lambda: AccountUpdate(
        name="toy", broker="ig", base_currency="GBP", min_trade_value=500.0, cost=COST, execution=ExecutionSpec()),
    BacktestListView: lambda: BacktestListView(items=[]),
    BacktestView: lambda: BacktestView(
        id="bt-1", config_name="c", created_at=NOW, start=date(2026, 1, 1), end=date(2026, 2, 1), performance=[],
        nav={"base": [(date(2026, 1, 1), 1.0)]}, drawdown={}, holdings={}, notes=[], biases=[]),
    PortfolioEmpty: lambda: PortfolioEmpty(campaign_id="c1", command="alpha-nodes portfolio <config> --campaign c1"),
    PortfolioView: lambda: PortfolioView(
        campaign_id="c1", rows=[], trades=[], not_held=[], evidence=[], notes=[], terms={},
        summary=PortfolioSummary(
            portfolio_id="p", created_at=NOW, formation_date=date(2026, 1, 1), policy="mean_variance",
            base_currency="GBP", account_value=1.0, names_held=0, ex_ante_vol=Shown(raw=None, display=None),
            cash=Shown(raw=1.0, display="100.0%"), sector_weights=[], region_weights=[],
            total_trade_cost=Shown(raw=0.0, display="0.00 GBP"), turnover=Shown(raw=0.0, display="0.0%"), binding=[],
        ),
    ),
    ChangeNotice: lambda: ChangeNotice(log="run", id="r1", seq=3),
    GlossaryExport: lambda: GlossaryExport(schema_version=1, content_hash="h", entries=[]),
}


def test_cited_view_terms_default_empty() -> None:
    cited = CitedView(id="i", cite="c", source_hash="h", kind="value")
    assert cited.terms == {}


@pytest.mark.parametrize("model", CONTRACT_MODELS, ids=lambda m: m.__name__)
def test_contract_models_roundtrip(model: type[BaseModel]) -> None:
    instance = MINIMAL[model]()
    again = model.model_validate_json(instance.model_dump_json())
    assert again == instance


def test_every_contract_model_has_a_minimal_instance() -> None:
    assert set(CONTRACT_MODELS) == set(MINIMAL)
    assert set(GENERIC_MODELS) <= set(CONTRACT_MODELS)


def test_view_models_frozen_and_strict() -> None:
    with pytest.raises(ValidationError):
        SourceNote.model_validate({**SOURCE.model_dump(), "bogus": 1})
    with pytest.raises(ValidationError):
        SourceNote.model_validate({**SOURCE.model_dump(), "live": "maybe"})
    with pytest.raises(ValidationError):
        SOURCE.live = True  # type: ignore[misc]
    with pytest.raises(ValidationError):
        CampaignTable.model_validate({**MINIMAL[CampaignTable]().model_dump(), "extra": 1})


def test_events_discriminated() -> None:
    run_events = [
        RunStarted(seq=0, at=NOW, info=INFO, config={"a": 1}, plan=PlanGraph(nodes=[], edges=[])),
        NodeFinished(seq=1, at=NOW, result=RESULT),
        RunFinished(seq=2, at=NOW, info=INFO,
                    llm_calls=[LLMCall(run_id="r1", candidate=None, node="n", model="m", attempts=1,
                                       input_tokens=1, output_tokens=1, cost_usd=None)]),
    ]
    campaign_events = [
        CampaignStarted(seq=0, at=NOW, record=RECORD),
        DrawsRecorded(seq=1, at=NOW, draws=[DRAW]),
        RunLinked(seq=2, at=NOW, link=CampaignRunLink(run_id="r1", batch=0, stage="stage[0]")),
        DecisionsRecorded(seq=3, at=NOW, decisions=[DECISION]),
        CampaignFinished(seq=4, at=NOW, record=RECORD),
    ]
    for adapter, events in ((TypeAdapter(RunEvent), run_events), (TypeAdapter(CampaignEvent), campaign_events)):
        for event in events:
            parsed = adapter.validate_json(json.dumps(adapter.dump_python(event, mode="json")))
            assert parsed == event and type(parsed) is type(event)
        with pytest.raises(ValidationError):
            adapter.validate_python({"kind": "nope", "seq": 0, "at": NOW})
    with pytest.raises(ValidationError):  # a campaign event is not a run event
        TypeAdapter(RunEvent).validate_python(campaign_events[1].model_dump())


def test_schema_hash_stable_and_sensitive() -> None:
    assert schema_hash() == schema_hash() and len(schema_hash()) == 16
    assert len(CONTRACT_MODELS) > len(GENERIC_MODELS)
    assert schema_hash() != generic_hash(GENERIC_MODELS)
    schema = contract_schema()
    assert set(schema) == {"$defs", *(m.__name__ for m in CONTRACT_MODELS)}

    class RunListItem2(RunListItem):
        extra_field: int = 0

    base = generic_hash(GENERIC_MODELS)
    assert base == generic_hash(GENERIC_MODELS)
    assert generic_hash([*GENERIC_MODELS, RunListItem2]) != base
    changed = [RunListItem2 if m is RunListItem else m for m in GENERIC_MODELS]
    assert generic_hash(changed) != base


def test_routes_are_unique_and_under_api() -> None:
    paths = {k: v for k, v in vars(routes).items() if k.isupper() and isinstance(v, str)}
    assert "CAMPAIGN_TABLE" in paths and "GLOSSARY_SNAPSHOT" in paths
    assert len(set(paths.values())) == len(paths)
    assert all(p == routes.API or p.startswith(routes.API + "/") for p in paths.values())


def test_toy_stores_finished(toy_run_store: "ToyStore", toy_campaign_store: "ToyStore") -> None:
    assert toy_run_store.run_id is not None and (toy_run_store.root / "blobs").is_dir()
    index = PostgresRunIndex.open(toy_run_store.location.index_dsn)
    try:
        assert index.run_info(toy_run_store.run_id).status == "ok"
    finally:
        index.close()

    cid = toy_campaign_store.campaign_id
    assert cid is not None and (toy_campaign_store.root / "blobs").is_dir()
    index = PostgresRunIndex.open(toy_campaign_store.location.index_dsn)
    try:
        assert index.campaign_record(cid).status == "ok"
        assert index.campaign_draws(cid)
        decisions = index.campaign_decisions(cid)
        assert any(d.stage == "stage[0]" and d.outcome == "reject" for d in decisions)
    finally:
        index.close()
