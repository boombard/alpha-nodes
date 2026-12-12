"""The finance company view over the replayed M7 campaign store; see frontend.md, Views (`CompanyView`).

The store (`web/conftest.py`): SAP.DE rejected at the price gate (stage[0]), VOD.L at the
`metric_gate` pre-gate (stage[1]), HSBA.L at the quality gate (stage[2]) and BP.L accepted after review.
"""

import subprocess
import sys
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
from alpha_nodes.registry import build_registry
from alpha_nodes.valuation import valuation_on
from alpha_nodes.web.finance import COLUMNS, build_company_view, read_profile
from alpha_nodes.web.finance.company import cite_anchors
from alpha_nodes.web.finance.models import CompanyView
from alpha_nodes.web.finance.price import valuation_history
from alpha_nodes.web.finance.sections import merged_results, stage_needing
from alpha_nodes.web.views.models import CitedView, SourceNote
from lensgraph.campaign import CampaignConfig
from lensgraph.glossary import Glossary
from lensgraph.plan import NodeResult
from lensgraph.sources import RateLimitPolicy, SourcesConfig
from lensgraph.store.duckdb_index import DuckDBRunIndex
from lensgraph.store.files import FileBlobStore

from ..conftest import ToyStore

SOURCE = SourceNote(
    origin="index", live=False, stalled=False, last_activity=datetime(2026, 12, 6, tzinfo=UTC), note=None
)
Build = Callable[..., CompanyView]


class Doctored:
    """A reader that forwards to `inner` but with `decisions` and per-run `node_results` replaced.

    Stands in for a campaign whose company is undecided, or whose node failed.
    """

    def __init__(
        self,
        inner: DuckDBRunIndex,
        decisions: bool = True,
        results: Callable[[list[NodeResult]], list[NodeResult]] = lambda r: r,
    ) -> None:
        self._inner, self._decisions, self._results = inner, decisions, results

    def campaign_decisions(self, campaign_id: str) -> Any:
        return self._inner.campaign_decisions(campaign_id) if self._decisions else []

    def node_results(self, run_id: str) -> list[NodeResult]:
        return self._results(self._inner.node_results(run_id))

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


@pytest.fixture(scope="module")
def index(finance_campaign_store: ToyStore) -> Iterator[DuckDBRunIndex]:
    reader = DuckDBRunIndex.open_read_only(finance_campaign_store.root / "index.duckdb")
    yield reader
    reader.close()


@pytest.fixture(scope="module")
def blobs(finance_campaign_store: ToyStore) -> FileBlobStore:
    return FileBlobStore(finance_campaign_store.root / "blobs")


@pytest.fixture(scope="module")
def glossary() -> Any:
    return Glossary.load(FINANCE_GLOSSARY_DIR).export()


@pytest.fixture(scope="module")
def build(finance_campaign_store: ToyStore, index: DuckDBRunIndex, blobs: FileBlobStore, glossary: Any) -> Build:
    """`build(candidate, reader=index)` -> the company view of the campaign store."""
    campaign_id = finance_campaign_store.campaign_id
    assert campaign_id is not None

    def make(candidate: str, reader: Any = None) -> CompanyView:
        reader = reader or index
        return build_company_view(
            campaign_id, candidate, reader, reader, blobs, build_registry(),
            store_root=finance_campaign_store.root, glossary=glossary, source=SOURCE,
        )  # fmt: skip

    return make


@pytest.fixture(scope="module")
def spec(finance_campaign_store: ToyStore, index: DuckDBRunIndex) -> Any:
    assert finance_campaign_store.campaign_id is not None
    record = index.campaign_record(finance_campaign_store.campaign_id)
    return CampaignConfig.model_validate(record.config).campaign


def lens(view: CompanyView, name: str):
    return next(entry for entry in view.verdict.lenses if entry.lens == name)


