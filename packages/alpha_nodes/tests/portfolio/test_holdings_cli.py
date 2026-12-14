"""`alpha-nodes holdings import`, driven in-process with `CliRunner` over a toy campaign, seeded closes and a scripted model."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from alpha_nodes.cli import main
from alpha_nodes.portfolio.pg_store import PortfolioStore
from click.testing import CliRunner
from lensgraph.campaign.models import CampaignResult, PopulationSnapshot
from lensgraph.llm import LLMProfile, ProfileRegistry
from lensgraph.store.files import FileBlobStore
from lensgraph.store.pg_index import PostgresRunIndex
from lensgraph.types import CandidateRef
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from .conftest import CAMPAIGN, MARKETS, SYMBOLS, location_of

NAMES = ["Alpha Resources PLC", "Bravo Bank PLC", "Charlie Oil PLC", "Delta Pharma PLC", "Echo Corp", "Foxtrot Inc", "Golf Health Inc", "Hotel Group"]
IMAGE = b"\x89PNG\r\n\x1a\nsynthetic"


@pytest.fixture
def store(tmp_path: Path, _store_databases) -> Path:
    """A store with a finished toy campaign whose snapshot members carry a name and a listing country."""
    blobs = FileBlobStore(tmp_path / "blobs")
    snapshot = PopulationSnapshot(members=sorted(
        (CandidateRef(id=s, attrs={"name": n, "listing_country": m}) for s, n, m in zip(SYMBOLS, NAMES, MARKETS, strict=True)),
        key=lambda c: c.id,
    ))  # fmt: skip
    index = PostgresRunIndex.open(location_of(tmp_path).index_dsn)
    try:
        index.start_campaign(CAMPAIGN, {}, blobs.put(snapshot))
        result = CampaignResult(
            campaign_id=CAMPAIGN, snapshot_hash="x", stop_reason="quotas_met", accepted=[], strata=[], shortfall=[],
            draws=[], decisions=[], run_ids=[], evaluated=0, llm_cost_usd=0.0,
        )  # fmt: skip
        index.finish_campaign(CAMPAIGN, "ok", blobs.put(result))
    finally:
        index.close()
    return tmp_path


@pytest.fixture
def screenshot(tmp_path: Path) -> Path:
    path = tmp_path / "shot.png"
    path.write_bytes(IMAGE)
    return path


@pytest.fixture
def model_says(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[Any]]:
    """Make the import's model answer with this payload; returns the list of requests it received."""
    calls: list[Any] = []

    def say(*rows: dict[str, Any]) -> list[Any]:
        def answer(messages: list[Any], info: AgentInfo) -> ModelResponse:
            calls.append(messages)
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"positions": list(rows)})])

        registry = ProfileRegistry({"dev": LLMProfile(name="dev", model="test")}, model_overrides={"dev": FunctionModel(answer)})
        monkeypatch.setattr("alpha_nodes.portfolio.holdings_import.default_registry", lambda: registry)
        return calls

    return say


def shown(name: str, quantity: float, value: float | None = None) -> dict[str, Any]:
    return {"name_shown": name, "quantity": quantity, "value": value, "currency": "GBP" if value else None, "row_text": f"{name} {quantity:g}"}


def run(store: Path, config: Path, image: Path, *extra: str, input: str | None = None) -> Any:
    return CliRunner().invoke(
        main,
        ["holdings", "import", str(image), "--config", str(config), "--campaign", CAMPAIGN, "--store", str(store),
         "--as-of", "2026-11-30", *extra],
        input=input,
    )  # fmt: skip


def latest(portfolio_store: PortfolioStore) -> Any:
    """The latest snapshot of the account `toy` (None when there is none)."""
    return portfolio_store.latest_holdings(portfolio_store.get_account("toy").account_id)


