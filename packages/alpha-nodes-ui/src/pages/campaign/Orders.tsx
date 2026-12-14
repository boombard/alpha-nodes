/**
 * The Portfolio tab's "Orders" section: fetches the campaign's order page when it mounts (no live
 * update) and shows the latest ticket, a stale notice when the ticket belongs to an older portfolio,
 * or the CLI commands when there is no ticket. The screenshot import (`HoldingsImport`) sits above
 * the ticket and replaces it on confirm.
 * See documentation/design/frontend.md, App (Portfolio tab).
 */
import Alert from "@mui/material/Alert";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { routePath } from "../../generic/data/client";
import { ACCOUNTS, ORDERS } from "../../generic/data/routes";
import { useJson } from "../../generic/live/useLiveView";
import { useState } from "react";
import type { AccountView, OrderTicketPage, OrderTicketView } from "../../generic/types/contracts";
import { AccountEdit } from "./AccountEdit";
import { AccountPicker } from "./AccountPicker";
import { HoldingsImport } from "./HoldingsImport";
import { OrderTicket } from "./OrderTicket";

/**
 * The orders section for the stored portfolio `portfolioId` of campaign `campaignId`; loads the page once per
 * mount and again when another account is picked. The picker defaults to the account the page reports (the
 * portfolio's); a pick sends `?account=` to the orders GET and to the import. An account edited in the edit
 * view replaces its fetched copy here without a refetch.
 */
export function Orders({ campaignId, portfolioId }: { campaignId: string; portfolioId: string }) {
  const [chosen, setChosen] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [edited, setEdited] = useState<Record<string, AccountView>>({});
  const { data: stored } = useJson<AccountView[]>(ACCOUNTS);
  const base = routePath(ORDERS, { campaign_id: campaignId });
  const { data: page, error } = useJson<OrderTicketPage>(chosen ? `${base}?account=${encodeURIComponent(chosen)}` : base);
  const accounts = (stored ?? []).map((a) => edited[a.account_id] ?? a);
  const accountId = chosen ?? page?.account?.account_id ?? "";
  const current = accounts.find((a) => a.account_id === accountId);
  return (
    <Stack spacing={1.5} data-testid="orders-section">
      <Typography variant="h6" component="h2">Orders</Typography>
      <AccountPicker accounts={accounts} value={accountId} onChange={setChosen} onEdit={current ? () => setEditing(true) : null} />
      {editing && current && (
        <AccountEdit account={current} onClose={() => setEditing(false)}
          onSaved={(a) => { setEdited((e) => ({ ...e, [a.account_id]: a })); setEditing(false); }} />
      )}
      {error ? <Alert severity="error">Could not load the orders: {error}</Alert>
        : !page ? <Typography>Loading…</Typography>
        : <OrdersLoaded page={page} campaignId={campaignId} portfolioId={portfolioId} accountId={accountId || null} />}
    </Stack>
  );
}

/**
 * The loaded page for `accountId` (null when the page named none). It holds the shown `ticket` in state, seeded from the fetched page; a confirmed
 * import replaces it with the ticket from the response, with no refetch.
 */
function OrdersLoaded({ page, campaignId, portfolioId, accountId }: { page: OrderTicketPage; campaignId: string; portfolioId: string; accountId: string | null }) {
  const [ticket, setTicket] = useState<OrderTicketView | null>(page.ticket);
  return (
    <>
      <HoldingsImport campaignId={campaignId} accountId={accountId} page={{ ...page, ticket }} onTicket={setTicket} />
      {ticket && ticket.portfolio_id !== portfolioId && (
        <Alert severity="info" data-testid="orders-stale">
          This ticket was built for portfolio {ticket.portfolio_id}; the latest is {portfolioId}. Import the holdings
          again, or run <code>alpha-nodes orders</code>, to re-size it.
        </Alert>
      )}
      {ticket && <OrderTicket ticket={ticket} terms={page.terms} campaignId={campaignId} />}
    </>
  );
}
