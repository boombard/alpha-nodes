---
id: TASK-271
title: 'Distilled quality screen: deterministic replica of the quality_value gate'
status: Done
assignee: []
created_date: '2026-12-16T01:12:32Z'
updated_date: '2026-12-21T04:36:01Z'
labels:
  - quality_value
  - research
milestone: m-18
dependencies:
  - TASK-268
  - TASK-269
  - TASK-270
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
- [x] #1 `quality_screen` applies the four vetoes and two floors with the boundary and None rules above, tested
- [x] #2 `share_count_cagr_max` defaults to `DILUTION_THRESHOLD` (single definition)
- [x] #3 `compare_quality_screen.py` prints counts, confusion matrix, kappa, stance by veto and the disagreements, offline; its kappa helper is tested
- [x] #4 lenses.md states the screen never enters `mu` or any score; operations.md has the usage
- [x] #5 Full suite passes (`uv run pytest -m ""`)
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-21 (user): this task now depends on TASK-268, TASK-269 and TASK-270. Fix the quality_value lens inputs first and decide on the cross_statement variant, so that the screen is compared with the gate the lens will actually run. Step 6 changes: after landing, run the comparison on a new live campaign made after those fixes (and after TASK-285), not on campaign-63cadca9b6cd or campaign-9b692f76a07c. Those two still serve as a check that the screen reproduces the audit's kappa of about 0.70. Support from TASK-287 (documentation/research/blend-gate-diagnostics.md, section 3): the gate's pass rate follows the ROIC rank quintile (0/0/5/17/39 %), with a correlation of 0.63 between stance and ROIC rank. On the same post-fix campaign, rerun the TASK-287 script (its section 8) to repeat the gate and floor measurement (follow-up C).

Worker: dispatch ctx_ba6ba35294cc, worktree task-271

round 2 sent: 2 findings (shared flag cut-offs, record step 6 result)

round 3 sent: 3 findings (drop AINode hook: invalidates all AI memo keys; lenses.md wording; test rename)

round 4 sent: 1 finding (override/base drift test)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-271: distilled quality screen, a deterministic replica of the quality_value gate (stacked on TASK-270)

Worker summary: added alpha_nodes/quality_screen.py with vetoes, floors and the boundary and None rules, plus agreement helpers (confusion matrix, Cohen's kappa) and gate_threshold. Added scripts/compare_quality_screen.py, which compares the screen with a campaign's stored quality_value verdicts. lenses.md and operations.md updated.

User-ruled change (round 2): the flag cut-offs have one definition. INTEREST_COVER_MIN, LOSS_YEARS_MAX, FCF_CONVERSION_MIN and DILUTION_THRESHOLD are constants in lenses/quality_value.py. QualityValue._system_prompt renders them into all three templates (default, buffett_persona, cross_statement), and QualityScreenParams uses them as its defaults. The rendered prompts are byte-identical to before; a pinned sha256 test, checked against the pre-change templates, proves it. A drift test checks the override against the base AINode._system_prompt; the reviewer confirmed it fails when the base gains a rule. lensgraph is unchanged from main. test_flag_thresholds_match_the_lens_constants (notebook guide) compares the notebook's definitions with the constants.

Step 6 (run by the coordinator on the main store, 2026-12-21): campaign-63cadca9b6cd: 468 screened, kappa 0.70, confusion 55/24/13/376. campaign-9b692f76a07c: 443 screened, kappa 0.66, confusion 48/22/17/356. These reproduce the note and are recorded in research/quality-value-claims-audit.md.

Checks: pytest -m "" 3552 passed, 3 skipped; ruff and pyright clean.

Rounds: 4. Round 1: no findings. Round 2: the user ruling on cut-offs plus step 6. Round 3: removed an AINode.prompt_vars hook the worker had added to lensgraph, because it changed every AI lens's code_version and so would have made every stored AI verdict a cache miss. Round 4: added the drift test. Verdict: no open findings.

Open points:
- QualityValue._system_prompt copies about 8 lines of the base prompt assembly and imports the private lensgraph.ai._JINJA. The drift test guards it. If lensgraph may change later, a base hook for extra template variables would remove the copy, but only if it leaves other lenses' code_version unchanged.
- The overridden method changes QualityValue's class source. TASK-270 already does that by registering the variant, so stored quality_value verdicts (default variant included) miss the cache after landing. Only that lens is affected.
- The comparison covers only candidates that reached quality_value. Abstained and not-ok verdicts are excluded. The script takes the first ok verdict per candidate across runs, and the gate threshold comes from the stored lens_gate, else --pass-stance.

Landed 77cb7648..77cb7648 on main
<!-- SECTION:FINAL_SUMMARY:END -->
