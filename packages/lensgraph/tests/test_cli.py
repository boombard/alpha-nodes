"""The `lensgraph` CLI, driven in-process against the toy domain with tmp_path stores."""

import os
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner
from lensgraph.cli import main
from lensgraph.config import RunConfig
from lensgraph.llm import ProfileRegistry
from lensgraph.store.duckdb_index import DuckDBRunIndex
from toy.sources import FakeAssaySource

TESTS_DIR = Path(__file__).parent
TOY_YAML = TESTS_DIR / "toy" / "toy_run.yaml"
AI_NODES = {"safety_lens", "review"}


@pytest.fixture(autouse=True)
def _empty_cwd(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run from an empty directory: the CLI loads `./.env`, which must never leak a real key into tests."""
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))


def _cli(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, str], str]:
    """Run `main(argv)`; return (exit code, stdout `key: value` lines as a dict, stderr)."""
    result = CliRunner().invoke(main, list(argv))
    code, out, err = result.exit_code, result.stdout, result.stderr
    fields = dict(line.split(": ", 1) for line in out.splitlines() if ": " in line)
    return code, fields, err


def _run(capsys, store: Path, *extra: str, config: Path = TOY_YAML):
    return _cli(capsys, "run", str(config), "--path", str(TESTS_DIR), "--store", str(store), *extra)


def _results(store: Path, run_id: str):
    index = DuckDBRunIndex(store / "index.duckdb")
    try:
        return {r.key: r for r in index.node_results(run_id)}
    finally:
        index.close()


def _hits(results, names: set[str]) -> set[bool]:
    return {r.cache_hit for k, r in results.items() if k.name in names and r.status == "ok"}


def test_cli_run_toy_prints_run_id_and_store_but_no_report(tmp_path, capsys):
    code, out, _ = _run(capsys, tmp_path)
    assert code == 0
    assert "report" not in out
    assert not (tmp_path / "reports").exists()
    assert out["store"] == str(tmp_path)
    results = _results(tmp_path, out["run id"])
    assert results and AI_NODES & {k.name for k in results}


def test_cli_rerun_all_cache_hits(tmp_path, capsys):
    _run(capsys, tmp_path)
    _, out, _ = _run(capsys, tmp_path)
    results = _results(tmp_path, out["run id"])
    memoizable = [r for r in results.values() if r.status == "ok" and r.memo_key is not None]
    assert memoizable
    assert all(r.cache_hit for r in memoizable)


def test_cli_invalidate_and_no_cache(tmp_path, capsys):
    _run(capsys, tmp_path)
    _, out, _ = _run(capsys, tmp_path, "--invalidate", "assay_clean")
    results = _results(tmp_path, out["run id"])
    assert _hits(results, {"assay_clean", "growth_rate"}) == {False}

    _, out, _ = _run(capsys, tmp_path, "--no-cache")
    assert not any(r.cache_hit for r in _results(tmp_path, out["run id"]).values())


def test_cli_profile_override_applies_to_ai_nodes(tmp_path, capsys):
    _run(capsys, tmp_path)
    code, out, _ = _run(capsys, tmp_path, "--profile", "test2")
    assert code == 0
    results = _results(tmp_path, out["run id"])
    assert _hits(results, AI_NODES) == {False}
    assert _hits(results, {"assay_clean", "growth_rate"}) == {True}
    index = DuckDBRunIndex(tmp_path / "index.duckdb")
    try:
        nodes = index.run_config(out["run id"])["nodes"]
    finally:
        index.close()
    assert nodes["safety_lens"]["profile"] == nodes["review"]["profile"] == "test2"


def test_cli_dump_prompts_writes_each_ai_call(tmp_path, capsys):
    dump = tmp_path / "prompts"
    code, _, _ = _run(capsys, tmp_path / "store", "--dump-prompts", str(dump))
    assert code == 0
    for node in AI_NODES:
        assert (dump / node / "S1.system.md").is_file()
        assert (dump / node / "S1.user.md").read_text()


def test_cli_brief_change_reruns_only_review(tmp_path, capsys):
    _run(capsys, tmp_path)
    raw = yaml.safe_load(TOY_YAML.read_text())
    raw["brief"]["horizon"] = "12 months"
    changed = tmp_path / "changed.yaml"
    changed.write_text(yaml.safe_dump(raw))
    _, out, _ = _run(capsys, tmp_path, config=changed)
    results = _results(tmp_path, out["run id"])
    assert _hits(results, {"review"}) == {False}
    assert _hits(results, {"safety_lens", "dossier", "growth_lens"}) == {True}


def test_cli_conflicting_node_brief_exit_2(tmp_path, capsys):
    raw = yaml.safe_load(TOY_YAML.read_text())
    raw["nodes"]["review"]["brief"] = {"purpose": "something else"}
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump(raw))
    code, _, err = _run(capsys, tmp_path / "store", config=bad)
    assert code == 2
    assert "brief" in err and "Traceback" not in err


def test_cli_config_error_exit_2(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text(TOY_YAML.read_text() + "\nbogus_key: 1\n")
    code, _, err = _run(capsys, tmp_path / "store", config=bad)
    assert code == 2
    assert "bogus_key" in err
    assert "Traceback" not in err
    assert len(err.strip().splitlines()) == 1


def test_cli_unknown_invalidate_exit_2(tmp_path, capsys):
    code, _, err = _run(capsys, tmp_path, "--invalidate", "nope")
    assert code == 2
    assert "nope" in err


def test_cli_missing_config_exit_2(tmp_path, capsys):
    code, _, err = _cli(capsys, "run", str(tmp_path / "missing.yaml"))
    assert code == 2
    assert "missing.yaml" in err


def test_report_command_gone(tmp_path, capsys):
    code, _, err = _cli(capsys, "report", "any-run", "--store", str(tmp_path))
    assert code == 2
    assert "No such command" in err


def test_no_report_option_gone(tmp_path, capsys):
    code, _, err = _run(capsys, tmp_path, "--no-report")
    assert code == 2
    assert "no-report" in err


def test_cli_store_from_environment(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("LENSGRAPH_STORE_ROOT", str(tmp_path / "env-store"))
    code, out, _ = _cli(capsys, "run", str(TOY_YAML), "--path", str(TESTS_DIR))
    assert code == 0
    assert out["store"] == str(tmp_path / "env-store")


def test_cli_aborted_run_exit_3(tmp_path, capsys, monkeypatch):
    from lensgraph.types import GlobalFailure

    def boom(self, strain: str):
        raise GlobalFailure("source down")

    monkeypatch.setattr(FakeAssaySource, "assays", boom)
    code, out, err = _run(capsys, tmp_path)
    assert code == 3
    assert "aborted" in err
    assert out["run id"]


def test_local_model_via_settings(monkeypatch):
    registry = ProfileRegistry()
    monkeypatch.delenv("LENSGRAPH_LOCAL_MODEL", raising=False)
    with pytest.raises(ValueError, match="LENSGRAPH_LOCAL_MODEL"):
        registry.get("local")
    monkeypatch.setenv("LENSGRAPH_LOCAL_MODEL", "ollama:qwen3:8b")
    assert registry.get("local").model == "ollama:qwen3:8b"


def test_run_config_roundtrip_is_stored(tmp_path, capsys):
    """The stored run config is the resolved RunConfig dump (registry refs and brief included)."""
    _, out, _ = _run(capsys, tmp_path)
    index = DuckDBRunIndex(tmp_path / "index.duckdb")
    try:
        stored = index.run_config(out["run id"])
    finally:
        index.close()
    assert stored["registry"] == "toy.registry:build_registry"
    assert stored["nodes"]["review"]["brief"]["horizon"] == "6 months"
    RunConfig.model_validate(stored)
    assert "report" not in stored


SOURCES_YAML = TESTS_DIR / "toy" / "sources_run.yaml"


def test_cli_offline_flag(tmp_path, capsys):
    """A sources run fetches online; `--offline` then serves it from the store, and a gap fails the node."""
    from toy import sources_nodes

    sources_nodes.CREATED.clear()
    code, out, _ = _run(capsys, tmp_path, config=SOURCES_YAML)
    assert code == 0
    assert sources_nodes.CREATED["fake"].calls  # type: ignore[attr-defined]

    sources_nodes.CREATED.clear()
    code, out, _ = _run(capsys, tmp_path, "--offline", config=SOURCES_YAML)
    assert code == 0
    assert all(r.status == "ok" for r in _results(tmp_path, out["run id"]).values())
    assert sources_nodes.CREATED["fake"].calls == []  # type: ignore[attr-defined]

    cfg = yaml.safe_load(SOURCES_YAML.read_text())
    cfg["candidates"] = [{"id": "NEW"}]  # never fetched: a gap
    gap = tmp_path / "gap.yaml"
    gap.write_text(yaml.safe_dump(cfg))
    code, out, _ = _run(capsys, tmp_path, "--offline", config=gap)
    assert code == 0
    statuses = {r.status for r in _results(tmp_path, out["run id"]).values()}
    assert "failed" in statuses
    assert sources_nodes.CREATED["fake"].calls == []  # type: ignore[attr-defined]


def _gap_config(tmp_path: Path, n_candidates: int = 1) -> Path:
    """The sources run config with unfetched candidates; offline, their fetch nodes fail."""
    cfg = yaml.safe_load(SOURCES_YAML.read_text())
    cfg["candidates"] = [{"id": f"NEW{i}"} for i in range(n_candidates)]
    path = tmp_path / "gap.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def test_cli_run_reports_node_counts_and_failed_nodes(tmp_path):
    from toy import sources_nodes

    sources_nodes.CREATED.clear()
    gap = _gap_config(tmp_path)
    result = CliRunner().invoke(
        main, ["run", str(gap), "--path", str(TESTS_DIR), "--store", str(tmp_path), "--offline"]
    )
    assert result.exit_code == 0
    lines = result.stdout.splitlines()
    assert lines[0].startswith("run id: ") and lines[1].startswith("store: ")
    assert lines[2].startswith("nodes: ") and "failed" in lines[2] and "0 " not in lines[2]
    failed = [ln for ln in lines if ln.startswith("failed: ")]
    assert any(ln.startswith("failed: strain_label[NEW0]: SourceUnavailable") for ln in failed)


def test_cli_run_toy_reports_its_failed_candidate(tmp_path):
    """The toy config's S3 has a bad assay; the run still exits 0 but now says so."""
    result = CliRunner().invoke(
        main, ["run", str(TOY_YAML), "--path", str(TESTS_DIR), "--store", str(tmp_path)]
    )
    lines = result.stdout.splitlines()
    assert result.exit_code == 0
    assert any(ln.startswith("nodes: ") and "ok" in ln and "failed" in ln and "skipped" in ln for ln in lines)
    assert [ln for ln in lines if ln.startswith("failed: ")] == [
        "failed: assay_clean[S3]: ContractViolation: assay_clean: raw is missing columns ['od600']"
    ]


def test_cli_run_caps_failed_lines():
    from lensgraph.cli import MAX_FAILED_LINES, _node_status_lines
    from lensgraph.plan import NodeKey, NodeResult, RunResult

    n = MAX_FAILED_LINES + 5
    results = {
        NodeKey(name="fetch", candidate=f"C{i}"): NodeResult(
            key=NodeKey(name="fetch", candidate=f"C{i}"), status="failed", error="boom\nsecond line"
        )
        for i in range(n)
    }
    skipped = NodeKey(name="after", candidate=None)
    results[skipped] = NodeResult(key=skipped, status="skipped")
    lines = _node_status_lines(RunResult(run_id="r", status="ok", results=results))
    assert lines[0] == f"nodes: {n} failed, 1 skipped"
    assert lines[1] == "failed: fetch[C0]: boom"
    assert len(lines) == 1 + MAX_FAILED_LINES + 1
    assert lines[-1] == "… and 5 more"


def test_cli_aborted_run_reports_nodes(tmp_path, monkeypatch):
    from lensgraph.types import GlobalFailure

    def boom(self, strain: str):
        raise GlobalFailure("source down")

    monkeypatch.setattr(FakeAssaySource, "assays", boom)
    result = CliRunner().invoke(main, ["run", str(TOY_YAML), "--path", str(TESTS_DIR), "--store", str(tmp_path)])
    assert result.exit_code == 3
    assert "aborted" in result.stderr
    assert any(ln.startswith("nodes: ") for ln in result.stdout.splitlines())


def _seeded_sources(root: Path, version: str = "1") -> None:
    """A source store with one ok, one suspect-row and one failed entity, written straight to `root`.

    `version` is the normaliser version the rows are stamped with.
    """
    import asyncio
    from datetime import UTC, date, datetime

    from lensgraph.sources import DateInterval, DuckDBSourceStore, FakeClock, SourceUnavailable
    from lensgraph.store.files import FileBlobStore
    from toy.sources_catalog import ASSAYS, FakeAssayProvider

    provider = FakeAssayProvider()
    provider.spike_days = {date(2026, 3, 3)}
    provider.script = {"BAD": ["error", "error", "error"]}
    provider.normaliser_version_value = version
    store = DuckDBSourceStore(
        root / "sources.duckdb", FileBlobStore(root / "blobs"), {"assays": ASSAYS}, {"assays": [provider]},
        clock=FakeClock(datetime(2026, 3, 10, 12, tzinfo=UTC)),
    )
    window = DateInterval(start=date(2026, 3, 1), end=date(2026, 3, 5))
    try:
        asyncio.run(store.get("assays", "S1", window))
        try:
            asyncio.run(store.get("assays", "BAD", window))
        except SourceUnavailable:
            pass
    finally:
        store.close()


def test_cli_sources_status_lists_attempts_and_suspect(tmp_path, capsys):
    _seeded_sources(tmp_path)
    result = CliRunner().invoke(main, ["sources", "status", "--store", str(tmp_path)])
    assert result.exit_code == 0
    out = result.stdout
    assert "assays" in out and "fake" in out
    assert "2026-03-01..2026-03-05" in out  # S1's covered range
    assert "ok=1" in out and "error=" in out  # attempts by kind
    assert "suspect=1" in out and "rejected=0" in out

    result = CliRunner().invoke(main, ["sources", "status", "--store", str(tmp_path), "--suspect"])
    assert result.exit_code == 0
    assert "S1" in result.stdout and "jump_x100" in result.stdout and "2026-03-03" in result.stdout

    other = CliRunner().invoke(main, ["sources", "status", "--store", str(tmp_path), "--dataset", "nope"])
    assert other.exit_code == 2
    assert "nope" in other.stderr and "available: assays" in other.stderr
    one = CliRunner().invoke(main, ["sources", "status", "--store", str(tmp_path), "--dataset", "assays"])
    assert one.exit_code == 0 and "provider fake" in one.stdout


def test_cli_sources_status_without_store_is_config_error(tmp_path):
    result = CliRunner().invoke(main, ["sources", "status", "--store", str(tmp_path)])
    assert result.exit_code == 2


def test_glossary_command_lists_drafts_first():
    result = CliRunner().invoke(main, ["glossary", str(TESTS_DIR / "toy" / "glossary")])
    assert result.exit_code == 0
    rows = [line.split() for line in result.stdout.splitlines()]
    assert [r[:2] for r in rows] == [
        ["draft", "growth-rate"],
        ["draft", "toxicity-note"],
        ["verified", "doubling-time"],
    ]
    assert rows[0][2:] == ["GrowthResult.rate"]


def test_glossary_command_fails_on_invalid(tmp_path):
    (tmp_path / "bad.md").write_text("no frontmatter here\n")
    result = CliRunner().invoke(main, ["glossary", str(tmp_path)])
    assert result.exit_code == 1
    assert "bad.md" in result.stderr


def _renormalise(root: Path, *args: str):
    return CliRunner().invoke(main, ["sources", "renormalise", *args, "--store", str(root), "--config", str(SOURCES_YAML)])


def test_cli_sources_renormalise_rewrites_stale_rows(tmp_path, monkeypatch):
    from toy import sources_catalog

    _seeded_sources(tmp_path, version="0")  # S1's day-3 spike is stored suspect
    monkeypatch.setattr(sources_catalog, "_SPIKE_RATIO", 1000.0)  # the "fixed" normaliser accepts it
    result = _renormalise(tmp_path, "assays", "fake")
    assert result.exit_code == 0, result.output
    assert "rows written: 1" in result.stdout and "raw responses read: 1" in result.stdout
    assert "normaliser version: 1" in result.stdout
    again = _renormalise(tmp_path, "assays", "fake")  # nothing changed: no new rows
    assert again.exit_code == 0 and "rows written: 0" in again.stdout


def test_cli_sources_renormalise_retract_prints_count(tmp_path, monkeypatch):
    from toy import sources_catalog

    _seeded_sources(tmp_path)
    plain = _renormalise(tmp_path, "assays", "fake")
    assert "rows retracted" not in plain.stdout
    original = sources_catalog._FakeProvider.normalise

    def dropping(self, dataset, raw, payload):
        frame = original(self, dataset, raw, payload)
        return frame.loc[frame["day"].dt.day != 2].reset_index(drop=True) if "day" in frame else frame

    monkeypatch.setattr(sources_catalog._FakeProvider, "normalise", dropping)
    result = _renormalise(tmp_path, "assays", "fake", "--retract")
    assert result.exit_code == 0, result.output
    assert "rows retracted: 1" in result.stdout and "rows written: 0" in result.stdout


def test_cli_sources_renormalise_unknown_names_exit_2(tmp_path):
    _seeded_sources(tmp_path)
    for args, word in (("nope fake", "dataset"), ("assays nope", "provider")):
        result = _renormalise(tmp_path, *args.split())
        assert result.exit_code == 2
        assert word in result.stderr and len(result.stderr.strip().splitlines()) == 1


def test_cli_sources_renormalise_without_store_is_config_error(tmp_path):
    assert _renormalise(tmp_path, "assays", "fake").exit_code == 2


def test_cli_sources_status_shows_versions_and_flags_stale(tmp_path):
    _seeded_sources(tmp_path, version="0")
    plain = CliRunner().invoke(main, ["sources", "status", "--store", str(tmp_path)])
    assert "versions: 0=" in plain.stdout and "STALE" not in plain.stdout  # no config: no current version
    cfg = ["--config", str(SOURCES_YAML)]
    stale = CliRunner().invoke(main, ["sources", "status", "--store", str(tmp_path), *cfg])
    assert stale.exit_code == 0
    assert "current 1" in stale.stdout and "0=" in stale.stdout and "STALE" in stale.stdout
    for dataset in ("assays", "strain_info"):
        assert _renormalise(tmp_path, dataset, "fake").exit_code == 0
    fresh = CliRunner().invoke(main, ["sources", "status", "--store", str(tmp_path), *cfg])
    assert "STALE" not in fresh.stdout and "stale 0" in fresh.stdout


def _seeded_snapshots(root: Path, *entities: str) -> None:
    """Store `strain_info` snapshots for `entities` (90-day TTL, so all fresh at the fake clock)."""
    import asyncio
    from datetime import UTC, datetime

    from lensgraph.sources import DuckDBSourceStore, FakeClock
    from lensgraph.store.files import FileBlobStore
    from toy.sources_catalog import STRAIN_INFO, FakeAssayProvider

    store = DuckDBSourceStore(
        root / "sources.duckdb", FileBlobStore(root / "blobs"), {"strain_info": STRAIN_INFO},
        {"strain_info": [FakeAssayProvider()]}, clock=FakeClock(datetime(2026, 3, 10, 12, tzinfo=UTC)),
    )
    try:
        for entity in entities:
            asyncio.run(store.get("strain_info", entity))
    finally:
        store.close()


def _expire(root: Path, *args: str):
    return CliRunner().invoke(main, ["sources", "expire", *args, "--store", str(root), "--config", str(SOURCES_YAML)])


def test_cli_sources_expire_prints_counts_and_unknown_entities(tmp_path):
    _seeded_snapshots(tmp_path, "S1", "S2")
    result = _expire(tmp_path, "strain_info", "fake", "S1", "NOPE")
    assert result.exit_code == 0, result.output
    assert "expired: 1" in result.stdout and "unknown: NOPE" in result.stdout


def test_cli_sources_expire_reads_an_entities_file(tmp_path):
    _seeded_snapshots(tmp_path, "S1", "S2")
    listing = tmp_path / "entities.txt"
    listing.write_text("S1\n\nS2\n")
    result = _expire(tmp_path, "strain_info", "fake", "--entities-file", str(listing))
    assert result.exit_code == 0, result.output
    assert "expired: 2" in result.stdout and "unknown: none" in result.stdout


def test_cli_sources_expire_without_entities_is_refused(tmp_path):
    _seeded_snapshots(tmp_path, "S1")
    result = _expire(tmp_path, "strain_info", "fake")
    assert result.exit_code == 2 and "entity" in result.stderr.lower()


def test_cli_sources_expire_date_axis_dataset_exit_2(tmp_path):
    _seeded_snapshots(tmp_path, "S1")
    result = _expire(tmp_path, "assays", "fake", "S1")
    assert result.exit_code == 2 and "snapshot" in result.stderr


def test_cli_sources_expire_reports_a_held_lock(tmp_path):
    import subprocess
    import sys

    _seeded_snapshots(tmp_path, "S1")
    holder = subprocess.Popen(
        [sys.executable, "-c", "import duckdb,sys,time; c=duckdb.connect(sys.argv[1]); print('ready',flush=True); time.sleep(30)",
         str(tmp_path / "sources.duckdb")],
        stdout=subprocess.PIPE, text=True,
    )
    try:
        assert holder.stdout is not None and holder.stdout.readline().strip() == "ready"
        result = _expire(tmp_path, "strain_info", "fake", "S1")
    finally:
        holder.kill()
        holder.wait()
    assert result.exit_code == 2 and "lock" in result.stderr.lower()


@pytest.mark.parametrize("command", [["sources", "status"], ["run"]])
def test_cli_provider_build_failure_is_a_clean_error(tmp_path, command):
    """A provider factory's ValueError (e.g. missing credentials) is `Error: ...`, exit 2, no traceback."""
    config = yaml.safe_load(SOURCES_YAML.read_text())
    config["sources"] = {"catalog": "toy.sources_nodes:FAILING_CATALOG", "providers": {"assays": ["fake"]}}
    path = tmp_path / "failing.yaml"
    path.write_text(yaml.safe_dump(config))
    args = [*command, "--store", str(tmp_path / "store")]
    args += ["--config", str(path)] if command[0] == "sources" else [str(path), "--path", str(TESTS_DIR)]
    (tmp_path / "store").mkdir()
    if command[0] == "sources":
        _seeded_sources(tmp_path / "store")
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 2
    assert "Error: " in result.stderr and "needs FAKE_CREDENTIAL" in result.stderr
    assert "Traceback" not in result.stderr
    assert isinstance(result.exception, SystemExit)  # click's clean exit, not a leaked ValueError


def keyed_services() -> dict:
    """Toy services whose `cloud` profile names a hosted provider (a key is needed; nothing is called)."""
    from lensgraph.llm import LLMProfile

    return {"profiles": ProfileRegistry({"cloud": LLMProfile(name="cloud", model="anthropic:fake")})}


def test_cli_run_fails_fast_without_provider_key(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    raw = yaml.safe_load(TOY_YAML.read_text())
    raw["services"] = "test_cli:keyed_services"
    raw["nodes"] = {"safety_lens": {"profile": "cloud"}, "review": {"profile": "cloud"}}
    config = tmp_path / "keyed.yaml"
    config.write_text(yaml.safe_dump(raw))
    code, _, err = _run(capsys, tmp_path / "store", config=config)
    assert code == 2
    assert "ANTHROPIC_API_KEY" in err and "'cloud'" in err
    assert not (tmp_path / "store" / "index.duckdb").exists()  # nothing ran


def test_cli_profile_flag_is_checked_too(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    raw = yaml.safe_load(TOY_YAML.read_text())
    raw["services"] = "test_cli:keyed_services"
    config = tmp_path / "keyed.yaml"
    config.write_text(yaml.safe_dump(raw))
    code, _, err = _run(capsys, tmp_path / "store", "--profile", "cloud", config=config)
    assert code == 2 and "ANTHROPIC_API_KEY" in err


def test_cli_loads_dotenv_without_overriding(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("FROM_DOTENV=file\nALREADY_SET=file\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FROM_DOTENV", raising=False)
    monkeypatch.setenv("ALREADY_SET", "environment")
    result = CliRunner().invoke(main, ["glossary", "--help"])
    assert result.exit_code == 0
    assert os.environ["FROM_DOTENV"] == "file"
    assert os.environ["ALREADY_SET"] == "environment"
    monkeypatch.delenv("FROM_DOTENV")  # loaded outside monkeypatch's tracking


def _extra_block_config(tmp_path: Path) -> Path:
    """The sources run config plus an arbitrary top-level block (as a lab config has)."""
    path = tmp_path / "extra.yaml"
    path.write_text(
        "sources:\n  catalog: toy.sources_nodes:CATALOG\n  providers:\n    assays: [fake]\n    strain_info: [fake]\n"
        "extra_block:\n  anything: 1\n"
    )
    return path


def test_cli_sources_renormalise_retract_accepts_config_with_extra_block(tmp_path):
    _seeded_sources(tmp_path)
    cfg = _extra_block_config(tmp_path)
    result = CliRunner().invoke(
        main, ["sources", "renormalise", "assays", "fake", "--retract", "--store", str(tmp_path), "--config", str(cfg)]
    )
    assert result.exit_code == 0, result.output
    assert "rows retracted: 0" in result.stdout


def test_cli_sources_expire_accepts_config_with_extra_block(tmp_path):
    _seeded_sources(tmp_path)
    cfg = _extra_block_config(tmp_path)
    result = CliRunner().invoke(
        main, ["sources", "expire", "strain_info", "fake", "S1", "--store", str(tmp_path), "--config", str(cfg)]
    )
    assert result.exit_code == 0, result.output


def test_cli_sources_config_without_sources_section_exits_2(tmp_path):
    _seeded_sources(tmp_path)
    cfg = tmp_path / "nosources.yaml"
    cfg.write_text("registry: x:y\n")
    result = CliRunner().invoke(
        main, ["sources", "renormalise", "assays", "fake", "--store", str(tmp_path), "--config", str(cfg)]
    )
    assert result.exit_code == 2
    assert "nosources.yaml" in result.stderr and "sources" in result.stderr
