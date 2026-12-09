---
id: TASK-99
title: >-
  M8.6 Finance company view: header, verdict strip, financials, price, verdicts,
  review, data
status: Done
assignee: []
created_date: '2026-12-05T14:30:16Z'
updated_date: '2026-12-06T10:10:25Z'
labels:
  - finance
milestone: m-8
dependencies:
  - TASK-97
  - TASK-98
references:
  - documentation/design/frontend.md
  - documentation/design/finance/README.md
type: feature
ordinal: 95000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The finance `CompanyView` builder: header, verdict strip and the Financials, Price, Verdicts & claims, Review and Data sections for one (campaign, company), showing only what the campaign gathered and a status everywhere else. Spec: `documentation/design/frontend.md`, Views (contracts): `CompanyView`, and Anti-goals; milestone M8.

**Design rules:**
- Node outputs come from `merged_results(decisions, candidate, runs)` (TASK-98, `web/finance/sections.py`) through `RunReader` and blobs. Node-stage runs are not cumulative: a node-stage reject's last run holds only that stage's nodes, so outputs are merged across the company's decision runs, with the deepest run winning. Use that helper; do not write your own copy (frontend.md, CompanyView "which run"). The dossier, and so stance, lenses and review flags, comes from the last run only (`company_run`, F13). Section statuses come from `section_status` (TASK-98). Never fetch; never read a run after the company's last decision.
- **Header:** snapshot attrs (always). Profile (name, exchange, currencies, industry, business summary) from the source store's `query("profile", candidate, as_of=<snapshot date>)` (F11) on a store built with the new `read_only=True` (opened for the call and closed; a read-write open would take the lock and could block a campaign starting). If the source store file is held by another process (`StoreLocked`): `profile_status = unavailable` ("source store in use by a running campaign"); missing file: `unavailable` ("no source store"). Data date = the latest `known_at` over the merged results' fetch frames. Key metrics = the `COLUMNS` facts of TASK-98 for this company.
- **Verdict strip:** decisions for this company; outcome and stopping stage from the last; the run's dossier overall stance; each lens of the campaign's final stage: ok/failed/abstained with stance and confidence from the dossier, or `not_run` with the stage that would have run it; review flag codes.
- **Financials:** the `annual_fundamentals` output frame pivoted to line items x fiscal period ends (ascending), in the reporting currency, scaled to millions with `scale="millions"`, provider from the fetch frame's `provider` column. Line items in `AnnualFundamentalsSchema` column order (canonical columns only, no fact meta columns); label and term from the glossary (`FundamentalsSchema.<col>`). Caveats per cell: suspect rows' `quality_reasons`; for fields named in a calc result's `field_periods` (older-period fallback) or `field_depth` (thin history), a caveat on the affected periods' cells naming the result field.
- **Price:** the `price_chart` output (`LineChart`) and the `total_return` frame as a cumulative chart; facts from `momentum`, `trend`, `volatility`, `drawdown`. Valuation (only when the `valuation` node ran): facts from `valuation` and `valuation_change`, and a P/E and earnings-yield history chart with `alpha_nodes.valuation.valuation_on` at each fiscal period end over the run's `prices`, `fundamentals` and `fx` outputs. No benchmark (no benchmark series exists in the outputs).
- **Verdicts & claims:** `candidate_view` (TASK-97) with the campaign's glossary terms; `anchors` maps each cited value to the tab and anchor where that value is also shown (statement line `financials#<line key>`, price fact `price#<fact key>`, header metric `overview#<fact key>`), and to `verdicts#<cited id>` otherwise.
- **Data:** per fetch node in the run (`prices`, `profile`, `fundamentals`, `news`, `fx`): provider, row count, latest `known_at`, suspect rows (canonical key columns plus reasons); FX notes from the valuation result (`fx_rate` None -> a note).
- Values the UI shows carry `display` strings from `lensgraph.units.format_value`.

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/company.py`: `build_company_view`
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/statements.py`: `financials_section`
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/price.py`: `price_section`
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/profile.py`: `read_profile` (read-only source store query)
  - `packages/alpha_nodes/tests/web/test_finance_company.py`, `packages/alpha_nodes/tests/web/test_finance_statements.py`
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/__init__.py` (exports)
  - `packages/lensgraph/src/lensgraph/sources/duckdb_store.py`: `read_only: bool = False` on `DuckDBSourceStore` (DuckDB `read_only=True` connection, no schema statements, `StoreLocked` when held, `FileNotFoundError` when missing; `ensure` and every write raise `RuntimeError("read-only source store")`)
  - `packages/lensgraph/src/lensgraph/sources/catalog.py`: `build_source_store(..., read_only: bool = False)` passes it through
  - `documentation/design/core/source-store.md`: Source store (read-only open)
- Test (lensgraph): `packages/lensgraph/tests/test_source_store_read_only.py`

## Interfaces
Consumes: `StoreLocked` (TASK-94); `company_run`, `merged_results`, `scoped_results`, `section_status`, `COLUMNS`, `finance_campaign_store` (TASK-98); `candidate_view`, `field_terms` (TASK-97); `CompanyView` and section models (TASK-95); `RunReader`, `CampaignReader` (TASK-94); `valuation_on`, `AnnualFundamentalsSchema`, `FundamentalsSchema`, `build_catalog`/`CATALOG` for the read-only store.

Produces:
```python
# lensgraph sources
class DuckDBSourceStore: def __init__(..., read_only: bool = False)
def build_source_store(cfg, store_root, blobs, *, clock=None, offline=None, read_only: bool = False) -> DuckDBSourceStore
# web/finance/profile.py
def read_profile(store_root: Path, sources: SourcesConfig | None, candidate: str, as_of: date
                 ) -> tuple[dict[str, Any] | None, SectionStatus]
