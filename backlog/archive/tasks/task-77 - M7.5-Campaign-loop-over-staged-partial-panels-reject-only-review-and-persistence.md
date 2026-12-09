---
id: TASK-77
title: >-
  M7.5 Campaign loop over staged partial panels, reject-only review and
  persistence
status: Done
assignee: []
created_date: '2026-11-30T09:05:32Z'
updated_date: '2026-12-05T02:01:58Z'
labels:
  - core
milestone: m-6
dependencies:
  - TASK-73
  - TASK-74
references:
  - documentation/design/core.md
type: feature
ordinal: 77000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The campaign loop and its persistence: snapshot the population, then batch by batch allocate, draw, run the staged partial panels, gate, accept, review (reject-only), record every draw and decision, and stop on quotas, budget or exhaustion. After M7.1 (TASK-73) and M7.2 (TASK-74). Spec: `documentation/design/core/campaigns.md`, Campaigns (as updated by TASK-73); Run configuration; Artifact store and run index.

## Files
- Create: `packages/lensgraph/src/lensgraph/campaign/loop.py`
- Modify:
  - `packages/lensgraph/src/lensgraph/store/duckdb_index.py` and `packages/lensgraph/src/lensgraph/store/base.py` (campaign tables and methods)
  - `packages/lensgraph/src/lensgraph/campaign/__init__.py`, `packages/lensgraph/src/lensgraph/__init__.py` (exports)
  - `documentation/design/core/campaigns.md` (Campaigns: loop details, budget semantics; Artifact store and run index: the campaign tables)
- Test: `packages/lensgraph/tests/test_campaign_loop.py`, extend `packages/lensgraph/tests/test_duckdb_index.py`

## Interfaces
Consumes (M7.1/M7.2): `CampaignConfig`, `CampaignSpec`, `CampaignRegistry`, `PopulationSnapshot`, `Decision`, records, `stratum_targets`, `allocate`, `pass_rate`, `draw_order`, `StratumState`. Earlier: `arun`, `RunConfig`, `Panel`, `dossiers`, `build_source_store`, `FileBlobStore`, `DuckDBRunIndex`, `LLMCall`, `RunAborted`, `load_object`.

Produces:
```python
# campaign/loop.py
class BatchProgress(BaseModel):   # frozen; for CLI progress lines
    batch: int; drawn: dict[str, int]; accepted_total: int; total_min: int
    evaluated: int; max_evaluated: int; llm_cost_usd: float; max_llm_cost_usd: float | None
async def acampaign(config: CampaignConfig, registry: NodeRegistry, campaigns: CampaignRegistry, *,
                    store_root: Path, services: Mapping[str, Any] | None = None,
                    campaign_id: str | None = None, clock: Callable[[], float] = time.monotonic,
                    on_batch: Callable[[BatchProgress], None] | None = None) -> CampaignResult
# store/duckdb_index.py (portable SQL only: no DuckDB-only features; Postgres may replace it)
def start_campaign(self, campaign_id: str, config: Mapping[str, Any], snapshot_hash: str) -> None
def record_campaign_run(self, campaign_id: str, run_id: str, batch: int, stage: str) -> None
def record_draws(self, campaign_id: str, draws: Sequence[DrawRecord]) -> None
def record_decisions(self, campaign_id: str, decisions: Sequence[CandidateDecision]) -> None
def finish_campaign(self, campaign_id: str, status: str, result_hash: str | None) -> None
def campaign_result_hash(self, campaign_id: str) -> str | None
```
Semantics:
- **Setup.**
  - Validate every registered name before any fetch: population, policies, the reviewer class, and that every stage lens is in `registry`. Raise `ParamsError` naming the bad name.
  - Build the source store once from `config.sources`. Pass it as the `sources` service to the snapshot and to every `arun`, and close it at the end.
  - `population.snapshot(services)`: store the snapshot in the blob store; its hash goes in `start_campaign`.
  - Members without the `strata` attr are excluded with reason "no <attr>". They count in the snapshot stats, not as draws.
- **Batch.**
  - Before each batch, stop if: quotas are met (`quotas_met`); `evaluated >= max_evaluated` (`budget_evaluated`); spent `>= max_llm_cost_usd` (`budget_cost`); the wall clock `>= max_wall_s` (`budget_wall_time`); or `allocate` returns all zeros (`exhausted`).
  - Otherwise take the next n members of each stratum from `draw_order` and record the draws. "Evaluated" counts drawn candidates.
- **Stages.**
  - Stage k is one `arun` over the batch's survivors with `RunConfig(panel=Panel(lenses=spec.stage_lenses(k)), nodes, limits, profile_override, brief)` and the shared services.
  - The gate's `Decision` (`stage = "stage[k]"`) removes rejected candidates. A candidate with no dossier (aggregator failed) is rejected with rule `run_failed`.
  - The last stage goes to acceptance (`stage = "acceptance"`).
