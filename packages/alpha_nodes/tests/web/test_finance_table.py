"""The finance campaign table over the replayed M7 campaign store; see frontend.md, Views (`CampaignTable`)."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
from alpha_nodes.registry import build_registry
from alpha_nodes.web.finance.models import CampaignRow, CampaignTable
from alpha_nodes.web.finance.sections import merged_results, section_status
from alpha_nodes.web.finance.table import COLUMNS, build_campaign_table
from alpha_nodes.web.views.models import SourceNote
from lensgraph.campaign import CampaignConfig
from lensgraph.glossary import Glossary, contract_model, model_fields
from lensgraph.plan import NodeKey
from lensgraph.store.duckdb_index import DuckDBRunIndex
from lensgraph.store.files import FileBlobStore
from pydantic import BaseModel

from ..conftest import ToyStore

SOURCE = SourceNote(
    origin="index", live=False, stalled=False, last_activity=datetime(2026, 12, 6, tzinfo=UTC), note=None
)
DRAW_ORDER = ["VOD.L", "BP.L", "HSBA.L", "ASML.AS", "SAP.DE"]


class Env(BaseModel):
    """Everything a table test reads: the table and the readers it was built from."""

    model_config = {"arbitrary_types_allowed": True}

    campaign_id: str
    index: DuckDBRunIndex
    blobs: FileBlobStore
    table: CampaignTable


@pytest.fixture(scope="module")
def glossary() -> Glossary:
    return Glossary.load(FINANCE_GLOSSARY_DIR)


def _terms(glossary: Glossary) -> dict[str, str]:
    """`<Model>.<field>` -> glossary term for every node column (what TASK-97's `field_terms` gives)."""
    registry, terms = build_registry(), {}
    for column in COLUMNS:
        node, _, field = column.source.partition(".")
        if column.source.startswith("attrs.") or (model := contract_model(registry.get(node).output)) is None:
            continue
        if term := glossary.term_for(model, field):
            terms[f"{model.__name__}.{field}"] = term
    return terms


@pytest.fixture(scope="module")
def env(finance_campaign_store: ToyStore, glossary: Glossary) -> Iterator[Env]:
    root, campaign_id = finance_campaign_store.root, finance_campaign_store.campaign_id
    assert campaign_id is not None
    index = DuckDBRunIndex.open_read_only(root / "index.duckdb")
    blobs = FileBlobStore(root / "blobs")
    table = build_campaign_table(
        campaign_id, index, index, blobs, build_registry(), _terms(glossary), glossary.export(),
        source=SOURCE,
    )
    yield Env(campaign_id=campaign_id, index=index, blobs=blobs, table=table)
    index.close()


def row(env: Env, candidate: str) -> CampaignRow:
    return next(r for r in env.table.rows if r.candidate == candidate)


def stage_status(env: Env, candidate: str, source: str):
    """`section_status` of one column's node in the candidate's run (what its cell derives from)."""
    run_id = row(env, candidate).run_id
    assert run_id is not None
    spec = CampaignConfig.model_validate(env.index.campaign_record(env.campaign_id).config).campaign
    return section_status(
        [source.partition(".")[0]], env.index.node_results(run_id), candidate, spec, build_registry()
    )


def test_table_rows_every_draw_in_order(env: Env) -> None:
    draws = env.index.campaign_draws(env.campaign_id)
    assert [r.candidate for r in env.table.rows] == [d.candidate for d in draws] == DRAW_ORDER
    assert [(r.stratum, r.batch) for r in env.table.rows] == [(d.stratum, d.batch) for d in draws]
    assert env.table.campaign_id == env.campaign_id
    assert env.table.source == SOURCE
    by_stage = {r.candidate: (r.outcome, r.stage, r.rule) for r in env.table.rows}
    assert by_stage["SAP.DE"] == ("reject", "stage[0]", "lens_gate")
    assert by_stage["VOD.L"] == ("reject", "stage[1]", "metric_gate")
    assert by_stage["HSBA.L"] == ("reject", "stage[2]", "lens_gate")
    assert by_stage["BP.L"] == ("pass", "review", "review")
    assert row(env, "BP.L").name == "BP p.l.c."
    assert row(env, "BP.L").reason


def test_overall_stance_from_the_runs_dossier(env: Env) -> None:
    bp = row(env, "BP.L")
    (result,) = (r for r in env.index.node_results(bp.run_id or "") if r.key == NodeKey(name="dossier", candidate="BP.L"))
    dossier = env.blobs.get(result.output_hash or "")
    assert bp.overall_stance == dossier.overall_stance
    assert bp.overall_stance is not None
    assert row(env, "SAP.DE").overall_stance is not None  # a stage[0] reject keeps its partial dossier
    assert row(env, "VOD.L").overall_stance is None  # the node-stage run has no dossier


def test_price_gate_reject_has_price_cells_and_not_fetched_fundamentals(env: Env) -> None:
    cells = row(env, "SAP.DE").cells
    assert cells["momentum.total_return"].status == "ok"
    assert cells["momentum.total_return"].display == "5.35%"
    assert cells["volatility.annualised"].status == "not_fetched"  # price_behaviour no longer reads volatility (TASK-170)
    for key in ("capital_returns.roic_pretax_mean", "profitability.roe_mean", "valuation.pe"):
        assert (cells[key].status, cells[key].raw, cells[key].display) == ("not_fetched", None, None), key
    status = stage_status(env, "SAP.DE", "capital_returns.roic_pretax_mean")
    assert (status.state, status.stage, status.lenses) == ("not_fetched", "stage[1]", ["capital_returns"])


def test_pre_gate_reject_has_fundamental_cells(env: Env) -> None:
    cells = row(env, "VOD.L").cells
    assert cells["capital_returns.roic_pretax_mean"].status == "ok"
    roic = cells["capital_returns.roic_pretax_mean"].raw
    assert isinstance(roic, float)
    assert roic < 0.05  # why the metric gate rejected it
    assert cells["momentum.total_return"].status == "ok"
    for key in ("profitability.roe_mean", "valuation.pe"):  # only the stage[2] quality lens needs these
        assert cells[key].status == "not_fetched", key
    status = stage_status(env, "VOD.L", "profitability.roe_mean")
    assert (status.state, status.stage, status.lenses) == ("not_fetched", "stage[2]", ["quality_value"])


def test_accepted_row_has_formatted_cells_and_terms(env: Env) -> None:
    cells = row(env, "BP.L").cells
    unused = "fundamental_trend.revenue_cagr_3y"  # no stage of the M7 config runs it
    risk = ("volatility.annualised", "drawdown.max_drawdown")  # price_behaviour dropped them (TASK-170)
    expected = dict.fromkeys(cells, "ok") | dict.fromkeys([unused, *risk], "not_fetched")
    assert {k: c.status for k, c in cells.items()} == expected
    status = stage_status(env, "BP.L", unused)
    assert (status.state, status.stage, status.lenses) == ("not_fetched", None, [])
    assert set(cells) == {c.key for c in env.table.columns}
    assert cells["momentum.total_return"].display == "45.5%"
    assert cells["momentum.total_return"].raw == pytest.approx(0.4554685)
    assert cells["balance_sheet.debt_to_equity"].display is not None
    assert cells["balance_sheet.debt_to_equity"].display.endswith("×")
    assert cells["mcap_usd"].display == "USD 113bn"
    assert cells["sector"].raw == "Energy"
    column = next(c for c in env.table.columns if c.key == "profitability.roe_mean")
    assert column.term == "return-on-equity"
    assert column.label == "Return on equity"
    assert column.numeric


def test_columns_declared_once(glossary: Glossary) -> None:
    registry = build_registry()
    assert len({c.key for c in COLUMNS}) == len(COLUMNS)
    for column in COLUMNS:
        if column.source.startswith("attrs."):
            assert column.key == column.source.removeprefix("attrs.")
            continue
        node, _, field = column.source.partition(".")
        assert column.key == column.source
        model = contract_model(registry.get(node).output)  # a registered node
        assert model is not None
        assert field in model_fields(model), column.source  # a field of its output model


def test_table_columns_match_declaration(env: Env, glossary: Glossary) -> None:
    """Served columns are `COLUMNS` with the glossary term and its entry name as label."""
    assert [c.key for c in env.table.columns] == [c.key for c in COLUMNS]
    assert [c.source for c in env.table.columns] == [c.source for c in COLUMNS]
    labels = {e.id: e.name for e in glossary.export().entries}
    for column in env.table.columns:
        if column.term is not None:
            assert column.label == labels[column.term]


def test_undecided_candidate_has_no_run(env: Env, glossary: Glossary) -> None:
    """A drawn company with no decision yet (running campaign): no run, attrs cells only."""
    index = env.index
    draws = index.campaign_draws(env.campaign_id)
    decisions = index.campaign_decisions(env.campaign_id)

    class Partial:
        """The reader with one candidate's decisions hidden, as mid-campaign."""

        def __getattr__(self, name: str):
            return getattr(index, name)

        def campaign_decisions(self, campaign_id: str):
            return [d for d in decisions if d.candidate != "SAP.DE"]

    table = build_campaign_table(
        env.campaign_id, Partial(), index, env.blobs, build_registry(), _terms(glossary), None,  # type: ignore[arg-type]
        source=SOURCE,
    )
    sap = next(r for r in table.rows if r.candidate == "SAP.DE")
    assert [r.candidate for r in table.rows] == [d.candidate for d in draws]
    assert (sap.outcome, sap.stage, sap.run_id, sap.overall_stance) == (None, None, None, None)
    assert sap.cells["sector"].status == "ok"
    assert sap.cells["momentum.total_return"].status == "not_fetched"


class _Blobs:
    """The store's blobs with some hashes missing or swapped for another value."""

    def __init__(self, inner: FileBlobStore, missing: set[str], swapped: dict[str, object]) -> None:
        self.inner, self.missing, self.swapped = inner, missing, swapped

    def get(self, h: str) -> object:
        if h in self.missing:
            raise KeyError(h)
        return self.swapped[h] if h in self.swapped else self.inner.get(h)


def _hash(env: Env, candidate: str, node: str) -> str:
    merged = merged_results(env.index.campaign_decisions(env.campaign_id), candidate, env.index)
    output_hash = merged[node].output_hash
    assert output_hash is not None
    return output_hash


def _build(env: Env, glossary: Glossary, blobs: _Blobs) -> CampaignTable:
    return build_campaign_table(
        env.campaign_id, env.index, env.index, blobs, build_registry(), _terms(glossary), None,  # type: ignore[arg-type]
        source=SOURCE,
    )


def test_missing_blob_fails_loudly(env: Env, glossary: Glossary) -> None:
    blobs = _Blobs(env.blobs, {_hash(env, "BP.L", "momentum")}, {})
    with pytest.raises(LookupError, match=r"momentum\[BP\.L\].*missing"):
        _build(env, glossary, blobs)


def test_wrong_result_model_fails_loudly(env: Env, glossary: Glossary) -> None:
    blobs = _Blobs(env.blobs, set(), {_hash(env, "BP.L", "momentum"): "not a model"})
    with pytest.raises(TypeError, match="momentum output for BP.L is str, not MomentumResult"):
        _build(env, glossary, blobs)


def test_merged_results_deepest_run_wins_and_covers_node_stage(env: Env) -> None:
    decisions = env.index.campaign_decisions(env.campaign_id)
    merged = merged_results(decisions, "VOD.L", env.index)  # stage[0] and stage[1] runs
    assert {"momentum", "capital_returns"} <= set(merged)  # price nodes from stage[0], ROIC from stage[1]
    assert "quality_value" not in merged
    bp = merged_results(decisions, "BP.L", env.index)
    review_run = row(env, "BP.L").run_id
    assert bp["review"].key.candidate == "BP.L" and review_run is not None
    assert merged_results(decisions, "nobody", env.index) == {}


def test_wrong_typed_dossier_fails_loudly(env: Env, glossary: Glossary) -> None:
    blobs = _Blobs(env.blobs, set(), {_hash(env, "BP.L", "dossier"): "not a dossier"})
    with pytest.raises(TypeError, match=r"dossier\[BP\.L\] output is str, not Dossier"):
        _build(env, glossary, blobs)
