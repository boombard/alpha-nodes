---
id: TASK-287
title: >-
  Blend diagnostics: does the quality_value gate or the evidence floor undo the
  value-momentum blend?
status: In Progress
assignee: []
created_date: '2026-12-19T10:03:41Z'
updated_date: '2026-12-20T02:42:20Z'
labels:
  - research
  - quality_value
milestone: m-18
dependencies: []
priority: medium
ordinal: 272000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
From the 2026-12-19 discussion with the user on blending anti-correlated signals (coordinator session on TASK-272).

`signal_scores` blends `mom_12_1`, `roic_pretax_mean` and `earnings_yield` (plus `season_1y` in GB) by IC weight. That is a soft blend, which suits anti-correlated signals. Two parts of the pipeline may undo it:

- **The hard gate.** `quality_value` rejects at stance <= 1 (runs/mvp_live.yaml). If that lens marks expensive, high-momentum names down, the gate acts as an AND filter ("strong momentum and not expensive"), the intersection problem the blend avoids.
- **The averaging panel.** The acceptance floor (`evidence_floor`, `min_direction` 0.3) averages the `momentum_context` and `quality_value` stances. When two lenses lean in opposite directions, the average falls toward 0, which acts the same way.

A third question: the live blend uses `weighting: ic`, which treats the signals as close to uncorrelated (design/finance/portfolio.md, `blend_coefficients`). TASK-272 found value correlates with momentum at about -0.2 to -0.6 and with profitability at about -0.6 (factor level). How correlated our own ranks are on the live cross-section has not been measured.

Measure all three from stored campaigns. No code change and no LLM calls: read the stored dossiers and `signal_scores` outputs.

## Files

- Create: `documentation/research/blend-gate-diagnostics.md` (run log: campaigns used, method, tables, findings, proposed follow-ups)
- Modify: `documentation/research/README.md` (index row)

A throwaway analysis script may live outside the repo. Embed the code in the note, as value-signals.md does.

## Steps

1. Read design/finance/portfolio.md (Signal scores, `blend_coefficients`, `ridge_coefficients`), design/core/verdicts.md (Aggregation), design/finance/lenses.md (`quality_value`, `momentum_context`), research/quality-value-claims-audit.md (Gate distillation) and research/value-signals.md (sections 3.3 and 3.7).
2. Pick the stored live campaigns with the most evaluated candidates (`uv run alpha-nodes` list commands, or the store; operations.md).
3. **Gate.** For candidates that reached stage 2, tabulate the `quality_value` gate pass rate by `mom_12_1` peer-rank quintile and by `earnings_yield` rank quintile. Test whether high momentum with low earnings yield is rejected more often than the rest. Give counts, not only rates.
4. **Floor.** For candidates that passed the gate, tabulate how often `min_direction` rejects by sign pattern of the two lens stances, and how far apart the two stances sit.
5. **Correlations.** On the latest campaign's `signal_scores` cross-section, give the Spearman correlation matrix of the signal ranks per market. Also give how much the top 20 by the blended score overlaps the top 20 of each single signal.
6. Write the note: findings, whether the gate or the floor undoes the blend, and proposed follow-ups (for example a correlation-aware live blend using `ridge_coefficients`, or a change to the gate or floor), for the user to approve. Add the README index row.
7. `uv run pytest` (nothing in packages changes).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Gate pass rates by momentum and earnings-yield rank quintile, with counts
- [ ] #2 Floor rejections by lens stance sign pattern
- [ ] #3 Spearman rank correlations of the live signals per market, and top-20 overlap of the blend against each signal
- [ ] #4 Follow-ups proposed; no code or config changed
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_f7df3219e89f, worktree task-287

round 1 sent: 5 findings

round 2 sent: 2 findings
<!-- SECTION:NOTES:END -->
