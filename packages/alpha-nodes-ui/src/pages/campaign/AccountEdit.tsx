/**
 * The account edit view: a dialog form over `AccountUpdate` (the account's broker-side settings: base
 * currency, minimum trade, the cost model per listing country, FX bps and the execution spec), opened from
 * the Portfolio tab's account picker. Saving PUTs the whole account (`ACCOUNT`); the server's validation
 * errors show on their fields. Name, broker, the cost `source` and `expiry` pass through unchanged.
 * See documentation/design/frontend.md, App (Portfolio tab, accounts).
 */
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { ApiError, putJson, routePath } from "../../generic/data/client";
import { ACCOUNT } from "../../generic/data/routes";
import type { AccountUpdate, AccountView } from "../../generic/types/contracts";

/** One listing country's cost inputs, as typed (text) plus whether orders there may be fractional. */
interface CountryForm { buy: string; sell: string; fee: string; fractional: boolean }

/** The form state: every number as typed text so a half-typed value is not lost. */
export interface AccountForm {
  currency: string;
  minTrade: string;
  fx: string;
  countries: Record<string, CountryForm>;
  rangeWindow: string;
  rangeMult: string;
  minOffset: string;
  maxOffset: string;
}

const NUMBER = /^-?(\d+\.?\d*|\.\d+)$/;

/** The text of a number the form shows. */
const text = (n: number | undefined): string => (n === undefined ? "" : String(n));

/** The form state of `account`: one row per country named by any of its cost maps, sorted. */
export function toForm(account: AccountView): AccountForm {
  const { cost, execution } = account;
  const codes = [...new Set([...Object.keys(cost.buy_bps), ...Object.keys(cost.sell_bps), ...Object.keys(cost.flat_fee), ...Object.keys(cost.fractional ?? {})])].sort();
  return {
    currency: account.base_currency,
    minTrade: text(account.min_trade_value),
    fx: text(cost.fx_bps ?? 0),
    countries: Object.fromEntries(codes.map((c) => [c, {
      buy: text(cost.buy_bps[c]), sell: text(cost.sell_bps[c]), fee: text(cost.flat_fee[c]), fractional: cost.fractional?.[c] === true,
    }])),
    rangeWindow: text(execution.range_window), rangeMult: text(execution.range_mult),
    minOffset: text(execution.min_offset_bps), maxOffset: text(execution.max_offset_bps),
  };
}

const MESSAGE = "Enter a number";

/**
 * The `AccountUpdate` the form says (name, broker, cost `source` and `expiry` taken from `account`) and the
 * client-side errors by field path: a text that is not a number. The body is only meaningful without errors.
 * Fractional lists only the countries that allow it (a country absent from the map is whole-share).
 */
export function toUpdate(form: AccountForm, account: AccountView): { body: AccountUpdate; errors: Record<string, string> } {
  const errors: Record<string, string> = {};
  const num = (path: string, value: string): number => {
    if (NUMBER.test(value.trim())) return Number(value);
    errors[path] = MESSAGE;
    return 0;
  };
  const buy: Record<string, number> = {};
  const sell: Record<string, number> = {};
  const flat: Record<string, number> = {};
  const fractional: Record<string, boolean> = {};
  for (const [code, c] of Object.entries(form.countries)) {
    buy[code] = num(`cost.buy_bps.${code}`, c.buy);
    sell[code] = num(`cost.sell_bps.${code}`, c.sell);
    flat[code] = num(`cost.flat_fee.${code}`, c.fee);
    if (c.fractional) fractional[code] = true;
  }
  const body: AccountUpdate = {
    name: account.name,
    broker: account.broker,
    base_currency: form.currency.trim(),
    min_trade_value: num("min_trade_value", form.minTrade),
    cost: { buy_bps: buy, sell_bps: sell, flat_fee: flat, fx_bps: num("cost.fx_bps", form.fx), fractional, source: account.cost.source },
    execution: {
      range_window: num("execution.range_window", form.rangeWindow),
      range_mult: num("execution.range_mult", form.rangeMult),
      min_offset_bps: num("execution.min_offset_bps", form.minOffset),
      max_offset_bps: num("execution.max_offset_bps", form.maxOffset),
      expiry: account.execution.expiry ?? "day",
    },
  };
  return { body, errors };
}

/** A numeric text field with its error (client or server) shown under it. */
function Field({ label, value, onChange, error, width = 130 }: {
  label: string; value: string; onChange: (v: string) => void; error?: string; width?: number;
}) {
  return (
    <TextField size="small" label={label} value={value} error={!!error} helperText={error} sx={{ width }}
      onChange={(e) => onChange(e.target.value)} slotProps={{ htmlInput: { inputMode: "decimal" } }} />
  );
}

/**
 * The edit dialog for `account`. `onSaved` receives the server's updated account; `onClose` is Cancel or
 * a dismissed dialog. Save is enabled only when the form differs from the account and every number parses.
 */
