---
id: TASK-191
title: Peer distribution memos must change when source facts are renormalised
status: In Review
assignee: []
created_date: '2026-12-11T04:27:19Z'
updated_date: '2026-12-11T05:54:31Z'
labels:
  - peer-ranking
dependencies: []
priority: high
type: bug
ordinal: 187000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run (2026-12-11): fundamental_peer_distribution was computed at 03:22; the fundamentals were renormalised (TASK-187, normaliser v2, revenue fallback) at 03:57; the campaign at 04:05 hit the same-day memo and ranked against the pre-fix facts, so op_margin_mean/min, capex_to_revenue_mean and revenue_cagr_3y had no rank for every candidate ("Industrials@Europe has 9 peers"). The memo salt (nodes/fundamental_peers.py memo_salt) holds the date, offline flag, screen and params only. A forced --invalidate fundamental_peer_distribution fixed it (116 peers).

Task: make shared distribution memos (fundamental_peer_distribution and peer_distribution) change when the underlying source facts are rebuilt or expired; keep lensgraph generic (the core exposes a store revision token; the finance node chooses the datasets). Document in design/core/nodes.md, Memoization.

Design: design/core/nodes.md (Memoization), design/core/source-store.md (renormalise, expire, the log tables), design/finance/lenses.md (Peer ranking: "Memoization and cost"; Fundamental peer ranking).

## Decisions taken in planning (coordinator)

- The token covers **store maintenance**, not every fetch: per dataset, the `seq` of the latest `renormalisations` row and of the latest `expirations` row (any provider). Renormalise (with or without `--retract`) and expire are exactly the operations that change facts behind a same-day memo; routine same-day fetches are already covered by the daily date key, and keying on every new fact version would recompute the distribution after each batch's candidate fetches (and on every intraday price bar).
- Normaliser versions are not in the token: a bumped version without a renormalise leaves the facts unchanged, and the renormalise that applies it is logged.
- The node names the datasets it reads: `fundamental_peer_distribution` → `fundamentals`, `prices`, `profile`; `peer_distribution` → `prices` (check `run` and its helpers for others, e.g. `listings` through the screen snapshot, and include every dataset either node reads).

## Files

- Modify: `packages/lensgraph/src/lensgraph/sources/base.py` (`SourceStore.revision` in the protocol)
- Modify: `packages/lensgraph/src/lensgraph/sources/duckdb_store.py` (implement it, read-only stores included; delegate in any wrapper store class in the file)
- Modify: `packages/alpha_nodes/src/alpha_nodes/nodes/fundamental_peers.py`, `packages/alpha_nodes/src/alpha_nodes/nodes/peers.py` (memo salts add `"store_revision"`)
- Test: `packages/lensgraph/tests/test_source_store.py`, `packages/lensgraph/tests/test_source_store_read_only.py` (if the read-only path needs a case), `packages/alpha_nodes/tests/test_fundamental_peers.py`, `packages/alpha_nodes/tests/test_peer_distribution.py`; test fakes implementing `SourceStore` only if they break (report which)
- Modify docs: `documentation/design/core/nodes.md` (Memoization bullet), `documentation/design/core/source-store.md` (the `revision` read), `documentation/design/finance/lenses.md` (Peer ranking "Memoization and cost" bullet only; mention in Fundamental peer ranking only if it restates the salt), `documentation/operations.md` (renormalise/expire section: shared peer memos now follow automatically; drop any advice to `--invalidate` them after a renormalise)

Not in Files: `lensgraph/ai.py`, `llm.py`, executor, `cost.py` (TASK-192); `lensgraph/review.py`, `campaign/*` (TASK-193); lenses.md Post-panel reviewer section (TASK-193 edits it; touch only the Peer ranking sections).

## Interfaces

```python
# lensgraph/sources/base.py, SourceStore protocol
def revision(self, datasets: Sequence[str]) -> str:
    """Token that changes whenever stored facts of `datasets` were rebuilt or expired.

    Built from the latest renormalise and expire log rows per dataset; the same before and
    after ordinary fetches. Used in shared nodes' memo salts (design/core/nodes.md, Memoization).
    """
```
Deterministic (a JSON string or `content_hash` of `{dataset: [renormalise_seq|None, expire_seq|None]}`, datasets sorted); an unknown dataset name raises `KeyError`/`ValueError` like other reads, so a typo cannot silently freeze the key.

Memo salts gain `"store_revision": store.revision(<the node's datasets>)` next to `date` and `offline`; with no store in `services` the salt is unchanged from today's behaviour (no `sources` service means no reads anyway).

## Steps

