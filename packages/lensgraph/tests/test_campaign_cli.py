"""`lensgraph campaign` and `campaign-report`, driven in-process against the toy domain."""

from pathlib import Path
from typing import Any

import pytest
import yaml
from click.testing import CliRunner, Result
from lensgraph.campaign import CampaignRegistry, CampaignResult, default_campaign_registry
from lensgraph.cli import main
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex
from toy.population import ToyPopulation

TESTS_DIR = Path(__file__).parent


@pytest.fixture(autouse=True)
def _store_databases(store_env: StoreLocation) -> StoreLocation:
    """Point the settings at this test's databases; `--store` then only picks the blob directory."""
    return store_env


@pytest.fixture(autouse=True)
def _empty_cwd(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run from an empty directory: the CLI loads `./.env`, which must never leak a real key into tests."""
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))


def toy_campaigns() -> CampaignRegistry:
    """Default campaign registry plus the toy population (referenced by `campaign_registry`)."""
    reg = default_campaign_registry()
    reg.register_population(ToyPopulation)
    return reg


def _raw(**spec: Any) -> dict[str, Any]:
    campaign = {
        "population": {"name": "toy_population"},
        "strata": "kind",
        "quotas": {"total_min": 4},
        "stages": [{"lenses": ["growth_lens"]}, {"lenses": ["safety_lens"]}],
        "acceptance": {"name": "evidence_floor", "params": {"min_direction": -1, "min_evidence_share": 0}},
        "review": {"reviewer": "toy_reviewer", "reject_on_flags": ["brief_conflict"]},
        "budget": {"max_evaluated": 100},
        "batch_size": 4,
        "seed": 1,
        **spec,
    }
    return {
        "registry": "toy.registry:build_registry",
        "services": "toy.registry:build_services",
        "campaign_registry": "test_campaign_cli:toy_campaigns",
        "brief": {"purpose": "Pick strains for a fast, safe pilot.", "horizon": "6 months",
                  "priorities": ["speed", "safety"], "out_of_scope": ["cost"]},
        "nodes": {"safety_lens": {"profile": "test"}, "review": {"profile": "test"}},
        "campaign": campaign,
    }


@pytest.fixture
def write_config(tmp_path: Path):
    def write(raw: dict[str, Any] | None = None) -> Path:
        path = tmp_path / "campaign.yaml"
        path.write_text(yaml.safe_dump(raw or _raw()))
        return path

    return write


def _invoke(*argv: str) -> Result:
    return CliRunner().invoke(main, list(argv))


def _campaign(config: Path, store: Path, *extra: str) -> Result:
    return _invoke("campaign", str(config), "--path", str(TESTS_DIR), "--store", str(store), *extra)


def test_campaign_cli_toy_end_to_end(tmp_path: Path, write_config) -> None:
    store = tmp_path / "store"
    result = _campaign(write_config(), store)
    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert any(line.startswith("batch 1: drew 4") for line in lines)
    assert "stop reason: quotas_met" in result.stdout
    assert "Quotas met" in result.stdout
    (campaign_dir,) = (store / "campaigns").iterdir()
    parsed = CampaignResult.model_validate_json((campaign_dir / "campaign.json").read_text())
    assert parsed.campaign_id == campaign_dir.name
    assert f"campaign: {parsed.campaign_id}" in result.stdout
    assert len(parsed.accepted) >= 4
    assert not (store / "reports").exists()  # no per-run reports are written
    assert "report:" not in result.stdout


def test_campaign_cli_shortfall_exits_zero(tmp_path: Path, write_config) -> None:
    raw = _raw(quotas={"total_min": 9})  # equal split: archaeon has only two members
    result = _campaign(write_config(raw), tmp_path / "store")
    assert result.exit_code == 0, result.output
    assert "Shortfall" in result.stdout and "archaeon" in result.stdout


def test_campaign_report_command_rerenders(tmp_path: Path, write_config) -> None:
    store = tmp_path / "store"
    first = _campaign(write_config(), store)
    campaign_id = next((store / "campaigns").iterdir()).name
    again = _invoke("campaign-report", campaign_id, "--store", str(store))
    assert again.exit_code == 0, again.output
    text = first.stdout[first.stdout.index("campaign:"):first.stdout.index("campaign.json:")]
    assert text.strip() == again.stdout.strip()
    missing = _invoke("campaign-report", "nope", "--store", str(store))
    assert missing.exit_code == 2 and "nope" in missing.stderr


def test_campaign_cli_bad_policy_name_is_cli_error(tmp_path: Path, write_config) -> None:
    raw = _raw(acceptance={"name": "no_such_policy"})
    result = _campaign(write_config(raw), tmp_path / "store")
    assert result.exit_code == 2
    assert "no_such_policy" in result.stderr and "Traceback" not in result.stderr


def test_campaign_cli_config_error_is_cli_error(tmp_path: Path, write_config) -> None:
    raw = _raw()
    raw["bogus_key"] = 1
    result = _campaign(write_config(raw), tmp_path / "store")
    assert result.exit_code == 2 and "bogus_key" in result.stderr
    missing = _campaign(tmp_path / "missing.yaml", tmp_path / "store")
    assert missing.exit_code == 2


def test_campaign_cli_offline_needs_sources(tmp_path: Path, write_config) -> None:
    result = _campaign(write_config(), tmp_path / "store", "--offline")
    assert result.exit_code == 2 and "sources" in result.stderr


def test_campaign_cli_abort_exits_aborted(tmp_path: Path, write_config, monkeypatch: pytest.MonkeyPatch) -> None:
    from lensgraph import cli
    from lensgraph.executor.base import RunAborted
    from lensgraph.plan import RunResult

    async def boom(*args: Any, **kwargs: Any) -> Any:
        raise RunAborted(RunResult(run_id="r1", status="aborted", results={}), RuntimeError("provider down"))

    monkeypatch.setattr(cli, "acampaign", boom)
    result = _campaign(write_config(), tmp_path / "store")
    assert result.exit_code == cli.EXIT_ABORTED
    assert "provider down" in result.stderr


def test_campaign_cli_fails_fast_without_provider_key(tmp_path: Path, write_config, monkeypatch, store_location) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    raw = _raw()
    raw["services"] = "test_cli:keyed_services"
    raw["nodes"] = {"safety_lens": {"profile": "cloud"}, "review": {"profile": "cloud"}}
    store = tmp_path / "store"
    result = _campaign(write_config(raw), store)
    assert result.exit_code == 2
    assert "ANTHROPIC_API_KEY" in result.stderr and "'cloud'" in result.stderr
    index = PostgresRunIndex.open(store_location.index_dsn)
    try:
        assert index.list_campaigns() == []  # no campaign was started
    finally:
        index.close()
