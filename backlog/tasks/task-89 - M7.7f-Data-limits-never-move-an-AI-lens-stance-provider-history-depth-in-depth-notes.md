---
id: TASK-89
title: >-
  M7.7f Data limits never move an AI lens stance; provider history depth in
  depth notes
status: Done
assignee: []
created_date: '2026-12-05T12:18:19Z'
updated_date: '2026-12-05T12:27:14Z'
labels:
  - finance
milestone: m-6
dependencies: []
references:
  - documentation/design/core/verdicts.md
  - documentation/design/finance/lenses.md
type: bug
ordinal: 89000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Stop the AI fundamentals lenses from scoring data limits as evidence against the company. In the TASK-80 pilot (campaign-fdcafd57345e), quality_value was never positive across 30 candidates, and price_vs_fundamentals was negative in 22 of 30. Two of the causes (see documentation/research/yfinance-live-findings.md Live findings):

1. The models write data limits ("evidence is thin: only four annual periods", "price in GBP, financials in EUR", "valuation rests on one period") as -1 claims, and these pull the stance down. Data limits are already handled deterministically through coverage (design/core/verdicts.md, Verdicts and dossiers), and should lower the model's conviction only.
2. quality_value wants 8 annual periods and yfinance supplies 4, so every candidate is told its history is thin and gets the thin_history flag. User ruling (2026-12-05): keep `desired=8, minimum=3` and coverage as it is (4 of 8 = 0.5, honest weight). The provider declares how much history it can supply, and the depth note tells the model about it, so a provider limit is not read as a weakness of the company.

The price-vs-value check inside quality_value (a conservative value range that quality companies always exceed) is out of scope. TASK-80 parks price_vs_fundamentals in its campaign config.

## Approach
1. **Provider history depth (generic, provider-neutral).** `ProviderCapabilities` gains an optional per-dataset history limit (e.g. `max_history: dict[str, int]`, missing = unknown), declared like `pit_reliable`. The yfinance adapter declares its annual fundamentals limit; check the recorded fixtures for the real number (expected 4) and note it next to the declaration.
2. **Depth note uses it.** A `DepthRequirement` can name the source dataset its input is drawn from (e.g. `source_dataset="fundamentals"`). When the provider serving that dataset declares a limit, the AI lens's depth note reads like "annual_fundamentals: 4 of 8 desired items; the data source supplies at most 4". Without a declared limit, the note stays as it is today. Coverage is unchanged in both cases. Reach the capability through the injected services (`ctx.services`); lensgraph stays free of finance concepts.
3. **Memoization.** The depth note is part of the prompt, so the declared limit must enter the lens's memo key (design/core/nodes.md, Memoization; e.g. through the memo salt). A provider with a different limit must not reuse cached verdicts.
4. **Data-limit rule in the prompt (DRY).** Add one domain-neutral rule to the AI lens system prompt in lensgraph, appended like `CITE_RULE`: data limits (short or stale history, missing fields, a currency or period mismatch between inputs) are not evidence about the candidate; they lower conviction and may raise a data-quality flag such as `thin_history`, but they are never a claim and never move the stance. In the three templates (`quality_value.md.j2`, `quality_value_buffett_persona.md.j2`, `price_vs_fundamentals.md.j2`), change the "say so when history is thin" lines to match, so they don't invite a claim. Bump each lens's version if that is how prompt changes are tracked.
5. **Docs.** design/core/verdicts.md (Verdicts and dossiers: depth note and the new capability; Source store: capabilities), design/finance/lenses.md (the quality_value decision around "run on what's available": the provider limit in the note, coverage unchanged; the yfinance capability in design/finance/providers.md).

