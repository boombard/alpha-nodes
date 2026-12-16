"""The Backtests view: stored reports listed and opened through the API (design/frontend.md, Views)."""

from datetime import date
from pathlib import Path

import pytest
from alpha_nodes.backtest.models import BacktestReport
from alpha_nodes.backtest.storage import save_backtest
from alpha_nodes.web import routes
from alpha_nodes.web.finance.backtests import build_backtest_list, build_backtest_view
from alpha_nodes.web.finance.models import BacktestListView, BacktestView
from alpha_nodes.web.server.app import create_app
from fastapi.testclient import TestClient
from lensgraph.store.location import StoreLocation

from ..backtest.conftest import portfolio_spec, report, spec  # noqa: F401  (fixtures: the tiny report)


def _later(base: BacktestReport) -> BacktestReport:
    """The same report created a day later (so a new id)."""
    doc = {k: v for k, v in base.model_dump(mode="json").items() if k != "id"}
    return BacktestReport.model_validate({**doc, "created_at": "2026-12-16T12:00:00Z"})


@pytest.fixture
def root(tmp_path: Path, report: BacktestReport) -> Path:  # noqa: F811
    """A store root holding the tiny report and a second one created a day later."""
    save_backtest(report, tmp_path)
    save_backtest(_later(report), tmp_path)
    return tmp_path


def test_list_returns_saved_runs_newest_first(root: Path) -> None:
    view = build_backtest_list(root)
    assert [i.created_at.day for i in view.items] == [16, 15]
    assert view.items[0].arms == ["base"]
    assert (view.items[0].start, view.items[0].end) == (date(2010, 1, 29), date(2010, 2, 26))


def test_view_nav_matches_returns_frame(report: BacktestReport) -> None:  # noqa: F811
    view = build_backtest_view(report)
    assert set(view.nav) == {"base", "screen_equal"}
    assert view.nav["base"] == [(date(2010, 1, 29), pytest.approx(1.10)), (date(2010, 2, 26), pytest.approx(1.10 * 0.95))]
    frame = report.returns_frame()
    base = frame[frame.series == "base"]
    assert [v for _, v in view.nav["base"]] == pytest.approx(list(base.nav))
    assert view.drawdown["base"][0][1] == 0.0
    assert view.drawdown["base"][1][1] == pytest.approx(-0.05)
    assert view.performance[0].series == "base"


def test_view_holdings_per_month(report: BacktestReport) -> None:  # noqa: F811
    view = build_backtest_view(report)
    months = view.holdings["base"]
    assert [m.date for m in months] == [date(2010, 1, 29), date(2010, 2, 26)]
    by_symbol = {p.symbol: p for p in months[0].positions}
    assert by_symbol["AAA.L"].weight == 0.6
    assert by_symbol["AAA.L"].trade == pytest.approx(0.1)
    assert by_symbol["AAA.L"].region == "Europe" and by_symbol["AAA.L"].sector == "Energy"
    assert by_symbol["BBB.L"].weight == 0.0 and by_symbol["BBB.L"].trade == pytest.approx(-0.1)
    assert by_symbol["BBB.L"].sector is None


def test_view_lists_biases(report: BacktestReport) -> None:  # noqa: F811
    view = build_backtest_view(report)
    assert view.notes == ["survivorship"]
    assert view.biases  # the standing biases are always listed


def test_routes_serve_views_and_unknown_id_is_404(store_location: StoreLocation, report: BacktestReport) -> None:  # noqa: F811
    save_backtest(report, store_location.root)
    save_backtest(_later(report), store_location.root)
    client = TestClient(create_app(store_location))
    listing = BacktestListView.model_validate(client.get(routes.BACKTESTS).json())
    first = listing.items[0]
    assert first.created_at.day == 16
    got = client.get(routes.BACKTEST.format(backtest_id=first.id))
    assert got.status_code == 200
    assert BacktestView.model_validate(got.json()).id == first.id
    assert client.get(routes.BACKTEST.format(backtest_id="bt-nope")).status_code == 404
    assert client.get(routes.BACKTEST.format(backtest_id="..")).status_code == 404
