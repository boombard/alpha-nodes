/**
 * The account picker above the Portfolio tab's orders: a select over the stored accounts (by name) and
 * the button that opens the account edit view. Picking an account makes the orders GET and the holdings
 * import use `?account=`. See documentation/design/frontend.md, App (Portfolio tab, accounts).
 */
import Button from "@mui/material/Button";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import type { AccountView } from "../../generic/types/contracts";

/**
 * `accounts` listed by name; `value` is the chosen account id ("" while none is known). `onEdit` is absent
 * until there is an account to edit.
 */
export function AccountPicker({ accounts, value, onChange, onEdit }: {
  accounts: AccountView[]; value: string; onChange: (accountId: string) => void; onEdit: (() => void) | null;
}) {
  return (
    <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
      <TextField select size="small" label="Account" value={accounts.some((a) => a.account_id === value) ? value : ""}
        onChange={(e) => onChange(e.target.value)} sx={{ minWidth: 200 }}>
        {accounts.map((a) => <MenuItem key={a.account_id} value={a.account_id}>{a.name}</MenuItem>)}
      </TextField>
      <Button size="small" disabled={!onEdit} onClick={onEdit ?? undefined}>Edit account</Button>
    </Stack>
  );
}
