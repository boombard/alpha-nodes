---
id: TASK-271
title: 'Distilled quality screen: deterministic replica of the quality_value gate'
status: To Do
assignee: []
created_date: '2026-12-16T01:12:32Z'
updated_date: '2026-12-16T02:16:20Z'
labels:
  - quality_value
  - research
milestone: m-18
dependencies: []
priority: medium
ordinal: 256000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Problem

The live method gates on `quality_value` (stance +2 needed), but the gate cannot be backtested: the model cannot be
replayed historically without look-ahead. The audit (documentation/research/quality-value-claims-audit.md, Gate
distillation) found the gate is close to a rule: a veto mirroring the flag triggers explains the rejections, and
veto + `roic_pretax_min` >= 15 % + `roe_min` >= 12 % matches the gate at kappa 0.70 (0.66 on the repeat run), against
the model's own run-to-run kappa of 0.91. A deterministic screen gives (a) a standing, cheap check of how much the AI
gate adds, campaign by campaign, and (b) later, a backtest arm once TASK-180 gives US point-in-time fundamentals.

## Change

A pure function and an offline comparison script. No lens, no campaign or config change, and its output never
enters `mu` or any score (the screen is a gate, like the AI gate it copies).

- `alpha_nodes.quality_screen`:
  - `QualityScreenParams` (pydantic): `interest_cover_min=3.0`, `loss_years_max=0`, `fcf_conversion_min=0.5`,
    `share_count_cagr_max=DILUTION_THRESHOLD` (import it from `lenses.quality_value`, one definition),
    `roic_pretax_min_floor=0.15`, `roe_min_floor=0.12`. Docstrings say the first four mirror the `quality_value` flag
    triggers (design/finance/lenses.md, Flag triggers) and the last two were fitted to the lens's gate, not to returns.
  - `QualityScreenResult` (pydantic): `passed: bool`, `vetoes: list[str]` (codes `high_leverage`,
    `inconsistent_earnings`, `low_cash_conversion`, `dilution`), `below_floor: list[str]` (field names),
    `missing: list[str]` (fields that were None).
  - `quality_screen(profitability: ProfitabilityResult, balance_sheet: BalanceSheetResult, cash_generation: CashGenerationResult,
    capital_returns: CapitalReturnsResult, params: QualityScreenParams | None = None) -> QualityScreenResult`. A None field
    neither vetoes nor meets a floor: a missing floor field fails the screen and is listed in `missing`.
- `packages/alpha_nodes/scripts/compare_quality_screen.py CAMPAIGN_ID [--store PATH] [--lens quality_value]`:
  offline (run index + blob store, the same way `compare_variants.py` opens them). For each ok verdict of the lens,
  load the four inputs from the blobs named in the verdict's `provenance.input_hashes`, apply the screen, and print:
  counts, the confusion matrix against "stance >= gate threshold" (threshold from the campaign's `lens_gate`
  `reject_at_or_below` + 1, else `--pass-stance`, default 2), Cohen's kappa, stance by veto/no-veto, and the
  disagreeing symbols with their stance, vetoes and floor fields.

## Files

- Create: `packages/alpha_nodes/src/alpha_nodes/quality_screen.py`, `packages/alpha_nodes/tests/test_quality_screen.py`,
  `packages/alpha_nodes/scripts/compare_quality_screen.py`
- Modify: `documentation/design/finance/lenses.md` (a short "Deterministic quality screen" paragraph under
  `quality_value`), `documentation/operations.md` (script usage)

## Interfaces

- Consumes: `ProfitabilityResult`, `BalanceSheetResult`, `CashGenerationResult`, `CapitalReturnsResult` from `alpha_nodes.metrics`;
  `DILUTION_THRESHOLD` from `alpha_nodes.lenses.quality_value`.
- Produces: `QualityScreenParams`, `QualityScreenResult`, `quality_screen(...)` as above.

## Steps

1. TDD in `test_quality_screen.py` (build the four metric models with a small fixture factory):
   - clean high-quality inputs pass with no vetoes;
   - each veto alone (interest cover 2.9, one loss year, FCF conversion 0.4, share CAGR 0.04) fails with exactly that
     code; boundary values (3.0, 0, 0.5, 0.03) do not veto;
   - `roic_pretax_min` 0.149 or `roe_min` 0.119 fails with the field in `below_floor`;
   - a None `roe_min` fails with it in `missing`; a None `interest_cover` does not veto;
   - custom params change the outcome.
2. Implement the module with docstrings pointing to the research note and lenses.md.
3. The script: a pure helper for kappa and the confusion matrix with its own tests (in `test_quality_screen.py`); the
   blob reading follows `compare_variants.py`. Keep the script thin; no test hits a real store.
4. Docs (lenses.md paragraph: what it is, that it is a measurement aid and future backtest arm, never a score input;
   operations.md usage line).
5. `uv run ruff check`, `uv run pyright`, `uv run pytest -m ""`.
6. Coordinator after landing: run the script on `campaign-63cadca9b6cd` and `campaign-9b692f76a07c` and check it
   reproduces the note (kappa about 0.70 and 0.66); record the result in the research note.

## Out of scope

- Using the screen as a campaign gate or stage-0 pre-filter (user decision after the TASK-270 comparison).
- A vectorised kernel and backtest arm (needs TASK-180's point-in-time fundamentals).
- Tuning thresholds against returns.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `quality_screen` applies the four vetoes and two floors with the boundary and None rules above, tested
- [ ] #2 `share_count_cagr_max` defaults to `DILUTION_THRESHOLD` (single definition)
- [ ] #3 `compare_quality_screen.py` prints counts, confusion matrix, kappa, stance by veto and the disagreements, offline; its kappa helper is tested
- [ ] #4 lenses.md states the screen never enters `mu` or any score; operations.md has the usage
- [ ] #5 Full suite passes (`uv run pytest -m ""`)
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
