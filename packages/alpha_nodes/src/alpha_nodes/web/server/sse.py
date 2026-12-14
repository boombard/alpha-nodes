"""Server-sent change notices: watch events logs and say when they grow.

See documentation/design/frontend.md, Events log (Live updates, F21): the server sends no data,
only that a log has new events, and the app refetches the affected view. Generic: no finance imports.
"""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Literal

from ..events.models import ChangeNotice

_FINISH_KINDS = frozenset({"run_finished", "campaign_finished"})
_CHUNK = 64 * 1024


def _last_event(path: Path) -> tuple[int, str] | None:
    """(`seq`, `kind`) of the last parsable line of the log at `path`, or None.

    Reads backwards from the end in growing chunks, so a long log costs little per poll. A
    truncated last line (a write in progress) is skipped, as the events reader does.
    """
    if not path.exists():
        return None
    with path.open("rb") as f:
        size = f.seek(0, 2)
        chunk = _CHUNK
        while True:
            start = max(0, size - chunk)
            f.seek(start)
            lines = f.read(size - start).split(b"\n")
            if start > 0:
                lines = lines[1:]  # the first piece may be cut mid-line
            for line in reversed(lines):
                try:
                    event = json.loads(line)
                    return int(event["seq"]), str(event["kind"])
                except (ValueError, KeyError, TypeError):
                    continue
            if start == 0:
                return None
            chunk *= 2


async def change_notices(
    log: Literal["campaign", "run"],
    id: str,
    paths: Callable[[], list[Path]],
    *,
    notice_count: Callable[[], int] | None = None,
    poll_s: float = 0.5,
) -> AsyncIterator[str]:
    """Yield `data: <ChangeNotice JSON>\\n\\n` frames while the logs grow; end after the finish event.

    Args:
        paths: the logs to watch, re-evaluated every poll (a campaign's run logs appear as runs
            start); the first is the main log, whose finish event ends the stream.
        notice_count: how many change notices the database holds for this id (a DB notice source); each one
            counts as an event of the stream. A count, never a `seq` high-water mark: `seq` is global and
            concurrent transactions can commit out of order, so a new row could sit below the last one seen.
        poll_s: seconds between polls.

    A notice is sent at connection (the state the app may have missed between its fetch and the
    stream opening) and whenever the total event count grows; its `seq` is that total minus one,
    which for a single log is its last `seq`.
    """
    sent = -1
    while True:
        tails = [_last_event(p) for p in paths()]
        noticed = await asyncio.to_thread(notice_count) if notice_count is not None else 0
        total = sum(t[0] + 1 for t in tails if t is not None) + noticed - 1
        if total > sent:
            sent = total
            yield f"data: {ChangeNotice(log=log, id=id, seq=total).model_dump_json()}\n\n"
        main = tails[0] if tails else None
        if main is not None and main[1] in _FINISH_KINDS:
            return
        await asyncio.sleep(poll_s)