- **Review (reject-only).** For accepted candidates, when `spec.review` is set, run one more `arun` with `Panel(lenses=all, reviewer=review.reviewer)`; the dossiers are cache hits. Any review flag code in `reject_on_flags` rejects (`stage = "review"`, rule "review", reason listing the codes and the flag texts). A failed review rejects with rule `review_failed`. A review never accepts a rejected candidate.
- **Cost.**
  - After each run, add the `cost_usd` of `index.llm_calls(run_id)`.
  - A `None` cost while `max_llm_cost_usd` is set stops the campaign with `cost_unknown` (never guessed).
  - The cost cap is checked between batches, so the last batch can overshoot by at most one batch's cost. Document this in core.md.
- **Quotas.** Met when every stratum has `accepted >= target` and the total is `>= total_min`. Each `Shortfall` reason is `exhausted` (no members left) or `stopped` (the budget ran out first). Quotas are never relaxed.
- **Records and abort.**
  - `arun` opens and closes `index.duckdb` per run (one writer). Open it briefly between runs for the campaign records; never hold it across an `arun`.
  - A `RunAborted` marks the campaign "aborted" and re-raises. Rerunning resumes from the memo cache: same seed means the same draws.
  - The `CampaignResult` is saved as a blob; its hash goes to `finish_campaign`.

## Steps
- [ ] Write the failing tests (toy registry, `ToyPopulation`, `scripted_model`, a fake clock):
  - `test_campaign_meets_quotas_and_stops` (stop_reason quotas_met; accepted per stratum >= target)
  - `test_small_stratum_shortfall_exhausted` (the 2-member stratum reports `exhausted`, not relaxed)
  - `test_stage_gate_rejects_before_later_lenses_run` (a gated candidate has no later-lens node results in the index)
  - `test_review_flag_rejects_accepted_only` (scripted `brief_conflict` -> rejected at review; rejected candidates never reviewed)
  - `test_budget_evaluated_stops`, `test_budget_cost_stops`, `test_cost_unknown_stops`, `test_wall_time_stops`
  - `test_draws_and_decisions_persisted` (index tables match the result; one decision per drawn candidate per stage reached)
  - `test_same_seed_same_draws`, `test_rerun_with_bigger_quota_reuses_cache` (second campaign: earlier candidates are all cache hits)
  - `test_unknown_policy_name_fails_before_snapshot`
  - `test_abort_marks_campaign_aborted`
  - index: `test_campaign_tables_roundtrip`
- [ ] Run the new tests. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(lensgraph): campaign loop and persistence (TASK-77)`.

Out of scope: the CLI and text report (M7.6), live view (TASK-23, parked), refer, relaxation policies.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 acampaign snapshots, allocates, draws, runs cumulative stages with gates, acceptance and reject-only review, and stops on quotas, budget, exhaustion or unknown cost
- [x] #2 Shortfall per stratum is reported as exhausted or stopped; quotas are never relaxed
- [x] #3 Draws, decisions, runs and the result hash are persisted in the run index with portable SQL
- [x] #4 Same seed gives the same draws; a rerun with a bigger quota reuses cached lens results
- [x] #5 core.md documents the loop, the one-batch cost overshoot bound and the campaign tables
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
Worker: dispatch ctx_fdff03396437, worktree task-77
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker: acampaign + BatchProgress (campaign/loop.py): validate names, snapshot once (blob), batch loop with allocate/draw_order, cumulative stage runs with gates, acceptance, reject-only review, cost/evaluated/wall/cost_unknown/exhausted stops, shortfall exhausted|stopped. Campaign tables campaigns/campaign_runs/campaign_draws/campaign_decisions with explicit seq (portable SQL) behind a new CampaignIndex protocol (store/base.py). design/core/campaigns.md Campaigns loop, budget semantics (one-batch overshoot) and campaign tables. Commits e476401, 8ea7f99, 5b94b58. pytest 1499 passed, ruff and pyright clean.
Review: 2 rounds. R1 (4 findings, all fixed): _usable keeps every other snapshot field (TASK-85 notes); wall clock starts at acampaign entry (snapshot counts); explicit quotas with sum(per_stratum_min) < total_min raise ParamsError; executemany inserts. R2 (1 finding caused by R1's executemany, fixed): empty record batches return early (an all-rejected last stage crashed the flush).
Verdict: approve.
Open points / rulings: campaign methods in a separate CampaignIndex protocol (InMemoryRunIndex untouched); default campaign_id = campaign-<hash(config, snapshot)>, reusing an id discards its rows; zero-based batches; a stage with no gate records a pass (rule no_gate); review passes are recorded as decisions; cost_unknown finishes the batch then stops; per-stage nodes params are filtered to the run's graph; a stratum can end slightly above target. core.md also edited by TASK-85 (separate hunks); converge resolves.

Landed 89cf96f..89cf96f on main (squashed).
<!-- SECTION:FINAL_SUMMARY:END -->
