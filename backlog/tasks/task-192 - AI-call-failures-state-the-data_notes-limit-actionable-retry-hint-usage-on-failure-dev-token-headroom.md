---
id: TASK-192
title: >-
  AI call failures: state the data_notes limit, actionable retry hint, usage on
  failure, dev token headroom
status: To Do
assignee: []
created_date: '2026-12-11T04:28:46Z'
labels: []
dependencies: []
ordinal: 188000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run pilot 1 (campaign-0610b8f7bf94, 2026-12-11): 2 of 54 quality_value calls failed, and lens_gate rejects a failed lens (by design; failures are not memoized, so a rerun retries them).
- WEIR.L: UsageLimitExceeded, total_tokens 51366 > 50000 (dev profile cap, lensgraph/llm.py _caps). A normal call is ~9-10k input tokens; each retry resends the full system prompt and user message, so 3-attempt calls already reach 35-46k (AJB.L 44k, FIE.DE 45k, RSW.L 46k). FGP.L hit the same cap in a later dump run.
- WHA.AS: data_notes had 4 items against max_data_notes=3 three times (first answer and both retries). The limit is only in the JSON schema: _system_prompt's "Answer limits" line (lensgraph/ai.py) states max claims and claim length but not data notes, contrary to design/core/ai-nodes.md. The retry text is pydantic's raw "List should have at most 3 items". This error is about half of all retries in the pilots (research/m7-pilots.md, fundamental-peer-ranks-m7.md, m11-ai-momentum-demo.md).
- A failed call stores no usage or rejections (provenance_extra is built on success only), so these failures cannot be diagnosed afterwards.

User ruling (one task): (1) state the data_notes limit in the Answer limits line; (2) an actionable retry hint for too many data notes (merge or drop to N), like _cite_hint; (3) record attempts, rejections and token usage on a failed call (node failure/error detail); (4) raise the dev profile total-token cap to about 75k so a 3-attempt call fits (model and effort unchanged). The rejection-on-failure rule stays; no truncation or placeholder. Update design/core/ai-nodes.md.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
