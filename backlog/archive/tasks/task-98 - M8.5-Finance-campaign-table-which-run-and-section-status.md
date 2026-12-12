---
id: TASK-98
title: M8.5 Finance campaign table, which-run and section status
status: Done
assignee: []
created_date: '2026-12-05T14:30:15Z'
updated_date: '2026-12-06T09:44:59Z'
labels:
  - finance
milestone: m-8
dependencies:
  - TASK-95
  - TASK-112
references:
  - documentation/design/frontend.md
  - documentation/design/finance/universe.md
type: feature
ordinal: 94000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The finance campaign table and the two rules every finance view shares: which run holds a company's outputs (F13), and each data section's status (`ok` / `not_fetched` with the stage that would have fetched it / `failed` with the node error). Also the replayed finance campaign store the finance view tests use. Spec: `documentation/design/frontend.md`, Views (contracts): `CampaignTable` and `CompanyView` ("which run", section status derivation); milestone M8.

**Design rules:**
- **Which run (F13):** a company's run is the `run_id` of its last `CandidateDecision` (its deepest stage). Drawn but undecided: no run.
- **Section status:** a section names its source nodes. Look each up in that run's `node_results`: `ok`/`recovered` -> ok; `failed`/`skipped` -> `failed` with the result's error; absent from the run -> `not_fetched` with the first stage `k` that runs it, and the names that need it: a node stage (`Stage.nodes`, TASK-112) that lists the node or depends on it (those stage nodes), or a lens stage whose `CampaignSpec.stage_lenses(k)` includes a lens that depends on it (those lenses; from `resolve_classes` over the stage's panel with the finance registry); no stage needs it -> `not_fetched` with `stage=None`. In the M7 config the pre-gate node stage `stage[1]` (`capital_returns`) needs `annual_fundamentals`, so fundamentals are attributed to `stage[1]`, not to the AI quality stage `stage[2]`. See `documentation/design/frontend.md`, section status derivation.
- **Columns** are one declared list (`COLUMNS`), each `attrs.<key>` (snapshot attrs) or `<node>.<field>` (a result model field). A node column's cell takes the value from that run's node output blob; its `display` comes from `lensgraph.units.format_value` with the field's unit (`unit_of`), its `term` from the glossary (`<Model>.<field>` via `field_terms`). Missing node -> the cell's status is the section-status rule's state, `raw=None`, `display=None`. Starting list: name, sector, listing country, company country, exchange, market cap USD, ADV USD (attrs); `momentum.total_return`, `volatility.annualised`, `drawdown.max_drawdown`, `profitability.roe_mean`, `capital_returns.roic_pretax_mean`, `balance_sheet.debt_to_equity`, `cash_generation.fcf_conversion`, `fundamental_trend.revenue_cagr_3y`, `valuation.pe`, `valuation.earnings_yield`. The label is the glossary entry's name when there is one, else the field name humanised.
- Builders read only through `RunReader` / `CampaignReader` and blobs, like the generic builders.

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/sections.py`: `company_run`, `section_status`, `stage_needing`
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/table.py`: `COLUMNS`, `build_campaign_table`
  - `packages/alpha_nodes/tests/m7_replay.py`: the replayed M7 campaign helpers moved out of `test_m7_e2e.py` (scripted model, replay wiring, config loading) so the web tests can build the same store
  - `packages/alpha_nodes/tests/web/test_finance_table.py`, `packages/alpha_nodes/tests/web/test_finance_sections.py`
- Modify:
  - `packages/alpha_nodes/tests/test_m7_e2e.py` (import the moved helpers; no behaviour change)
  - `packages/alpha_nodes/tests/web/conftest.py`: session-scoped `finance_campaign_store` fixture (`ToyStore` shape: root and campaign id) built with `m7_replay`; at least one company rejected at the price gate, one rejected at the metric_gate pre-gate (`stage[1]`), and one accepted
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/__init__.py` (exports)

## Interfaces
Consumes: `RunReader`, `CampaignReader` (TASK-94); `CampaignTable`, `CampaignRow`, `Column`, `Cell`, `SectionStatus`, `SourceNote` (TASK-95); `field_terms` (TASK-97: if it has not landed, take the term map as a parameter and test with a literal map); `build_registry`, `build_campaign_registry` (TASK-80); `CampaignConfig`, `resolve_classes`, `Panel`, `panel_registry`, `unit_of`, `format_value`.

Produces:
```python
# web/finance/sections.py
def company_run(decisions: Sequence[CandidateDecision], candidate: str) -> str | None
def stage_needing(node: str, spec: CampaignSpec, registry: NodeRegistry) -> tuple[str, list[str]] | None   # ("stage[k]", lenses or stage nodes that need it) or None
def section_status(nodes: Sequence[str], results: Sequence[NodeResult], candidate: str,
                   spec: CampaignSpec, registry: NodeRegistry) -> SectionStatus
    # first failed source node wins; else the first not_fetched; else ok. Candidate-scoped results only, plus shared (candidate None) ones.
# web/finance/table.py
COLUMNS: tuple[Column, ...]
def build_campaign_table(campaign_id: str, reader: CampaignReader, runs: RunReader, blobs: BlobStore,
                         registry: NodeRegistry, terms: Mapping[str, str], glossary: GlossaryExport | None,
                         *, source: SourceNote) -> CampaignTable
```
Rows: every drawn candidate in draw order, name and stratum from the snapshot members' attrs, outcome/stage/rule/reason from its last decision, `overall_stance` from that run's dossier (aggregator named in the run config) when present.

## Steps
- [ ] Write the failing tests:
  - `test_company_run_is_last_decision`, `test_company_run_none_when_undecided`
  - `test_stage_needing_fundamentals_is_pre_gate_stage` (M7 config: `annual_fundamentals` -> ("stage[1]", ["capital_returns"]); `prices` -> ("stage[0]", ["price_behaviour"]); a node only an AI quality lens needs, e.g. `valuation` -> ("stage[2]", its lenses))
  - `test_stage_needing_lens_stage_only` (a spec with no node stage: fundamentals -> the first lens stage, as before)
  - `test_section_status_ok_failed_not_fetched` (parametrised over results lists)
  - `test_table_rows_every_draw_in_order` (finance store)
  - `test_price_gate_reject_has_price_cells_and_not_fetched_fundamentals` (status `not_fetched`, stage "stage[1]", names ["capital_returns"])
  - `test_pre_gate_reject_has_fundamental_cells` (a company rejected at `stage[1]`, rule `metric_gate`: `capital_returns.roic_pretax_mean` cell ok; columns from nodes only stage[2] runs are `not_fetched` at stage[2])
  - `test_accepted_row_has_formatted_cells_and_terms` (display strings from units; `profitability.roe_mean` column has its glossary term)
  - `test_columns_declared_once` (every `COLUMNS` node source names a registered node and a field of its output model)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/web/test_finance_table.py packages/alpha_nodes/tests/web/test_finance_sections.py packages/alpha_nodes/tests/test_m7_e2e.py -q`. Expected: FAIL (the e2e passes once its helpers move).
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): finance campaign table and section status (TASK-<n>)`.

Out of scope: `CompanyView` (TASK-99), the server and caching (TASK-100), column choice UI (TASK-103).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 company_run picks the run of the last decision; an undecided company has none
- [x] #2 section_status gives ok, failed with the node error, or not_fetched with the first stage (node stage or lens stage) and the stage nodes or lenses that need the node
- [x] #3 build_campaign_table lists every drawn company in draw order with declared COLUMNS, formatted cells, terms and per-cell status
- [x] #4 A price-gate reject has price cells and not_fetched fundamentals cells naming stage[1] (the capital_returns pre-gate); a pre-gate reject has its capital_returns cells
- [x] #5 The replayed M7 campaign store is a shared fixture; test_m7_e2e still passes with its helpers moved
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
Worker: dispatch ctx_71948d38093e, worktree task-98

round 1 sent: 5 findings

round 2 sent: 3 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-98 (M8.5 Finance campaign table, which-run and section status) review summary

Worker summary: adds web/finance/sections.py, with company_run, section_status, stage_needing, scoped_results and merged_results. Adds web/finance/table.py, with the declared COLUMNS and build_campaign_table: a row per draw in order, cells formatted with terms, section-status states for unfetched or failed nodes, and overall_stance from the dossier. Moves the M7 replay helpers into tests/m7_replay.py and adds a session-scoped finance_campaign_store fixture in tests/web/conftest.py; test_m7_e2e still passes. Edits documentation/design/frontend.md, outside the Files list; CLAUDE.md requires doc updates. pytest 1887 passed, ruff clean, pyright 0 errors.

Rounds: 3.
- Round 1: 5 findings, all fixed.
  - The merge across runs was moved into the public merged_results helper, for TASK-99 to reuse.
  - The stale "stages are cumulative" claim was removed from the company_run docstring.
  - frontend.md: the line was wrapped, and the doc now says CompanyView must use merged_results.
  - A missing blob or missing output hash now raises instead of giving an ok None cell.
  - A wrong result model or missing field now fails loudly.
- Round 2: 3 findings, all fixed. Two long doc lines were re-wrapped. The doc now notes the dossier exception. A wrong-typed dossier blob now raises TypeError.
- Round 3: the delta since 6f07d0e was verified; no findings.

Verdict: ready for human review.

Open points (rulings accepted in review):
- The design doc was corrected because node-stage runs are not cumulative: a stage[1] run holds only that stage's nodes. Table cells therefore merge across all of the company's decision runs, with the deepest run winning (merged_results). TASK-99's CompanyView must use the same helper; frontend.md says so.
- overall_stance comes from the last run's dossier only, so a node-stage reject (VOD.L) has no stance. A failed dossier node also gives None; that is a recorded failure, not a swallowed one.
- The test fixture raises stage[0] reject_at_or_below to 0, so ASML.AS and SAP.DE are price-gate rejects. With the recorded prices, the stances are 0 or 1 and the default gate (-1) rejects nobody. This is test-only; no src or default config changes. Outcomes: ASML.AS and SAP.DE stage[0], VOD.L stage[1] metric_gate, HSBA.L stage[2], BP.L accepted.
- terms is a parameter keyed <ResultModel>.<field>, because field_terms (TASK-97) was not on main. Wire field_terms in once both land.
- stage_needing resolves classes per stage on the plain registry, not panel_registry. fundamental_trend.revenue_cagr_3y stays not_fetched with stage None in the M7 config.

Landed a7c56c9..a7c56c9 on main
<!-- SECTION:FINAL_SUMMARY:END -->
