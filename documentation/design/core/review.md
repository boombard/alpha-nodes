# Assessment brief and post-panel review

The run-level `AssessmentBrief`, why lenses never see it, and the post-panel `DossierReviewer` that judges fit to the brief and can demote but never promote.

## Assessment brief and post-panel review

- **Assessment brief.** A run-level `AssessmentBrief` states what the assessment is for: purpose,
  horizon, priorities, out-of-scope. It is stated as facts, not a persona ("you are advising...").
  The core model is generic; domains supply fields or templates.
  ```yaml
  brief:
    purpose: "Screen listed equities for a long-only private portfolio"
    horizon: "3–5 years"
    priorities: ["capital preservation", "balance-sheet resilience", "avoid heavy dilution"]
    out_of_scope: ["short-term trading signals", "tax considerations"]
  ```
- **Lenses never see the brief.** Panel lenses assess the *candidate*; the brief judges *fit*.
  This keeps lenses independent evidence (no shared nudge moving every AI lens together) and
  makes panel verdicts reusable across briefs. If a priority needs measuring (e.g. dilution),
  add a component to a deterministic lens rather than putting the brief in a prompt.
- **Where the brief applies**, cheapest first: campaign population filters and strata;
  the acceptance policy (floors, veto rules); and the post-panel reviewer, for fit judgements
  that need reading rather than arithmetic.
- **Post-panel reviewer (`DossierReviewer`).** A separate tier, not a `LensNode` and never in a
  panel. It is a `consumes_verdicts` node that reads the finished dossier plus the brief (and
  optional macro context).
  - Output is a `DossierReview`: a narrative summary, fit to the brief, gaps ("what evidence
    would change this"), and flags from a closed list (e.g. `brief_conflict`). It has **no stance
    and no score**, and every statement cites verdict claims, flags or context ids under the
    same citation guard rail.
  - **It can demote, never promote.** It never changes `overall_stance`. Its flags act only
    through explicit acceptance rules, which the dossier records when they fire
    ([campaigns.md](campaigns.md), Acceptance).
  - Anchoring risk: a reviewer shown the lens stances tends to echo them. For a summary that's
    fine; any independent fit judgement should be given the evidence and claims, not the stances.
  - Node name `review` (`Panel.reviewer` names the registered class; `panel_registry` wires it
    to the aggregator, and `Panel.targets()` adds it to the run targets). Citable ids:
    `verdict.<lens>`, `verdict.<lens>.claim[<i>]` (0-based), `flag.<lens>.<code>` and the evidence ids
    `<input>.<field>` (below). Guard
    rails: unknown cites, flag codes outside the closed list, priorities outside the brief's,
    and any `fit` when there is no brief are retried, then the node fails (no fallback). The
    brief goes in the system prompt, the dossier in the user message; `show_stances=False`
    leaves stances out of the rendered dossier.
  - Citation rule: `DossierReviewer._system_prompt` appends the shared `REVIEW_CITE_RULE` to every
    reviewer prompt (the review-side counterpart of the AI lenses' `CITE_RULE`). It says to cite
    ids without the heading's brackets, keep the literal brackets of the claim index, copy ids
    exactly as listed and never invent sub-ids. Templates must not restate it.
  - **Evidence nodes.** `Panel.reviewer_evidence` (campaigns: `review.evidence`, checked
    at setup against the registry, `ParamsError` for an unknown name) lists nodes the reviewer reads
    directly, next to the dossier. `panel_registry` wires each as an *optional* input of `review`
    (kwarg = node name), so a failed evidence node leaves the review running and shows as
    `NOT AVAILABLE`, not citable. Evidence is rendered by the lens renderer (`render_context`,
    with the bound units) and cited as `<input>.<field>` under the same guard rail: `review_citables`
    is the dossier ids plus `citable_ids` of the available evidence. Why: a priority such as dilution
    is answered by a calc number that otherwise reaches the reviewer only if an AI lens happens to
    write a claim about it. The reviewer still has no stance or score and cannot promote.
  - **Data dictionary for evidence.** A reviewer with a `glossary` directory gets the same data
    dictionary as an AI lens for the evidence fields (`glossary.bind_dictionary`, shared with
    `AINode`), appended after the cite rule; an evidence field without an entry fails plan build.
  - Its memo key is the dossier hash plus the brief hash, the evidence input hashes (so a changed
    evidence value reruns only the review) and the rendered-prompt, dictionary and unit fingerprint.
    Dossiers carry no `run_id`, so reviews rerun only when one of these changes.
- **Caching:** anything the brief is rendered into must include the brief's hash in its memo key
  and provenance. A template-only prompt hash would serve stale results under a new brief.