def test_accepted_company_all_sections_ok(build: Build) -> None:
    view = build("BP.L")

    assert view.header.name == "BP p.l.c."
    assert view.header.profile_status.state == "ok"
    assert (view.header.business_summary or "").startswith("BP p.l.c.")
    assert {f.key: f.raw for f in view.header.profile}["profile.exchange"] == "XLON"
    assert view.header.attrs["sector"] == "Energy"
    assert view.header.data_date is not None
    metrics = {m.key: m for m in view.header.key_metrics}
    assert set(metrics) == {c.source for c in COLUMNS if not c.source.startswith("attrs.")}
    assert metrics["momentum.total_return"].status.state == "ok"
    assert metrics["momentum.total_return"].display is not None
    assert metrics["fundamental_trend.revenue_cagr_3y"].status.state == "ok"  # quality_value reads it through revenue_cagr_3y_rank (TASK-184)

    assert view.financials.status.state == "ok"
    assert view.financials.currency == "USD" and view.financials.scale == "millions"
    assert view.financials.provider == "yfinance"
    assert view.financials.periods == sorted(view.financials.periods) and view.financials.periods
    revenue = next(line for line in view.financials.lines if line.key == "revenue")
    assert revenue.label == "Revenue" and revenue.term == "revenue"
    assert len(revenue.values) == len(revenue.display) == len(revenue.caveats) == len(view.financials.periods)

    assert view.price.status.state == "ok"
    assert len(view.price.charts) == 2
    assert "trend.pct_above_ma" in {f.key for f in view.price.facts}  # derived from total_return (TASK-177)
    labels = {f.key: f.label for f in view.price.valuation_facts}
    assert labels["valuation.pe"] == "P/E"  # fallback: the field name with its abbreviation
    assert view.financials.notes == []  # currency and scale are on the section, not a note
    assert view.price.valuation_status.state == "ok"
    assert {"valuation.pe", "valuation.earnings_yield"} <= {f.key for f in view.price.valuation_facts}
    assert len(view.price.valuation_charts) == 2

    assert view.verdicts.status.state == "ok" and view.verdicts.candidate is not None
    claims = view.verdicts.candidate.claims
    assert claims and all(ref is not None for c in claims for ref in c.cites.values())
    assert all(ref in view.verdicts.cited for c in claims for ref in c.cites.values() if ref)
    assert view.review.status.state == "ok" and view.review.review is not None

    assert view.data.status.state == "ok"
    assert {d.dataset for d in view.data.datasets} == {"prices", "profile", "fundamentals", "fx"}
    assert all(d.provider == "yfinance" and d.rows > 0 for d in view.data.datasets)

    assert (view.verdict.outcome, view.verdict.stopped_at) == ("pass", "review")
    assert view.verdict.overall_stance is not None
    assert [(e.lens, e.status) for e in view.verdict.lenses] == [("price_behaviour", "ok"), ("quality_value", "ok")]
    assert all(e.stance is not None and e.confidence is not None for e in view.verdict.lenses)
    assert view.verdict.review_flags == []
    assert view.run_id is not None


def test_price_gate_reject_financials_not_fetched(build: Build, spec: Any) -> None:
    view = build("SAP.DE")

    assert view.verdict.outcome == "reject" and view.verdict.stopped_at == "stage[0]"
    assert view.financials.status.model_dump() == {
        "state": "not_fetched", "stage": "stage[1]", "lenses": ["capital_returns"], "error": None, "derived": [],
    }  # the pre-gate node stage, not the first AI stage
    stage, needing = stage_needing("valuation", spec, build_registry()) or (None, [])
    assert view.price.valuation_status.model_dump() == {
        "state": "not_fetched", "stage": stage, "lenses": needing, "error": None, "derived": [],
    }
    assert stage == "stage[2]"
    assert view.price.status.state == "ok" and len(view.price.charts) == 2  # trend facts derived from total_return
    assert "trend.pct_above_ma" in {f.key for f in view.price.facts}
    assert view.price.valuation_charts == []
    assert lens(view, "price_behaviour").status == "ok"
    quality = lens(view, "quality_value")
    assert (quality.status, quality.not_run_stage, quality.stance) == ("not_run", "stage[2]", None)
    assert view.verdicts.status.state == "ok"  # a partial dossier from the lens that ran
    assert view.review.status.state == "not_fetched" and view.review.review is None
    assert view.header.profile_status.state == "ok"  # the profile was gathered with the population


