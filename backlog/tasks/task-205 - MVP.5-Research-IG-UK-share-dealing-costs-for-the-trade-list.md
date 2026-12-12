---
id: TASK-205
title: 'MVP.5 Research: IG UK share-dealing costs for the trade list'
status: Done
assignee: []
created_date: '2026-12-12T05:20:42Z'
updated_date: '2026-12-12T06:05:49Z'
labels:
  - finance
  - research
  - portfolio
milestone: m-16
dependencies: []
ordinal: 199000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16. A research task, not a build. The trade list and the optimiser's cost term need the user's real dealing costs on **IG UK share dealing**; the planning used assumptions (GBP 50,000 account, GBP 5 per trade, 50 bps UK stamp duty on buys, plus spread). Find IG's published numbers on its own website and turn them into a `CostModel` for the MVP config. The account value stays the assumed GBP 50,000 (user ruling 2026-12-12); only costs are researched.

## Questions (open: find what IG publishes, don't assume)
1. What does IG UK share dealing charge per trade on UK shares, and on US shares? Does it depend on trade frequency in the previous month, account type (general account, ISA, SIPP) or a subscription? Which tier fits someone who trades by hand in one monthly batch of about 15 to 30 orders?
2. What FX conversion charge applies to US (and any EUR) trades, and on what is it charged?
3. Are there other per-trade or periodic charges that matter at GBP 50,000 (custody, inactivity, platform fees, PTM levy, US regulatory fees)?
4. Which European venues on our broker list (`reference/brokers.yaml`: XLON, XETR, XAMS, XWBO) have their own commission, and what transaction taxes apply on buys there (UK stamp duty / SDRT, any others)?
5. What spread or execution cost should be assumed per side for large and mid caps on each venue (IG's own statements, or say that none is published and keep the lab's assumption, citing `runs/m9_lab.yaml` costs)?

## Files
- Create: `documentation/research/ig-dealing-costs.md` (header with date checked and URLs; one section per question; a final `CostModel` block in YAML ready to paste under `portfolio.cost` with `source:` naming this note; what is assumed vs published)
- Modify: `documentation/research/README.md` (index row)

No code changes. Use web search and fetch IG's public pages (and gov.uk for stamp duty). Do not sign in anywhere. Do not include any personal details in searches.

## Steps
1. Read the `CostModel` fields in design/finance/portfolio.md (contracts task) or the task list for m-16; read user-manual-trading context in research/signal-lab-gb-costs.md.
2. Research the questions, citing each number with its URL and the date checked.
3. Write the note and the YAML block (`buy_bps`, `sell_bps`, `flat_fee`, `fx_bps` by listing country: GB, DE, NL, AT, US).
4. `uv run pytest` (nothing changed in packages).

## Out of scope
Tax treatment of gains and dividends; account type advice; any broker other than IG; placing trades.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 documentation/research/ig-dealing-costs.md answers each question with IG or gov.uk URLs and dates checked
- [x] #2 The note ends with a CostModel YAML block for GB, DE, NL, AT and US, marking published vs assumed values
- [x] #3 No code changes; research README lists the note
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
Worker: dispatch ctx_898c0e19bc8b, worktree task-205

round 1 sent: 3 findings (head 531708d)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-205 review summary

Worker summary: documentation/research/ig-dealing-costs.md answers the task's questions 1-5 with IG and gov.uk URLs (checked 2026-12-12) and gives a CostModel YAML for GB, DE, NL, AT, US with published vs assumed figures marked; README index row added. Docs only, no code. Findings: commission GBP 0 on UK, US and EU under the default instant-FX setting, but only under a trade-frequency rule (3+ trades the previous month; otherwise GBP 8 UK / GBP 10 US); FX fee 0.7% (one IG page says 0.5%); UK stamp duty 0.5% on buys; PTM levy not reached at <= GBP 5k orders; IG publishes no spreads.

Rounds: 2. Round 1: 3 findings (3-trade tier as a cost risk, frequency rule for UK too, per-side fx reading). Round 2: resolved, NO FINDINGS.

Verdict: ready for human review.

Open points:
1. flat_fee.US is 0.0 (optimistic); worst case GBP 10 per US order (20 bps on GBP 5,000, 100 bps on GBP 1,000) in the first batch and after a month with fewer than 3 US orders. A commented "US: 10.0" sensitivity sits under it. Same frequency risk for UK (GBP 8).
2. CostModel.fx_bps is a single float (TASK-203 contract), so 70 bps per side for every non-GB listing; per-country FX would be a contract change. "Per side" is the note's reading; the contract is silent, so the cost-term code (TASK-214 or the build task) must apply it on buys and sells (140 bps round trip).
3. Spreads kept from runs/m9_lab.yaml (GB 10, US 10, DE 15); NL and AT assumed 15 like DE.
4. DE/NL/AT zero transaction tax is unverified.
5. IG's comparison page could not be fetched; its figures come from a search snippet.

Landed 7e71fed..7e71fed on main
<!-- SECTION:FINAL_SUMMARY:END -->
