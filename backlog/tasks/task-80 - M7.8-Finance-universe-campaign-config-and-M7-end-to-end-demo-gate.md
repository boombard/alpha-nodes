---
id: TASK-80
title: M7.8 Finance universe campaign config and M7 end-to-end (demo gate)
status: In Review
assignee: []
created_date: '2026-11-30T09:05:34Z'
updated_date: '2026-12-05T14:33:22Z'
labels:
  - finance
milestone: m-6
dependencies:
  - TASK-76
  - TASK-78
  - TASK-79
  - TASK-85
  - TASK-86
  - TASK-88
references:
  - documentation/design/finance.md
type: feature
ordinal: 80000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M7 end-to-end and its demo gate: the finance campaign registry, the UK + Europe sector-balanced campaign config with a brief and the finance reviewer, an offline replayed campaign e2e, and the live demo. After M7.4 (TASK-76), M7.6 (TASK-78) and M7.7 (TASK-79). Spec: milestone M7 demo gate; finance.md Universe campaign; core.md Campaigns.

**Demo gate (milestone M7):** a UK + Europe sector-balanced campaign reaches >= 50 accepted, or reports an honest shortfall within budget.

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/campaigns.py`: `build_campaign_registry()` = the default registry plus `ListingScreen`
  - `runs/m7_universe.yaml`
  - `packages/alpha_nodes/tests/test_m7_e2e.py`
- Modify only if needed: `packages/alpha_nodes/tests/conftest.py`, `packages/alpha_nodes/tests/yf_replay.py`, `documentation/design/finance.md` (Universe campaign: point at the config)

## Interfaces
Consumes: `CampaignConfig`, `acampaign`, `default_campaign_registry`, `ListingScreen`, `FinanceReviewer`, `build_registry`, the CLI.

Produces:
```python
def build_campaign_registry() -> CampaignRegistry
```
`runs/m7_universe.yaml` (CampaignConfig), with the starting values below:
- `registry: alpha_nodes.registry:build_registry`; `campaign_registry: alpha_nodes.campaigns:build_campaign_registry`
- `sources` from `alpha_nodes.catalog:CATALOG`; `listings: [yfinance]` (the only provider-specific choice), `fundamentals: [yfinance]` (no EDGAR, so no SEC User-Agent is needed)
- `brief`: purpose "Screen listed UK and European equities for a long-only private portfolio", horizon "3–5 years", priorities ["balance-sheet resilience", "durable profitability", "avoid heavy dilution"]
- `nodes.review.show_stances: false`
- `campaign`:
  - population `listing_screen {countries: [GB, DE, NL, AT], broker: ig_uk_share_dealing, min_mcap_usd: 3.0e8, min_adv_usd: 1.0e6}`; strata `sector`
  - quotas `{total_min: 50, mode: equal}`
  - stages: `[{lenses: [price_behaviour], gate: {name: lens_gate, params: {lens: price_behaviour, reject_at_or_below: -1}}}, {lenses: [quality_value, price_vs_fundamentals]}]`
  - acceptance `{name: evidence_floor, params: {min_direction: 0.5, min_evidence_share: 0.5}}`
  - review `{reviewer: finance_reviewer, reject_on_flags: [brief_conflict]}`
  - budget `{max_evaluated: 400, max_llm_cost_usd: 20}`; batch_size 20; seed 7

## Steps
- [ ] Write the failing tests (replayed listings/profile/prices/fundamentals/fx fixtures, a small country set; `FunctionModel` for the lenses and the reviewer; no network):
  - `test_m7_config_loads_and_validates_names`
  - `test_m7_campaign_replayed` (completes; every accepted candidate has a dossier and a review; per-stratum stats add up: drawn = rejected + accepted)
  - `test_m7_review_rejection_recorded` (the scripted reviewer flags one accepted candidate `brief_conflict`; it is rejected at review)
  - `test_m7_shortfall_honest` (a quota larger than the fixture population: `exhausted` shortfall per stratum, exit 0 via the CLI)
  - `test_m7_rerun_reuses_cache` (second run: no provider fetches, lens nodes are cache hits)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/test_m7_e2e.py -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): M7 universe campaign end-to-end (TASK-80)`.
- [ ] In `worker_done`, give the exact live demo commands. Run the live demo only if the coordinator asks (on dev/Haiku; source `.env` in a subshell; `--store /Users/guy/projects/alpha-nodes/.lensgraph`). Report: the stop reason, accepted per sector, the shortfall, evaluated, cost, review rejections, and the first-snapshot time.

