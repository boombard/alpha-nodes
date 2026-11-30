"""Campaign contracts (M7): spec, config, population, policies, registry and records.

See documentation/design/core.md, Campaigns.
"""

from .config import CampaignConfig
from .models import (
    BetaPrior,
    Budget,
    CampaignResult,
    CampaignSpec,
    CandidateDecision,
    DrawRecord,
    Exclusion,
    Outcome,
    PopulationSnapshot,
    Quotas,
    RegisteredRef,
    ReviewRule,
    Shortfall,
    Stage,
    StopReason,
    StratumStats,
)
from .policies import Decision, DossierPolicy, EvidenceFloor, LensGate
from .population import Population
from .registry import CampaignRegistry, default_campaign_registry

__all__ = [
    "BetaPrior", "Budget", "CampaignConfig", "CampaignRegistry", "CampaignResult", "CampaignSpec",
    "CandidateDecision", "Decision", "DossierPolicy", "DrawRecord", "EvidenceFloor", "Exclusion",
    "LensGate", "Outcome", "Population", "PopulationSnapshot", "Quotas", "RegisteredRef",
    "ReviewRule", "Shortfall", "Stage", "StopReason", "StratumStats", "default_campaign_registry",
]
