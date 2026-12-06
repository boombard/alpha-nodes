"""Store access for the read-only server: which source wins, the finished-view cache, the id lists.

See documentation/design/frontend.md, Events log (which source wins) and Server. The index is
opened read-only per request and closed in `finally`; a file held by a running campaign
(`StoreLocked`) is retried briefly, then treated as locked. Generic: no finance imports.
"""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any, Literal

from lensgraph.campaign.models import CampaignRecord
from lensgraph.records import RunInfo
from lensgraph.store.base import CampaignReader, RunReader, StoreLocked
from lensgraph.store.duckdb_index import DuckDBRunIndex
from lensgraph.store.files import FileBlobStore

from ..events import (
    EventLogCampaignReader,
    EventLogError,
    EventLogRunReader,
    campaign_log_path,
    last_activity,
    run_log_path,
)
from ..views.models import STALL_AFTER, SourceNote

LOCK_RETRIES = 2
"""Extra attempts to open a locked index, `LOCK_RETRY_WAIT_S` apart, before it counts as locked."""
LOCK_RETRY_WAIT_S = 0.05
_EPOCH = datetime.min.replace(tzinfo=UTC)


class StoreBusy(Exception):
    """The index is held by another process and no events log can stand in; the server answers 503."""


class UnknownId(KeyError):
    """No campaign or run has this id (in the index or as a log); the server answers 404."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def check_id(id: str) -> None:
    """Raise `UnknownId` unless `id` is a single path segment (ids name directories under the store)."""
    if id in ("", ".", "..") or "/" in id or "\\" in id:
        raise UnknownId(id)


class StoreAccess:
    """Opens the store for one request at a time and decides whether the index or the log answers.

    Rules (frontend.md, F15/F20): a readable index whose campaign (run) is not `running` is
    authoritative (`origin="index"`). If it says `running`, or the index is locked, the events log
    answers (`origin="log"`, `live` while the log says running); a running campaign with no log
    is read from the index with the note "running, no live data"; a locked index with no log is
    `StoreBusy`. A campaign read from its log reads its runs from their logs.

    Args:
        store_root: the store directory (`index.duckdb`, `blobs/`, `campaigns/`, `runs/`).
        clock: current UTC time; replaced in tests to age a log past `STALL_AFTER`.
    """

    def __init__(self, store_root: Path, *, clock: Callable[[], datetime] = _utc_now) -> None:
        self.store_root = store_root
        self.blobs = FileBlobStore(store_root / "blobs")
        self._clock = clock
        self._cache: dict[tuple[str, str, datetime], object] = {}
        self._latest: dict[tuple[str, str], object] = {}
        self._lock = Lock()

    @contextmanager
    def _index(self) -> Iterator[tuple[DuckDBRunIndex | None, bool]]:
        """The read-only index and whether it is locked; (None, False) when there is no file.

        Retries a locked file `LOCK_RETRIES` times; the connection closes when the block ends.
        """
        index: DuckDBRunIndex | None = None
        locked = False
        for attempt in range(LOCK_RETRIES + 1):
            try:
                index = DuckDBRunIndex.open_read_only(self.store_root / "index.duckdb")
                locked = False
                break
            except FileNotFoundError:
                break
            except StoreLocked:
                locked = True
                if attempt < LOCK_RETRIES:
                    time.sleep(LOCK_RETRY_WAIT_S)
        try:
            yield index, locked
        finally:
            if index is not None:
                index.close()

    def _note(
        self, origin: Literal["index", "log"], *, running: bool, live: bool, last: datetime | None, note: str | None = None
    ) -> SourceNote:
        """A `SourceNote`; `stalled` is a running thing with no activity for `STALL_AFTER`."""
        stalled = running and last is not None and self._clock() - last > STALL_AFTER
        return SourceNote(origin=origin, live=live, stalled=stalled, last_activity=last, note=note)

    def _log_campaign(self, campaign_id: str) -> CampaignRecord | None:
        """The campaign's record from its events log, or None without a usable log."""
        if not campaign_log_path(self.store_root, campaign_id).exists():
            return None
        try:
            return EventLogCampaignReader(self.store_root).campaign_record(campaign_id)
        except (KeyError, EventLogError):
            return None

    def _log_run(self, run_id: str) -> RunInfo | None:
        """The run's info from its events log, or None without a usable log."""
        if not run_log_path(self.store_root, run_id).exists():
            return None
        try:
            return EventLogRunReader(self.store_root).run_info(run_id)
        except (KeyError, EventLogError):
            return None

    @contextmanager
    def campaign(
        self, campaign_id: str
    ) -> Iterator[tuple[CampaignReader, RunReader, SourceNote, CampaignRecord]]:
        """The readers for a campaign and its runs, the `SourceNote` and the campaign's record.

        A context manager (not a plain tuple) because the index readers are only valid while the
        index is open.

        Raises:
            UnknownId: no index row and no log for `campaign_id` (a `KeyError`).
            StoreBusy: the index is locked and the campaign has no log.
        """
        check_id(campaign_id)
        with self._index() as (index, locked):
            record = None
            if index is not None:
                try:
                    record = index.campaign_record(campaign_id)
                except KeyError:
                    pass
            if index is not None and record is not None and record.status != "running":
                note = self._note("index", running=False, live=False, last=record.finished_at)
                yield index, index, note, record
                return
            log_record = self._log_campaign(campaign_id)
            if log_record is not None:
                last = last_activity(campaign_log_path(self.store_root, campaign_id))
                running = log_record.status == "running"
                note = self._note("log", running=running, live=running, last=last)
                yield EventLogCampaignReader(self.store_root), EventLogRunReader(self.store_root), note, log_record
            elif index is not None and record is not None:
                latest = [
                    i.finished_at for link in index.campaign_runs(campaign_id)
                    if (i := self._index_run(index, link.run_id)) is not None and i.finished_at
                ]
                note = self._note(
                    "index", running=True, live=False, last=max(latest, default=record.started_at),
                    note="running, no live data",
                )  # fmt: skip
                yield index, index, note, record
            elif locked:
                raise StoreBusy(campaign_id)
            else:
                raise UnknownId(campaign_id)

    @staticmethod
    def _index_run(index: DuckDBRunIndex, run_id: str) -> RunInfo | None:
        try:
            return index.run_info(run_id)
        except KeyError:
            return None

    @contextmanager
    def run(self, run_id: str) -> Iterator[tuple[RunReader, SourceNote, RunInfo]]:
        """The reader for a run, its `SourceNote` and `RunInfo`; the rules of `campaign`.

        Raises:
            UnknownId: no index row and no log for `run_id` (a `KeyError`).
            StoreBusy: the index is locked and the run has no log.
        """
        check_id(run_id)
        with self._index() as (index, locked):
            info = self._index_run(index, run_id) if index is not None else None
            if index is not None and info is not None and info.status != "running":
                yield index, self._note("index", running=False, live=False, last=info.finished_at), info
                return
            log_info = self._log_run(run_id)
            if log_info is not None:
                last = last_activity(run_log_path(self.store_root, run_id))
                running = log_info.status == "running"
                note = self._note("log", running=running, live=running, last=last)
                yield EventLogRunReader(self.store_root), note, log_info
            elif index is not None and info is not None:
                note = self._note(
                    "index", running=True, live=False, last=info.started_at, note="running, no live data"
                )
                yield index, note, info
            elif locked:
                raise StoreBusy(run_id)
            else:
                raise UnknownId(run_id)

    def _campaign_starts(self) -> dict[str, datetime]:
        """Campaign id -> start time, from the index (when readable) plus campaign logs not in it."""
        starts: dict[str, datetime] = {}
        with self._index() as (index, _):
            if index is not None:
                starts.update({c.campaign_id: c.started_at for c in index.list_campaigns()})
        for log in sorted((self.store_root / "campaigns").glob("*/events.jsonl")):
            cid = log.parent.name
            if cid not in starts and (record := self._log_campaign(cid)) is not None:
                starts[cid] = record.started_at
        return starts

    def campaign_ids(self) -> list[str]:
        """Every campaign: index rows (if readable) plus campaign logs not in the index, newest first."""
        starts = self._campaign_starts()
        return sorted(starts, key=lambda cid: (starts[cid], cid), reverse=True)

    def run_ids(self) -> list[tuple[str, str | None]]:
        """Every run as (run_id, campaign_id): index rows plus run logs, newest first.

        The campaign id comes from the campaign links (index and campaign logs); a run no
        campaign links has None.
        """
        starts: dict[str, datetime] = {}
        owner: dict[str, str] = {}
        with self._index() as (index, _):
            if index is not None:
                for info in index.list_runs():
                    starts[info.run_id] = info.started_at or _EPOCH
                for campaign in index.list_campaigns():
                    owner.update({
                        link.run_id: campaign.campaign_id
                        for link in index.campaign_runs(campaign.campaign_id)
                    })
        for cid in self._campaign_starts():
            if campaign_log_path(self.store_root, cid).exists():
                reader = EventLogCampaignReader(self.store_root)
                owner.update({link.run_id: cid for link in reader.campaign_runs(cid)})
        for log in sorted((self.store_root / "runs").glob("*/events.jsonl")):
            rid = log.parent.name
            if rid not in starts and (info := self._log_run(rid)) is not None:
                starts[rid] = info.started_at or _EPOCH
        ordered = sorted(starts, key=lambda rid: (starts[rid], rid), reverse=True)
        return [(rid, owner.get(rid)) for rid in ordered]

    def cached[V](
        self, kind: str, id: str, finished_at: datetime | None, build: Callable[[], V]
    ) -> V:
        """`build()`, remembered under (kind, id, finished_at) when `finished_at` is set.

        Only finished campaigns and runs are cached; a restarted id has a new finish time, so its
        key changes (frontend.md, Which source wins).
        """
        if finished_at is None:
            return build()
        key = (kind, id, finished_at)
        with self._lock:
            if key in self._cache:
                return self._cache[key]  # type: ignore[return-value]
        value = build()
        with self._lock:
            self._cache[key] = value
            self._latest[kind, id] = value
        return value

    def last_cached(self, kind: str, id: str) -> Any:
        """The most recent finished view cached for (kind, id), or None.

        Lets pages already seen stay readable while a later campaign holds the index.
        """
        with self._lock:
            return self._latest.get((kind, id))
