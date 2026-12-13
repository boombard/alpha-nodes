"""The API path table: one constant per route; the server mounts them, the UI client reuses them.

See documentation/design/frontend.md, Server. All GET, JSON unless noted; `{...}` are path
parameters. Generic: finance routes are named here too, as plain strings, so the table is the one
place paths live.
"""

API = "/api"
CAMPAIGNS = "/api/campaigns"  # list[CampaignListItem]
CAMPAIGN = "/api/campaigns/{campaign_id}"  # CampaignView
CAMPAIGN_TABLE = "/api/campaigns/{campaign_id}/table"  # CampaignTable
PORTFOLIO = "/api/campaigns/{campaign_id}/portfolio"  # PortfolioView | PortfolioEmpty
COMPANY = "/api/campaigns/{campaign_id}/companies/{candidate}"  # CompanyView
CAMPAIGN_EVENTS = "/api/campaigns/{campaign_id}/events"  # SSE of ChangeNotice
RUNS = "/api/runs"  # list[RunListItem]
RUN = "/api/runs/{run_id}"  # RunView
RUN_EVENTS = "/api/runs/{run_id}/events"  # SSE of ChangeNotice
GLOSSARY = "/api/glossary"  # GlossaryExport (current)
GLOSSARY_SNAPSHOT = "/api/glossary/{content_hash}"  # GlossaryExport (a stored snapshot)
CAMPAIGN_GLOSSARY = "/api/campaigns/{campaign_id}/glossary"
"""GlossaryExport: the campaign's snapshot or the current one; header `X-Glossary-Origin` says which."""
RUN_GLOSSARY = "/api/runs/{run_id}/glossary"
"""GlossaryExport: the run's sidecar snapshot or the current one; same `X-Glossary-Origin` header."""
