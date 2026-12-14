/**
 * The review step of the holdings import (Portfolio tab, Orders): the parsed screenshot rows as an
 * editable table (symbol, quantity, skip), the account value input and Accept. Nothing is written
 * until Accept. See documentation/design/frontend.md, App (Portfolio tab) and
 * design/finance/portfolio.md, Orders.
 */
import Alert from "@mui/material/Alert";
import Autocomplete from "@mui/material/Autocomplete";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { alpha } from "@mui/material/styles";
import { useState } from "react";
import type { DraftRowView, HoldingsConfirmRequest, HoldingsDraftView, SymbolOption } from "../../generic/types/contracts";

/** The user's changes to one draft row: a picked/typed symbol, a skip, a corrected quantity (the raw text while typing, or a number). */
export interface RowChoice { symbol?: string; skip?: boolean; quantity?: number | string }

/** The user's changes to the draft, keyed by `name_shown`. */
export type Choices = Record<string, RowChoice>;

/** Tooltip and in-row text of the skip control: skipping drops the position from the holdings. */
export const SKIP_WARNING = "Drops this position from your holdings: the ticket will treat it as not held.";

const SKIPPED_NOTE = "Skipped: dropped from your holdings, so the ticket treats it as not held.";

const FLAGGED = new Set(["value_mismatch", "no_quote"]);

const symbolOf = (row: DraftRowView, choices: Choices) => choices[row.name_shown]?.symbol ?? row.symbol;

/** The quantity a row will be confirmed with: the draft's, or the user's correction; null when the correction is not a number > 0. */
export function quantityValue(row: DraftRowView, choice: RowChoice | undefined): number | null {
  const q = choice?.quantity;
  if (q === undefined) return row.quantity;
  const value = typeof q === "number" ? q : q.trim() === "" ? NaN : Number(q);
  return Number.isFinite(value) && value > 0 ? value : null;
}

/** Names of rows that are not skipped and have no symbol or no valid quantity (these block Accept). */
export function unresolvedRows(rows: DraftRowView[], choices: Choices): string[] {
  return rows
    .filter((r) => !choices[r.name_shown]?.skip && (!symbolOf(r, choices) || quantityValue(r, choices[r.name_shown]) === null))
    .map((r) => r.name_shown);
}

/** Names of `value_mismatch` / `no_quote` rows the user has neither skipped nor re-mapped (shown as a warning, not blocking). */
export function flaggedRows(rows: DraftRowView[], choices: Choices): string[] {
  return rows
    .filter((r) => FLAGGED.has(r.status) && !choices[r.name_shown]?.skip && choices[r.name_shown]?.symbol === undefined)
    .map((r) => r.name_shown);
}

/** An account value typed as text ("50,000") as a number; null unless it is a number > 0. */
export function parseAmount(text: string): number | null {
  const cleaned = text.replaceAll(",", "").trim();
  if (!/^\d+(\.\d*)?$|^\.\d+$/.test(cleaned)) return null;
  const value = Number(cleaned);
  return value > 0 ? value : null;
}

/**
 * The confirm request: one edit per explicit symbol pick (even one equal to the row's own, so the alias
 * file learns it) or skip (`null`), quantities only for changed, kept rows with a valid quantity.
 */
export function confirmBody(draft: HoldingsDraftView, choices: Choices, accountValue: number): HoldingsConfirmRequest {
  const edits: Record<string, string | null> = {};
  const quantities: Record<string, number> = {};
  for (const row of draft.rows) {
    const choice = choices[row.name_shown];
    if (!choice) continue;
    if (choice.skip) edits[row.name_shown] = null;
    else {
      if (choice.symbol !== undefined) edits[row.name_shown] = choice.symbol;
      const quantity = quantityValue(row, choice);
      if (quantity !== null && quantity !== row.quantity) quantities[row.name_shown] = quantity;
    }
  }
  return { draft_id: draft.draft_id, edits, quantities, account_value: accountValue };
}

const STATUS_COLOR = { ok: "default", unmatched: "error", value_mismatch: "warning", no_quote: "warning" } as const;

/** The picker's input text is the bare symbol (so a blur re-commits the symbol, not a label); the dropdown shows "SYMBOL, Name". */
const optionLabel = (o: SymbolOption | string) => (typeof o === "string" ? o : o.symbol);

/** The symbol picker of one row: members of the campaign's screen, or any typed symbol (upper-cased). */
function SymbolPicker({ row, value, members, onPick }: { row: DraftRowView; value: string | null; members: SymbolOption[]; onPick: (symbol: string | undefined) => void }) {
  const isMember = value !== null && members.some((m) => m.symbol === value);
  return (
    <Autocomplete
      freeSolo
      autoSelect
      size="small"
      sx={{ minWidth: 200 }}
      options={members}
      getOptionLabel={optionLabel}
      renderOption={(props, o) => <li {...props} key={o.symbol}>{`${o.symbol}, ${o.name}`}</li>}
      isOptionEqualToValue={(o, v) => o.symbol === (typeof v === "string" ? v : v.symbol)}
      value={value}
      onChange={(_e, v) => {
        const symbol = typeof v === "string" ? v.trim().toUpperCase() : v?.symbol;
        onPick(symbol || undefined);
      }}
      renderInput={(params) => (
        <TextField
          {...params}
          slotProps={{ ...params.slotProps, htmlInput: { ...params.slotProps.htmlInput, "aria-label": `Symbol for ${row.name_shown}` } }}
          helperText={value && !isMember ? "not in this campaign's screen" : row.matched_by ? `matched by ${row.matched_by}` : " "}
        />
      )}
    />
  );
}

