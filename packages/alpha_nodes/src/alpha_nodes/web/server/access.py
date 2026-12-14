"""Store access for the read-only server: the index first, the log for index-less ids, the finished-view cache, the id lists.

See documentation/design/frontend.md, Events log (which source wins) and Server. The run index is
Postgres, readable while a campaign writes, so one pooled `PostgresRunIndex` per server answers every
view; a campaign or run with no index row is built from its events log. Generic: no finance imports.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from threading import Lock
from typing import Literal

from lensgraph.campaign.models import CampaignRecord
from lensgraph.db.engine import make_engine
from lensgraph.records import RunInfo
from lensgraph.store.base import CampaignReader, RunReader
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex

from ..events import (
    EventLogCampaignReader,
    EventLogError,
    EventLogRunReader,
    campaign_log_path,
    last_activity,
    run_log_path,
)
from ..views.models import STALL_AFTER, SourceNote

_EPOCH = datetime.min.replace(tzinfo=UTC)


class UnknownId(KeyError):
    """No campaign or run has this id (in the index or as a log); the server answers 404."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def check_id(id: str) -> None:
    """Raise `UnknownId` unless `id` is a single path segment (ids name directories under the store)."""
    if id in ("", ".", "..") or "/" in id or "\\" in id:
        raise UnknownId(id)


class StoreAccess:
    """Serves every view from the run index; only an id with no index row is read from its events log.

    Rules (frontend.md, F24): an index row is authoritative (`origin="index"`), finished or running;
    a running one is `live`. An id with no index row but an events log (recorded before the index was
    readable live) is built from the log (`origin="log"`, `live` while the log says running); a
    campaign read from its log reads its runs from their logs. Neither: `UnknownId`.

    Args:
        location: the store: its run-index database and the directory (`blobs/`, `campaigns/`, `runs/`).
        clock: current UTC time; replaced in tests to age activity past `STALL_AFTER`.
    """

    def __init__(self, location: StoreLocation, *, clock: Callable[[], datetime] = _utc_now) -> None:
        self.location = location
        self.store_root = location.root
        self.blobs = FileBlobStore(location.blobs_dir)
        self._clock = clock
        self._index = PostgresRunIndex(make_engine(location.index_dsn))  # pooled; connects on first use
        self._cache: dict[tuple[str, str, datetime], object] = {}
        self._lock = Lock()

    def close(self) -> None:
        """Close the pooled index connections."""
        self._index.close()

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

    def _index_campaign(self, campaign_id: str) -> CampaignRecord | None:
        try:
            return self._index.campaign_record(campaign_id)
        except KeyError:
            return None

    def _index_run(self, run_id: str) -> RunInfo | None:
        try:
            return self._index.run_info(run_id)
        except KeyError:
            return None

    @contextmanager
    def campaign(
        self, campaign_id: str
    ) -> Iterator[tuple[CampaignReader, RunReader, SourceNote, CampaignRecord]]:
        """The readers for a campaign and its runs, the `SourceNote` and the campaign's record.

        A context manager so both sources look alike to the callers.

        Raises:
            UnknownId: no index row and no log for `campaign_id` (a `KeyError`).
        """
        check_id(campaign_id)
        record = self._index_campaign(campaign_id)
        if record is not None:
            running = record.status == "running"
            if running:
                latest = [
                    i.finished_at for link in self._index.campaign_runs(campaign_id)
                    if (i := self._index_run(link.run_id)) is not None and i.finished_at
                ]
                last = max(latest, default=record.started_at)
            else:
                last = record.finished_at
            yield self._index, self._index, self._note("index", running=running, live=running, last=last), record
            return
        log_record = self._log_campaign(campaign_id)
        if log_record is None:
            raise UnknownId(campaign_id)
        last = last_activity(campaign_log_path(self.store_root, campaign_id))
        running = log_record.status == "running"
        note = self._note("log", running=running, live=running, last=last)
        yield EventLogCampaignReader(self.store_root), EventLogRunReader(self.store_root), note, log_record

    @contextmanager
    def run(self, run_id: str) -> Iterator[tuple[RunReader, SourceNote, RunInfo]]:
        """The reader for a run, its `SourceNote` and `RunInfo`; the rules of `campaign`.

        Raises:
            UnknownId: no index row and no log for `run_id` (a `KeyError`).
        """
        check_id(run_id)
        info = self._index_run(run_id)
        if info is not None:
            running = info.status == "running"
            last = info.started_at if running else info.finished_at
            yield self._index, self._note("index", running=running, live=running, last=last), info
            return
        log_info = self._log_run(run_id)
        if log_info is None:
            raise UnknownId(run_id)
        last = last_activity(run_log_path(self.store_root, run_id))
        running = log_info.status == "running"
        yield EventLogRunReader(self.store_root), self._note("log", running=running, live=running, last=last), log_info

    def _campaign_starts(self) -> dict[str, datetime]:
        """Campaign id -> start time, from the index plus campaign logs not in it."""
        starts: dict[str, datetime] = {}
        starts.update({c.campaign_id: c.started_at for c in self._index.list_campaigns()})
        for log in sorted((self.store_root / "campaigns").glob("*/events.jsonl")):
            cid = log.parent.name
            if cid not in starts and (record := self._log_campaign(cid)) is not None:
                starts[cid] = record.started_at
        return starts

    def campaign_ids(self) -> list[str]:
        """Every campaign: index rows plus campaign logs not in the index, newest first."""
        starts = self._campaign_starts()
        return sorted(starts, key=lambda cid: (starts[cid], cid), reverse=True)

    def run_ids(self) -> list[tuple[str, str | None]]:
        """Every run as (run_id, campaign_id): index rows plus run logs, newest first.

        The campaign id comes from the campaign links (index and campaign logs); a run no
        campaign links has None.
        """
        starts: dict[str, datetime] = {}
        owner: dict[str, str] = {}
        for info in self._index.list_runs():
            starts[info.run_id] = info.started_at or _EPOCH
        for campaign in self._index.list_campaigns():
            owner.update({
                link.run_id: campaign.campaign_id for link in self._index.campaign_runs(campaign.campaign_id)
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
        return value
