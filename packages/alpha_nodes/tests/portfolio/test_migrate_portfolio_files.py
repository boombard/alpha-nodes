"""`scripts/migrate_portfolio_files.py`: the old portfolio-side files moved into the finance tables.

The fixture tree follows the old layout (portfolios, order tickets, import provenance JSON, notices log, holdings
YAML and alias file); the script is loaded by path since it lives outside every package.
"""

import importlib.util
import json
import os
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from alpha_nodes.portfolio.accounts import AccountSettings
from alpha_nodes.portfolio.models import PortfolioSpec
from alpha_nodes.portfolio.pg_store import PortfolioStore
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex
from pg_fixtures import fetch_rows

from .conftest import toy_cost_model
from .test_pg_store import _result, _ticket  # pyright: ignore[reportPrivateUsage]

_SCRIPT = Path(__file__).parents[4] / "scripts" / "migrate_portfolio_files.py"
CAMPAIGN = "campaign-a"
UNKNOWN = "campaign-gone"
ACCOUNT = "ig-uk"


def _write(path: Path, content: str, when: datetime | None = None) -> Path:
    """Write `content` and, when given, set the file's mtime (the script's clock for tickets and the holdings file)."""
    path.write_text(content)
    if when is not None:
        os.utime(path, (when.timestamp(), when.timestamp()))
    return path


def _day(month: int, day: int) -> datetime:
    return datetime(2026, month, day, 9, tzinfo=UTC)