/** One review row; editing is reported through `onChange`. */
function ReviewRow({ row, choice, members, onChange }: { row: DraftRowView; choice: RowChoice; members: SymbolOption[]; onChange: (c: RowChoice) => void }) {
  const skipped = !!choice.skip;
  const symbol = choice.symbol ?? row.symbol;
  const parsed = quantityValue(row, choice);
  const quantity = choice.quantity === undefined ? row.quantity : choice.quantity;
  const edited = parsed !== null && parsed !== row.quantity;
  const badQuantity = !skipped && parsed === null;
  const status = skipped ? "skipped" : row.status;
  return (
    <TableRow
      data-status={row.status === "ok" ? undefined : row.status}
      sx={(theme) => ({
        textDecoration: skipped ? "line-through" : undefined,
        // a light tint (alert-background strength, readable in light and dark); the strong colour stays on the status chip
        bgcolor: row.status === "unmatched" ? alpha(theme.palette.error.main, 0.12) : FLAGGED.has(row.status) ? alpha(theme.palette.warning.main, 0.12) : undefined,
      })}
    >
      <TableCell><Tooltip title={row.row_text}><span>{row.name_shown}</span></Tooltip></TableCell>
      <TableCell>
        <SymbolPicker row={row} value={symbol} members={members} onPick={(s) => onChange({ ...choice, symbol: s })} />
      </TableCell>
      <TableCell>
        <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
          <TextField
            size="small"
            type="number"
            sx={{ width: 110 }}
            value={quantity}
            error={badQuantity}
            helperText={badQuantity ? "Enter a quantity above 0" : undefined}
            onChange={(e) => onChange({ ...choice, quantity: e.target.value })}
            slotProps={{ htmlInput: { "aria-label": `Quantity for ${row.name_shown}`, min: 0, step: "any" } }}
          />
          {edited && <Chip size="small" label="edited" />}
        </Stack>
      </TableCell>
      <TableCell>{row.value.display ? `${row.value.display}${row.currency ? ` ${row.currency}` : ""}` : "–"}</TableCell>
      <TableCell>{row.value_at_close.display ?? "–"}</TableCell>
      <TableCell>{row.gap.display ?? "–"}</TableCell>
      <TableCell>
        <Chip size="small" color={STATUS_COLOR[row.status as keyof typeof STATUS_COLOR] ?? "default"} label={status} title={row.note ?? undefined} />
      </TableCell>
      <TableCell>
        <Tooltip title={SKIP_WARNING}>
          <Switch size="small" checked={skipped} onChange={(e) => onChange({ ...choice, skip: e.target.checked })} slotProps={{ input: { "aria-label": `Skip ${row.name_shown}` } }} />
        </Tooltip>
        {skipped && <Typography variant="caption" component="div">{SKIPPED_NOTE}</Typography>}
      </TableCell>
    </TableRow>
  );
}

/**
 * The review of a parsed draft: editable rows, the account value (prefilled only from the draft's
 * suggestion) and Accept, which calls `onAccept` with the confirm request. `busy` disables the
 * controls during the confirm; `error` is the last confirm failure.
 */
export function DraftReview({ draft, busy, error, onAccept, onCancel }: {
  draft: HoldingsDraftView; busy: boolean; error: string | null;
  onAccept: (body: HoldingsConfirmRequest) => void; onCancel: () => void;
}) {
  const [choices, setChoices] = useState<Choices>({});
  const [accountText, setAccountText] = useState(draft.suggested_account_value.raw !== null ? String(draft.suggested_account_value.raw) : "");
  const unresolved = unresolvedRows(draft.rows, choices);
  const flagged = flaggedRows(draft.rows, choices);
  const amount = parseAmount(accountText);
  const canAccept = !busy && unresolved.length === 0 && amount !== null;
  return (
    <Stack spacing={2} data-testid="draft-review">
      <Table size="small" aria-label="Parsed holdings">
        <TableHead>
          <TableRow>
            {["Name", "Symbol", "Quantity", "IG value", "Value at close", "Gap", "Status", "Skip"].map((h) => <TableCell key={h}>{h}</TableCell>)}
          </TableRow>
        </TableHead>
        <TableBody>
          {draft.rows.map((row) => (
            <ReviewRow
              key={row.name_shown}
              row={row}
              choice={choices[row.name_shown] ?? {}}
              members={draft.members}
              onChange={(c) => setChoices((prev) => ({ ...prev, [row.name_shown]: c }))}
            />
          ))}
        </TableBody>
      </Table>
      <TextField
        label={`Account value (${draft.base_currency})`}
        value={accountText}
        onChange={(e) => setAccountText(e.target.value)}
        helperText={draft.account_value_note}
        sx={{ maxWidth: 320 }}
        slotProps={{ htmlInput: { inputMode: "decimal" } }}
      />
      {flagged.length > 0 && (
        <Alert severity="warning" data-testid="flagged-summary">
          {flagged.length} {flagged.length === 1 ? "row" : "rows"} flagged: check {flagged.length === 1 ? "it" : "them"} before accepting ({flagged.join(", ")}).
        </Alert>
      )}
      {error && <Alert severity="error">{error}</Alert>}
      <Stack direction="row" spacing={1}>
        <Button variant="contained" disabled={!canAccept} onClick={() => amount !== null && onAccept(confirmBody(draft, choices, amount))}>Accept</Button>
        <Button disabled={busy} onClick={onCancel}>Cancel</Button>
      </Stack>
    </Stack>
  );
}
