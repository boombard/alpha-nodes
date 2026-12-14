---
id: TASK-224
title: 'Holdings import: read IG positions screenshots with a guard-railed Haiku call'
status: In Progress
assignee: []
created_date: '2026-12-13T03:57:17Z'
updated_date: '2026-12-14T00:53:16Z'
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
- [ ] #1 call_structured accepts images; one dev-profile call transcribes the positions into a schema-checked ScreenshotPositions whose rows quote their source text, with no fallback when retries run out
- [ ] #2 Names map to symbols only via the alias file or an exact normalised match; ambiguous or unknown names are unmatched; values off the latest close by more than the tolerance are flagged
- [ ] #3 Nothing is written without the user's confirmation; the confirmed holdings YAML loads with load_holdings and the provenance JSON holds image hashes, not images
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_3741ec78c6dd, worktree task-224

round 1 sent: rebase onto TASK-221 (docs conflict) + 3 findings
<!-- SECTION:NOTES:END -->
