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
import { ORDERS } from "../../generic/data/routes";
import { useJson } from "../../generic/live/useLiveView";
import { useState } from "react";
import type { OrderTicketPage, OrderTicketView } from "../../generic/types/contracts";
import { HoldingsImport } from "./HoldingsImport";
import { OrderTicket } from "./OrderTicket";

/** The orders section for the stored portfolio `portfolioId` of campaign `campaignId`; loads the page once per mount. */
export function Orders({ campaignId, portfolioId }: { campaignId: string; portfolioId: string }) {
  const { data: page, error, busy } = useJson<OrderTicketPage>(routePath(ORDERS, { campaign_id: campaignId }));
  return (
    <Stack spacing={1.5} data-testid="orders-section">
      <Typography variant="h6" component="h2">Orders</Typography>
      {error ? <Alert severity="error">Could not load the orders: {error}</Alert>
        : !page ? <Typography>{busy ? "Store busy, retrying…" : "Loading…"}</Typography>
        : <OrdersLoaded page={page} campaignId={campaignId} portfolioId={portfolioId} />}
    </Stack>
  );
}

/**
 * The loaded page. It holds the shown `ticket` in state, seeded from the fetched page; a confirmed
 * import replaces it with the ticket from the response, with no refetch.
 */
function OrdersLoaded({ page, campaignId, portfolioId }: { page: OrderTicketPage; campaignId: string; portfolioId: string }) {
  const [ticket, setTicket] = useState<OrderTicketView | null>(page.ticket);
  return (
    <>
      <HoldingsImport campaignId={campaignId} page={{ ...page, ticket }} onTicket={setTicket} />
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
