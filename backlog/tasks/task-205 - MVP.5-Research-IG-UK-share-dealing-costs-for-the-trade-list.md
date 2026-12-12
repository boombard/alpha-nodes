---
id: TASK-205
title: 'MVP.5 Research: IG UK share-dealing costs for the trade list'
status: In Progress
assignee: []
created_date: '2026-12-12T05:20:42Z'
updated_date: '2026-12-12T05:56:51Z'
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
- [ ] #1 documentation/research/ig-dealing-costs.md answers each question with IG or gov.uk URLs and dates checked
- [ ] #2 The note ends with a CostModel YAML block for GB, DE, NL, AT and US, marking published vs assumed values
- [ ] #3 No code changes; research README lists the note
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_898c0e19bc8b, worktree task-205

round 1 sent: 3 findings (head 531708d)
<!-- SECTION:NOTES:END -->
