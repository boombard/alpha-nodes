"""`alpha-nodes backtest` end to end on a store seeded through a fake feed, run offline (replays a whole backtest, so `e2e`)."""

import asyncio
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import yaml
from alpha_nodes.backtest.models import BacktestReport
from alpha_nodes.backtest.run import load_backtest_config, run_backtest
from alpha_nodes.backtest.storage import list_backtests
from alpha_nodes.cli import main
from alpha_nodes.datasets import DATASETS
from click.testing import CliRunner
from evaluation.conftest import PriceFeed
from lensgraph.config import Settings
from lensgraph.sources import FakeClock
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from pg_fixtures import open_source_store

pytestmark = pytest.mark.e2e

class YFinanceNamedFeed(PriceFeed):
    """The fake feed under the name the config's providers list, so the offline CLI store serves what it stored."""

    name = "yfinance"


SYMBOLS = [f"S{i}.L" for i in range(8)]
CONFIG = {
    "sources": {
        "catalog": "alpha_nodes.catalog:CATALOG",
        "providers": {d: ["yfinance"] for d in ("listings", "profile", "fx", "prices")},
    },
    "backtest": {
        "markets": [{"name": "GB", "calendar_mic": "XLON", "symbols": SYMBOLS}],
        "history_start": "2023-01-01",
        "start": "2024-03-01",
        "min_peers": 3,
        "signals": [{"signal_id": "mom", "source": "peer_distribution", "field": "mom_6_1"}],
        "evidence": {"window": "expanding", "min_months": 3},
        "blend": {},
        "candidates": {"mode": "quota", "per_region": {"Europe": 6}},
        "portfolio": {
            "base_currency": "GBP", "account_value": 40000, "max_weight": 0.3, "max_names": 5,
            "sector_cap": None, "cov_window": 26, "min_trade_value": 100.0,
            "cost": {"buy_bps": {"GB": 50}, "sell_bps": {"GB": 10}, "flat_fee": {"GB": 5}, "source": "test"},
        },
        "arms": [{"name": "base"}],
    },
}  # fmt: skip


@pytest.fixture
def seeded_store(tmp_path: Path, store_env: StoreLocation) -> Path:
    """A store root whose source store already holds the eight symbols' prices, profiles and GBP fx."""
    root = tmp_path / "store"
    root.mkdir()
    now = datetime.now(UTC)  # the CLI reads the system clock: prices must reach today to count as fresh
    feed = YFinanceNamedFeed(
        dict.fromkeys(SYMBOLS, date(2023, 1, 2)), now.date(),
        profiles={s: {} for s in SYMBOLS}, fx={"GBP": 1.25},
    )  # fmt: skip
    location = StoreLocation.from_settings(Settings(), root)
    fake = open_source_store(
        location.sources_dsn, FileBlobStore(location.raw_blobs),
        {d: DATASETS[d] for d in ("listings", "profile", "fx", "prices")},
        {d: [feed] for d in ("listings", "profile", "fx", "prices")}, clock=FakeClock(now),
    )  # fmt: skip
    config_path = tmp_path / "seed.yaml"
    config_path.write_text(yaml.safe_dump(CONFIG))
    asyncio.run(run_backtest(load_backtest_config(config_path).backtest, fake))
    fake.close()
    return root


def test_cli_prints_report_and_saves_json_that_loads(seeded_store: Path, tmp_path: Path) -> None:
    config = tmp_path / "bt_tiny.yaml"
    config.write_text(yaml.safe_dump(CONFIG))
    result = CliRunner().invoke(main, ["backtest", str(config), "--store", str(seeded_store), "--offline"])
    assert result.exit_code == 0, result.output
    assert result.stdout.startswith(f"config: {config}\n")
    assert "Biases and assumptions" in result.stdout and "screen_equal" in result.stdout
    *_, id_line, path_line = result.stdout.rstrip().splitlines()
    (listing,) = list_backtests(seeded_store)
    assert id_line == f"id: {listing.id}" and path_line == str(listing.path)
    assert listing.config_name == "bt_tiny" and listing.path.parent == seeded_store / "backtest"
    report = BacktestReport.model_validate_json(listing.path.read_text())
    assert report.id == listing.id and [a.arm for a in report.arms] == ["base"]
    assert report.arms[0].months


def test_cli_out_writes_there(seeded_store: Path, tmp_path: Path) -> None:
    config = tmp_path / "bt_tiny.yaml"
    config.write_text(yaml.safe_dump(CONFIG))
    out = tmp_path / "elsewhere" / "report.json"
    result = CliRunner().invoke(
        main, ["backtest", str(config), "--store", str(seeded_store), "--out", str(out), "--offline"]
    )
    assert result.exit_code == 0, result.output
    assert result.stdout.rstrip().splitlines()[-1] == str(out)
    assert BacktestReport.model_validate_json(out.read_text()).config_name == "bt_tiny"


def test_cli_bad_config_exits_2(tmp_path: Path) -> None:
    config = tmp_path / "bad.yaml"
    config.write_text(yaml.safe_dump({**CONFIG, "extra": 1}))
    assert CliRunner().invoke(main, ["backtest", str(config)]).exit_code == 2
