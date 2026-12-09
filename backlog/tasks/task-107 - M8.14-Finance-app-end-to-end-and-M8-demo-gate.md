---
id: TASK-107
title: M8.14 Finance app end-to-end and M8 demo gate
status: Done
assignee: []
created_date: '2026-12-05T14:30:27Z'
updated_date: '2026-12-07T03:24:43Z'
labels:
  - finance
milestone: m-8
dependencies:
  - TASK-106
references:
  - documentation/design/frontend.md
type: feature
ordinal: 103000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M8 end-to-end: a Playwright test of the served app against a replayed finance campaign store, and the milestone's live demo. Spec: milestone M8 demo gate; `documentation/design/frontend.md`, Demo gate.

**Demo gate (milestone M8):**
1. `uv run alpha-nodes serve` opens the app; home lists past campaigns, including one recorded before this milestone (no events log), which opens correctly.
2. Start a campaign with `alpha-nodes campaign runs/<config>.yaml`; watch it fill in live on home and on its campaign page.
3. Open an accepted company: header with business summary, statements, charts, claims.
4. Open a company rejected at the price gate: header and Price tab filled, Financials "not fetched at this stage (rejected at stage[0], price_behaviour)".
5. Follow a claim to its cited number on another tab; follow a metric label to its glossary entry.

**Which campaigns (decide with the user at demo time; TASK-80 was still in progress at planning):** the pre-milestone campaign is one recorded in the real store before M8 (TASK-80's demo campaign is the natural one). Campaign ids hash the config and the snapshot, so rerunning the same config on the same snapshot reuses the id and **discards that campaign's records**. The live campaign therefore uses a config that differs (a new `runs/m8_demo.yaml`: TASK-80's config with another seed and a small budget, e.g. `max_evaluated: 40`), unless the user picks otherwise. Run it on the default `dev` profile.

## Files
- Create:
  - `packages/alpha_nodes/tests/web/make_e2e_store.py`: builds a store at a given path with the replayed M7 campaign through `execute_campaign` and the `FinanceObserver` (events logs and glossary sidecars), plus one toy run with no campaign
  - `packages/alpha-nodes-ui/tests/e2e/global-setup.ts` (runs `make_e2e_store.py` into a temp dir, starts `uv run alpha-nodes serve --store <dir> --no-open --port <free port>`, waits for `/api/campaigns`), `global-teardown.ts`, `tests/e2e/app.spec.ts`
  - `runs/m8_demo.yaml` (only if the user confirms the default above)
- Modify: `packages/alpha-nodes-ui/playwright.config.ts`, `packages/alpha-nodes-ui/README.md` (e2e section), `documentation/design/frontend.md` (Status), `documentation/research/yfinance-live-findings.md` (Live findings from the demo, if any)

## Interfaces
Consumes: everything in M8; `m7_replay` helpers (TASK-98); `execute_campaign`, `FinanceObserver` (TASK-101).

Produces: `pnpm -C packages/alpha-nodes-ui e2e` (not part of `pnpm test` or `uv run pytest`).

## Steps
- [ ] Write `app.spec.ts`:
  - home lists the campaign with accepted/target and the toy run under "Runs outside campaigns"
  - campaign page: funnel and grid shown; companies tab lists every drawn company; filter "rejected" narrows it
  - an accepted company: business summary, a statements table, a price chart and at least one claim
  - a price-gate reject: Price tab has a chart; Financials shows "Not fetched at this stage"
  - a claim's cite chip with an anchor switches tab and highlights the value; a table header term link opens its glossary entry
  - no page errors in the console
- [ ] Run `pnpm -C packages/alpha-nodes-ui e2e` (one-time `pnpm exec playwright install chromium`). Expected: FAIL until wired, then PASS.
- [ ] Run `uv run pytest -q`, ruff, pyright, `pnpm -C packages/alpha-nodes-ui test`. Expected: PASS.
- [ ] Ask the coordinator to confirm the demo campaigns with the user, then run the demo gate steps 1-5 on the real store and record what was seen (and any issues as follow-up notes) in the final report.
- [ ] Commit: `test(alpha-nodes-ui): M8 end-to-end and demo gate (TASK-<n>)`.

Out of scope: fixing issues the demo finds beyond small ones (file follow-up tasks via the coordinator); M9.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A Playwright e2e against a served replayed campaign store covers home, campaign, an accepted company, a price-gate reject, a cite jump and a glossary link
- [x] #2 The demo gate runs on the real store with campaigns confirmed with the user, without overwriting the pre-milestone campaign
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
M7 signed off 2026-12-06 on pilot 7, campaign-d78ff0933b03: use it as the pre-milestone campaign. runs/m7_universe.yaml now equals its config, so do not rerun that file before the demo (same id, records discarded); the live campaign needs runs/m8_demo.yaml with another seed. See the m-8 milestone notes.

Worker: dispatch ctx_3dbffd471521, worktree task-107

round 2 sent: 1 findings (user-requested: fail fast on missing LLM key, previous head e2f09e3)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: Playwright e2e added for the finance app (5 tests in packages/alpha-nodes-ui/tests/e2e/app.spec.ts, seeded by make_e2e_store.py via global setup/teardown; each test fails on page or console errors). The M8 demo gate was run on the real store: campaign-ab681f633571 (runs/m8_demo.yaml, seed 8, max_evaluated 40, dev profile) finished budget_evaluated with 8 accepted of 40 evaluated at about $0.05. The pre-milestone campaign-d78ff0933b03 is untouched and opens. Checks: pytest 1960, ruff clean, pyright 0, vitest 164, pnpm e2e 5.

Commits: 8a50606 e2e; c1f7123 legacy 'report' key fix (user-approved, outside Files); e2f09e3 runs/m8_demo.yaml; 683c471 fail fast on a missing LLM provider key + .env loading (round 2, user-requested, outside Files).

Rounds: 2. Round 1 NO FINDINGS (OUTSIDE on app.spec.ts is a path-prefix artifact; campaign.py and its test were approved). Round 2 (user-requested scope): ProfileRegistry.require_credentials in lensgraph/llm.py; lensgraph and alpha-nodes run/campaign exit 2 naming the profile and variable before any store work, for the profiles the plan actually uses (--profile, nodes.<n>.profile, class default; reviewer included); both CLIs load ./.env without overriding. Checks: pytest 1967, ruff clean, pyright 0. Verdict: NO FINDINGS.

Open points:
- Legacy fix: web/views/campaign.py drops the stored 'report' key before CampaignConfig.model_validate (campaigns recorded before TASK-106 gave 500 and broke the home list). CampaignConfig stays strict.
- The chart selector is the MUI class svg.MuiChartsSvgLayer-root; a MUI X Charts upgrade could break it.
- Fixed in round 2 (missing key fail-fast, .env loading). python-dotenv is now declared explicitly in packages/lensgraph/pyproject.toml (already a transitive dep of pydantic-settings; uv.lock +2 lines). CLI tests run from an empty cwd (autouse fixture) so a worktree .env can't leak a real key. A fully memo-cached rerun without a key now fails fast too. The campaign CLI test shares one profile between the lens and the reviewer, so the reviewer path isn't tested separately.
- The Financials tab of a stage[0] reject says "rejected at stage[0], capital_returns" (the node that would have fetched financials). The reviewer found frontend.md accurate as-is.
- Reviewer evidence_gap for "avoid heavy dilution" fires on almost every dossier (structural: no citable dilution evidence unless the flag fires). Filed as TASK-119.

Landed 4a04d7e..4a04d7e on main
<!-- SECTION:FINAL_SUMMARY:END -->