Out of scope: lens backtests of review rejections (M8, TASK-15), delisted detection (TASK-39), a campaign UI page.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 build_campaign_registry adds listing_screen; runs/m7_universe.yaml loads and validates all names
- [ ] #2 Replayed campaign e2e: per-stratum stats add up, a review rejection is recorded, an oversized quota gives an honest shortfall
- [ ] #3 A rerun makes no provider fetches and lens nodes are cache hits
- [ ] #4 worker_done gives the exact live demo commands for the human
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
From TASK-76 (user ruling 2026-11-30): set the campaign's ReviewRule.reject_on_flags to [brief_conflict] only. evidence_gap fired (warn) on both live tickers (run 20261130T104403-9aa5d4), so rejecting on it would reject nearly every accepted candidate; it stays informational in the dossier.

Worker: dispatch ctx_50811976f785, worktree task-80

round 2 sent: user ruling, pilot config (llm cap 0.10 USD, ~10 accepted, scaled params) plus one live pilot run

Parked by the user 2026-12-05: the live pilot failed in the DE screen (77k quotes, count drift, ScreenError). Waits on TASK-88 (venue-scoped listings screen). Work so far is kept on branch boom/task-80 (057ddd6, 713d951) in worktree /Users/guy/orca/workspaces/alpha-nodes/task-80: continue from it; the remaining step is the live pilot run (runs/m7_universe.yaml pilot values) once TASK-88 lands.

Resumed 2026-12-05 after TASK-88 landed: coordinator rebased boom/task-80 onto main (2cbd220, 95f99e5); test_m7_e2e replay broke on venue-scoped listings; sent fix + live pilot as round 3 (dispatch ctx_852c8eae2250)

round 3 reviewed: 0 findings sent

round 4 sent: 1 finding (user ruling: min_direction 0.5 -> 0.3, project full-run acceptance)

TASK-89 landed (153277f); coordinator rebased boom/task-80 onto main; round 5 sent: park price_vs_fundamentals, rerun pilot

round 5 reviewed: 0 findings; pilot 2 campaign-6ef3418984ef 5/60 accepted

TASK-89..92 landed; profiles renormalised to v5 (58 rows); coordinator rebased boom/task-80 (80deed8); round 6 sent: pilot 3

round 6 reviewed: 0 findings; pilot 3 campaign-45dc4bad6ec1 10/60 accepted, quotas_met
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: build_campaign_registry adds listing_screen, and runs/m7_universe.yaml (pilot values; full-run values in its header comment) loads and validates. The replayed e2e covers per-stratum stats, a review rejection and an honest shortfall, and a rerun makes no fetches with cache-hit lenses. After TASK-88 the e2e replays venue-scoped listings (GB:XLON, NL:XAMS, DE:XETR). User rulings after pilot 1: evidence_floor min_direction 0.5 -> 0.3, and price_vs_fundamentals parked (the campaign runs price_behaviour, then quality_value). TASK-89 (data limits never move a lens stance) landed in between.

Pilot 1 (campaign-fdcafd57345e): stopped on budget_cost at 0.10 USD, 0 accepted of 40; all 31 at acceptance failed the 0.5 floor. Pilot 2 (campaign-6ef3418984ef, same snapshot e086503e0bbf, dev/Haiku): stopped on budget_evaluated, 5 accepted of 60, 0.075 USD (about 0.0013 USD per candidate, review included). 17 rejected at the price_behaviour gate and 37 at evidence_floor; 1 of 6 rejected at review (brief_conflict, ENQ.L). Direction at acceptance moved from median -0.38 / max 0.44 (n 31) to median 0.00 / Q3 0.31 / max 1.24 (n 43). quality_value stances moved toward 0 (+1 x1, 0 x11, -1 x22, -2 x7). Both pilots are recorded in finance.md Live findings. Commits main..HEAD: the original two, the e2e venue fix, the pilot docs, the floor change, 245c7d8 (park price_vs_fundamentals), 88388b1 (pilot 2 docs). pytest 1613 passed; ruff and pyright clean.

Rounds: 5 (3 to 5 after the TASK-88 resume and the user rulings). Verdict: approved, no open findings.

Open points: (1) at about 8 percent accepted, the full run's documented max_evaluated 400 projects to about 33 accepted, under 50; the snapshot has 607 members (about 50 if all are evaluated, at about 0.80 USD). (2) Stale raw Yahoo sector names in stored profiles create extra strata; renormalise the stored profiles. (3) The data-limit claim share (29 vs 33 percent) is a keyword heuristic, and the four-period depth is still mentioned in claims. (4) The price-vs-value check inside quality_value is unaddressed; price_vs_fundamentals is parked, not fixed.
<!-- SECTION:FINAL_SUMMARY:END -->
