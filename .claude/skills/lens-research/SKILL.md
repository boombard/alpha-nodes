---
name: lens-research
description: Research the evidence behind a method alpha-nodes actually implements (a calc field, kernel, lens component, scoring rule or campaign gate, e.g. "12-1 momentum", "price_behaviour trend", "the ROIC pre-gate") by extracting the exact spec from the code, running it through the quant-research skill, and reporting where our implementation departs from the evidence. Saves a research note, upgrades glossary entries to verified, and proposes backlog tasks. Use for "research the method behind X", "is our X well founded?", "verify the glossary entry for X".
---

# lens-research

A project wrapper around the user-level `quant-research` skill. That skill does the
research; this one makes sure the question is about **what our code computes**, and
files the answer where this repo keeps it. Do not copy or edit `quant-research` itself
(it lives in the user's skills repo). If something here would help it generally, print
the proposed change for the user instead.

## 1. Extract the spec as implemented

Pin the target: a glossary term, a lens component, a scoring rule or a gate. Then read,
in this order, and record what each says (with `file:line`):

1. The glossary entry or entries
   (`packages/alpha_nodes/src/alpha_nodes/glossary/<id>.md`): definition, calculation,
   `implemented_by`, `fields`.
2. The kernel (`alpha_nodes.kernels.*`), frame adapter (`alpha_nodes.series`) and calc
   node (`alpha_nodes.nodes.*`) those point to. Window and annualisation constants are
   in `alpha_nodes.conventions`.
3. How it is used: the lens (`alpha_nodes.lenses.*`: thresholds, weights, direction,
   and whether it is absolute or cross-sectional) or the campaign gate config.
4. The policy and its rationale in `documentation/design/finance/lenses.md` (v1 lenses,
   Calculation layers, Universe campaign).
5. For a technical indicator (moving averages, volatility, drawdown, oscillators and the
   like), the TA-Lib reference: `documentation/reference/ta-lib/README.md` indexes
   verbatim per-function docs with formulas, inputs, params and defaults. Note where we
   match TA-Lib and where we deliberately differ (e.g. `ddof`, warm-up, price vs total
   return). The kernel's oracle tests (`packages/alpha_nodes/tests/`) show which
   functions are already checked against it.

Write the spec in the shape quant-research's implementation notes use: the exact signal
definition, price or total-return basis, windows in bars, minimum history, how missing
data and suspect bars are treated, parameters and where their values came from, how the
result is scored (absolute or ranked, thresholds, weights), and rebalance or as-of
cadence. Say "not specified" where the code leaves something open; don't guess.

## 2. Research it

Invoke the `quant-research` skill in two passes, so our method doesn't anchor the
answer. First ask the open question about the problem the method solves ("What is the
evidence-backed way to measure X, and how well does it work?"), without our spec or a
list of candidate methods. Then give it the spec: "How well supported is this exact
method, and are its parameter choices the evidence-backed ones?" (see
`documentation/research/README.md`, Writing a research task). Pass along two pieces of
context:

- **The use case.** By default: a long-only personal account (UK share dealing), liquid
  listed equities across the ~24 countries the broker covers, not only the US; no
  shorting, no leverage, retail costs. This is only a default: if the user names another
  use case, use theirs and record it in the note's header.
- **The method's role.** It screens and assesses candidates in a panel of lenses. It is
  not a stand-alone trading strategy, so also judge it as one input among several.

Keep the general findings apart from the use-case ones. Whether the effect exists, how
robust it is and which definition is standard are general. Anything that holds only for
this use case (e.g. "the premium is mostly in the short leg, so long-only captures
less", cost drag at retail spreads, thin evidence outside the US) is labelled
**use case:** in the note and the gap table, so the note stays useful for other use
cases. Reference-grade sources and TA-Lib (step 1) are the authority on definitions;
the literature is the authority on whether a method works.

For an AI lens, research the criteria its rubric asks the model to weigh (e.g. what the
evidence says about return on capital as a quality measure). The prompt wording is out
of scope.

**Paper requests pause everything.** When quant-research asks for papers (its
papers.md request, or a subagent result marked "waiting on the user for papers"), the
whole lens-research run stops there until the request is resolved. Pass the request on
to the user unchanged, then end your turn. While it is open, do not start or continue
the other pass, do not appraise, compare or write the gap table, and do not write the
note, glossary entries or task proposals: nothing in steps 3-5 runs on partial
evidence. Resume only when the user replies "done" (read the new PDFs as papers.md
says) or "skip" (go on from what you have). Then finish the pass that asked before
moving on. If the later pass wants papers already requested and resolved, don't ask
again; if it needs new ones, the same pause applies.

## 3. Compare the evidence with our implementation

For each aspect of the spec, set what we do against what the evidence supports:

| Aspect | Ours | Evidence | Gap | Severity |
|---|---|---|---|---|

If no tier 1-3 source supports a component as a predictor, say that plainly, rate it
low trust, and keep any reference-grade definition apart from the absence of evidence
that it works. When quant-research cannot check something with free data (e.g. a
stock-level rule), list it under "couldn't check" together with the data a check would
need.

Severity: **wrong** (contradicts the evidence or a standard definition), **weak**
(defensible but not the evidence-backed choice), **unguarded** (a known failure regime
the lens does not flag), or **ok**. Prefix the Gap with **use case:** when it follows
only from the use case, not from the evidence in general. Separate what the sources say
from your own judgement, as quant-research requires.

## 4. File the result

1. **Research note**: `documentation/research/<slug>.md`, following the template in
   `documentation/research/README.md`, plus a row in that README's index. Sources,
   authors and investor names belong here.
2. **Glossary**: for each entry whose definition and conventions the sources confirm,
   set `status: verified`, fill `sources` (one string per source: authors, year, title,
   venue, link), replace the "## Sources" body with those sources plus the research
   note's path, and correct the definition or calculation text if research showed it
   was wrong. Write the note's path as inline code
   (`` `documentation/research/<slug>.md` ``), not a Markdown link: the glossary loader
   rejects links to files outside the glossary. List only sources you could read, at
   least in abstract; one known only from secondary summaries can go in the note, marked
   as such, but cannot be the basis for `verified`. Where our name differs from the
   literature's (e.g. our "12-1" is the "12-2" or "prior 2-12" of other sources), add the
   equivalence to the entry's calculation text or aliases. `verified` means the *definition* is standard and sourced, not that the
   signal works; the tradability verdict stays in the note. Leave an entry as `draft`
   when the sources don't support our definition, and say why in the note.
   **Never put names, papers or years in the "## Prompt note" section**: it goes into AI
   lens prompts, and names prime the model (see design/overview.md and the glossary rules
   in design/core/).
3. **Gaps**: list each `wrong`, `weak` or `unguarded` gap at the end of the note as a
   proposed backlog task (title, what to change, which files). Ask the user before
   creating them as Backlog drafts. Do not change kernels, calc nodes or lenses in this
   skill: behaviour changes go through the normal task workflow (`documentation/workflow.md`).
4. Run `uv run pytest packages/alpha_nodes/tests/test_glossary_finance.py packages/lensgraph/tests/test_glossary.py`
   after touching glossary entries.

## 5. Reply

In chat, keep it short: the verdict, the gap table, the files written and the proposed
tasks. The detail is in the note.
