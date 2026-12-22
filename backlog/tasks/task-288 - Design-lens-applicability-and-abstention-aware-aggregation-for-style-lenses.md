---
id: TASK-288
title: 'Design: lens applicability and abstention-aware aggregation for style lenses'
status: To Do
assignee: []
created_date: '2026-12-19T10:03:42Z'
updated_date: '2026-12-22T02:14:27Z'
labels:
  - plan
  - design
  - deferred
milestone: m-18
dependencies: []
priority: low
ordinal: 273000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
From the 2026-12-19 discussion with the user (coordinator session on TASK-272) on adding style lenses (for example growth or income) later. Plan this in detail before any build task. It changes core aggregation rules in `lensgraph` (generic) and their finance use.

## Problem

The panel averages lens stances (`direction = sum(w_i * stance_i) / sum(w_i)`, design/core/verdicts.md, Aggregation). Opposing-style lenses (growth against value) disagree by construction. So averaging pulls good growth or good value names toward 0 and under an acceptance floor: a soft "every lens must like it" rule. Related effects:

- `W_max` counts every panel lens, so a lens that rightly does not apply (an income lens on a non-payer) still lowers the evidence share.
- The acceptance floors were tuned for the current two-lens panel.
- `lens_disagreement` (design/core/review.md) would fire routinely between lenses that are meant to disagree, and stop meaning anything.

## Direction agreed in discussion (to be designed, not yet decided)

- **Style mixing stays numeric.** Styles enter `signal_scores` as signals with measured ICs. Lenses never feed scores.
- **Lenses check a style rather than vote on it.** A style lens checks whether the reason its style favours a name is real (durable growth, covered dividend), and can veto.
- **Applicability is a deterministic predicate in config, on calc fields.** It is never decided by the lens or an AI, and never depends on another lens's verdict. The preferred form ties it to the style's own signal (for example "growth signal in the top third within sector"). The dossier records the predicate, the values and the result.
- **Two kinds of abstention.**
  - *Not applicable:* the lens drops out of `W_max`, with no penalty.
  - *Abstained on thin data:* the lens stays in `W_max` and is penalised, as now.
- **Things to settle:**
  - comparability of `direction` across candidates checked by different lens sets (a floor on the number of applicable lenses delivered?);
  - threshold cliffs;
  - pre-registering and lab-measuring the predicates' thresholds;
  - `evidence_gap` semantics;
  - excluding expected opposing-style pairs from `lens_disagreement`.
- **The reviewer** gains a role interpreting disagreement (what a growth +2 against value -1 split means). It does not blend: no stance, demote only, and style preference expressed through the brief's priorities.

Design output: an update to design/core/verdicts.md, design/core/review.md and design/finance/lenses.md, plus build tasks with Files and Steps for the user to approve. Keep the hard rules: `lensgraph` stays generic; AI never produces numbers used in scoring; lenses never depend on other lenses' verdicts.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Design docs updated: applicability predicate, W_max over applicable lenses, two kinds of abstention, lens_disagreement for opposing styles
- [ ] #2 Build tasks with Files and Steps proposed for user approval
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
2026-12-21, numbers from TASK-287 (documentation/research/blend-gate-diagnostics.md, section 3 and follow-up 2) for this design. In campaign-63cadca9b6cd, 88 of 532 drawn names (17 %) had no earnings-yield rank, and 65 of them are not in the fundamentals distribution at all. The draw treats them as a neutral 0 on the ROIC and earnings-yield legs. `quality_value` then abstains on 62 of them, and the gate's `reject_abstained: true` drops them: 2 of 88 pass. So abstention on missing data acts as a hard reject, and the live book is limited to names with fundamentals. The design should say whether an abstaining lens rejects, is ignored, or lowers the evidence share (the evidence floor's `min_evidence_share` 0.45 already rejected AMC.L when `momentum_context` gave no stance).

2026-12-22 (user): deferred. The abstention question is split out to TASK-291. Resume the style-lens parts (applicability predicate, W_max over applicable lenses, opposing-style lens_disagreement, reviewer role) once a growth or income signal has a measured IC.
<!-- SECTION:NOTES:END -->