def test_pre_gate_reject_has_financials_and_no_ai_verdicts(build: Build, index: DuckDBRunIndex, finance_campaign_store: ToyStore) -> None:
    view = build("VOD.L")

    assert (view.verdict.outcome, view.verdict.stopped_at, view.verdict.rule) == ("reject", "stage[1]", "metric_gate")
    assert "roic_pretax_mean" in (view.verdict.reason or "")
    assert view.financials.status.state == "ok" and view.financials.lines
    quality = lens(view, "quality_value")
    assert (quality.status, quality.not_run_stage) == ("not_run", "stage[2]")
    assert view.verdict.overall_stance is None and view.verdict.review_flags == []
    assert view.verdicts.status.state == "not_fetched" and view.verdicts.status.stage == "stage[2]"
    assert view.verdicts.candidate is None and view.verdicts.cited == {} and view.verdicts.anchors == {}
    assert view.review.status.state == "not_fetched" and view.review.review is None
    assert view.price.status.state == "ok"  # price nodes ran at stage[0]; trend etc. are derived (TASK-177)
    assert view.run_id != build("BP.L").run_id


def test_quality_gate_reject_abstained_lens(build: Build) -> None:
    view = build("HSBA.L")
    quality = lens(view, "quality_value")
    assert (quality.status, quality.stance) == ("abstained", None)
    assert view.verdict.stopped_at == "stage[2]" and view.verdicts.status.state == "ok"


def test_drawn_undecided_company_header_only(build: Build, index: DuckDBRunIndex) -> None:
    view = build("BP.L", Doctored(index, decisions=False))

    assert view.run_id is None
    assert view.header.attrs["sector"] == "Energy" and view.header.name == "BP p.l.c."
    assert view.header.data_date is None
    assert all(m.status.state == "not_fetched" for m in view.header.key_metrics)
    assert view.verdict.outcome is None and view.verdict.overall_stance is None
    assert [(e.lens, e.status, e.not_run_stage) for e in view.verdict.lenses] == [
        ("price_behaviour", "not_run", "stage[0]"), ("quality_value", "not_run", "stage[2]"),
    ]  # fmt: skip
    expected = {
        "financials": ("stage[1]", ["capital_returns"]),
        "price": ("stage[0]", ["price_behaviour"]),
        "verdicts": ("stage[0]", []),
        "review": ("review", []),
        "data": ("stage[0]", ["price_behaviour"]),
    }
    sections = {
        "financials": view.financials.status, "price": view.price.status, "verdicts": view.verdicts.status,
        "review": view.review.status, "data": view.data.status,
    }  # fmt: skip
    for name, status in sections.items():
        assert (status.state, status.stage, status.lenses) == ("not_fetched", *expected[name]), name
    assert view.price.valuation_status.state == "not_fetched"
    assert view.financials.lines == [] and view.price.charts == [] and view.data.datasets == []


def test_failed_node_section_failed(build: Build, index: DuckDBRunIndex) -> None:
    def fail_fundamentals(results: list[NodeResult]) -> list[NodeResult]:
        return [
            r.model_copy(update={"status": "failed", "error": "fundamentals boom", "output_hash": None})
            if r.key.name == "fundamentals" else r
            for r in results
        ]  # fmt: skip

    view = build("BP.L", Doctored(index, results=fail_fundamentals))

    assert (view.financials.status.state, view.financials.status.error) == ("failed", "fundamentals boom")
    assert view.financials.lines == []
    fundamentals = next(d for d in view.data.datasets if d.dataset == "fundamentals")
    assert fundamentals.status.state == "failed" and fundamentals.rows == 0
    assert view.price.status.state == "ok"  # other sections are untouched


@pytest.fixture
def holding_sources(finance_campaign_store: ToyStore) -> Iterator[None]:
    """Another process holds `sources.duckdb` open, as a running campaign would."""
    holder = subprocess.Popen(
        [sys.executable, "-c",
         "import duckdb, sys, time; c = duckdb.connect(sys.argv[1]); print('ready', flush=True); time.sleep(60)",
         str(finance_campaign_store.root / "sources.duckdb")],
        stdout=subprocess.PIPE, text=True,
    )  # fmt: skip
    try:
        assert holder.stdout is not None and holder.stdout.readline().strip() == "ready"
        yield
    finally:
        holder.kill()
        holder.wait()


def test_profile_unavailable_when_store_locked(build: Build, holding_sources: None) -> None:
    view = build("BP.L")

    status = view.header.profile_status
    assert (status.state, status.error) == ("unavailable", "source store in use by a running campaign")
    assert view.header.business_summary is None and view.header.profile == []
    assert view.header.attrs["sector"] == "Energy" and view.header.name == "BP p.l.c."  # the snapshot attrs still show
    assert view.financials.status.state == "ok"


