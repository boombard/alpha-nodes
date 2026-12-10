---
id: TASK-177
title: Company page price section runs trend, volatility and drawdown itself
status: Done
assignee: []
created_date: '2026-12-10T06:24:04Z'
updated_date: '2026-12-10T09:25:52Z'
labels:
  - peer-ranking
dependencies:
  - TASK-165
ordinal: 173000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
After TASK-165, price_behaviour no longer takes trend. After TASK-170 (ranked price_behaviour), it no longer takes volatility or drawdown either. So no campaign stage runs the Trend, Volatility or Drawdown nodes, and the company page price section (web/finance/price.py PRICE_NODES) shows not_fetched, with no charts, for campaign candidates. User ruling 2026-12-10: accept not_fetched in TASK-165 and TASK-170, and fix it here.

Scope:
- Make the price section obtain trend, volatility and drawdown itself (not through a lens input), and restore the trend assertions in tests/web/test_finance_company.py.
- Regenerate the UI fixtures (packages/alpha-nodes-ui/fixtures, via tests/web/make_ui_fixtures.py). They are stale from before TASK-165: the old absolute-band claims, and ASML.AS as the price-gate reject where the generator now uses SAP.DE.
- Update the UI tests: vitest company.test.tsx, and Playwright tests/e2e/app.spec.ts. Line 62 expects the old "12-1 month total return" claim instead of the ranked claim. Line 66 uses ASML.AS as the price reject instead of SAP.DE.
- Rebuild the bundle if needed.
- Playwright app.spec.ts state after TASK-170 (user ruling 2026-12-10: deferred here): all 5 tests fail. Tests 50, 65 and 74 need the Price chart. Test 28 (home) still expects the accepted/target cell '1 / 4', and test 37 (campaign page) still expects 4 candidates after the rejected chip; TASK-170 changed the store outcomes (ASML.AS passes stage 0, SAP.DE is the price-gate reject), so update both to the new counts.
- Closes out TASK-171 AC #4 (user ruling 2026-12-10): once the price section is ok, screenshot a company page Price tab showing the momentum_rank and risk_profile facts (e.g. BP.L in the make_e2e_store.py store) and attach it to the report. The coordinator then closes TASK-171 with OPS close 171 --landed c82a803..c82a803.

## Approach

Compute at view time, from the stored `total_return` frame, the way the valuation history is already recomputed from `prices`/`fundamentals`/`fx` (price.py `valuation_history`). No campaign or lens change, so existing stores (including campaigns recorded since TASK-165) get a filled Price tab with no rerun. Rules:
- A run that stored `trend`/`volatility`/`drawdown` (e.g. `trend` when the AI stage ran `price_vs_fundamentals`) keeps the stored output: it is what the dossier cites, so cite anchors and values match.
- Otherwise the node class runs on `total_return` with the campaign's stored run-config params (`record.config["nodes"][<name>]`, defaults when absent), so view values equal what a run with that config would have stored. The maths stays in the node classes (`Trend.run`, etc.): no copy in the web layer.
- The section's status rests on what actually ran: `PRICE_NODES` becomes `("price_chart", "total_return", "momentum")`.

## Files

