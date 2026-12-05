---
id: TASK-80
title: M7.8 Finance universe campaign config and M7 end-to-end (demo gate)
status: In Review
assignee: []
created_date: '2026-11-30T09:05:34Z'
updated_date: '2026-12-05T12:34:05Z'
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
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: build_campaign_registry adds listing_screen and runs/m7_universe.yaml (pilot values; full-run values in its header comment) loads and validates. The replayed e2e covers per-stratum stats, a review rejection and an honest shortfall, and a rerun makes no fetches with cache-hit lenses. Resumed after TASK-88: the coordinator rebased onto main, and the worker moved the e2e replay to venue-scoped entities (GB:XLON, NL:XAMS, DE:XETR; AT:XWBO has no fixture and reads as not covered). One live pilot ran: campaign-fdcafd57345e (snapshot e086503e0bbf, dev/Haiku, about 10 min). Venue screens had no drift (XLON 3,472, XETR 2,381, XAMS 377, XWBO 7,994 quotes); the snapshot had 607 members. It stopped on budget_cost at 0.10 USD with 0 accepted of 40 evaluated: 9 rejected at the price gate, and all 31 that reached acceptance failed evidence_floor (best direction 0.44 vs the 0.5 floor). That is about 0.0025 USD per candidate for the two AI lenses; review cost is unmeasured. Recorded in finance.md Live findings. Commits main..HEAD: 2cbd220, 95f99e5, d606f14, 877bac8. pytest 1595 passed; ruff and pyright clean.

Rounds: 3 (round 3 after the TASK-88 resume). Verdict: approved, no open findings. The round 3 review noted that test_m7_e2e.py isn't ruff-formatted; main isn't format-clean either (113 files), so that wasn't sent to the worker.

Open points: (1) the evidence_floor min_direction 0.5 passed none of 31, so a full run of 50 accepted needs a decision on the floor, the quota and the cost cap before the demo gate. (2) Ten stored profiles carry raw Yahoo sector names, which create extra strata; renormalising the stored profiles fixes it. (3) 117 listings were excluded for having no sector.
<!-- SECTION:FINAL_SUMMARY:END -->
