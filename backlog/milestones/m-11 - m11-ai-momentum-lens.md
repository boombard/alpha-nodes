---
id: m-11
title: "M11 AI momentum lens"
---

## Description

Sketch (2026-12-08). An AI lens that judges price-based return signals in context, reading only calc outputs: peer percentiles from M10, market state (index trend, recent momentum-crash conditions), market and region. Its principles are distilled from documentation/research/ (neutral wording, no names; see the prompt-neutrality rule). Inputs are blinded (no company name, ticker or dates) so the model cannot recall what happened next. Includes the repeatability check of TASK-17. The M10 deterministic lens stays as its baseline.

**Needs a user ruling first:** backtesting a blinded AI lens is a narrow exception to D9 (AI backtesting out of scope); without it, M12 can only compare the two lenses on current runs.

**Demo gate:** AI and baseline momentum stances side by side on the same candidates, with the AI lens's claims citing the percentile and market-state fields.
