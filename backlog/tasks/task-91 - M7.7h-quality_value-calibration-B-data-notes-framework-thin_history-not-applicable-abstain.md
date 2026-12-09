---
id: TASK-91
title: >-
  M7.7h quality_value calibration B: data notes, framework thin_history,
  not-applicable abstain
status: Done
assignee: []
created_date: '2026-12-05T13:41:29Z'
updated_date: '2026-12-05T14:14:51Z'
labels:
  - finance
milestone: m-6
dependencies: []
references:
  - documentation/design/core/ai-nodes.md
  - documentation/design/finance/lenses.md
type: bug
ordinal: 91000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Generic guard-rails so data limits stop showing up as directional claims, plus a deterministic not-applicable abstain. A review of pilot 2 (campaign-6ef3418984ef, 43 candidates) found the following.

- **Data-limit claims.** Even after TASK-89's prompt rule, about 27 claims across 26 candidates state data limits ("only four annual periods against eight wanted", "valuation price date is after the latest fundamentals"), some as +1 and some as -1. CITE_RULE forces every statement to be a directional claim, so the model has nowhere else to put them.
- **thin_history.** The flag fired on 40 of 43 candidates, because the 4 of 8 periods are the provider's limit. Your ruling (TASK-89) stands: keep `desired=8` and keep coverage honest.
- **Unsuitable instruments.** Banks, insurers and closed-end funds get scored (HSBA -1 on null ROIC and interest cover, NN 0, GCP -1), and BIPS and NBS abstained only after a model call.

lensgraph stays free of finance concepts. Hard rule: AI output passes validation or fails, with no placeholder fallbacks. So the guard-rail rejects and retries; it doesn't edit the output.

## Approach
1. **data_notes (generic).** Add an optional `data_notes: list[str]` (bounded count and length) to the AI lens answer schema, and carry it to `LensAssessment` and the verdict. Show it in the run report data (run.json), next to the claims. It needs no citations, has no direction, and never enters stance, weights or aggregation. The lensgraph system prompt (next to DATA_LIMIT_RULE) says data limits go in `data_notes`.
2. **Guard-rail.** Add a lens-configurable list of data-limit patterns. lensgraph gets generic, domain-neutral defaults about periods, history depth, staleness, missing or null inputs and dates; lenses may extend the list. A claim whose text matches is a validation error, and the model retries with a message to move it to `data_notes`. Use the existing retry path, so exhausted retries fail the node. Test false positives too: "revenue fell in each of the last four years" is a fact about the company and must pass. Prefer narrow patterns.
3. **Framework thin_history.** Remove `thin_history` from the flags the model may emit (`QUALITY_VALUE_FLAGS`). The framework adds a data-quality flag when an input with a `DepthRequirement` has fewer items than desired and also fewer than the provider's declared limit (`history_limit`, TASK-89). When the limit is unknown it falls back to fewer than desired. It is warn below `minimum`-adjacent depth and info otherwise; document the rule. Coverage is unchanged.
4. **Not-applicable abstain.** Add a generic hook in lensgraph's AI lens: a pre-check returns an abstain reason before any model call, so it costs nothing. `quality_value` implements it from the profile's canonical industry (see `sectors.py`; map Yahoo industries in the adapter if the canonical taxonomy lacks them). It uses a param list, defaulting to banks, insurance and closed-end or investment funds. Without a profile it doesn't abstain.
5. **Docs.** design/core/ai-nodes.md (AI lenses: data notes, guard-rail, framework flags, pre-check abstain) and design/finance/lenses.md (`quality_value`).

## Files
- Modify: `packages/lensgraph/src/lensgraph/ai.py`, `packages/lensgraph/src/lensgraph/lens.py`, `packages/lensgraph/src/lensgraph/verdict.py`, `packages/alpha_nodes/src/alpha_nodes/lenses/quality_value.py`, `packages/alpha_nodes/src/alpha_nodes/sectors.py` (only if an industry mapping is missing), `documentation/design/core/ai-nodes.md`, `documentation/design/finance/lenses.md`; the run-report data builder if `data_notes` needs wiring there; `packages/lensgraph-ui/fixtures/toy-run.json` (regenerate only)
- Tests: `packages/lensgraph/tests/test_ai_lens.py`, `packages/alpha_nodes/tests/test_quality_value_lens.py`, the lensgraph verdict and report tests that cover the new field