def test_holdings_import_saves_snapshot_aliases_and_provenance(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    calls = model_says(shown("Bravo Bank", 100), shown("Foxtrot Inc", 20), shown("Odd Name Ltd", 5))
    result = run(store, config_file(), screenshot, input="BBB.L\ny\n")
    assert result.exit_code == 0, result.output
    assert len(calls) == 1
    snapshot = latest(portfolio_store)
    assert snapshot is not None and snapshot.source == "import" and snapshot.as_of.isoformat() == "2026-11-30"
    assert {h.symbol: h.shares for h in snapshot.holdings} == {"BBB.L": 105.0, "FFF": 20.0}  # Odd Name mapped to the same symbol and summed
    assert portfolio_store.aliases(snapshot.account_id) == {"Odd Name Ltd": "BBB.L"}
    assert snapshot.provenance is not None and snapshot.provenance.image_sha256
    assert IMAGE.hex() not in snapshot.provenance.model_dump_json()
    assert snapshot.account_value is None  # no silent cash of 0
    assert "Account value not shown on the screens: pass --account-value to `alpha-nodes orders`" in result.output
    assert f"snapshot {snapshot.snapshot_id}" in result.output


def test_nothing_written_without_confirmation(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    model_says(shown("Bravo Bank", 100))
    result = run(store, config_file(), screenshot, input="n\n")
    assert result.exit_code == 1 and "Nothing written" in result.output
    assert latest(portfolio_store) is None and portfolio_store.aliases(portfolio_store.get_account("toy").account_id) == {}


def test_yes_refused_with_unresolved_rows(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    model_says(shown("Bravo Bank", 100), shown("Odd Name Ltd", 5))
    result = run(store, config_file(), screenshot, "--yes")
    assert result.exit_code == 2 and "--yes refused" in result.output
    assert latest(portfolio_store) is None


def test_yes_accepts_when_every_row_is_ok(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    model_says(shown("Bravo Bank", 100), shown("Foxtrot Inc", 20))
    result = run(store, config_file(), screenshot, "--yes")
    assert result.exit_code == 0, result.output
    snapshot = latest(portfolio_store)
    assert snapshot is not None and {h.symbol for h in snapshot.holdings} == {"BBB.L", "FFF"}


def test_second_import_matches_by_the_accounts_aliases(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    """The mapping typed in the first import is the account's alias: the second matches the name unprompted."""
    model_says(shown("Odd Name Ltd", 5))
    config = config_file()
    assert run(store, config, screenshot, input="BBB.L\ny\n").exit_code == 0
    second = run(store, config, screenshot, "--yes")
    assert second.exit_code == 0, second.output
    snapshot = latest(portfolio_store)
    assert snapshot is not None and [(h.symbol, h.shares) for h in snapshot.holdings] == [("BBB.L", 5.0)]


def test_value_mismatch_shown_and_blocks_yes(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    model_says(shown("Bravo Bank", 100, value=1.0))
    result = run(store, config_file(), screenshot, "--yes")
    assert result.exit_code == 2 and "value_mismatch" in result.output
    assert latest(portfolio_store) is None


def test_failed_read_writes_nothing(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], portfolio_store: PortfolioStore
) -> None:
    model_says({"name_shown": "Bravo Bank", "quantity": 100, "row_text": "Bravo Bank 7"})  # quantity never in the row
    result = run(store, config_file(), screenshot, input="y\n")
    assert result.exit_code == 2 and "screenshot read failed" in result.output and "quantity" in result.output
    assert latest(portfolio_store) is None


def test_non_image_file_refused(store: Path, config_file: Callable[..., Path], model_says: Callable[..., Any], tmp_path: Path) -> None:
    model_says()
    text = tmp_path / "notes.txt"
    text.write_text("x")
    result = run(store, config_file(), text)
    assert result.exit_code == 2 and "not a PNG" in result.output


def test_out_flag_is_gone(store: Path, config_file: Callable[..., Path], screenshot: Path, tmp_path: Path) -> None:
    result = run(store, config_file(), screenshot, "--out", str(tmp_path / "h.yaml"))
    assert result.exit_code == 2 and "No such option" in result.output


def load(store: Path, path: Path, *extra: str) -> Any:
    return CliRunner().invoke(main, ["holdings", "load", str(path), "--store", str(store), *extra])


def test_holdings_load_records_manual_snapshot(
    store: Path, config_file: Callable[..., Path], tmp_path: Path, portfolio_store: PortfolioStore
) -> None:
    config_file()  # creates the account `toy`
    path = tmp_path / "held.yaml"
    path.write_text(yaml.safe_dump([{"symbol": "BBB.L", "shares": 10}, {"symbol": "FFF", "shares": 2.5}]))
    result = load(store, path, "--account", "toy", "--as-of", "2026-11-30", "--account-value", "12345")
    assert result.exit_code == 0, result.output
    snapshot = latest(portfolio_store)
    assert snapshot is not None and snapshot.source == "manual" and snapshot.provenance is None
    assert snapshot.as_of.isoformat() == "2026-11-30" and snapshot.account_value == 12345
    assert {h.symbol: h.shares for h in snapshot.holdings} == {"BBB.L": 10.0, "FFF": 2.5}
    assert f"snapshot {snapshot.snapshot_id}" in result.output


@pytest.mark.parametrize(
    ("content", "message"),
    [("- [unclosed", "not valid YAML"), ("- {symbol: A}", "invalid holdings"), ("- {symbol: A, shares: 1}\n- {symbol: A, shares: 2}", "duplicate holding")],
)
def test_holdings_load_bad_file_exit_2(
    store: Path, config_file: Callable[..., Path], tmp_path: Path, portfolio_store: PortfolioStore, content: str, message: str
) -> None:
    config_file()
    path = tmp_path / "held.yaml"
    path.write_text(content)
    result = load(store, path, "--account", "toy")
    assert result.exit_code == 2 and message in result.output
    assert latest(portfolio_store) is None


def test_holdings_load_unknown_account_exit_2(store: Path, tmp_path: Path) -> None:
    path = tmp_path / "held.yaml"
    path.write_text("[]")
    result = load(store, path, "--account", "nobody")
    assert result.exit_code == 2 and "no account 'nobody'" in result.output
