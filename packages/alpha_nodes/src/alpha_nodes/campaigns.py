"""The finance `CampaignRegistry`, referenced by campaign configs as `alpha_nodes.campaigns:build_campaign_registry`."""

from lensgraph import CampaignRegistry, default_campaign_registry

from alpha_nodes.universe import ListingScreen


def build_campaign_registry() -> CampaignRegistry:
    """The generic campaign policies (`evidence_floor`, `lens_gate`, `metric_gate`) plus the `listing_screen` population.

    See documentation/design/finance/universe.md, Universe campaign, and documentation/design/core/campaigns.md.
    """
    registry = default_campaign_registry()
    registry.register_population(ListingScreen)
    return registry