def test_profile_unavailable_when_source_store_missing(
    finance_campaign_store: ToyStore, index: DuckDBRunIndex, blobs: FileBlobStore, tmp_path: Path
) -> None:
    assert finance_campaign_store.campaign_id is not None
    view = build_company_view(
        finance_campaign_store.campaign_id, "BP.L", index, index, blobs, build_registry(),
        store_root=tmp_path, glossary=None, source=SOURCE,
    )  # fmt: skip
    assert (view.header.profile_status.state, view.header.profile_status.error) == ("unavailable", "no source store")
    assert not (tmp_path / "sources.duckdb").exists()  # a read-only open never creates the file


def test_company_not_drawn_raises(build: Build) -> None:
    with pytest.raises(KeyError):
        build("NOPE.L")


def test_valuation_history_uses_valuation_on(build: Build, index: DuckDBRunIndex, blobs: FileBlobStore) -> None:
    view = build("BP.L")
    run_id = view.run_id
    assert run_id is not None
    decisions = index.campaign_decisions("m7")
    merged = merged_results(decisions, "BP.L", index)
    hashes = {n: merged[n].output_hash for n in ("prices", "fundamentals", "fx")}
    frames = {n: blobs.get(h) for n, h in hashes.items() if h is not None}
    pe_chart, yield_chart = view.price.valuation_charts

    assert pe_chart.x == yield_chart.x and len(pe_chart.x) >= 3
    expected = [valuation_on(frames["prices"], frames["fundamentals"], frames["fx"], day) for day in pe_chart.x]
    assert pe_chart.series["pe"] == [r.pe for r in expected]
    assert yield_chart.series["earnings_yield"] == [r.earnings_yield for r in expected]
    # BP's 2024 net income is below 1% of revenue, so that year's P/E is None by design (with a note);
    # its earnings yield stays, so the history is not vacuous.
    assert any(v is not None for v in yield_chart.series["earnings_yield"])


def _history_inputs(fundamentals_rows: Callable[..., pd.DataFrame], first_bar: str = "2016-12-05") -> tuple:
    """Weekly GBP prices from `first_bar` to 2026-12-04, no fx rows, and annual fundamentals 2022-2025.

    Net income is 100 on revenue 1000 except 2024 (5, below 1% of revenue); no filing dates.
    """
    days = pd.date_range(first_bar, "2026-12-04", freq="7D")
    prices = pd.DataFrame({"date": days, "close": [10.0 + i / 100 for i in range(len(days))], "currency": "GBP"})
    fx = pd.DataFrame({"entity": [], "date": pd.to_datetime([]), "usd_per_unit": []})
    rows = [
        {"period_end": f"{y}-12-31", "revenue": 1000.0, "net_income": 5.0 if y == 2024 else 100.0 + y - 2022,
         "shares_outstanding": 10.0}
        for y in range(2022, 2026)
    ]  # fmt: skip
    return prices, fundamentals_rows(*rows), fx


def test_valuation_history_values_each_year_on_its_known_date(fundamentals_rows: Callable[..., pd.DataFrame]) -> None:
    prices, fundamentals, fx = _history_inputs(fundamentals_rows)
    pe_chart, yield_chart = valuation_history(prices, fundamentals, fx)
    expected_days = [date(y, 12, 31) + timedelta(days=90) for y in range(2022, 2026)]
    assert pe_chart.x == yield_chart.x == expected_days
    assert "became known" in pe_chart.title and "became known" in yield_chart.title
    expected = [valuation_on(prices, fundamentals, fx, d) for d in expected_days]
    assert pe_chart.series["pe"] == [r.pe for r in expected]
    assert yield_chart.series["earnings_yield"] == [r.earnings_yield for r in expected]
    # 2022's point uses 2022's own earnings (net income 100, 10 shares)
    first = expected[0]
    assert first.market_cap is not None and first.earnings_yield == pytest.approx(100.0 / first.market_cap)


def test_valuation_history_notes_explain_a_missing_pe(fundamentals_rows: Callable[..., pd.DataFrame]) -> None:
    prices, fundamentals, fx = _history_inputs(fundamentals_rows)
    pe_chart, yield_chart = valuation_history(prices, fundamentals, fx)
    i = pe_chart.x.index(date(2025, 3, 31))  # the 2024 report
    assert pe_chart.series["pe"][i] is None and yield_chart.series["earnings_yield"][i] is not None
    result = valuation_on(prices, fundamentals, fx, date(2025, 3, 31))
    assert pe_chart.notes["pe"][i] == result.field_notes["pe"]
    assert yield_chart.notes["earnings_yield"][i] is None
    assert pe_chart.notes["pe"][0] is None  # nothing to say about a clean point


