"""Events log: the JSONL sink, the tolerant reader, and log-backed readers equal to the index."""

import importlib.util
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alpha_nodes.web.events import (
    EventLogCampaignReader,
    EventLogError,
    EventLogRunReader,
    EventSink,
    campaign_log_path,
    last_activity,
    read_campaign_events,
    read_run_events,
    run_log_path,
)
from lensgraph.store.duckdb_index import DuckDBRunIndex

# The sibling conftest's name clashes with lensgraph's on sys.modules, so load it by path.
_spec = importlib.util.spec_from_file_location("web_conftest", Path(__file__).with_name("conftest.py"))
assert _spec and _spec.loader
_web_conftest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_web_conftest)
ToyStore = _web_conftest.ToyStore
build_toy_run_store = _web_conftest.build_toy_run_store
build_toy_campaign_store = _web_conftest.build_toy_campaign_store


@pytest.fixture(scope="module")
def observed_run(tmp_path_factory: pytest.TempPathFactory) -> ToyStore:
    """A finished toy run whose store also holds an events log."""
    root = tmp_path_factory.mktemp("observed_run")
    return build_toy_run_store(root, observer=EventSink(root))


@pytest.fixture(scope="module")
def observed_campaign(tmp_path_factory: pytest.TempPathFactory) -> ToyStore:
    """A finished toy campaign whose store also holds campaign and run events logs."""
    root = tmp_path_factory.mktemp("observed_campaign")
    return build_toy_campaign_store(root, observer=EventSink(root))


def _index(store: ToyStore) -> DuckDBRunIndex:
    return DuckDBRunIndex.open_read_only(store.root / "index.duckdb")


def _assert_run_equal(root: Path, run_id: str, index: DuckDBRunIndex) -> None:
    reader = EventLogRunReader(root)
    assert reader.run_info(run_id) == index.run_info(run_id)
    assert reader.run_config(run_id) == index.run_config(run_id)
    assert reader.plan_graph(run_id) == index.plan_graph(run_id)
    assert reader.node_results(run_id) == index.node_results(run_id)
    assert reader.llm_calls(run_id) == index.llm_calls(run_id)


def test_sink_writes_one_line_per_callback_with_seq(observed_run: ToyStore) -> None:
    path = run_log_path(observed_run.root, observed_run.run_id or "")
    lines = path.read_text().splitlines()
    events = read_run_events(path)
    assert len(lines) == len(events) >= 3
    assert [e.seq for e in events] == list(range(len(events)))
    assert events[0].kind == "run_started" and events[-1].kind == "run_finished"
    assert all(json.loads(line)["kind"] for line in lines)


def test_run_started_truncates_existing_log(tmp_path: Path) -> None:
    store = build_toy_run_store(tmp_path, observer=EventSink(tmp_path))
    path = run_log_path(tmp_path, store.run_id or "")
    first = path.read_text()
    sink = EventSink(tmp_path)
    info = _index(store).run_info(store.run_id or "")
    path.write_text(first + first)  # stale content from an earlier run with this id
    sink.run_started(info, {}, _index(store).plan_graph(info.run_id))
    events = read_run_events(path)
    assert [e.seq for e in events] == [0]


def test_campaign_started_truncates_existing_log(tmp_path: Path) -> None:
    store = build_toy_campaign_store(tmp_path, observer=EventSink(tmp_path))
    path = campaign_log_path(tmp_path, store.campaign_id or "")
    assert len(read_campaign_events(path)) > 1
    record = _index(store).campaign_record(store.campaign_id or "")
    EventSink(tmp_path).campaign_started(record)
    assert [e.seq for e in read_campaign_events(path)] == [0]


def test_reader_skips_truncated_final_line(observed_run: ToyStore, tmp_path: Path) -> None:
    src = run_log_path(observed_run.root, observed_run.run_id or "")
    full = read_run_events(src)
    path = tmp_path / "events.jsonl"
    path.write_text(src.read_text() + '{"kind": "node_fin')
    assert read_run_events(path) == full


def test_reader_skips_final_line_cut_inside_multibyte_char(observed_run: ToyStore, tmp_path: Path) -> None:
    src = run_log_path(observed_run.root, observed_run.run_id or "")
    full = read_run_events(src)
    path = tmp_path / "events.jsonl"
    path.write_bytes(src.read_bytes() + '{"kind": "node_finished", "x": "é"}'.encode()[:-3])
    assert read_run_events(path) == full
    assert last_activity(path) == full[-1].at


def test_reader_raises_on_bad_middle_line(observed_run: ToyStore, tmp_path: Path) -> None:
    lines = run_log_path(observed_run.root, observed_run.run_id or "").read_text().splitlines()
    lines.insert(1, "not json")
    path = tmp_path / "events.jsonl"
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(EventLogError, match=r"events\.jsonl.*2"):
        read_run_events(path)


def test_run_log_reader_equals_index(observed_run: ToyStore) -> None:
    _assert_run_equal(observed_run.root, observed_run.run_id or "", _index(observed_run))


def test_campaign_log_reader_equals_index(observed_campaign: ToyStore) -> None:
    cid = observed_campaign.campaign_id or ""
    index = _index(observed_campaign)
    reader = EventLogCampaignReader(observed_campaign.root)
    assert reader.campaign_record(cid) == index.campaign_record(cid)
    assert reader.campaign_draws(cid) == index.campaign_draws(cid)
    assert reader.campaign_decisions(cid) == index.campaign_decisions(cid)
    links = index.campaign_runs(cid)
    assert links and reader.campaign_runs(cid) == links
    for link in links:
        _assert_run_equal(observed_campaign.root, link.run_id, index)


def test_running_run_reader_partial(observed_run: ToyStore, tmp_path: Path) -> None:
    run_id = observed_run.run_id or ""
    events = run_log_path(observed_run.root, run_id).read_text().splitlines()[:3]
    log = run_log_path(tmp_path, run_id)
    log.parent.mkdir(parents=True)
    log.write_text("\n".join(events) + "\n")
    reader = EventLogRunReader(tmp_path)
    assert reader.run_info(run_id).status == "running"
    assert len(reader.node_results(run_id)) == 2
    assert reader.llm_calls(run_id) == []


def test_missing_log_raises_key_error(tmp_path: Path) -> None:
    with pytest.raises(KeyError):
        EventLogRunReader(tmp_path).run_info("nope")
    with pytest.raises(KeyError):
        EventLogCampaignReader(tmp_path).campaign_record("nope")


def test_last_activity(observed_run: ToyStore, tmp_path: Path) -> None:
    assert last_activity(tmp_path / "missing.jsonl") is None
    path = run_log_path(observed_run.root, observed_run.run_id or "")
    assert last_activity(path) == read_run_events(path)[-1].at


def test_sink_clock_stamps_events(tmp_path: Path) -> None:
    fixed = datetime(2026, 1, 2, tzinfo=UTC)
    store = build_toy_run_store(tmp_path, observer=EventSink(tmp_path, clock=lambda: fixed))
    assert {e.at for e in read_run_events(run_log_path(tmp_path, store.run_id or ""))} == {fixed}


def test_sink_error_does_not_break_campaign(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    (tmp_path / "campaigns").write_text("a file where the log directory should be")
    (tmp_path / "runs").write_text("a file where the log directory should be")
    with caplog.at_level(logging.ERROR, logger="lensgraph.observe"):
        store = build_toy_campaign_store(tmp_path, observer=EventSink(tmp_path))
    assert _index(store).campaign_record(store.campaign_id or "").status != "running"
    assert "observer callback" in caplog.text
