---
id: TASK-92
title: 'M7.7i quality_value calibration C: prompt, stance rule and flag thresholds'
status: Done
assignee: []
created_date: '2026-12-05T13:41:47Z'
updated_date: '2026-12-05T14:25:48Z'
labels:
  - finance
milestone: m-6
dependencies:
  - TASK-90
  - TASK-91
references:
  - documentation/design/finance/lenses.md
type: bug
ordinal: 92000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Prompt-side calibration of `quality_value`, after TASK-90 (valuation inputs) and TASK-91 (data notes, guard-rail, framework thin_history) have landed. A review of pilot 2 (campaign-6ef3418984ef, 43 candidates) found the following.

- **Stance.** It is only loosely tied to the claims: three positive and two negative claims gave 0 for some candidates and -1 for others. Valuation seems to dominate.
- **Computed numbers.** The model computes new numbers despite the "never compute new numbers" rule ("net debt about 3.4x net income": BOSS, SBMO, BOWL, LUCE, TATE, ITH). DGE also mislabels FCF conversion as an owner-earnings ratio.
- **Principles that prime a direction.** Principle 2 ("little or no debt") makes leverage a near-automatic -1 for telcos, utilities and airlines (KPN, BT, LHA, DGE). Principle 7 ("Buy only at a clear discount") and "+2 = strong buy at this price" make price the dominant criterion.
- **Template line 17** still ends "and say so", which the model turns into data-limit claims.
- **Flags are inconsistent.** `high_leverage` covers both 1.78x and 49x debt to equity, and ITH's dilution (1.01bn to 1.65bn shares) wasn't flagged.
- **Cite rule and inputs.** The cite rule says never to add a `.field` suffix, yet 52 claims cite fields such as `valuation.price_to_value`. The "Interpret the numbers" bullet omits `capital_returns` and `annual_fundamentals`.

Project rules: no investor or source names in lens prompts except the separately named persona variant, and definitions live in the central glossary.

## Approach
1. **Stance rule.** In both templates, quality (returns, consistency, cash conversion, balance-sheet resilience) sets the stance. Valuation moves it by at most one step, and only when price_to_value is available. A value range above 1x is a no-growth floor, so being above it alone is at most a one-step adjustment. Rewrite the stance scale's "+2 = strong buy at this price" to match.
2. **No computed numbers.** Make the rule explicit: a claim quotes evidence values only. Extend TASK-91's guard-rail with a narrow lens-specific pattern for "about N times" / "Nx" comparisons that aren't in the evidence, if it can be done without false positives. Otherwise prompt only, and say so in the summary.
3. **Soften the principles.** Judge leverage against interest cover and the business's stability, not "little or no debt". Rephrase the discount principle to match the stance rule. Remove "say so" and anything else that invites a data-limit claim; point to `data_notes` instead.
4. **Flag triggers.** Give each flag code an explicit trigger in the template, e.g. `high_leverage`: D/E above 2 or interest cover below 3; `dilution`: diluted shares up more than 10% over the window; `inconsistent_earnings`: a loss year or net income CV above 0.5. Propose the thresholds in your summary as rulings. Remove `thin_history` from the template's flag list (TASK-91 makes it a framework flag).
5. **Cite rule and inputs.** Check how field-level cites are actually validated. Either allow `.field` cites in CITE_RULE's wording, or stop rendering per-field headings, whichever matches the validator. List every input in "Interpret the numbers".
6. **Glossary.** Move any new definitions (value range as a floor, owner earnings) into the glossary, not the template.

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/prompts/quality_value.md.j2`, `packages/alpha_nodes/src/alpha_nodes/prompts/quality_value_buffett_persona.md.j2`, `packages/alpha_nodes/src/alpha_nodes/lenses/quality_value.py`, `packages/alpha_nodes/src/alpha_nodes/glossary/` (entries touched), `packages/lensgraph/src/lensgraph/ai.py` (CITE_RULE wording only, if step 5 needs it), `documentation/design/finance/lenses.md`
- Tests: `packages/alpha_nodes/tests/test_quality_value_lens.py`, `packages/alpha_nodes/tests/test_glossary_finance.py`, `packages/lensgraph/tests/test_ai_lens.py` (only for a CITE_RULE change)

## Steps
- [ ] Failing tests first: the rendered prompts (default and persona) contain the stance rule and each flag trigger and no "say so"; the flag list has no thin_history; the input list matches the lens inputs; the computed-number guard-rail cases if implemented; glossary entries resolve.
- [ ] Implement; update design/finance/lenses.md.
- [ ] No live calls. The TASK-80 pilot rerun is the live check.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `fix(alpha_nodes): quality_value prompt, stance rule and flag triggers (TASK-92)`.

Out of scope: valuation maths (TASK-90), the generic guard-rail and data notes (TASK-91).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The quality_value templates (default and persona) state the stance rule: quality leads and valuation moves the stance by at most one step
- [x] #2 Claims may not contain computed ratios or comparisons that are not in the evidence; the prompt says so, and the guard-rail rejects obvious cases
- [x] #3 Leverage and discount principles are softened (judged against interest cover and the sector, and the value range is described as a floor) and no line invites a data-limit claim
- [x] #4 Each flag code has a stated numeric or explicit trigger in the template; the cite rule and the input list match the rendered context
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
Worker: dispatch ctx_8698b8389df2, worktree task-92

round 1 sent: 4 findings (separate computed-number hook, dilution on share_count_cagr, stance rule thresholds, guard tests)

round 2 reviewed: 0 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: both quality_value templates (default and persona) state the stance rule. Quality (returns, earnings consistency, cash conversion, balance-sheet resilience) sets the stance; price_to_value then moves it by at most one step (below about 0.7 adds one, above 2 removes one, otherwise none; no adjustment when it is null), and the value range is described as a no-growth floor (also in the glossary). The leverage and discount principles are softened, and no line invites a data-limit claim (data limits go to data_notes). Each flag has an explicit trigger: high_leverage D/E > 2 or interest cover < 3; dilution share_count_cagr > 3%/yr; inconsistent_earnings loss_years >= 1 or net_income_cv > 0.5; stretched_valuation price_to_value > 2; accounting_concern fcf_conversion < 0.5 with positive earnings or contradictory figures. thin_history is gone from the template list. A generic AINode.computed_number_patterns hook (in the memo salt) rejects computed multiples ("about 3.4 times net income") with its own retry message; quoted values such as "interest cover 9.2x" pass, and a hedged quote ("nearly 9.2x") is rejected on purpose. CITE_RULE allows real per-field headings and rejects invented suffixes. The input list matches the lens inputs. design/finance/lenses.md updated; toy-run.json regenerated. Commits main..HEAD: 977d802 plus a round 1 fix. pytest 1703 passed; ruff and pyright clean.

Rounds: 2. Verdict: approved. Round 1 fixed: a separate computed-number hook (it had reused the data-limit hook, which told the model to move computed numbers to data_notes), the dilution trigger on a rendered field, a self-contradicting stance rule now tied to price_to_value levels, and guard-rail tests for quoted values. Accepted rulings: the flag thresholds above, the CITE_RULE rewording, renamed principle headings, and the persona no longer defining owner earnings inline.

Open points: the live effect of TASK-89 to TASK-92 is measured by the TASK-80 pilot rerun. Before it, renormalise the stored profiles to v5 (TASK-91).

Landed 9803abf..9803abf on main
<!-- SECTION:FINAL_SUMMARY:END -->
