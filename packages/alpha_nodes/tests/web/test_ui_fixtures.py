"""The UI's vitest fixtures validate against the contract models and the route table."""

import json
from pathlib import Path

import pytest
from alpha_nodes.web import routes
from alpha_nodes.web.finance.models import CampaignTable, CompanyView, PortfolioEmpty, PortfolioView
from alpha_nodes.web.views import CampaignListItem, CampaignView, RunListItem, RunView
from lensgraph.glossary import GlossaryExport
from pydantic import BaseModel, TypeAdapter

FIXTURES = Path(__file__).resolve().parents[3] / "alpha-nodes-ui" / "fixtures"

MODELS: dict[str, type[BaseModel] | TypeAdapter] = {
    "run-view": RunView,
    "runs": TypeAdapter(list[RunListItem]),
    "campaign-view": CampaignView,
    "campaign-table": CampaignTable,
    "glossary": GlossaryExport,
    "portfolio": PortfolioView,
    "portfolio-empty": PortfolioEmpty,
    "company-accepted": CompanyView,
    "company-price-reject": CompanyView,
    "company-metric-reject": CompanyView,
    "campaigns": TypeAdapter(list[CampaignListItem]),
}


def _load(name: str) -> object:
    return json.loads((FIXTURES / f"{name}.json").read_text())


@pytest.mark.parametrize("name", sorted(MODELS))
def test_ui_fixtures_validate(name: str) -> None:
    model = MODELS[name]
    data = _load(name)
    if isinstance(model, TypeAdapter):
        assert model.validate_python(data)
    else:
        model.model_validate(data)


def test_routes_fixture_matches_routes_module() -> None:
    expected = {
        name: value
        for name, value in vars(routes).items()
        if name.isupper() and isinstance(value, str)
    }
    assert _load("routes") == expected


def test_runs_fixture_has_a_campaign_run_and_a_standalone_run() -> None:
    items = TypeAdapter(list[RunListItem]).validate_python(_load("runs"))
    assert {i.campaign_id is None for i in items} == {True, False}


def test_campaign_fixtures_describe_one_campaign_and_a_stalled_one() -> None:
    view = CampaignView.model_validate(_load("campaign-view"))
    table = CampaignTable.model_validate(_load("campaign-table"))
    items = TypeAdapter(list[CampaignListItem]).validate_python(_load("campaigns"))
    assert table.campaign_id == view.campaign_id
    assert view.campaign_id in {i.campaign_id for i in items}
    assert any(i.source.stalled for i in items)


def test_company_fixtures_are_an_accepted_and_a_price_rejected_company() -> None:
    accepted = CompanyView.model_validate(_load("company-accepted"))
    rejected = CompanyView.model_validate(_load("company-price-reject"))
    assert accepted.verdict.outcome == "pass" and accepted.financials.status.state == "ok"
    assert rejected.verdict.stopped_at == "stage[0]" and rejected.financials.status.state == "not_fetched"


def test_company_metric_fixture_is_a_metric_gate_reject() -> None:
    view = CompanyView.model_validate(_load("company-metric-reject"))
    assert view.verdict.outcome == "reject"
    assert (view.verdict.stopped_at, view.verdict.rule) == ("stage[1]", "metric_gate")
    assert view.financials.status.state == "ok"