def test_valuation_history_notes_a_missing_price(fundamentals_rows: Callable[..., pd.DataFrame]) -> None:
    prices, fundamentals, fx = _history_inputs(fundamentals_rows, first_bar="2023-06-01")
    pe_chart, yield_chart = valuation_history(prices, fundamentals, fx)
    assert pe_chart.series["pe"][0] is None
    assert pe_chart.notes["pe"][0] == "no price on or before 2023-03-31"
    assert yield_chart.notes["earnings_yield"][0] == "no price on or before 2023-03-31"


def test_valuation_history_notes_a_missing_fx_rate(fundamentals_rows: Callable[..., pd.DataFrame]) -> None:
    prices, fundamentals, fx = _history_inputs(fundamentals_rows)
    usd = prices.assign(currency="USD")
    pe_chart, _ = valuation_history(usd, fundamentals, fx)
    assert pe_chart.series["pe"][0] is None
    assert pe_chart.notes["pe"][0] == "no FX rate USD->GBP on 2023-03-31"


def test_valuation_history_notes_an_older_period(fundamentals_rows: Callable[..., pd.DataFrame]) -> None:
    prices, fundamentals, fx = _history_inputs(fundamentals_rows)
    fundamentals.loc[fundamentals["period_end"] == "2025-12-31", "shares_outstanding"] = float("nan")
    _, yield_chart = valuation_history(prices, fundamentals, fx)
    note = yield_chart.notes["earnings_yield"][-1]
    assert note is not None and "2024-12-31" in note


def test_valuation_history_empty_without_periods(fundamentals_rows: Callable[..., pd.DataFrame]) -> None:
    prices, _, fx = _history_inputs(fundamentals_rows)
    assert valuation_history(prices, fundamentals_rows(), fx) == []


def test_company_view_never_fetches(build: Build, index: DuckDBRunIndex, finance_campaign_store: ToyStore) -> None:
    """Built over a read-only index and a read-only source store: nothing is written anywhere."""
    sources = finance_campaign_store.root / "sources.duckdb"
    before = sources.stat().st_mtime_ns
    build("BP.L")
    assert sources.stat().st_mtime_ns == before


def test_cite_anchors_point_at_shown_values(build: Build) -> None:
    view = build("BP.L")
    anchors = view.verdicts.anchors
    assert set(anchors) == set(view.verdicts.cited) and anchors
    line_keys = {line.key for line in view.financials.lines}
    price_keys = {f.key for f in (*view.price.facts, *view.price.valuation_facts)}
    metric_keys = {m.key for m in view.header.key_metrics}
    for cited_id, anchor in anchors.items():
        tab, _, key = anchor.partition("#")
        cite = view.verdicts.cited[cited_id].cite
        shown = {"financials": line_keys, "price": price_keys, "overview": metric_keys, "verdicts": set(view.verdicts.cited)}
        assert key in shown[tab], (cite, anchor)
    by_cite = {view.verdicts.cited[i].cite: a for i, a in anchors.items()}
    assert by_cite["momentum.total_return"] == "price#momentum.total_return"  # the price section is ok, so it wins over the header metric
    assert by_cite["profitability.roe_mean"] == "overview#profitability.roe_mean"


def test_cite_anchor_rules() -> None:
    def cited(cite: str) -> CitedView:
        return CitedView(id=f"h:{cite}", cite=cite, source_hash="h", kind="field")

    views = {v.id: v for v in map(cited, ["annual_fundamentals.revenue", "annual_fundamentals.nope", "valuation.pe", "momentum.total_return", "news[n1]", "annual_fundamentals"])}
    anchors = cite_anchors(views, ["revenue"], ["valuation.pe", "momentum.total_return"], ["momentum.total_return"])
    assert anchors == {
        "h:annual_fundamentals.revenue": "financials#revenue",
        "h:annual_fundamentals.nope": "verdicts#h:annual_fundamentals.nope",
        "h:valuation.pe": "price#valuation.pe",
        "h:momentum.total_return": "price#momentum.total_return",
        "h:news[n1]": "verdicts#h:news[n1]",
        "h:annual_fundamentals": "verdicts#h:annual_fundamentals",
    }


