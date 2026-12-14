"""Server-sent change notices: a log growing, a campaign's run logs growing, ending on finish.

See documentation/design/frontend.md, Events log (Live updates). The stream reads each log's
last line as plain JSON (`seq`, `kind`), so these tests write minimal event lines.
"""

import asyncio
import json
from pathlib import Path

import pytest
from alpha_nodes.web import routes
from alpha_nodes.web.events import EventSink
from alpha_nodes.web.events.models import ChangeNotice
from alpha_nodes.web.server.app import create_app
from alpha_nodes.web.server.sse import change_notices
from fastapi.testclient import TestClient

from ..conftest import ToyStore, build_toy_campaign_store

POLL = 0.01


def append(path: Path, seq: int, kind: str) -> None:
    """Append one minimal event line to the log at `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps({"seq": seq, "kind": kind}) + "\n")


async def next_notice(stream: object) -> ChangeNotice:
    """The next `data: ...` frame of `stream` as a `ChangeNotice` (fails the test after 2 s)."""
    frame = await asyncio.wait_for(anext(stream), 2)  # type: ignore[call-overload]
    assert frame.startswith("data: ") and frame.endswith("\n\n")
    return ChangeNotice.model_validate_json(frame.removeprefix("data: "))


async def test_sse_sends_notice_on_new_event_and_ends_on_finish(tmp_path: Path) -> None:
    log = tmp_path / "runs" / "r1" / "events.jsonl"
    append(log, 0, "run_started")
    stream = change_notices("run", "r1", lambda: [log], poll_s=POLL)

    assert await next_notice(stream) == ChangeNotice(log="run", id="r1", seq=0)  # the state at connect
    append(log, 1, "node_finished")
    assert await next_notice(stream) == ChangeNotice(log="run", id="r1", seq=1)
    append(log, 2, "run_finished")
    assert await next_notice(stream) == ChangeNotice(log="run", id="r1", seq=2)
    with pytest.raises(StopAsyncIteration):
        await asyncio.wait_for(anext(stream), 2)


async def test_sse_ignores_a_truncated_last_line(tmp_path: Path) -> None:
    log = tmp_path / "events.jsonl"
    append(log, 0, "run_started")
    stream = change_notices("run", "r1", lambda: [log], poll_s=POLL)
    await next_notice(stream)

    pending = asyncio.ensure_future(anext(stream))
    with log.open("a") as f:
        f.write('{"seq": 1, "ki')  # a write in progress
    await asyncio.sleep(0.1)
    assert not pending.done()
    with log.open("a") as f:
        f.write('nd": "node_finished"}\n')

    frame = await asyncio.wait_for(pending, 2)
    assert ChangeNotice.model_validate_json(frame.removeprefix("data: ")).seq == 1


async def test_campaign_sse_notices_when_a_run_log_grows(tmp_path: Path) -> None:
    campaign = tmp_path / "campaigns" / "c1" / "events.jsonl"
    run = tmp_path / "runs" / "r1" / "events.jsonl"
    append(campaign, 0, "campaign_started")
    append(run, 0, "run_started")
    stream = change_notices("campaign", "c1", lambda: [campaign, run], poll_s=POLL)

    first = await next_notice(stream)
    append(run, 1, "node_finished")
    second = await next_notice(stream)
    append(campaign, 1, "campaign_finished")
    third = await next_notice(stream)

    assert (first.log, first.id) == ("campaign", "c1")
    assert first.seq < second.seq < third.seq
    with pytest.raises(StopAsyncIteration):
        await asyncio.wait_for(anext(stream), 2)


def test_events_route_streams_a_finished_campaign_and_ends(tmp_path: Path, store_location) -> None:
    store: ToyStore = build_toy_campaign_store(store_location, observer=EventSink(tmp_path))
    client = TestClient(create_app(store_location))

    with client.stream("GET", routes.CAMPAIGN_EVENTS.format(campaign_id=store.campaign_id)) as response:
        body = response.read().decode()
        content_type = response.headers["content-type"]

    assert content_type.startswith("text/event-stream")
    notices = [ChangeNotice.model_validate_json(f.removeprefix("data: ")) for f in body.strip().split("\n\n")]
    assert notices and all(n.id == store.campaign_id and n.log == "campaign" for n in notices)


def test_events_route_404_without_a_log(tmp_path: Path, store_location) -> None:
    client = TestClient(create_app(store_location))

    assert client.get(routes.CAMPAIGN_EVENTS.format(campaign_id="nope")).status_code == 404
    assert client.get(routes.RUN_EVENTS.format(run_id="nope")).status_code == 404


@pytest.mark.parametrize(
    ("url", "finish"),
    [("/api/campaigns/%2E%2E/events", "campaign_finished"), ("/api/runs/%2E%2E/events", "run_finished")],
)
def test_events_routes_reject_traversal_ids(tmp_path: Path, url: str, finish: str, store_location) -> None:
    store = tmp_path / "store"
    for sub in ("campaigns", "runs"):
        (store / sub).mkdir(parents=True)
    # What ".." would reach: a finished log, so an unguarded route streams one notice and ends (fails, never hangs).
    (store / "events.jsonl").write_text(json.dumps({"seq": 0, "kind": finish}) + "\n")
    client = TestClient(create_app(store_location.model_copy(update={"root": store})))

    assert client.get(url).status_code == 404
