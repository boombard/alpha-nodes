"""`alpha-nodes holdings import`, driven in-process with `CliRunner` over a toy campaign, seeded closes and a scripted model."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from alpha_nodes.cli import main
from alpha_nodes.portfolio.trades import load_holdings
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


def run(store: Path, config: Path, image: Path, out: Path, *extra: str, input: str | None = None) -> Any:
    return CliRunner().invoke(
        main,
        ["holdings", "import", str(image), "--config", str(config), "--campaign", CAMPAIGN, "--store", str(store),
         "--out", str(out), "--as-of", "2026-11-30", *extra],
        input=input,
    )  # fmt: skip


def test_import_confirmed_writes_yaml_aliases_and_provenance(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], tmp_path: Path
) -> None:
    calls = model_says(shown("Bravo Bank", 100), shown("Foxtrot Inc", 20), shown("Odd Name Ltd", 5))
    out = tmp_path / "held" / "holdings.yaml"
    result = run(store, config_file(), screenshot, out, input="BBB.L\ny\n")
    assert result.exit_code == 0, result.output
    assert len(calls) == 1
    held = {h.symbol: h.shares for h in load_holdings(out)}
    assert held == {"BBB.L": 105.0, "FFF": 20.0}  # Bravo Bank matched, Odd Name mapped to the same symbol and summed
    assert yaml.safe_load((out.parent / "holdings_aliases.yaml").read_text()) == {"Odd Name Ltd": "BBB.L"}
    record = next((store / "holdings").glob("*.json"))
    assert json.loads(record.read_text())["image_sha256"] and IMAGE.hex() not in record.read_text()
    assert "Account value not shown on the screens: pass --account-value to `alpha-nodes orders`" in result.output  # no silent cash of 0
    assert result.output.strip().splitlines()[-1] == str(record)


def test_nothing_written_without_confirmation(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], tmp_path: Path
) -> None:
    model_says(shown("Bravo Bank", 100))
    out = tmp_path / "holdings.yaml"
    result = run(store, config_file(), screenshot, out, input="n\n")
    assert result.exit_code == 1 and "Nothing written" in result.output
    assert not out.exists() and not (store / "holdings").exists() and not (tmp_path / "holdings_aliases.yaml").exists()


def test_yes_refused_with_unresolved_rows(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], tmp_path: Path
) -> None:
    model_says(shown("Bravo Bank", 100), shown("Odd Name Ltd", 5))
    out = tmp_path / "holdings.yaml"
    result = run(store, config_file(), screenshot, out, "--yes")
    assert result.exit_code == 2 and "--yes refused" in result.output
    assert not out.exists() and not (store / "holdings").exists()


def test_yes_accepts_when_every_row_is_ok(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], tmp_path: Path
) -> None:
    model_says(shown("Bravo Bank", 100), shown("Foxtrot Inc", 20))
    out = tmp_path / "holdings.yaml"
    result = run(store, config_file(), screenshot, out, "--yes")
    assert result.exit_code == 0, result.output
    assert {h.symbol for h in load_holdings(out)} == {"BBB.L", "FFF"}


def test_value_mismatch_shown_and_blocks_yes(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], tmp_path: Path
) -> None:
    model_says(shown("Bravo Bank", 100, value=1.0))
    out = tmp_path / "holdings.yaml"
    result = run(store, config_file(), screenshot, out, "--yes")
    assert result.exit_code == 2 and "value_mismatch" in result.output and not out.exists()


def test_failed_read_writes_nothing(
    store: Path, config_file: Callable[..., Path], screenshot: Path, model_says: Callable[..., Any], tmp_path: Path
) -> None:
    model_says({"name_shown": "Bravo Bank", "quantity": 100, "row_text": "Bravo Bank 7"})  # quantity never in the row
    out = tmp_path / "holdings.yaml"
    result = run(store, config_file(), screenshot, out, input="y\n")
    assert result.exit_code == 2 and "screenshot read failed" in result.output and "quantity" in result.output
    assert not out.exists() and not (store / "holdings").exists()


def test_non_image_file_refused(store: Path, config_file: Callable[..., Path], model_says: Callable[..., Any], tmp_path: Path) -> None:
    model_says()
    text = tmp_path / "notes.txt"
    text.write_text("x")
    result = run(store, config_file(), text, tmp_path / "h.yaml")
    assert result.exit_code == 2 and "not a PNG" in result.output
