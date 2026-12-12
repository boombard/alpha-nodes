"""Campaign contracts (M7): spec, config, population, policies, registry and records.

See documentation/design/core/campaigns.md, Campaigns. `acampaign` (M7.5) is the loop.
"""

from .allocate import (
    StratumState,
    allocate,
    draw_order,
    pass_rate,
    ranked_order,
    stratum_key,
    stratum_parts,
    stratum_targets,
)
from .config import CampaignConfig
from .loop import BatchProgress, acampaign
from .models import (
    BetaPrior,
    Budget,
    CampaignRecord,
    CampaignResult,
    CampaignRunLink,
    CampaignSpec,
    CandidateDecision,
    DrawRecord,
    DrawSpec,
    Exclusion,
    Outcome,
    PopulationSnapshot,
    QuotaLevel,
    Quotas,
    RegisteredRef,
    ReviewRule,
    Shortfall,
    Stage,
    StopReason,
    StratumStats,
)
from .policies import (
    Decision,
    DossierPolicy,
    DrawScores,
    EvidenceFloor,
    LensGate,
    MetricGate,
    MetricThresholds,
    NodePolicy,
)
from .population import Population
from .registry import CampaignRegistry, default_campaign_registry

__all__ = [
    "BatchProgress", "BetaPrior", "Budget", "CampaignConfig", "CampaignRecord", "CampaignRegistry", "CampaignResult",
    "CampaignRunLink", "CampaignSpec",
    "CandidateDecision", "Decision", "DossierPolicy", "DrawRecord", "DrawScores", "DrawSpec", "EvidenceFloor", "Exclusion",
    "LensGate", "MetricGate", "MetricThresholds", "NodePolicy", "Outcome", "Population", "PopulationSnapshot", "QuotaLevel", "Quotas", "RegisteredRef",
    "ReviewRule", "Shortfall", "Stage", "StopReason", "StratumState", "StratumStats", "acampaign", "allocate",
    "default_campaign_registry", "draw_order", "pass_rate", "ranked_order", "stratum_key", "stratum_parts", "stratum_targets",
]
