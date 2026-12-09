---
id: TASK-80
title: M7.8 Finance universe campaign config and M7 end-to-end (demo gate)
status: Done
assignee: []
created_date: '2026-11-30T09:05:34Z'
updated_date: '2026-12-05T23:01:12Z'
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
  - documentation/design/finance/universe.md
type: feature
ordinal: 80000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M7 end-to-end and its demo gate: the finance campaign registry, the UK + Europe sector-balanced campaign config with a brief and the finance reviewer, an offline replayed campaign e2e, and the live demo. After M7.4 (TASK-76), M7.6 (TASK-78) and M7.7 (TASK-79). Spec: milestone M7 demo gate; design/finance/universe.md Universe campaign; design/core/campaigns.md Campaigns.

**Demo gate (milestone M7):** a UK + Europe sector-balanced campaign reaches >= 50 accepted, or reports an honest shortfall within budget.

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/campaigns.py`: `build_campaign_registry()` = the default registry plus `ListingScreen`
  - `runs/m7_universe.yaml`
  - `packages/alpha_nodes/tests/test_m7_e2e.py`
- Modify only if needed: `packages/alpha_nodes/tests/conftest.py`, `packages/alpha_nodes/tests/yf_replay.py`, `documentation/design/finance/universe.md` (Universe campaign: point at the config)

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
- [x] #1 build_campaign_registry adds listing_screen; runs/m7_universe.yaml loads and validates all names
- [x] #2 Replayed campaign e2e: per-stratum stats add up, a review rejection is recorded, an oversized quota gives an honest shortfall
- [x] #3 A rerun makes no provider fetches and lens nodes are cache hits
- [x] #4 worker_done gives the exact live demo commands for the human
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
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

round 7 sent (user ruling): quality_value lens_gate at stage 2 (stance >= 0, reject abstained), tighter durable-profitability brief, pilot 4

round 7 addition (user ruling): XWBO calendar in markets.py (+ check other broker MICs)

round 7 reviewed: 0 findings; pilot 4 campaign-03f825ecb88c 9/60

round 8 sent (user ruling): proportional quotas

round 8 reviewed: 0 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: build_campaign_registry adds listing_screen, and runs/m7_universe.yaml (pilot values; full-run values in its header comment) loads and validates. The replayed e2e covers per-stratum stats, a review rejection and an honest shortfall, and a rerun makes no fetches with cache-hit lenses. After TASK-88 the e2e replays venue-scoped listings (GB:XLON, NL:XAMS, DE:XETR). User rulings after pilot 1: evidence_floor min_direction 0.5 -> 0.3, and price_vs_fundamentals parked (the campaign runs price_behaviour, then quality_value). TASK-89 (data limits never move a lens stance) landed in between.

Pilot 1 (campaign-fdcafd57345e): stopped on budget_cost at 0.10 USD, 0 accepted of 40; all 31 at acceptance failed the 0.5 floor. Pilot 2 (campaign-6ef3418984ef, same snapshot e086503e0bbf, dev/Haiku): stopped on budget_evaluated, 5 accepted of 60, 0.075 USD (about 0.0013 USD per candidate, review included). 17 rejected at the price_behaviour gate and 37 at evidence_floor; 1 of 6 rejected at review (brief_conflict, ENQ.L). Direction at acceptance moved from median -0.38 / max 0.44 (n 31) to median 0.00 / Q3 0.31 / max 1.24 (n 43). quality_value stances moved toward 0 (+1 x1, 0 x11, -1 x22, -2 x7). Pilot 3 (campaign-45dc4bad6ec1, after TASK-89..92 and the profile renormalise to v5; snapshot 49c7ede03769, 607 members): stopped on quotas_met, 10 accepted of 60, 0.098 USD; 22 rejected at the price_behaviour gate, 28 at evidence_floor, none at review. Direction median 0.13, Q3 0.86 (16 of 38 at or above 0.3). quality_value stances: +2 x2, +1 x7, 0 x7, -1 x9, -2 x11; 2 not-applicable abstains (Banks); 13 of 36 calls retried, none failed; thin_history flags 2 (was 39); claims mentioning data limits 15% (was 29-33%). Accepted: MOON, AUTO, RKT, SNW.DE, STEM, DCC, SGE, EMG, CRDA, SUPR. User rulings after pilot 3: a quality floor (lens_gate on quality_value at stage 2: stance 0 or better, abstentions rejected) and an explicit durable-profitability brief priority (no loss years; returns on capital well above the cost of capital); the XWBO, XASX and XASE calendars were added, with a test that every broker MIC has one. Pilot 4 (campaign-03f825ecb88c, same snapshot; 52 of 60 lens results were memo hits from pilot 3, so its 0.019 USD cost is not comparable): stopped on budget_evaluated, 9 accepted of 60; 23 rejected at the price gate, 20 at the quality gate (9 at -2, 9 at -1, 2 abstained), 7 at evidence_floor, 1 at review (VPK.AS brief_conflict: a loss year). Accepted: AUTO, RKT (+2), EMG, MOON, SGE, SHEL, SNW.DE, STEM (+1), CRDA (0). It ran before the XWBO fix, so the Vienna names failed at the price gate. Round 8 (user ruling): quotas are proportional to stratum size; for the full run (total_min 50) the targets are Communication Services 3, Consumer Discretionary 7, Consumer Staples 3, Energy 2, Financials 9, Health Care 3, Industrials 10, Information Technology 6, Materials 4, Real Estate 2, Utilities 1. All four pilots are recorded in documentation/research/yfinance-live-findings.md Live findings. Commits main..HEAD: the original two, the e2e venue fix, the pilot docs, the floor change, 245c7d8 (park price_vs_fundamentals), 88388b1 (pilot 2 docs), 01d7c43 (pilot 3 docs), aad9d6a (quality gate and brief), e0e6a0d (calendars), b6ad2eb (pilot 4 docs), 407e7a8 (proportional quotas). pytest 1712 passed; ruff and pyright clean.

Rounds: 8 (3 to 8 after the TASK-88 resume, the user rulings and the TASK-89..92 calibration). Verdict: approved, no open findings.

Open points: (1) the full run (400 evaluated, total_min 50, proportional quotas) projects to about 50-60 accepted at about 15%; Real Estate (pass rate about 0.05) may still miss its 2, and Financials' 9 may be hard because the quality gate rejects the banks and insurers (44 of 113) quality_value abstains on. The pilot's total_min 10 asks nothing of Energy, Real Estate and Utilities. (2) The quality gate rejects only after the lens cost is paid. (3) The Vienna names are untested live since the XWBO fix. (4) STEM.L is a low-conviction accept. (5) price_vs_fundamentals is parked, not fixed. (6) 117 profiles have no sector; no profile maps to Investment Funds. (7) Wrong citation ids are the main retry cost.

Landed a285690..a285690 on main
<!-- SECTION:FINAL_SUMMARY:END -->
