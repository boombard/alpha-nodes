# `lensgraph`: the core library

This document was split; see [core/README.md](core/README.md).

| Old section | Now in |
|---|---|
| Intro, Vocabulary, Pydantic-first | core/README.md |
| Nodes, Contracts, Graph, Execution (Observer hook), Failure semantics, Memoization | core/nodes.md |
| Verdicts and dossiers (Critical inputs and minimum coverage, Coverage, Lens weight, aggregation), Deterministic lenses | core/verdicts.md |
| Possible future: fuzzy rule bases | ../research/fuzzy-rule-bases.md |
| AI nodes (guard rails) incl. Data notes, Context assembly, Rendering, Prompt dump; Model profiles incl. Output caps, Credentials | core/ai-nodes.md |
| Glossary (Entry file, Claims, Data dictionary in AI prompts), Units | core/glossary-units.md |
| Run configuration (wiring, fetch nodes) | core/run-config.md |
| Run configuration: CLI (run, sources, store root, .env, exit codes) | ../operations.md, CLI reference |
| Source store (TTL semantics, Circuit breakers, Read-only open) | core/source-store.md |
| Artifact store and run index, Reporting: run view (LineChart) | core/artifact-store.md |
| Assessment brief and post-panel review (Evidence nodes) | core/review.md |
| Campaigns (spec, Loop, Output and CLI, acceptance rule) | core/campaigns.md |
| Campaign CLI flags and printed lines | ../operations.md, CLI reference |