- Modify: `packages/alpha_nodes/src/alpha_nodes/web/finance/price.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/web/finance/company.py` (pass the run config's node params)
- Modify: `packages/alpha_nodes/tests/web/test_price_peer_facts.py` (or a new `tests/web/test_price_derived.py` for the unit tests below)
- Modify: `packages/alpha_nodes/tests/web/test_finance_company.py` (restore the price assertions: lines ~131, 170, 191, 244 now expect `ok`, charts and `trend.*` facts)
- Regenerate: `packages/alpha-nodes-ui/fixtures/*.json` (`uv run python packages/alpha_nodes/tests/web/make_ui_fixtures.py`)
- Modify: `packages/alpha-nodes-ui/tests/unit/pages/company.test.tsx` (only what the regenerated fixtures break)
- Modify: `packages/alpha-nodes-ui/tests/e2e/app.spec.ts`
- Bundle (`alpha_nodes/web/app/index.html`, `BUILD_INFO.json`): rebuild only if UI source changes; say whether it did
- Modify: `documentation/design/frontend.md` (Views, price bullet ~line 292, and the CompanyView Price bullet ~line 351)

## Interfaces

Consumes: `Trend`, `Volatility`, `Drawdown` (alpha_nodes/nodes/price_calcs.py; `run(ctx, tr)`); `NodeContext`, `CandidateRef` (lensgraph); the stored `total_return` frame (`TotalReturnSchema`); the campaign record's `config["nodes"]`.

Produces (price.py):
- `PRICE_NODES = ("price_chart", "total_return", "momentum")`: the section is `ok` when these ran.
- `DERIVED_NODES: dict[str, type[CalcNode]] = {"trend": Trend, "volatility": Volatility, "drawdown": Drawdown}`, with a docstring saying why (no stage runs them since TASK-165/170; frontend.md, Views, price).
- `derived_results(tr: pd.DataFrame, outputs: Mapping[str, Any], node_params: Mapping[str, Mapping[str, Any]], candidate: str) -> dict[str, BaseModel]`: per `DERIVED_NODES` name, `outputs[name]` when present, else `cls.model_validate(node_params.get(name, {})).run(NodeContext(run_id="view", candidate=CandidateRef(id=candidate)), tr)`.
- `price_section(outputs, status, valuation_status, terms, labels=None, *, node_params: Mapping[str, Mapping[str, Any]] | None = None, candidate: str = "")` (exact keyword shape is the worker's call, but keep it keyword-only and backward compatible for `test_price_peer_facts.py`): when `status` is ok, facts for `FACT_NODES` come from `outputs` merged with `derived_results`. `FACT_NODES` order unchanged, so fact keys stay `<node>.<field>`.
- company.py: `wanted` adds `DERIVED_NODES` (stored outputs are used when present); passes `record.config.get("nodes", {})` and `candidate`.

## Steps

1. Read price.py, company.py (price block), price_calcs.py (`Trend`/`Volatility`/`Drawdown`), `test_price_peer_facts.py`, and frontend.md Views (price).
2. Tests first (pytest functions):
   - `test_derived_results_compute_from_total_return`: equals `Trend().run(...)` etc. on a hand-built TR frame.
   - `test_derived_results_use_run_config_params`: `{"trend": {"ma_window": 50}}` changes `trend.ma`.
   - `test_stored_derived_output_wins`: a stored `TrendResult` is returned unchanged.
   - `test_price_section_ok_without_trend_nodes`: outputs with only `price_chart`, `total_return`, `momentum` give `trend.*`, `volatility.*`, `drawdown.*` facts.
   - In `test_finance_company.py`: accepted company and price-gate reject (SAP.DE) have an `ok` price section with 2 charts and `trend.pct_above_ma` among the facts; the drawn-but-undecided company keeps `not_fetched` at `stage[0]` with `["price_behaviour"]`.
3. Implement. Quick run green.
4. Regenerate the UI fixtures; fix `company.test.tsx` only where the new fixtures require it; `pnpm -C packages/alpha-nodes-ui test` and `typecheck`.
5. Playwright (`pnpm -C packages/alpha-nodes-ui e2e`): read the new counts and claims from the store (`make_e2e_store.py`), don't guess. Update test 28 (home accepted/target cell), test 37 (candidate count after the Rejected chip), test 50 (the ranked price_behaviour claim text instead of "12-1 month total return +45.5%"), test 65 (`SAP.DE` as the price-gate reject). All 5 pass.
6. TASK-171 AC #4: `uv run alpha-nodes serve` on the e2e store (or the m8 demo store offline), open BP.L's Price tab, screenshot it showing the momentum_rank and risk_profile facts, and attach the path in `worker_done`.
7. frontend.md: the price facts' trend/volatility/drawdown are recomputed from `total_return` with the run's node params when the run did not store them (stored output wins). Full run (`uv run pytest -m ""`), ruff, pyright.

## Out of scope

Adding these nodes to campaign stages or lens inputs; a volatility/drawdown chart; changing node params or the peer facts (TASK-171).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Price section is ok for any company whose run has price_chart, total_return and momentum; trend, volatility and drawdown facts are computed from total_return with the run config's node params, a stored output winning, with tests
- [x] #2 test_finance_company.py price assertions restored (accepted and price-gate reject show charts and trend facts)
- [x] #3 UI fixtures regenerated; vitest and typecheck pass; bundle rebuilt only if UI source changed
- [x] #4 All 5 Playwright tests in app.spec.ts pass with the new store outcomes (SAP.DE price reject, ranked claim, new counts)
- [x] #5 Screenshot of BP.L's Price tab with momentum_rank and risk_profile facts attached (closes TASK-171 AC #4); frontend.md updated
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
Worker: dispatch ctx_38bef401cbc4, worktree task-177

round 2 sent: 2 findings (user request: peer fact labels, BP.L drawdown_pct; previous head 04cede3)

round 3 sent: 2 findings (PeerRankResult glossary entries must stay generic, group prefix in view; risk peer entries describe risk_profile; previous head 7dc0817)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: the company page price section computes trend, volatility and drawdown itself from the stored total_return frame. It uses the run config's node params and the node classes, and a stored output wins. PRICE_NODES is now (price_chart, total_return, momentum), so campaign candidates get an ok Price tab again with no rerun. The price assertions in test_finance_company.py are restored, with 4 new unit tests in test_price_derived.py. The UI fixtures are regenerated, and all 5 Playwright tests in app.spec.ts pass: home cell 2 / 4, 3 candidates after the Rejected chip, the ranked claim text, and SAP.DE as the price reject. The bundle was not rebuilt because no UI source changed.

Rounds 2-3 (user request after round 1): the peer facts on the Price tab now name their group. The PeerRankResult glossary entries stay generic, because the model serves every rank. price.py adds a group prefix per peer node (PEER_FACT_PREFIX, group_label), so the labels read "Momentum peer percentile", "Risk level", "Risk volatility percentile" and so on. The risk-peer-count, risk-peer-set and risk-peer-fallback glossary entries say the values come from the volatility rank, and from the drawdown rank only when volatility has no percentile. The momentum-peer-set entry is deleted and peer-ranked-field is added. test_peer_fact_labels_name_their_group covers the labels, and frontend.md notes the prefix. BP.L's drawdown percentile "—" is expected: max_dd_756 needs 756 bars and the e2e store has 484 (checked against the code).

Checks: full suite 2477 passed, ruff and pyright clean, vitest 167 pass, typecheck clean, Playwright 5/5.

Rounds: 3 (round 1 NO FINDINGS; round 2 the user's label request; round 3 two glossary findings, resolved).
Verdict: ready to land.

Screenshots (round 1 closed TASK-171 AC #4): /private/tmp/claude-501/-Users-guy-orca-workspaces-alpha-nodes-task-177/d820f318-14e3-47cd-8302-0e31b03f2e7e/scratchpad/bp-l-price.png and bp-l-price-3.png (latest labels).

Open points:
- Worker rulings, accepted in review: test_cite_anchors_point_at_shown_values expects price#momentum.total_return; the Playwright claim text comes from the regenerated fixture; the glossary ids peer-count and peer-fallback are kept, and new ids are risk-peer-count, risk-peer-set, risk-peer-fallback and peer-ranked-field.
- Cosmetic: the risk group reads "Risk peer count", "Risk peer set", then "Risk fallback", while the momentum group reads "Momentum peer fallback".

Landed 5cd9c2e..5cd9c2e on main
<!-- SECTION:FINAL_SUMMARY:END -->
