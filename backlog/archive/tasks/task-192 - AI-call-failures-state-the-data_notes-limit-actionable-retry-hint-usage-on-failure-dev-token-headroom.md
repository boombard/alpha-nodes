---
id: TASK-192
title: >-
  AI call failures: state the data_notes limit, actionable retry hint, usage on
  failure, dev token headroom
status: Done
assignee: []
created_date: '2026-12-11T04:28:46Z'
updated_date: '2026-12-11T06:46:50Z'
labels:
  - ai
dependencies: []
priority: medium
ordinal: 188000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run pilot 1 (campaign-0610b8f7bf94, 2026-12-11): 2 of 54 quality_value calls failed, and lens_gate rejects a failed lens (by design; failures are not memoized, so a rerun retries them).
- WEIR.L: UsageLimitExceeded, total_tokens 51366 > 50000 (dev profile cap, lensgraph/llm.py _caps). A normal call is ~9-10k input tokens; each retry resends the full system prompt and user message, so 3-attempt calls already reach 35-46k (AJB.L 44k, FIE.DE 45k, RSW.L 46k). FGP.L hit the same cap in a later dump run.
- WHA.AS: data_notes had 4 items against max_data_notes=3 three times (first answer and both retries). The limit is only in the JSON schema: _system_prompt's "Answer limits" line (lensgraph/ai.py) states max claims and claim length but not data notes, contrary to design/core/ai-nodes.md. The retry text is pydantic's raw "List should have at most 3 items". This error is about half of all retries in the pilots (research/m7-pilots.md, fundamental-peer-ranks-m7.md, m11-ai-momentum-demo.md).
- A failed call stores no usage or rejections (provenance_extra is built on success only), so these failures cannot be diagnosed afterwards. It is also missing from `llm_calls`, so the campaign budget does not count what a failed call spent.

User ruling (one task): (1) state the data_notes limit in the Answer limits line; (2) an actionable retry hint for too many data notes (merge or drop to N), like _cite_hint; (3) record attempts, rejections and token usage on a failed call (node failure/error detail); (4) raise the dev profile total-token cap to about 75k so a 3-attempt call fits (model and effort unchanged). The rejection-on-failure rule stays; no truncation or placeholder. Update design/core/ai-nodes.md.

Planning rulings (user, 2026-12-11):
- `usage_limits` leave the profile fingerprint (`ProfileRegistry.fingerprint`): a cap only decides whether a call succeeds, and failed calls are never memoized, so a cap cannot make a cached answer stale. Model id, settings (including `max_tokens`, which can change an answer) and output mode stay in it.
- This task changes every AI lens's system prompt, so it invalidates all cached AI verdicts once. **It lands after pilot 2 of the live run** (converge holds it; unleashing and review proceed now).

Design: design/core/ai-nodes.md (AI nodes guard rails, Data notes, Output validators, Model profiles), design/core/nodes.md (Failure semantics, Memoization; read only), design/core/campaigns.md (budget).

## Decisions taken in planning (coordinator)

- Failure detail rides on the existing, persisted but unused `NodeResult.meta` (`meta_json` column): no index schema change. The executor copies an exception's `meta` into `NodeResult.meta` through a small generic base exception in `lensgraph.types`, so the executor stays AI-agnostic.
- Usage on failure is summed from the run's messages, captured with pydantic-ai's `capture_run_messages()` (each `ModelResponse.usage`); attempts = number of model responses; rejections = `rejections_from(messages)`.
- A failed call that names a model becomes an `LLMCall` row (cost counted against the campaign budget), with the same fields as a successful one.
- The too-many-data-notes hint is produced where schema errors become retry text: a pydantic `too_long` error on `data_notes` gets an appended hint. Choose the mechanism (e.g. wrap the schema with a `field_validator` that raises a readable `ValueError`, or post-process in an output validator); report which, and pin the retry text in a test. Do not truncate.

## Files

- Modify: `packages/lensgraph/src/lensgraph/ai.py` (`_system_prompt` Answer limits line; data-notes hint; `call_structured` failure path raises `AICallFailed` with meta)
- Modify: `packages/lensgraph/src/lensgraph/llm.py` (dev `_caps(... tokens=75_000 ...)`; `fingerprint` without `usage_limits`; docstrings)
- Modify: `packages/lensgraph/src/lensgraph/types.py` (`FailureMeta` base exception)
- Modify: `packages/lensgraph/src/lensgraph/executor/asyncio_executor.py` (failure branch copies `exc.meta`)
- Modify: `packages/lensgraph/src/lensgraph/cost.py` (`llm_calls_from_result` also emits failed calls from `NodeResult.meta`)
- Test: `packages/lensgraph/tests/test_ai_lens.py`, `test_llm_profiles.py`, `test_executor.py`, `test_cost.py`; `test_review.py` only to add one reviewer-failure-meta test if it fits there better (coordinate: TASK-193 edits that file too; prefer `test_ai_lens.py`)
- Modify docs: `documentation/design/core/ai-nodes.md`, `documentation/design/core/campaigns.md` (one sentence: failed calls count against `max_llm_cost_usd`)

Not in Files (in flight elsewhere): `lensgraph/review.py`, `campaign/*`, `design/core/review.md`, `design/core/nodes.md` (TASK-191), any finance file.

## Interfaces

```python
# lensgraph/types.py
class FailureMeta(Exception):
    """An exception carrying structured detail for the failed node's `NodeResult.meta`."""
    meta: dict[str, Any]   # JSON-serialisable

# lensgraph/ai.py
class AICallFailed(UnexpectedModelBehavior, FailureMeta):
    """A guard-railed call that exhausted its retries or a usage limit."""
    # meta keys (same names as call_structured's success extras):
    # model: str, model_settings: dict, attempts: int, rejections: list[str],
    # input_tokens: int, output_tokens: int, reason: str  # e.g. "retries_exhausted" | "usage_limit"

async def call_structured(...) -> tuple[Any, dict[str, Any]]  # signature unchanged; raises AICallFailed
```
`UnexpectedModelBehavior` and `UsageLimitExceeded` from the agent run both become `AICallFailed` (message keeps the current text, including "last rejection: ..."). Existing callers catching `UnexpectedModelBehavior` keep working.

