"""Everything frontend in Python; see documentation/design/frontend.md, Where things live.

Package map:
- `views/`: GENERIC run and campaign view models (contracts) and, later, their builders.
- `events/`: GENERIC event models (run and campaign logs, change notices) and, later, the sink and readers.
- `schema.py`, `routes.py`: GENERIC JSON Schema/hash over the contract models and the API path table.
- `finance/`: FINANCE view models (`CampaignTable`, `CompanyView`) and the full contract model list.
- `server/`, `app/`: the read-only web server and the built UI bundle (later tasks).

The rule: generic modules and packages import nothing from `alpha_nodes` outside `alpha_nodes.web`
generic modules (no `web.finance`, finance datasets, nodes or lenses); `tests/web/test_web_boundaries.py`
enforces it, as lensgraph's import check does for the core.
"""
