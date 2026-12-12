---
id: TASK-93
title: 'Plan M8 in detail: finance frontend'
status: Done
assignee: []
created_date: '2026-12-05T14:02:24Z'
updated_date: '2026-12-06T08:09:27Z'
labels:
  - plan
  - sketch
milestone: m-8
dependencies:
  - TASK-80
references:
  - documentation/design/frontend.md
  - documentation/design/core/README.md
type: task
ordinal: 89000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Design: documentation/design/frontend.md (approved by the user 2026-12-05; decisions F1-F18). Supersedes design/core/artifact-store.md "Reporting: run view" and the parked sketches TASK-23 (live run view) and TASK-65 (glossary in the browser): rewrite both into this milestone's tasks (or archive them and reference them) rather than leaving parallel sketches.

Sketched tasks (detail and re-cut when planning; names provisional):
- M8.1 contracts: lensgraph observer protocol (no-op default, wired into `arun` and `acampaign`, observer errors logged not raised); `alpha_nodes.web` package skeleton with generic/finance split and an import check that generic modules never import finance ones; event models with sequence numbers; `CampaignView`, `CampaignTable`, `CompanyView` (section status ok / not_fetched / failed) models; schema hash + TS type generation; FastAPI + uvicorn dependencies.
- M8.2 events: JSONL sink observer, tolerant reader, Python reducer; invariant test (folded events == index-built `CampaignView` / `RunView`); fresh log on campaign restart; stalled detection (F15).
- M8.3 views: move `RunView` and `build_run_view` (generic parts) into `alpha_nodes.web.views` alongside the lensgraph copy (removed in M8.9); `CampaignView` builder from the index and `CampaignResult`.
- M8.4 finance views: `CompanyView` (run of last decision F13; profile via read-only `query(as_of=snapshot date)` F11; statements pivot with caveats; price/valuation; data provenance; not_fetched derivation from stage_lenses and the plan graph); `CampaignTable` with one declared column list (metric = result field + glossary term).
- M8.5 server + CLI: `alpha-nodes serve|campaign|run` (click), read-only routes (generic and finance routers), SSE streams, glossary snapshot sidecar (F12), lock-tolerant index reads, bundle served at `/`.
- M8.6 app scaffold: `packages/alpha-nodes-ui` (pnpm), carried-over generic code from lensgraph-ui into `src/generic/` (F9) with its tests, lint rule for generic->pages imports, bundle committed into `alpha_nodes` with an up-to-date check; run page at parity with today's run view.
- M8.7 app pages: Home, Campaign (tabs), Company (header + tabs), live store applying events with the TS reducer (tested against the Python fixtures).
- M8.8 glossary in the app: Glossary page (grouped, search, KaTeX, status badge), term links and summary tooltips on metric labels, resolved against the campaign's glossary snapshot.
- M8.9 removal (last, F16): delete `packages/lensgraph-ui`, `lensgraph.view`, report writing and `lensgraph report`, view tests and the Playwright toy e2e; update design/core/README.md (pointer to frontend.md), overview.md D10, CLAUDE.md commands, README.
- M8.10 demo gate: the milestone's demo on a real store (one pre-milestone campaign plus a live one) and a Playwright e2e against a fixture store.

Questions for the user at planning time: which existing campaign is the "pre-milestone" one for the demo; whether the demo's live campaign reuses TASK-80's config.

## How to do this task (coordinator/Opus, not a worker)
1. Re-read the milestone file, documentation/design/frontend.md, design/core/artifact-store.md (Reporting, Campaigns), and the code as it now stands (lensgraph.view, lensgraph-ui, campaign loop, run index).
2. Create this milestone's tasks with `backlog task create` in the format of task-1 to task-9:
   - Description sections: Files, Interfaces (Consumes/Produces with exact signatures), Steps (TDD, with test names and assertions), Out of scope.
   - Single-line ACs, `--dep` edges, the milestone, and labels.
   - The first task is a `contracts` task (shared models, protocols, fixtures).
   - Tasks that run concurrently touch disjoint files.
3. Re-point TASK-15 (Plan M9) at this milestone's final task.
4. Get the human's approval of the new tasks before starting any of them.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Planned M8 in commit 975ce58: created TASK-94 to TASK-107 (M8.1-M8.14), re-pointed TASK-15 at TASK-107, archived TASK-23 and TASK-65 (absorbed), recorded planning decisions F19-F23 in documentation/design/frontend.md. New tasks approved by the user.
<!-- SECTION:FINAL_SUMMARY:END -->