## Files
- Modify: `packages/lensgraph/src/lensgraph/sources/models.py`, `packages/lensgraph/src/lensgraph/lens.py`, `packages/lensgraph/src/lensgraph/ai.py`, `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/provider.py`, `packages/alpha_nodes/src/alpha_nodes/lenses/quality_value.py`, `packages/alpha_nodes/src/alpha_nodes/lenses/price_vs_fundamentals.py`, `packages/alpha_nodes/src/alpha_nodes/prompts/quality_value.md.j2`, `packages/alpha_nodes/src/alpha_nodes/prompts/quality_value_buffett_persona.md.j2`, `packages/alpha_nodes/src/alpha_nodes/prompts/price_vs_fundamentals.md.j2`, `documentation/design/core/verdicts.md`, `documentation/design/core/source-store.md`, `documentation/design/finance/lenses.md`, `documentation/design/finance/providers.md`
- Tests: the lensgraph AI lens and source-capability tests, `packages/alpha_nodes/tests/test_quality_value_lens.py`, the price_vs_fundamentals lens tests, `packages/alpha_nodes/tests/ai_lens_helpers.py` if a helper is needed

## Steps
- [ ] Failing tests first: the capability defaults to no limits; the yfinance adapter declares its fundamentals limit; a depth note with a declared limit names it, without one it is unchanged; coverage is identical with and without the limit; a different declared limit changes the lens memo key; the rendered system prompt of each AI lens (and the persona variant) contains the data-limit rule exactly once.
- [ ] Implement steps 1-4 of the Approach; update the docs (step 5).
- [ ] No live LLM calls: the TASK-80 pilot rerun is the live check.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `feat: provider history depth in lens depth notes; data limits never move a stance (TASK-89)`.

Out of scope: the price-vs-value check in quality_value, campaign config (TASK-80), changing `desired`/`minimum` or the coverage formula.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 ProviderCapabilities declares an optional per-dataset history limit; yfinance declares its annual fundamentals limit
- [x] #2 An AI lens depth note names the provider's declared limit when there is one and is unchanged otherwise; coverage is unchanged either way, and the declared limit enters the lens memo key
- [x] #3 Every AI lens system prompt (and the persona variant) carries one domain-neutral rule: data limits lower conviction and may raise a data-quality flag, but are never a claim and never move the stance
- [x] #4 design/core/verdicts.md and design/finance/providers.md describe the capability, the depth note and the rule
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
Worker: dispatch ctx_722ed0c6cae6, worktree task-89

round 1 sent: 2 findings (history_limit over the chain; clear error for an unserved dataset)

round 2 reviewed: 0 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: ProviderCapabilities gains max_history (per dataset, default empty); yfinance declares fundamentals: 4 (from the recorded fixtures). SourceStore.history_limit(dataset) returns the largest declared limit over the dataset's provider chain, None if any provider declares none, and a ValueError for an unknown dataset. DepthRequirement.source_dataset (default None) lets an AI lens's depth note say "the data source supplies at most N"; without a limit or a sources service the note is unchanged. Coverage is unchanged, and the limit enters the lens memo salt. DATA_LIMIT_RULE (domain-neutral) is appended once to every AI lens system prompt after CITE_RULE; the thin-history lines in quality_value, its persona variant and price_vs_fundamentals now say data limits lower conviction and are not a claim about the company. design/core/verdicts.md and design/finance/providers.md updated. Commits main..HEAD: 45cd99b, plus a round 1 fix commit. pytest 1607 passed; ruff and pyright clean. No live LLM calls.

Rounds: 2. Verdict: approved. Round 1 fixed: history_limit now spans the provider chain instead of the primary only, and an unknown dataset gives a clear error. Accepted rulings: SourceStore.history_limit added to the protocol (base.py, duckdb_store.py, outside the Files list, the only route to the capability); toy-run.json UI fixture regenerated (the prompt token count changed); no lens version bump (the prompt hash is in the memo salt).

Open points: the live effect is measured by the TASK-80 pilot rerun after this lands. The price-vs-value check inside quality_value is still unaddressed.

Landed 153277f..153277f on main
<!-- SECTION:FINAL_SUMMARY:END -->