1. Read nodes.md (Memoization), source-store.md, both nodes' `memo_salt` and `run`, and `renormalise`/`expire` and their log tables in `duckdb_store.py`.
2. Tests first:
   - lensgraph: `revision` is stable across `ensure`/fetch of new rows; changes after `renormalise(dataset, provider)` (also when it writes 0 rows, which is acceptable: one recompute), after `renormalise(..., retract=True)` and after `expire`; changes only for the dataset touched (a renormalise of `fundamentals` leaves `revision(["prices"])` equal); works on a read-only store.
   - finance: `memo_salt` of `fundamental_peer_distribution` differs before and after a renormalise of `fundamentals` on the same store and date; same for `peer_distribution` after a renormalise of `prices`; the salt is unchanged by an ordinary fetch.
   - A regression test in the shape of the incident: run the node (memoized) → renormalise → run again in the same "day" (fixed store clock) → the second run is not a cache hit.
3. Implement, with docstrings citing design/core/nodes.md, Memoization.
4. Docs per Files.
5. Full run (`uv run pytest -m ""`; this touches stores and memo keys, so the full run is required), ruff, pyright. No live run and no main-store operation needed.

## Out of scope

Keying memos on every fact write; other memoized nodes (none of the candidate-scope nodes need it: they take fetch-node outputs by content hash); renormalising the main store; Postgres (M14) beyond keeping the SQL portable.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 SourceStore.revision(datasets) is stable across ordinary fetches and changes after renormalise (with and without retract) and expire, per dataset, on read-write and read-only stores (tests)
- [ ] #2 fundamental_peer_distribution and peer_distribution memo salts include the revision of every dataset they read (tests)
- [ ] #3 Regression: memoized peer node, renormalise, same-day rerun is not a cache hit (test)
- [ ] #4 design/core/nodes.md (Memoization), source-store.md, lenses.md (peer memo bullet) and operations.md updated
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
Planned 2026-12-11 (coordinator). Wave: 193, 191, 192 in parallel (WIP cap 3; disjoint code files); 190 after 192 (both edit lensgraph/ai.py). Doc overlap: design/finance/lenses.md is edited by 191 (Peer ranking), 193 (Post-panel reviewer), 190 (Fundamental peer ranking, Lens use): disjoint sections, rebased at converge. Landing: 193 and 191 before pilot 2 (193 gates it; budget cap stays $0.20); 192 and 190 converge after pilot 2, since both invalidate every cached AI lens verdict.

Worker: dispatch ctx_7bb2e4bae3fb, worktree task-191

round 2 sent (user ruling: include listings and fx), squashed head faf331e
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-191 review summary

Worker summary: SourceStore.revision(datasets) added to the lensgraph protocol and DuckDBSourceStore. It returns a deterministic JSON token (sorted keys) of the max renormalise/expire log seq per dataset, and raises on an unknown dataset. The finance helper memo_salt_facts() adds store_revision to the memo salts of fundamental_peer_distribution (fundamentals, prices, profile) and peer_distribution (prices). Without a sources service the key is omitted, so the salt is byte-identical to before. Docs: nodes.md (Memoization), source-store.md, lenses.md (peer memo bullets), operations.md (shared peer memos now follow renormalise/expire; there was no --invalidate advice to drop).

Checks: pytest -m '' 2594 passed; ruff clean; pyright 0 errors.
Rounds: 2.
- Round 1: NO FINDINGS (generic core kept, deterministic token, unknown-dataset contract per Interfaces).
- Round 2 (user ruling): the salts also cover the screen snapshot's datasets through a shared SCREEN_DATASETS constant. fundamental_peer_distribution covers fundamentals, prices, listings, fx and profile; peer_distribution covers prices, listings, fx and profile. Tests: listings/fx renormalise and listings expire on a real store. NO FINDINGS. The reviewer confirmed that 'unknown dataset' means a dataset not registered in the store, not an empty one, so fresh stores don't crash. Every production run config that uses peer nodes registers these datasets.

Open points (rulings to check):
- The real-store regression fixture was fixed to hold every feed dataset; the worker chose that over filtering to the datasets a store knows. Any future real-store peer test must register them too.
- runs/debug_review.yaml uses fundamental_peer_distribution without a listings provider. That run already failed before this change (the screen snapshot reads listings); it now fails earlier, at salt time. The config needs a separate fix. It is in TASK-193's Files.
- fx is date-axis, so expire on it raises; the fx expire case is not tested.
- The token uses json.dumps, not content_hash, to keep a hashing import out of the store.
- The tests were written first but not run red before the implementation.
<!-- SECTION:FINAL_SUMMARY:END -->
