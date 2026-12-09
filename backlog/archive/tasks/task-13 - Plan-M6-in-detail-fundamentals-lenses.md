---
id: TASK-13
title: 'Plan M6 in detail: fundamentals lenses'
status: Done
assignee: []
created_date: '2026-11-23T08:03:32Z'
updated_date: '2026-11-25T23:11:47Z'
labels:
  - plan
  - sketch
milestone: m-5
dependencies:
  - TASK-48
references:
  - documentation/design/finance.md
type: task
ordinal: 13000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
**Note from the scoring research (2026-11-23):** LLMs drift toward analyst ratings placed in their context (reported herding; weak evidence, but cheap to guard). Don't feed analyst consensus or price targets into an AI lens's context unless that is the lens's deliberate purpose, and record the choice in the lens's docstring.

**Provider resilience (noted 2026-11-24):** real runs will hit provider outages; we saw repeated 529 Overloaded responses during M2. Consider pydantic-ai's `FallbackModel` per profile, e.g. Haiku via the Anthropic API, then via another provider. If adopted: provenance must record the model that actually answered (not the first in the chain), the profile fingerprint must cover the whole chain, and a run must be able to forbid fallback when comparability across candidates matters.

**Critical inputs (noted 2026-11-24):** TASK-25 sketches `critical_inputs` / `min_coverage` on LensNode, so a lens abstains (without an LLM call) when its key evidence is missing. Decide each M6 lens's critical inputs (e.g. `quality_value` on fundamentals periods) and land TASK-25 first or alongside.

Sketched tasks:
- M6.1 contracts: canonical `fundamentals`, `filings_text`, `news` schemas with field kinds; money/currency calc helpers that refuse mixed currencies without fx.
- M6.2 `EdgarProvider` (companyfacts XBRL, ticker->CIK map, curated tag map, filing dates, 10-K sections; SEC User-Agent from settings). [parallel]
- M6.3 yfinance fundamentals/news adapters (statement merge on period_end, sparse-column drop, balance check, capex sign, no `.info` ratios). [parallel]
- M6.4 quality calc nodes (ROE level/consistency, margins, leverage, owner earnings, FCF conversion, share-count trend, valuation band). [after M6.1]
- M6.5 `quality_value` AINode: rubric prompt with sourced principles (default) + `buffett_persona` variant; depth `desired_periods=8, min_periods=3`.
- M6.6 `price_vs_fundamentals` AINode (divergence framing, flag codes) + mixed UK/European/US demo run.

Design refs: design/finance/README.md (Datasets, Providers, Data quality, v1 lenses 2 and 3, Known data limitations).

## How to do this task (coordinator/Opus, not a worker)
1. Re-read the milestone file, the design sections listed, and the code as it now stands.
2. Create this milestone's tasks with `backlog task create` in the format of task-1 to task-9:
   - Description sections: Files, Interfaces (Consumes/Produces with exact signatures), Steps (TDD, with test names and assertions), Out of scope.
   - Single-line ACs, `--dep` edges, the milestone, and labels.
   - The first task is a `contracts` task when the milestone introduces new shared interfaces.
   - Tasks that run concurrently touch disjoint files.
3. Re-point the next "Plan M…" task's dependency at this milestone's final task.
4. Get the human's approval of the new tasks before starting any of them.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Planned 2026-11-25: TASK-49..57 plus TASK-25 detailed as M6.3; sketches TASK-58 (filings_text), TASK-59 (ESEF), TASK-60 (FallbackModel). finance.md gained 'Fundamentals: datasets, providers and pinned conventions'. TASK-14 now depends on TASK-57. Awaiting human approval before dispatch.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
M6 planned (commit d58f7ea): TASK-49 contracts, TASK-50 kernels, TASK-25 (moved into M6 as M6.3 critical inputs) -> TASK-51 EDGAR, TASK-52 yfinance fundamentals+news, TASK-53 adapters+calcs, TASK-55 quality_value, TASK-56 price_vs_fundamentals -> TASK-54 valuation -> TASK-57 e2e/demo gate. Sketches TASK-58 filings_text (deferred), TASK-59 ESEF research, TASK-60 FallbackModel. TASK-14 re-pointed at TASK-57. Human approval: TASK-50 (2026-11-25), TASK-49 and TASK-25 (2026-11-26); user closed this plan task 2026-11-26 after TASK-25/49 landed. Open for the user: verify the rubric's Buffett sources in TASK-55; provide ALPHA_NODES_SEC_USER_AGENT when TASK-51 records fixtures.
<!-- SECTION:FINAL_SUMMARY:END -->