## Steps
- [ ] Failing tests first: data_notes round-trips to the verdict and report and doesn't change aggregation; a data-limit claim triggers a retry and then passes once moved (FunctionModel); a factual multi-year claim passes; exhausted retries fail the node; the framework thin_history fires below the provider limit and not at it, and the model's thin_history is rejected; the not-applicable abstain makes no model call; without a profile there is no abstain.
- [ ] Implement; update docs.
- [ ] No live calls. The TASK-80 pilot rerun is the live check.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `feat: data notes, data-limit guard-rail, framework thin_history, not-applicable abstain (TASK-91)`.

Out of scope: template wording (TASK-92), valuation inputs (TASK-90).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 AI lens output has a non-directional data_notes list carried to the verdict and run report; it never affects stance, weight or aggregation
- [x] #2 A configurable guard-rail rejects (model retry) a claim that only states a data limit, telling the model to move it to data_notes; it never strips silently
- [x] #3 thin_history is computed by the framework from depth, desired and the provider's declared limit, and the model can no longer emit it
- [x] #4 quality_value abstains before any model call when the candidate's canonical industry is in its not-applicable list
- [x] #5 design/core/ai-nodes.md and design/finance/lenses.md describe data notes, the guard-rail, the framework flag and the abstain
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
Worker: dispatch ctx_e6f224ade9ac, worktree task-91

round 1 sent: 3 findings (narrow data-limit patterns, false-positive tests, renormalise operator note)

round 2 reviewed: 0 findings

round 3 sent: 1 finding (user ruling: neutral industry names; quality_value owns its exclusion list)

round 3 reviewed: 0 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: AI lens output gains data_notes (bounded, default max 3; no citations or direction), carried to LensAssessment, the verdict and run.json, never to stance, weights or aggregation, and not shown in the UI yet. A lens-extendable list of domain-neutral DATA_LIMIT_PATTERNS rejects a claim that states a data limit through the existing ModelRetry path (asking the model to move it to data_notes); exhausted retries fail the node. The patterns need a data noun nearby, so facts such as "limited operating history", "products becoming outdated" or "client is absent" pass. thin_history is now a framework flag: an input with a DepthRequirement below desired and below the provider's history_limit (or below desired when the limit is unknown); warn at or below minimum, else info. The model may not emit it, and it applies to every AI lens with a depth requirement (price_vs_fundamentals included). A not_applicable hook on LensNode abstains before any model call; sectors.py names the canonical FINANCIAL_INDUSTRIES (Banks, Insurance, Investment Funds), mapped in the yfinance profile adapter (canonical_industry); quality_value owns QUALITY_VALUE_EXCLUDED_INDUSTRIES as the default of its not_applicable_industries param, so only it abstains on them. The profile normaliser is v5. Docs: design/core/ai-nodes.md (AI nodes) and design/finance/lenses.md. Commits main..HEAD: a7e5092 plus a round 1 fix and a round 3 rename. pytest, ruff and pyright clean.

Rounds: 3 (round 3: user ruling on neutral industry names). Verdict: approved. Round 1 fixed: three default patterns hit genuine company facts (now need a data noun, with pass tests), and the docs now say stored profiles are not renormalised automatically. Accepted rulings: industry canonicalisation in the yfinance adapter, the price_vs_fundamentals severity fix (framework flags), the test_m6_e2e change (HSBA.L abstains), the generated UI files, and one true-positive test sentence reworded ("Financial history is short") because bare "History is short" no longer matches.

Open points: (1) OPERATOR STEP before any live run: stored profiles are v4 and nothing renormalises them, so quality_value would never abstain; run the source store's renormalise("profile", "yfinance") on .lensgraph/sources.duckdb (no CLI exists; it reads stored raw responses, no network). (2) data_notes is not rendered in the run-view UI. (3) The pattern list is a heuristic; the TASK-80 pilot rerun measures its hit rate.

Landed 3336142..3336142 on main
<!-- SECTION:FINAL_SUMMARY:END -->