# web/finance/statements.py
def financials_section(annual: pd.DataFrame | None, fetched: pd.DataFrame | None, results: Mapping[str, BaseModel],
                       status: SectionStatus, terms: Mapping[str, str], glossary: GlossaryExport | None) -> FinancialsSection
# web/finance/price.py
def price_section(outputs: Mapping[str, Any], status: SectionStatus, valuation_status: SectionStatus,
                  terms: Mapping[str, str]) -> PriceSection
# web/finance/company.py
def build_company_view(campaign_id: str, candidate: str, reader: CampaignReader, runs: RunReader,
                       blobs: BlobStore, registry: NodeRegistry, *, store_root: Path,
                       glossary: GlossaryExport | None, source: SourceNote) -> CompanyView   # KeyError: candidate not drawn
```

## Steps
- [ ] Write the failing tests:
  - lensgraph: `test_read_only_store_queries_and_refuses_writes`, `test_read_only_store_locked_raises_store_locked` (subprocess holds the file), `test_read_only_store_missing_file`
  - `test_accepted_company_all_sections_ok` (finance store: header with business summary, financials lines and periods, price charts, verdicts with resolved cites, review present)
  - `test_price_gate_reject_financials_not_fetched` (financials `not_fetched` at "stage[1]" with ["capital_returns"], the pre-gate node stage; valuation `not_fetched` at the first stage needing its source nodes per `stage_needing` (stage[1] if they hang off annual_fundamentals, else stage[2]); price `ok`; quality_value `not_run` with stage "stage[2]")
  - `test_pre_gate_reject_has_financials_and_no_ai_verdicts` (rejected at stage[1], rule `metric_gate` with its reason; financials `ok`; quality_value and price_vs_fundamentals `not_run` at stage[2]; no review flags)
  - `test_drawn_undecided_company_header_only` (reader double: no run; header from attrs; every section `not_fetched` with its stage)
  - `test_failed_node_section_failed` (a run whose `fundamentals` failed: financials `failed` with the error)
  - `test_profile_unavailable_when_store_locked` (a subprocess holds `sources.duckdb`: `profile_status.state == "unavailable"`, attrs still present)
  - `test_statements_pivot_and_scale` (`financials_section` on a small frame: lines in schema order, values in millions, display strings, ascending periods)
  - `test_statement_caveats_from_field_periods_and_suspect_rows`
  - `test_valuation_history_uses_valuation_on` (P/E chart points equal `valuation_on` at each period end)
  - `test_cite_anchors_point_at_shown_values`
- [ ] Run `uv run pytest packages/alpha_nodes/tests/web/test_finance_company.py packages/alpha_nodes/tests/web/test_finance_statements.py packages/lensgraph/tests/test_source_store_read_only.py -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): finance company view (TASK-<n>)`.

Out of scope: routes and caching (TASK-100), the company page UI (TASK-104), a benchmark series, any fetch.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 An accepted company's view has header with business summary, financials, price, verdicts with cites and review, all ok
- [x] #2 A price-gate reject has price ok, financials not_fetched at stage[1] (capital_returns pre-gate), quality_value not_run at stage[2]; a metric_gate reject has financials ok and both AI lenses not_run at stage[2]
- [x] #3 Financials pivot annual_fundamentals to lines x fiscal years in millions with display strings and caveats from suspect rows, field_periods and field_depth
- [x] #4 Valuation history comes from valuation_on at each fiscal period end; no fetch happens anywhere
- [x] #5 The source store opens read-only; a store held by another process gives profile_status unavailable with the reason
- [x] #6 Cite anchors name the tab and anchor where each cited value is shown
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
Follow-up from TASK-91 (landed 2026-12-05): AI lens verdicts now carry `data_notes` (bounded list of non-directional notes about data limits: short history, stale or missing inputs), and quality_value can abstain before any model call as not applicable (verdict `error` gives the reason). The old lensgraph-ui run view does not show data_notes; the Verdicts & claims section of the CompanyView should show them next to each lens's claims, and show a not-applicable abstain as such. Framework-added flags (e.g. thin_history) also appear in verdict flags.

Worker: dispatch ctx_143197f5eadb, worktree task-99

round 1 sent: 3 findings

round 3 sent: 1 finding (user: make table.py helpers public)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-99 review summary (head 831da59, 4 commits ahead of main)

Worker summary: Finance company view (header, verdict strip, financials pivot/scale/caveats, price and valuation history, verdicts, review, data), a read-only lensgraph source store (generic, writes and expire refused), and design/core/source-store.md and frontend.md updates. All 6 ACs met. pytest 1937 passed, ruff and pyright clean.

Rounds: 2. Round 1 had 3 findings: the profile read now narrows the sources config to the profile provider, so EDGAR without credentials no longer marks the profile unavailable and no cache dirs are created; the profile as_of is normalised to UTC; the valuation history test asserts a non-None earnings_yield point. Round 2: all resolved, no new findings. Round 3 (the user's call): table.py's private helpers were made public (stored_output, cell_raw, display_value, column_source, ColumnSource) with docstrings, and table.py was edited outside Files by the user's authorisation. Behaviour is unchanged; reviewed with no findings.

Verdict: approve.

Open points for the human:
- Dossier from the last run only (per F13): a metric_gate reject shows price_behaviour as not_run at stage[0] even though it ran.
- The task text names price_vs_fundamentals at stage[2]; the strip follows the shipped config (quality_value) instead.
- LensStance.confidence = verdict.coverage. Profile as_of = campaign start date (UTC), so a profile fetched after midnight would be missed.
- Optional: a test for a near-midnight non-UTC started_at (RunInfo is always UTC-aware today, so low value).
- P/E history is None for BP in the test store (net income under 1% of revenue), so the P/E chart is only checked for equality with valuation_on.
- frontend.md was edited outside the Files list (As built note).

Landed 12332b4..12332b4 on main
<!-- SECTION:FINAL_SUMMARY:END -->