`NodeResult.meta` for a failed AI node = `AICallFailed.meta`. `cost.llm_calls_from_result` yields an `LLMCall` for each `status == "failed"` result whose `meta` has `model`, with `cost_usd` from `price_usd`.

## Steps

1. Read ai-nodes.md (Data notes, Output validators, Model profiles), `call_structured`, `rejections_from`, `_rejection_text`, `_caps`, `fingerprint`, the executor's failure branch, `cost.py`, and the `NodeResult.meta` read/write in `store/duckdb_index.py` (unchanged).
2. Tests first (`FunctionModel`, no network):
   - `test_answer_limits_state_data_notes`: the system prompt's Answer limits line names `max_data_notes`.
   - `test_too_many_data_notes_retry_hint`: an answer with 4 notes at `max_data_notes=3` is retried with text telling the model to merge or drop notes down to 3; a second valid answer passes; the recorded rejection is that text (not only "List should have at most 3 items").
   - `test_failed_call_records_usage`: a model that always breaks the guard rail fails the node; its `NodeResult.meta` has attempts 3, the rejections, and summed tokens; `llm_calls_from_result` yields one `LLMCall` for it with a cost.
   - `test_usage_limit_failure_records_usage`: a call that exceeds a small `total_tokens_limit` fails as `AICallFailed` with meta (reason `usage_limit`).
   - `test_dev_profile_token_cap`: dev `total_tokens_limit == 75_000`, model and thinking unchanged.
   - `test_fingerprint_ignores_usage_limits`: two profiles that differ only in caps have equal fingerprints; a `max_tokens` change still changes it.
   - Executor: a node raising a `FailureMeta` gets that meta on its `NodeResult` (and in the index after a round trip); a plain exception still gets `{}`.
3. Implement. Keep failure-as-data: the node still fails, no fallback, no truncation.
4. Docs: ai-nodes.md (Answer limits names data notes; the data-notes retry hint; failure meta recorded on the node result and as an LLM call; Model profiles: dev cap 75k and why, caps not in the fingerprint and why); campaigns.md one sentence on budget counting failed calls.
5. Full run (`uv run pytest -m ""`), ruff, pyright. No live LLM call is needed.

## Out of scope

Truncating or auto-fixing answers; changing `max_retries`, models or effort; the quality profile's cap; prompt token reductions (TASK-190); reviewer prompt or flags (TASK-193); showing failure meta in the app.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The Answer limits line states max_data_notes (test)
- [x] #2 Too many data notes is retried with an actionable hint to merge or drop to N, recorded as the rejection text; no truncation (test)
- [x] #3 A failed AI call (retries exhausted or usage limit) raises AICallFailed; its attempts, rejections and token usage land in NodeResult.meta and the run index (tests)
- [x] #4 llm_calls_from_result yields an LLMCall for a failed AI call, so the campaign budget counts it (test)
- [x] #5 dev profile total_tokens_limit is 75_000; model and thinking unchanged (test)
- [x] #6 ProfileRegistry.fingerprint ignores usage_limits but still changes with model, settings and output mode (test)
- [x] #7 design/core/ai-nodes.md and campaigns.md updated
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
Planned 2026-12-11 (coordinator). Wave: 193, 191, 192 in parallel (WIP cap 3; disjoint code files); 190 after 192 (both edit lensgraph/ai.py). Doc overlap: design/finance/lenses.md is edited by 191 (Peer ranking), 193 (Post-panel reviewer), 190 (Fundamental peer ranking, Lens use): disjoint sections, rebased at converge. Landing: 193 and 191 before pilot 2 (193 gates it; budget cap stays $0.20); 192 and 190 converge after pilot 2, since both invalidate every cached AI lens verdict.

Worker: dispatch ctx_6fe754f14027, worktree task-192

round 1 sent: 2 findings (head bbce25c)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-192 review summary

Worker summary:
- The system prompt's Answer limits line now names max_data_notes.
- Too many data notes is retried with an actionable merge-or-drop-to-N hint. A field_validator on data_notes raises the error, the schema keeps maxItems, and the answer is never truncated.
- A failed AI call raises AICallFailed with meta (attempts, rejections, token usage). The meta lands on NodeResult/index, and cost.py emits the failed call as an LLMCall, so it counts against max_llm_cost_usd.
- The dev profile total-token cap is raised to 75k so a 3-attempt call fits; model and effort are unchanged.
- The profile fingerprint ignores usage_limits.
- ai-nodes.md and campaigns.md are updated.

Checks: pytest -m '' 2589 passed; ruff clean; pyright 0 errors.
Rounds: 2.
- Round 1: two doc findings. The ai-nodes.md data-notes coverage was incomplete, and the llm.py docstring ran two topics together.
- Round 2: NO FINDINGS.

Open points (rulings to check):
- A failed call counts retry prompts as rejections, so 3 attempts give 2 rejections (the last answer gets no retry prompt).
- test_changing_usage_limits_changes_fingerprint is replaced by test_fingerprint_ignores_usage_limits. Changing a cap no longer invalidates cached verdicts.
- FailureMeta takes an optional meta kwarg.
- The change alters every AI lens system prompt, so every cached AI verdict misses once. As planned, land it after pilot 2.

Landed 199f44d..199f44d on main
<!-- SECTION:FINAL_SUMMARY:END -->
