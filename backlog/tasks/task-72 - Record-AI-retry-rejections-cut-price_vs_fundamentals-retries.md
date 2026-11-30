---
id: TASK-72
title: Record AI retry rejections; cut price_vs_fundamentals retries
status: In Review
assignee: []
created_date: '2026-11-30T07:43:00Z'
updated_date: '2026-11-30T08:18:58Z'
labels:
  - core
  - finance
dependencies: []
priority: high
ordinal: 72000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Found on the M6 sign-off re-run (2026-11-30). After TASK-70, `price_vs_fundamentals` retried 14 of 15 calls (2.0 attempts per call, up from 1.5), and its run cost went up (0.033 -> 0.042 USD), against the saving the caps were meant to bring. Its first attempts are short (about 1,300 output tokens), so the cost is in the retries, which resend the whole conversation. Run 20261126T094017-5fdd3a vs 20261126T090401-626dd4. `quality_value` did not get worse (1.4 -> 1.5 attempts).

Guess, unverified: the new claim bounds (`max_claims=5`, `max_claim_chars=300`) reject first answers. Today nobody can check, because a call that succeeds after retries keeps no record of why it was sent back. Only a call that fails keeps its last rejection.

Two parts:
1. **Record rejections (core).** Every guard-railed call records the reason for each retry: schema validation errors and guard-rail `ModelRetry` messages, taken from the pydantic-ai message history (`RetryPromptPart`). They go into the verdict provenance and the run index, so any run can be queried for its retry causes. A short, bounded text per rejection; no new LLM call. Portable SQL only (Postgres may follow DuckDB).
2. **Diagnose, then the human picks the fix.** Re-run the M6 config live on `dev` with `--invalidate price_vs_fundamentals` (one lens, about 0.04 USD; needs the Anthropic key in the env; ask the coordinator first, since the human may prefer to run it). Report the rejection breakdown per reason, for both AI lenses. Diagnose and iterate on fixes with the minimal `runs/debug_ai.yaml` first (AAPL + BP.L, both AI lenses, about a cent; command in its header, `--offline` with both lenses invalidated); keep the full M6 re-run for the final breakdown and the attempt-rate check (AC #4), since two calls per lens can't measure an average. Then `ask` with a recommended fix, for example per-lens claim bounds as node params, a prompt fix, or a guard-rail message that tells the model what to change. Don't implement the fix until the coordinator answers.

## Files
- Modify: `packages/lensgraph/src/lensgraph/ai.py` (`call_structured` collects rejections), `verdict.py` (provenance field), `records.py` (`LLMCall`), `store/duckdb_index.py` (column; old index files still open), `view/models.py` + `view/build.py` only if the run view already shows provenance attempts
- Modify: `documentation/design/core.md` (AI nodes: rejections are recorded)
- Debug config (exists): `runs/debug_ai.yaml`, the minimal live run for part 2
- Fix part (after the ruling): `packages/alpha_nodes/src/alpha_nodes/lenses/price_vs_fundamentals.py`, `prompts/price_vs_fundamentals.md.j2`, `runs/m6_fundamentals.yaml`, or `ai.py`, as ruled
- Test: `packages/lensgraph/tests/test_ai_lens.py`, `test_store*.py` / index tests; `packages/alpha_nodes/tests/test_price_vs_fundamentals_lens.py`

## Steps
- [ ] Failing tests: `test_rejections_recorded_for_schema_retry` (FunctionModel answers with 6 claims, then 5), `test_rejections_recorded_for_guard_rail_retry` (unknown cite, then valid), `test_no_rejections_on_first_pass`, `test_llm_calls_index_stores_rejections`, `test_old_index_without_rejections_column_opens`.
- [ ] Run. Expected: FAIL.
- [ ] Implement part 1. Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS. Commit: `feat(lensgraph): record AI retry rejections (TASK-72)`.
- [ ] Part 2: first a minimal run with `runs/debug_ai.yaml` (see its header) to see the rejection reasons; ask before any live run; run it (or take the human's run id); report the breakdown with `ask` and a recommendation. Wait.
- [ ] Implement the ruled fix with a test, and run the checks. Commit: `fix(alpha_nodes): <what> (TASK-72)`.

Expected side effect: provenance changes, so AI verdicts may miss the cache once. Say so if they do.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Every guard-railed call records each retry's rejection reason in the verdict provenance and the run index
- [ ] #2 Old run indexes without the new column still open
- [ ] #3 The rejection breakdown of a live M6 re-run is reported per lens and reason
- [ ] #4 The fix the human rules on is implemented and tested, and price_vs_fundamentals averages under 1.5 attempts on a re-run
- [ ] #5 core.md describes recorded rejections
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
Worker: dispatch ctx_0deaa50304f2, worktree task-72
Part 1 committed 33e8b04, reviewed: approved, no findings (out-of-Files: generated UI types/fixture/BUILD_INFO, cost.py, stale UI token count from TASK-70 - accepted).
Part 2 diagnosis, run 20261130T080602-23fbc6 (AAPL+BP.L, 0.013 USD): pvf 2/2 attempts, qv 3/1; 7 rejections, none claim bounds: 4 bracketed cite ids (headings are ### [id] and the lens prompts say cite 'as given'), 2 invented ids, 1 direction not +-1.
Human ruling: one shared cite rule in the AINode system prompt (drop the duplicated line from the 3 lens templates, persona one approved out of Files), bracket hint in the guard-rail retry message (exact match kept), debug_ai.yaml header without --offline. Full M6 re-run pre-approved after checks pass. Follow-up dispatch ctx_b94eaaae6305.

Round 1 fix 8338f3d (shared CITE_RULE, bracket hint) reviewed: approved. Full M6 run 20261130T081155-9bb1d1: pvf 1.87 attempts (AC #4 not met), qv 1.53; bracket cause gone; remaining: invented sub-ids (x.field, 15) and direction 0 (6).
Human ruling round 2: suffix + direction rules in CITE_RULE, direction description in schema, prefix hint in guard rail; check with a 6-ticker live run (3 US + 3 UK/EU, both AI lenses, config outside repo) instead of full M6. Follow-up dispatch ctx_233da1d9d849.

Human ruling: fix direction nit (description on Claim.direction), then full M6 run for AC #4 before landing.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker (Sonnet, worktree task-72, branch boom/task-72, 3 commits):
- 33e8b04 feat(lensgraph): record AI retry rejections: Provenance.rejections + llm_calls.rejections_json (old indexes get the column on open; portable ALTER ... ADD COLUMN IF NOT EXISTS). Each text cut to 300 chars.
- 8338f3d fix(lensgraph): one shared CITE_RULE in AINode._system_prompt (duplicated line removed from the 3 lens templates; test guards it), bracket hint in the guard rail.
- 1ef43df fix(lensgraph): CITE_RULE adds no-suffix and direction (+1/-1, never 0) rules; direction description in the output schema; hint generalised to longest valid dotted prefix. Ids still exact-match.
Checks: pytest 1303 passed, ruff and pyright clean, UI tests 60 passed.
Diagnosis: claim-bounds guess wrong. Debug run 20261130T080602-23fbc6: bracketed ids (headings ### [id] + ambiguous prompt line). Full M6 20261130T081155-9bb1d1 after round 1: pvf 1.87, qv 1.53; causes invented sub-ids (x.field) and direction 0. 6-ticker check 20261130T081633-44be85 after round 2 (AAPL MSFT JNJ HSBA.L BOOT.L NOVO-B.CO, both AI lenses, 0.021 USD): pvf 2.17->1.17, qv 2.00->1.17 paired vs 9bb1d1; 2 rejections left (column suffix on annual_fundamentals).
Review: 3 rounds (part 1, round 1, round 2), all approved, no open findings. Out-of-Files accepted: cost.py, generated UI types/toy fixture/BUILD_INFO, candidate.test.tsx token count (\d+), quality_value_buffett_persona.md.j2, test_glossary_finance.py.
Open: AC #4 (pvf < 1.5) unconfirmed on a full run (6-ticker evidence only). Nit: assessment_schema restates Claim.direction's Literal type to attach the description. AI verdicts miss the cache once (prompt + code changed).
<!-- SECTION:FINAL_SUMMARY:END -->
