"""The UI's vitest fixtures validate against the contract models and the route table."""

import json
from pathlib import Path

import pytest
from alpha_nodes.web import routes
from alpha_nodes.web.views import RunListItem, RunView
from pydantic import BaseModel, TypeAdapter

FIXTURES = Path(__file__).resolve().parents[3] / "alpha-nodes-ui" / "fixtures"

MODELS: dict[str, type[BaseModel] | TypeAdapter] = {
    "run-view": RunView,
    "runs": TypeAdapter(list[RunListItem]),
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