@pytest.fixture(scope="module")
def script() -> ModuleType:
    """The migration script as a module."""
    spec = importlib.util.spec_from_file_location("migrate_portfolio_files", _SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def old_tree(tmp_path: Path, store_location: StoreLocation, portfolio_spec: PortfolioSpec, portfolio_store: PortfolioStore) -> Path:
    """An old-layout store under the store root; returns the campaign config path.

    Imports on 1 Nov (AAA 5) and 1 Dec (AAA 5, BBB 2); the holdings YAML (dated 5 Dec) adds CCC, so it differs
    from the latest import. Portfolio `p1` (campaign-a) holds tickets `t1` (3 Dec, after both imports) and
    `t2` (15 Nov, between them); `p2` belongs to a campaign that is not in the index.
    """
    index = PostgresRunIndex.open(store_location.index_dsn)
    try:
        index.start_campaign(CAMPAIGN, {}, "snap")
    finally:
        index.close()
    root = store_location.root
    config = tmp_path / "cfg" / "campaign.yaml"
    config.parent.mkdir(parents=True)
    block = {"base_currency": "GBP", "cost": toy_cost_model().model_dump(mode="json"), "min_trade_value": 250.0, "holdings": "holdings/main.yaml"}
    config.write_text(yaml.safe_dump({"portfolio": block}))
    holdings = config.parent / "holdings"
    holdings.mkdir()
    rows = [{"symbol": s, "shares": n} for s, n in {"AAA": 5, "BBB": 2, "CCC": 1}.items()]
    _write(holdings / "main.yaml", yaml.safe_dump(rows), _day(12, 5))
    (holdings / "holdings_aliases.yaml").write_text(yaml.safe_dump({"Aaa Plc": "AAA", "Bbb Corp": "BBB"}))

    (root / "holdings").mkdir(parents=True)
    for created, rows in ((_day(11, 1), {"AAA": 5.0}), (_day(12, 1), {"AAA": 5.0, "BBB": 2.0})):
        record = {
            "created_at": created.isoformat(), "out": "ignored.yaml",
            "draft": {"rows": [], "cash": None, "account_value": 4000.0}, "edits": {"Aaa Plc": "AAA", "Skip": None},
            "quantities": {"AAA": 5.0}, "confirmed": [{"symbol": s, "shares": n} for s, n in rows.items()],
            "image_sha256": ["ab" * 32], "meta": {"model": "test"},
        }  # fmt: skip
        (root / "holdings" / f"{created.strftime('%Y%m%dT%H%M%S')}Z.json").write_text(json.dumps(record))

    orders = root / "portfolios" / CAMPAIGN / "orders"
    orders.mkdir(parents=True)
    _write(root / "portfolios" / CAMPAIGN / "p1.json", _result("p1", spec=portfolio_spec).model_dump_json(), _day(11, 10))
    _write(orders / "t1.json", _ticket("t1", "p1").model_dump_json(), _day(12, 3))
    _write(orders / "t2.json", _ticket("t2", "p1").model_dump_json(), _day(11, 15))
    gone = root / "portfolios" / UNKNOWN
    gone.mkdir(parents=True)
    (gone / "p2.json").write_text(_result("p2", UNKNOWN, spec=portfolio_spec).model_dump_json())

    log = root / "campaigns" / CAMPAIGN / "notices.jsonl"
    log.parent.mkdir(parents=True)
    lines = [
        {"seq": 0, "kind": "ticket_saved", "at": _day(11, 15).isoformat(), "ticket_id": "t2"},
        {"seq": 1, "kind": "ticket_saved", "at": _day(12, 3).isoformat(), "ticket_id": "t1"},
    ]
    log.write_text("".join(json.dumps(line) + "\n" for line in lines))
    return config


@pytest.fixture
def migrate(script: ModuleType, old_tree: Path, store_location: StoreLocation) -> Callable[..., Any]:
    """`migrate(**kw)`: run the migration on the fixture tree for the account `ig-uk`."""
    return lambda **kw: script.migrate_portfolio_files(store_location.root, store_location, old_tree, ACCOUNT, **kw)


def _count(location: StoreLocation, table: str) -> int:
    return int(fetch_rows(location.index_dsn, f"SELECT count(*) FROM {table}")[0][0])


def test_migrates_account_from_config(migrate: Callable[..., Any], store_location: StoreLocation) -> None:
    migrate()
    store = PortfolioStore.open(store_location)
    try:
        account = store.get_account(ACCOUNT)
        assert account.settings.base_currency == "GBP"
        assert account.settings.min_trade_value == 250.0
        assert account.settings.cost == toy_cost_model()
        assert store.aliases(account.account_id) == {"Aaa Plc": "AAA", "Bbb Corp": "BBB"}
    finally:
        store.close()


def test_reuses_an_existing_account(migrate: Callable[..., Any], store_location: StoreLocation, portfolio_store: PortfolioStore) -> None:
    existing = portfolio_store.create_account(ACCOUNT, "other", AccountSettings(cost=toy_cost_model()))
    migrate()
    assert portfolio_store.get_account(ACCOUNT) == existing
    assert _count(store_location, "accounts") == 1


def test_migrates_imports_as_snapshots_with_provenance(migrate: Callable[..., Any], store_location: StoreLocation) -> None:
    report = migrate()
    rows = fetch_rows(
        store_location.index_dsn,
        "SELECT source, as_of, created_at, account_value, provenance->'image_sha256'->>0, provenance->'edits'->>'Aaa Plc'"
        " FROM holdings_snapshots ORDER BY created_at",
    )
    assert [r[0] for r in rows] == ["import", "import", "migrated"]
    assert rows[0][1] == date(2026, 11, 1) and rows[0][2] == _day(11, 1)
    assert rows[1][3] == 4000.0 and rows[1][4] == "ab" * 32 and rows[1][5] == "AAA"
    assert rows[2][1] == date(2026, 12, 5) and rows[2][2] == _day(12, 5) and rows[2][3] is None
    assert report.counts["snapshots"] == 3
    store = PortfolioStore.open(store_location)
    try:
        latest = store.latest_holdings(store.get_account(ACCOUNT).account_id)
    finally:
        store.close()
    assert latest is not None and {h.symbol: h.shares for h in latest.holdings} == {"AAA": 5.0, "BBB": 2.0, "CCC": 1.0}


def test_holdings_equal_to_latest_import_add_no_migrated_snapshot(
    migrate: Callable[..., Any], old_tree: Path, store_location: StoreLocation
) -> None:
    (old_tree.parent / "holdings" / "main.yaml").write_text(yaml.safe_dump([{"symbol": "BBB", "shares": 2}, {"symbol": "AAA", "shares": 5}]))
    migrate()
    sources = fetch_rows(store_location.index_dsn, "SELECT source FROM holdings_snapshots ORDER BY created_at")
    assert [r[0] for r in sources] == ["import", "import"]


def test_migrates_portfolios_and_tickets_with_ids(migrate: Callable[..., Any], store_location: StoreLocation) -> None:
    report = migrate()
    assert [r[0] for r in fetch_rows(store_location.index_dsn, "SELECT portfolio_id FROM portfolios")] == ["p1"]
    tickets = fetch_rows(store_location.index_dsn, "SELECT ticket_id, portfolio_id, created_at FROM order_tickets ORDER BY ticket_id")
    assert tickets == [("t1", "p1", _day(12, 3)), ("t2", "p1", _day(11, 15))]
    notices = fetch_rows(store_location.index_dsn, "SELECT kind, fields->>'ticket_id' FROM notices WHERE campaign_id = 'campaign-a' ORDER BY seq")
    assert notices == [("ticket_saved", "t2"), ("ticket_saved", "t1")]
    assert report.counts["portfolios"] == 1 and report.counts["tickets"] == 2 and report.counts["notices"] == 2
    assert report.counts["aliases"] == 2


def test_ticket_linked_to_latest_prior_snapshot(migrate: Callable[..., Any], store_location: StoreLocation) -> None:
    report = migrate()
    linked = dict(
        fetch_rows(
            store_location.index_dsn,
            "SELECT t.ticket_id, s.created_at FROM order_tickets t JOIN holdings_snapshots s USING (snapshot_id)",
        )
    )
    assert linked == {"t1": _day(12, 1), "t2": _day(11, 1)}
    assert any("t1" in w and "snapshot" in w for w in report.warnings)


def test_skips_portfolio_of_unknown_campaign(migrate: Callable[..., Any], store_location: StoreLocation) -> None:
    report = migrate()
    assert any("p2" in w and UNKNOWN in w for w in report.warnings)
    assert _count(store_location, "portfolios") == 1


def test_second_run_inserts_nothing(migrate: Callable[..., Any], store_location: StoreLocation) -> None:
    migrate()
    tables = ("accounts", "account_aliases", "holdings_snapshots", "holdings_rows", "portfolios", "order_tickets", "notices")
    before = {t: _count(store_location, t) for t in tables}
    again = migrate()
    assert {t: _count(store_location, t) for t in tables} == before
    assert sum(again.counts.values()) == 0


def test_dry_run_writes_nothing(migrate: Callable[..., Any], store_location: StoreLocation) -> None:
    report = migrate(dry_run=True)
    assert report.counts["snapshots"] == 3 and report.counts["portfolios"] == 1 and report.counts["tickets"] == 2
    for table in ("accounts", "account_aliases", "holdings_snapshots", "portfolios", "order_tickets", "notices"):
        assert _count(store_location, table) == 0


def test_ticket_without_any_snapshot_is_skipped(migrate: Callable[..., Any], old_tree: Path, store_location: StoreLocation) -> None:
    for record in (store_location.root / "holdings").glob("*.json"):
        record.unlink()
    (old_tree.parent / "holdings" / "main.yaml").unlink()
    report = migrate()
    assert _count(store_location, "order_tickets") == 0
    assert report.counts["tickets"] == 0 and report.counts["snapshots"] == 0
    assert any("t1" in w and "no holdings snapshot" in w for w in report.warnings)


def test_existing_alias_is_not_overwritten(migrate: Callable[..., Any], portfolio_store: PortfolioStore) -> None:
    account = portfolio_store.create_account(ACCOUNT, "ig", AccountSettings(cost=toy_cost_model()))
    portfolio_store.set_aliases(account.account_id, {"Aaa Plc": "ZZZ"})
    report = migrate()
    assert portfolio_store.aliases(account.account_id) == {"Aaa Plc": "ZZZ", "Bbb Corp": "BBB"}
    assert report.counts["aliases"] == 1  # only the name that was not there yet


def test_broker_names_the_new_account(migrate: Callable[..., Any], portfolio_store: PortfolioStore) -> None:
    migrate(broker="x")
    assert portfolio_store.get_account(ACCOUNT).broker == "x"
