---
id: TASK-97
title: >-
  M8.4 Generic view builders: run view moved over, CampaignView, list items,
  glossary terms
status: Done
assignee: []
created_date: '2026-12-05T14:30:14Z'
updated_date: '2026-12-06T09:42:22Z'
labels:
  - finance
milestone: m-8
dependencies:
  - TASK-95
references:
  - documentation/design/frontend.md
type: feature
ordinal: 93000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The generic view builders in `alpha_nodes.web.views`: the run view builder moved over from `lensgraph.view` (reading through `RunReader`, adding glossary terms to cited values), the `CampaignView` builder over `CampaignReader`, the home list items, and the glossary field-to-term map. One builder per view, whatever feeds the readers (index or events log, F20). Spec: `documentation/design/frontend.md`, Views (contracts) and Removal from lensgraph (what moves); milestone M8.

**Design rules:**
- Builders read only through `RunReader` / `CampaignReader` and the blob store; they never open a database. The caller passes the `SourceNote`.
- `build_run_view` is a copy of `lensgraph.view.build.build_run_view` with three changes: it takes a `RunReader` (find a node's result in `node_results`, no `node_result` call), it fills `CitedView.terms` from `field_terms`, and it sets `source`. The lensgraph copy stays until the removal task.
- `CitedView.terms`: for a field or model cite, `"<type(parent).__name__>.<field>"` looked up in `field_terms`; for a table of models, each column as `"<ModelName>.<column>"`. Frames get no terms here (finance views map statement columns themselves). No match means no entry; never a guess.
- `CampaignView` strata (targets, available, drawn, accepted, rejected_at, pass_rate) and shortfall are computed from the snapshot blob, the stored config and the decisions with `lensgraph.campaign.allocate.stratum_targets` and `pass_rate`, for running, aborted and finished campaigns alike. Accepted = candidates whose last decision is a pass at the final step ("review" when the spec has a review, else "acceptance"). Cost = sum of each linked run's `llm_calls` cost, None if any is unknown (as `RunSummary`).

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/web/views/cited.py`: `json_safe`, `frame_table`, `cited_view` (moved copies, `cited_view` gains `terms`)
  - `packages/alpha_nodes/src/alpha_nodes/web/views/run.py`: `build_run_view`, `run_list_item`
  - `packages/alpha_nodes/src/alpha_nodes/web/views/campaign.py`: `build_campaign_view`, `campaign_list_item`
  - `packages/alpha_nodes/src/alpha_nodes/web/views/glossary.py`: `field_terms`
  - `packages/alpha_nodes/tests/web/test_views_run.py`, `packages/alpha_nodes/tests/web/test_views_campaign.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/web/views/__init__.py` (exports)

## Interfaces
Consumes: `RunReader`, `CampaignReader`, `DuckDBRunIndex.open_read_only` (TASK-94); view models, `SourceNote` (TASK-95); the toy store fixtures in `packages/alpha_nodes/tests/web/conftest.py` (TASK-95); `GlossaryExport`; `stratum_targets`, `pass_rate`; `CampaignConfig`, `PopulationSnapshot`, `CampaignResult`.

Produces:
```python
# web/views/glossary.py
def field_terms(export: GlossaryExport) -> dict[str, str]   # "<Model>.<field>" -> entry id, from each entry's `fields`
# web/views/cited.py
def json_safe(value: Any) -> Any
def frame_table(frame: pd.DataFrame, *, max_rows: int) -> TableData
def cited_view(cited: CitedValue, *, max_rows: int, cite_units: Mapping[str, Unit] | None = None,
               row: Mapping[str, Any] | None = None, parent_model: str | None = None,
               field_terms: Mapping[str, str] = {}) -> CitedView
# web/views/run.py
def build_run_view(run_id: str, reader: RunReader, blobs: BlobStore, *, source: SourceNote,
                   max_rows: int = 200, field_terms: Mapping[str, str] = {}) -> RunView
def candidate_view(run_id: str, candidate: str, reader: RunReader, blobs: BlobStore, *,
                   max_rows: int = 200, field_terms: Mapping[str, str] = {}
                   ) -> tuple[CandidateView, dict[str, CitedView]] | None   # None: no dossier; used by CompanyView
def run_list_item(run_id: str, reader: RunReader, *, campaign_id: str | None, source: SourceNote) -> RunListItem
# web/views/campaign.py
def build_campaign_view(campaign_id: str, reader: CampaignReader, runs: RunReader, blobs: BlobStore,
                        *, source: SourceNote) -> CampaignView
def campaign_list_item(view: CampaignView) -> CampaignListItem
```

## Steps
- [ ] Write the failing tests:
  - `test_run_view_matches_lensgraph_builder` (toy run: `build_run_view` dump minus `terms` and `source` equals `lensgraph.view.build_run_view` dump)
  - `test_run_view_reads_only_through_reader` (a reader double exposing only the `RunReader` methods works)
  - `test_cited_terms_from_toy_glossary` (toy glossary: a cited model field with an entry gets its term id; one without gets none)
  - `test_field_terms_maps_entry_fields`
  - `test_running_run_view` (reader double: status "running", some node results, no dossier yet: no candidates, node counts so far)
  - `test_campaign_view_matches_result` (finished toy campaign: strata, shortfall, accepted, evaluated, stop_reason and cost equal the `CampaignResult` blob's)
  - `test_campaign_funnel_counts` (entered/passed/rejected per stage label equal counts over decisions)
  - `test_running_campaign_view_partial` (reader double with draws and one batch of decisions, no finish: status "running", stop_reason None, strata drawn/accepted so far)
  - `test_aborted_campaign_view` (no result blob: strata still computed, stop_reason None)
  - `test_list_items` (campaign_list_item / run_list_item fields from the views)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/web/test_views_run.py packages/alpha_nodes/tests/web/test_views_campaign.py -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): generic run and campaign view builders (TASK-<n>)`.

Out of scope: choosing index vs log and caching (TASK-100), finance views (TASK-98, TASK-99), deleting `lensgraph.view` (TASK-106).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 build_run_view reads only through RunReader and equals the lensgraph builder's output apart from terms and source
- [x] #2 Cited model fields and model-table columns carry glossary term ids from field_terms; no match means no term
- [x] #3 build_campaign_view computes strata, shortfall, accepted, evaluated, funnel and cost; for a finished toy campaign they equal the CampaignResult
- [x] #4 Running and aborted campaigns build from partial readers without a result blob
- [x] #5 campaign_list_item and run_list_item are derived from the views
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
Worker: dispatch ctx_b61d12f0d172, worktree task-97

round 1 sent: 3 findings (models.py docstring-only edit authorised outside Files)

round 2 sent: 1 findings (blank line above sum_costs)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-97 (M8.4 Generic view builders) review summary

Worker summary: adds the web/views builders in alpha_nodes.
- run.py: build_run_view, candidate_view and run_list_item, which read only through RunReader and match the lensgraph builder.
- campaign.py: build_campaign_view and campaign_list_item, with funnel, strata, shortfall and cost, built from partial readers for running or aborted campaigns.
- cited.py: cited views, terms from field_terms, and the shared sum_costs.
- glossary.py: field_terms.
15 tests in tests/web/test_views_run.py and test_views_campaign.py. pytest 1875 passed, ruff clean and pyright 0 errors (at round 1).

Rounds: 3.
- Round 1: 3 findings. (a) The cost-summing rule was duplicated in three places; it is now one sum_costs in cited.py. (b) The RunListItem.candidates docstring was misleading; it was reworded in views/models.py. That was a docstring-only edit outside the Files list, authorised by the coordinator. (c) Extra blank lines in cited.py.
- Round 2: 1 finding. Only one blank line remained above sum_costs; fixed.
- Round 3: verified the one-line delta; no findings.

Verdict: ready for human review.

Open points (rulings accepted in review):
- The lensgraph run-view builder is kept on purpose; it is removed in TASK-106.
- Toy llm_calls have cost_usd None, so the view's cost is None while the CampaignResult blob says 0.0, because the campaign loop counts unknown costs as 0. The views never guess a cost.
- RunListItem.candidates counts candidates whose aggregator node has an output, without opening blobs. That is not "dossiers opened", but for a finished run it equals len(view.candidates).
- field_terms looks up the literal Model.field only. A glossary entry that names just the model gives its fields no term; a fallback can be added later.
- Shortfall reason for a running or aborted campaign: "exhausted" if every member was drawn, else "stopped".
- A linked run the reader cannot read gets status None and cost None, so the campaign's cost is None.
- The repo is not ruff-formatted as a whole (122 files differ on main). Only ruff check is enforced.

Landed a32557e..a32557e on main
<!-- SECTION:FINAL_SUMMARY:END -->
