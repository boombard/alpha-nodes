/**
 * The order ticket as the Portfolio tab's Orders section shows it: facts, shortfall warning,
 * placement note, the orders grid (sells first, with copy buttons for shares and level), then the
 * trades not made and the notes. Read-only. See documentation/design/frontend.md, App (Portfolio tab)
 * and design/finance/portfolio.md, Orders.
 */
import Alert from "@mui/material/Alert";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useMemo } from "react";
import type { GridColDef } from "@mui/x-data-grid";
import { DataTable } from "../../generic/DataTable";
import { Facts } from "../../generic/Facts";
import { TermLabel } from "../../generic/glossary/TermLabel";
import type { OrderRowView, OrderTicketView } from "../../generic/types/contracts";
import { companyHref } from "../../router";
import { CopyIconButton } from "../shared/CopyButton";

/**
 * The level as plain text for the broker's price box: the display value without its unit and
 * without thousands separators ("1,234.50 GBp" -> "1234.50").
 */
export function levelText(row: OrderRowView): string {
  return (row.level_display.display ?? "").split(" ")[0].replaceAll(",", "");
}

/** A value with a copy icon beside it. */
function Copyable({ value, text, label }: { value: string; text: string; label: string }) {
  return (
    <Stack direction="row" spacing={0.5} sx={{ alignItems: "center" }}>
      <span>{value}</span>
      <CopyIconButton text={text} label={label} />
    </Stack>
  );
}

function orderColumns(terms: Record<string, string>, campaignId: string): GridColDef<OrderRowView>[] {
  const head = (label: string, key: string) => () => <TermLabel label={label} term={terms[key]} />;
  return [
    { field: "step", headerName: "Step", type: "number", minWidth: 60, sortable: false },
    {
      field: "side", headerName: "Side", minWidth: 80, sortable: false,
      renderCell: ({ row }) => <Chip size="small" label={row.side} color={row.side === "sell" ? "error" : "success"} />,
    },
    {
      field: "symbol", headerName: "Symbol", minWidth: 100, sortable: false,
      renderCell: ({ row }) => <Link href={companyHref(campaignId, row.symbol)}>{row.symbol}</Link>,
    },
    {
      field: "shares", headerName: "Shares", minWidth: 120, sortable: false,
      renderCell: ({ row }) => <Copyable value={row.shares_display} text={row.shares_display} label={`Copy shares for ${row.symbol}`} />,
    },
    {
      field: "level", headerName: "Limit level", minWidth: 160, sortable: false, renderHeader: head("Limit level", "level"),
      renderCell: ({ row }) => <Copyable value={row.level_display.display ?? "—"} text={levelText(row)} label={`Copy level for ${row.symbol}`} />,
    },
    {
      field: "offset", headerName: "Offset", minWidth: 100, sortable: false, renderHeader: head("Offset", "offset"),
      renderCell: ({ row }) => row.offset_bps.display ?? "—",
    },
    { field: "close", headerName: "Close", minWidth: 130, sortable: false, renderCell: ({ row }) => row.close.display ?? "—" },
    { field: "expiry", headerName: "Expiry", minWidth: 80, sortable: false },
    {
      field: "flags", headerName: "Flags", flex: 1, minWidth: 140, sortable: false,
      renderCell: ({ row }) => <>{row.flags.map((f) => <Chip key={f} size="small" variant="outlined" label={f} sx={{ mr: 0.5 }} />)}</>,
    },
  ];
}

/** The ticket: facts, shortfall warning, placement note, orders grid, trades not made, notes. */
export function OrderTicket({ ticket, terms, campaignId }: {
  ticket: OrderTicketView; terms: Record<string, string>; campaignId: string;
}) {
  const columns = useMemo(() => orderColumns(terms, campaignId), [terms, campaignId]);
  return (
    <Stack spacing={2} data-testid="order-ticket">
      <Facts
        facts={[
          { label: "Trading day", value: ticket.as_of },
          { label: "Account value", value: ticket.account_value.display ?? "—" },
          { label: "Cash left", value: ticket.cash_left.display ?? "—" },
          { label: "Worst-case cash", term: terms.worst_case_cash, value: ticket.worst_case_cash.display ?? "—" },
          { label: "Total cost", value: ticket.total_cost.display ?? "—" },
          { label: "Turnover", value: ticket.turnover.display ?? "—" },
        ]}
      />
      {ticket.shortfall.length > 0 && (
        <Alert severity="warning">
          {ticket.shortfall.map((s) => <div key={s}>{s}</div>)}
        </Alert>
      )}
      <Typography variant="body2">{ticket.placement}</Typography>
      <DataTable label="Orders" columns={columns} rows={ticket.orders} getRowId={(r) => r.step} disableColumnSorting />
      {ticket.skipped.length > 0 && (
        <Stack spacing={0.5}>
          <Typography variant="subtitle1" component="h3">Not traded</Typography>
          {ticket.skipped.map((s) => <Typography key={s.symbol} variant="body2">{s.symbol}: {s.reason}</Typography>)}
        </Stack>
      )}
      {ticket.notes.length > 0 && (
        <Stack spacing={0.5}>
          <Typography variant="subtitle1" component="h3">Notes</Typography>
          {ticket.notes.map((n) => <Typography key={n} variant="body2">{n}</Typography>)}
        </Stack>
      )}
    </Stack>
  );
}