export function AccountEdit({ account, onSaved, onClose }: { account: AccountView; onSaved: (a: AccountView) => void; onClose: () => void }) {
  const initial = JSON.stringify(toForm(account));
  const [form, setForm] = useState<AccountForm>(() => toForm(account));
  const [server, setServer] = useState<ApiError | null>(null);
  const [saving, setSaving] = useState(false);
  const [newCountry, setNewCountry] = useState("");
  const { body, errors: clientErrors } = toUpdate(form, account);
  const errors = { ...(server?.fields ?? {}), ...clientErrors };
  const dirty = JSON.stringify(form) !== initial;
  const canSave = dirty && !saving && Object.keys(clientErrors).length === 0 && form.currency.trim() !== "";
  const shown = new Set([...Object.keys(toUpdate(form, account).errors), "min_trade_value", "base_currency", "cost.fx_bps", ...Object.keys(form.countries).flatMap((c) => [`cost.buy_bps.${c}`, `cost.sell_bps.${c}`, `cost.flat_fee.${c}`]), "execution.range_window", "execution.range_mult", "execution.min_offset_bps", "execution.max_offset_bps"]);
  const unplaced = server ? Object.entries(server.fields).filter(([k]) => !shown.has(k)).map(([k, m]) => `${k}: ${m}`) : [];
  const formError = server ? (Object.keys(server.fields).length === 0 ? server.detail : unplaced.join("; ")) : "";

  /** Apply `change` to the form and forget the server's answer to the previous values. */
  function edit(change: (f: AccountForm) => AccountForm) {
    setServer(null);
    setForm(change);
  }
  const setCountry = (code: string, patch: Partial<CountryForm>) =>
    edit((f) => ({ ...f, countries: { ...f.countries, [code]: { ...f.countries[code], ...patch } } }));

  async function save() {
    setSaving(true);
    setServer(null);
    try {
      onSaved(await putJson<AccountView>(routePath(ACCOUNT, { account_id: account.account_id }), body));
    } catch (e) {
      setServer(e instanceof ApiError ? e : new ApiError(0, e instanceof Error ? e.message : String(e)));
      setSaving(false);
    }
  }

  function addCountry() {
    const code = newCountry.trim().toUpperCase();
    if (!code || code in form.countries) return;
    edit((f) => ({ ...f, countries: { ...f.countries, [code]: { buy: "0", sell: "0", fee: "0", fractional: false } } }));
    setNewCountry("");
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="md" aria-labelledby="account-edit-title">
      <DialogTitle id="account-edit-title">Edit account {account.name}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          {formError && <Alert severity="error">{formError}</Alert>}
          <Stack direction="row" spacing={2}>
            <TextField size="small" label="Base currency" value={form.currency} error={!!errors.base_currency} helperText={errors.base_currency}
              onChange={(e) => edit((f) => ({ ...f, currency: e.target.value }))} sx={{ width: 130 }} />
            <Field label="Minimum trade value" value={form.minTrade} error={errors.min_trade_value} width={190} onChange={(v) => edit((f) => ({ ...f, minTrade: v }))} />
            <Field label="FX bps" value={form.fx} error={errors["cost.fx_bps"]} onChange={(v) => edit((f) => ({ ...f, fx: v }))} />
          </Stack>
          <Typography variant="subtitle2" component="h3">Costs by listing country</Typography>
          {Object.entries(form.countries).map(([code, c]) => (
            <Stack key={code} direction="row" spacing={2} sx={{ alignItems: "flex-start" }} role="group" aria-label={`Costs ${code}`}>
              <Typography sx={{ width: 40, pt: 1 }}>{code}</Typography>
              <Field label={`Buy bps ${code}`} value={c.buy} error={errors[`cost.buy_bps.${code}`]} onChange={(v) => setCountry(code, { buy: v })} />
              <Field label={`Sell bps ${code}`} value={c.sell} error={errors[`cost.sell_bps.${code}`]} onChange={(v) => setCountry(code, { sell: v })} />
              <Field label={`Flat fee ${code}`} value={c.fee} error={errors[`cost.flat_fee.${code}`]} onChange={(v) => setCountry(code, { fee: v })} />
              <Stack direction="row" sx={{ alignItems: "center" }}>
                <Checkbox checked={c.fractional} onChange={(e) => setCountry(code, { fractional: e.target.checked })} slotProps={{ input: { "aria-label": `Fractional ${code}` } }} />
                <Typography variant="body2">Fractional</Typography>
              </Stack>
            </Stack>
          ))}
          <Stack direction="row" spacing={1}>
            <TextField size="small" label="Add country" value={newCountry} onChange={(e) => setNewCountry(e.target.value)} sx={{ width: 130 }} />
            <Button onClick={addCountry} disabled={!newCountry.trim()}>Add</Button>
          </Stack>
          <Typography variant="subtitle2" component="h3">Execution</Typography>
          <Stack direction="row" spacing={2}>
            <Field label="Range window" value={form.rangeWindow} error={errors["execution.range_window"]} onChange={(v) => edit((f) => ({ ...f, rangeWindow: v }))} />
            <Field label="Range multiple" value={form.rangeMult} error={errors["execution.range_mult"]} onChange={(v) => edit((f) => ({ ...f, rangeMult: v }))} />
            <Field label="Min offset bps" value={form.minOffset} error={errors["execution.min_offset_bps"]} onChange={(v) => edit((f) => ({ ...f, minOffset: v }))} />
            <Field label="Max offset bps" value={form.maxOffset} error={errors["execution.max_offset_bps"]} onChange={(v) => edit((f) => ({ ...f, maxOffset: v }))} />
          </Stack>
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" disabled={!canSave} onClick={() => void save()}>Save</Button>
      </DialogActions>
    </Dialog>
  );
}