def test_profile_read_ignores_other_configured_providers(
    finance_campaign_store: ToyStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second dataset whose provider cannot be built (no EDGAR credentials) leaves the profile ok."""
    monkeypatch.delenv("ALPHA_NODES_SEC_USER_AGENT", raising=False)
    root = finance_campaign_store.root
    sources = SourcesConfig(
        catalog="alpha_nodes.catalog:CATALOG",
        providers={"profile": ["yfinance"], "fundamentals": ["edgar"]},
        limits={"edgar": RateLimitPolicy(per_second=1)},
    )
    profile, status = read_profile(root, sources, "BP.L", date(2026, 12, 6))
    assert status.state == "ok" and profile is not None and profile["exchange"] == "XLON"
    assert not (root / "provider_cache" / "edgar").exists()


PRICE_VIEW_NODES = {"total_return", "momentum", "price_chart", "trend", "volatility", "drawdown"}


def _without(*names: str) -> Callable[[list[NodeResult]], list[NodeResult]]:
    """A `Doctored` results transform dropping the node results called `names`."""
    return lambda results: [r for r in results if r.key.name not in names]


def test_price_section_is_derived_when_no_stage_ran_the_price_nodes(build: Build, index: DuckDBRunIndex) -> None:
    """The GAMA.L case: prices (and total_return) are stored, the display nodes never ran."""
    view = build("BP.L", reader=Doctored(index, results=_without("momentum", "price_chart", "trend", "volatility", "drawdown")))

    assert view.price.status.state == "ok"
    assert view.price.status.derived == ["momentum", "price_chart", "trend", "volatility", "drawdown"]
    assert len(view.price.charts) == 2
    assert {f.key: f.status.derived for f in view.price.facts}["momentum.total_return"] == ["momentum"]
    metrics = {m.key: m for m in view.header.key_metrics}
    assert metrics["momentum.total_return"].status.state == "ok"
    assert metrics["momentum.total_return"].display is not None
    assert metrics["momentum.total_return"].status.derived == ["momentum"]


def test_price_section_derives_total_return_from_stored_prices(build: Build, index: DuckDBRunIndex) -> None:
    view = build("BP.L", reader=Doctored(index, results=_without(*PRICE_VIEW_NODES)))

    assert view.price.status.state == "ok"
    assert set(view.price.status.derived) == PRICE_VIEW_NODES
    assert len(view.price.charts) == 2


def test_price_section_not_fetched_without_stored_prices(build: Build, index: DuckDBRunIndex) -> None:
    view = build("BP.L", reader=Doctored(index, results=_without("prices", *PRICE_VIEW_NODES)))

    assert view.price.status.state == "not_fetched"
    assert view.price.charts == [] and view.price.facts == []


def test_failed_price_node_is_not_recomputed(build: Build, index: DuckDBRunIndex) -> None:
    def fail_total_return(results: list[NodeResult]) -> list[NodeResult]:
        return [
            r.model_copy(update={"status": "failed", "error": "boom", "output_hash": None})
            if r.key.name == "total_return" else r
            for r in results
        ]

    view = build("BP.L", reader=Doctored(index, results=fail_total_return))

    assert view.price.status.state == "failed" and view.price.status.error == "boom"
    assert view.price.charts == []


def test_stored_price_outputs_are_not_marked_derived(build: Build) -> None:
    view = build("BP.L")

    assert view.price.status.derived == ["trend", "volatility", "drawdown"]  # the nodes this store's stages never ran
    assert all(not f.status.derived for f in view.price.facts if f.key.startswith("momentum."))
    assert all(f.status.derived == [f.key.split(".")[0]] for f in view.price.facts if f.key.startswith("trend."))


def test_header_metric_says_failed_when_the_price_section_failed(build: Build, index: DuckDBRunIndex) -> None:
    def fail_total_return(results: list[NodeResult]) -> list[NodeResult]:
        kept = [r for r in results if r.key.name not in {"momentum", "price_chart"}]
        return [
            r.model_copy(update={"status": "failed", "error": "boom", "output_hash": None})
            if r.key.name == "total_return" else r
            for r in kept
        ]

    view = build("BP.L", reader=Doctored(index, results=fail_total_return))

    metric = {m.key: m for m in view.header.key_metrics}["momentum.total_return"]
    assert metric.status.state == "failed" and metric.status.error == "boom"
