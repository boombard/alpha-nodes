"""Generic view contracts (run, campaign, list items) and their builders.

See documentation/design/frontend.md, Views. `models` are the contracts; `run`, `campaign`,
`cited` and `glossary` build them from a `RunReader` / `CampaignReader` and the blob store.
"""

from .campaign import build_campaign_view, campaign_list_item
from .cited import cited_view, frame_table, json_safe
from .glossary import field_names, field_terms
from .models import (
    CampaignListItem,
    CampaignRunView,
    CampaignView,
    CandidateView,
    CitedView,
    ClaimRef,
    FlagRef,
    RunListItem,
    RunSummary,
    RunView,
    SourceNote,
    StageCount,
    StratumView,
    TableData,
)
from .run import build_run_view, candidate_view, run_list_item

__all__ = [
    "CampaignListItem", "CampaignRunView", "CampaignView", "CandidateView", "CitedView", "ClaimRef",
    "FlagRef", "RunListItem", "RunSummary", "RunView", "SourceNote", "StageCount", "StratumView",
    "TableData", "build_campaign_view", "build_run_view", "campaign_list_item", "candidate_view",
    "cited_view", "field_names", "field_terms", "frame_table", "json_safe", "run_list_item",
]
