"""Generic event log: models, JSONL sink observer, tolerant reader, log-backed readers.

See documentation/design/frontend.md, Events log.
"""

from .reader import (
    EventLogCampaignReader,
    EventLogError,
    EventLogRunReader,
    last_activity,
    read_campaign_events,
    read_run_events,
)
from .sink import EventSink, campaign_log_path, run_log_path

__all__ = [
    "EventLogCampaignReader",
    "EventLogError",
    "EventLogRunReader",
    "EventSink",
    "campaign_log_path",
    "last_activity",
    "read_campaign_events",
    "read_run_events",
    "run_log_path",
]
