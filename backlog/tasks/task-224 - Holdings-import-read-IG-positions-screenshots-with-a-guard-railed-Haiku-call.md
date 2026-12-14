---
id: TASK-224
title: 'Holdings import: read IG positions screenshots with a guard-railed Haiku call'
status: Done
assignee: []
created_date: '2026-12-13T03:57:17Z'
updated_date: '2026-12-14T01:22:22Z'
labels:
  - portfolio
  - ai
milestone: m-17
dependencies:
  - TASK-221
ordinal: 217000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Follow-up to TASK-219 (user, 2026-12-13). Typing the holdings YAML each month is the slow part of the routine. IG UK share dealing has no CSV export of positions, so read them from screenshots of the IG positions screen with one guard-railed Haiku call. Matching the names to symbols, cross-checking against prices and saving the file are deterministic, and the user confirms before anything is sized. CLI first. The app drop zone is TASK-225 and TASK-222.

## Decisions
- **Where the AI's numbers go.** The model only transcribes what the screen shows (shares and values). These numbers size trades but never scores, and the user confirms every row, so the AI-numbers rule (overview.md) is kept: nothing the model reads reaches the ticket unreviewed.
- **The call.** `lensgraph.ai.call_structured` gains optional image input: `images: Sequence[tuple[bytes, str]] = ()` (bytes, media type), sent as pydantic-ai `BinaryContent` after the text message. It is generic; no finance concepts go into lensgraph. Profile `dev` (Haiku 5.5, the default); usage limits and rejection recording as for every call. One call per import, with all screenshots in it (a long positions list can need 2 or 3 screens).
- **Output schema** (`ScreenshotPositions`): `positions: list[ScreenPosition]` with `name_shown: str`, `quantity: float`, `value: float | None`, `currency: str | None`, `row_text: str` (the row as printed, the call's citation), plus `cash: float | None`, `account_value: float | None`, `cash_currency: str | None`. The validator rejects (ModelRetry, naming the field) quantity <= 0, a duplicate `name_shown`, and an empty `row_text` or one that does not contain the quantity as written. No fallback: exhausted retries fail the import with the last rejection.
- **Prompt.** A template file next to the module: transcribe exactly, never compute or infer, omit a row that is cut off rather than guess it, and quote each row. No investor or source names (prompt-neutrality memory).
- **Matching, deterministic.** Each `name_shown` goes to a symbol by, in order: (1) the alias file, (2) an exact match after normalising (casefold, punctuation removed, trailing legal suffixes dropped: plc, inc, corp, corporation, ltd, ag, se, nv, sa, co, group, class A/B), against the names of the campaign's screen members (campaign snapshot `name` attr) and the symbols in the previous holdings file. A name with zero or several candidates is `unmatched`, never guessed. Alias file: `holdings_aliases.yaml` (`name_shown: symbol`) next to the holdings file. A confirmed manual mapping is appended to it, so each IG name is mapped once.
- **Cross-check.** For a matched row with a `value`: quantity x latest close (in the value's currency, fx as the build does) against `value`. A gap over `value_tolerance` (default 5 %, since IG values are live and closes are not) flags the row `value_mismatch`. A row with no quote is flagged `no_quote`.
- **Confirmation.** `HoldingsDraft` (rows with status `ok`, `unmatched`, `value_mismatch` or `no_quote`, plus cash and account value) is shown as a table. In the CLI: unmatched rows prompt for a symbol (or `skip`), then a final y/N. Nothing is written without a yes. A non-interactive `--yes` is refused while any row is not `ok`.
- **Saved.** The confirmed holdings YAML (the existing `load_holdings` format) is written to `--out`, default the config's `holdings:` path. A provenance JSON `<store>/holdings/<UTC time>.json` holds the draft, the confirmed rows, the image SHA-256s (not the images), model, tokens and rejections. A confirmed `account_value` (else cash + holdings value at the closes) is printed for `alpha-nodes orders --account-value`.

## Interfaces
- Modify `lensgraph.ai.call_structured(..., images: Sequence[tuple[bytes, str]] = ())`.
- Produce in `alpha_nodes.portfolio.holdings_import`: `ScreenPosition`, `ScreenshotPositions`, `DraftRow`, `HoldingsDraft` (pydantic); `async read_positions(images, *, registry, profile="dev") -> tuple[ScreenshotPositions, dict]`; `match_positions(screen: ScreenshotPositions, names: Mapping[str, str], previous: Sequence[Holding], aliases: Mapping[str, str]) -> HoldingsDraft`; `cross_check(draft, quotes: Mapping[str, Quote], tolerance: float) -> HoldingsDraft`; `confirm(draft, edits: Mapping[str, str | None]) -> list[Holding]`; `save_import(...)`.
- CLI: `alpha-nodes holdings import IMAGE... --config CONFIG --campaign ID [--out PATH] [--profile dev] [--store PATH] [--offline] [--yes]`. Credentials are checked up front as `run` and `campaign` do (`require_credentials`).
- Consumes: the build's quote helper as generalised in TASK-221 (`as_of` = today), the campaign snapshot names, `load_holdings`, `read_holdings`.

## Files
- Modify: `packages/lensgraph/src/lensgraph/ai.py`, `packages/lensgraph/tests/test_ai.py` (or the existing ai test file)
- Create: `packages/alpha_nodes/src/alpha_nodes/portfolio/holdings_import.py`, `packages/alpha_nodes/src/alpha_nodes/portfolio/prompts/holdings_screenshot.md` (follow where lens prompts live)
- Modify: `packages/alpha_nodes/src/alpha_nodes/cli.py`
- Create: `packages/alpha_nodes/tests/portfolio/test_holdings_import.py`, `packages/alpha_nodes/tests/portfolio/test_holdings_cli.py`, a small synthetic PNG fixture (generated in the test, no real screenshot or account data in the repo)
- Modify: `documentation/design/core/ai-nodes.md` (image input), `documentation/design/finance/portfolio.md` (Holdings import section), `documentation/operations.md` (monthly routine: screenshot, import, orders)

## Steps
1. Tests first, with `FunctionModel` only: `test_call_structured_sends_images` (the model sees the `BinaryContent` parts), `test_quantity_not_in_row_text_retried`, `test_duplicate_name_retried`, `test_retries_exhausted_fails_import`, `test_match_exact_after_normalising`, `test_match_alias_first`, `test_ambiguous_name_unmatched`, `test_value_mismatch_flagged`, `test_no_quote_flagged`, `test_confirm_applies_manual_mapping_and_appends_alias`, `test_yes_refused_with_unresolved_rows`, `test_nothing_written_without_confirmation`, `test_saved_yaml_loads_with_load_holdings`, `test_provenance_has_image_hash_not_image`.
2. Implement; regenerate nothing unless a schema test requires it.
3. Live check with the user (one dev-profile call, approved first): the user runs the import on a real screenshot of their positions. Record the misreads, if any, in the task notes. Never commit the screenshot or its contents.
4. Docs; `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.

## Out of scope
- The app upload and review flow (TASK-225, TASK-222). Reading orders or fills from IG. Any IG API.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 call_structured accepts images; one dev-profile call transcribes the positions into a schema-checked ScreenshotPositions whose rows quote their source text, with no fallback when retries run out
- [x] #2 Names map to symbols only via the alias file or an exact normalised match; ambiguous or unknown names are unmatched; values off the latest close by more than the tolerance are flagged
- [x] #3 Nothing is written without the user's confirmation; the confirmed holdings YAML loads with load_holdings and the provenance JSON holds image hashes, not images
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_3741ec78c6dd, worktree task-224

round 1 sent: rebase onto TASK-221 (docs conflict) + 3 findings

Live check 2026-12-14: 8/8 rows read correctly (quantity, value), no misreads; 4 matched + value ok; 2 '(USD)'-tagged names unmatched until normalise_name strips the currency tag (fixed); 2 non-members unmatched (need aliases); no cash/account value on the screen. Screenshot was committed by mistake, untracked by coordinator and dropped by the squash.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: `alpha-nodes holdings import IMAGES --config --campaign`: one guard-railed dev-profile (Haiku) call transcribes the IG positions rows (validator rejects a bad or non-positive quantity, a duplicate name, empty row_text, a quantity absent from row_text; bounded retries, no fallback). Matching is deterministic (alias file, normalised exact match, previous holdings; ambiguous or unknown stays unmatched, never guessed); a value cross-check (quantity x latest close, pence-aware, FX via fx_to_base, tolerance 5%) flags value_mismatch / no_quote. The user resolves unmatched rows and confirms; nothing is written without a yes. It saves the holdings YAML (loads with load_holdings), appends aliases, and writes provenance with image hashes only. It prints the account value for `orders --account-value`, or a note when it can't be worked out. lensgraph call_structured accepts image input (generic). Docs: ai-nodes.md, portfolio.md, operations.md (routine: import holdings, run orders, place sells then buys with expiry Day in market hours). Full suite 3024 passed, 2 skipped; ruff and pyright clean.

Rounds: 2 (round 1: 3 quality findings (pence scaling helper, tolerance default constant, account value in a non-base currency), plus a rebase onto TASK-221 with a docs conflict resolved by keeping both sides; round 2 delta checked clean by the coordinator; rebased onto main after TASK-221 landed).
Verdict: ready for human review. Step 3 live check done 2026-12-14 (user-approved, dev profile, run twice, declined at y/N so nothing written): all 8 rows read with correct quantity and value, no misreads; 4 matched and passed the value check; Nucor (USD) and Anglogold Ashanti (USD) did not match until a fix (normalise_name strips a trailing bracketed currency tag, with a test); Fagron and an iShares Nikkei 225 ETF are not campaign members and stay unmatched without aliases; the screen prints no cash or account value. The worker committed the screenshot by mistake; the coordinator untracked it and the squash drops it (file kept on disk, excluded locally; never pushed).

Open points:
1. Live check command (done), for reference:
   `uv run alpha-nodes holdings import <shot.png> --config runs/mvp.yaml --campaign campaign-97efddc675fa --out <scratch path>.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph`
   Record misreads in the task notes; never commit the screenshot or its contents.
2. Prompt at portfolio/prompts/holdings_screenshot.md (plain .md, no variables), not alpha_nodes/prompts/*.md.j2.
3. CLI adds --value-tolerance (default DEFAULT_VALUE_TOLERANCE 0.05) and --as-of.
4. cross_check takes keyword base_currency; a currency that is neither the quote's nor the base is flagged no_quote with a note.
5. save_import takes 9 keyword args (one caller; not bundled into a model).
6. Exit codes: declined y/N exits 1 "Nothing written"; refused --yes or a failed read exits 2.
7. Known weakness: the quantity check accepts any number in row_text (e.g. a price); the value cross-check and the user's confirmation cover it.
8. One flake seen in test_suite_guards::test_model_requests_forbidden_everywhere (pytester under xdist); unrelated to this code per review.
9. Held names outside the campaign members (e.g. Fagron, an ETF) can only be matched through the alias file; the screen shows no cash, so --account-value must be passed by hand.

Landed 509ecec..509ecec on main
<!-- SECTION:FINAL_SUMMARY:END -->
