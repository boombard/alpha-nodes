import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "@/App";
import { COPIED_MS } from "@/pages/shared/CopyButton";
import { levelText } from "@/pages/campaign/OrderTicket";
import type { OrderTicketPage } from "@/generic/types/contracts";
import {
  campaignHash, CAMPAIGN_ID, loadCampaignTable, loadCampaignView, loadGlossary, loadOrdersPage, loadOrdersPageEmpty,
  loadPortfolio, loadPortfolioEmpty,
} from "../helpers/fixture";
import { renderThemed } from "../helpers/render";

const VIEW_PATH = `/api/campaigns/${CAMPAIGN_ID}`;

/** Serve the campaign pages, the glossary, the portfolio and the orders page. Returns the fetch mock. */
function stubApi(orders: OrderTicketPage = loadOrdersPage(), portfolio: unknown = loadPortfolio()) {
  vi.stubGlobal("EventSource", class { onopen = null; onmessage = null; onerror = null; close() {} });
  const fetchMock = vi.fn(async (path: string) => {
    if (path === VIEW_PATH) return new Response(JSON.stringify(loadCampaignView()));
    if (path === `${VIEW_PATH}/table`) return new Response(JSON.stringify(loadCampaignTable()));
    if (path === `${VIEW_PATH}/glossary`) return new Response(JSON.stringify(loadGlossary()));
    if (path === `${VIEW_PATH}/portfolio`) return new Response(JSON.stringify(portfolio));
    if (path === `${VIEW_PATH}/orders`) return new Response(JSON.stringify(orders));
    return new Response("{}", { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

/** A ticket that belongs to the fixture portfolio (so it is not stale). */
function currentOrders() {
  const page = loadOrdersPage();
  page.ticket!.portfolio_id = loadPortfolio().summary.portfolio_id;
  return page;
}

async function openOrders() {
  window.location.hash = campaignHash("/portfolio");
  renderThemed(<App />);
  return screen.findByTestId("orders-section");
}

test("the orders section shows the ticket facts and the orders in placement order", async () => {
  const page = currentOrders();
  stubApi(page);
  const t = page.ticket!;
  const section = await openOrders();
  await within(section).findByTestId("order-ticket");
  expect(within(section).getByRole("heading", { name: "Orders" })).toBeInTheDocument();
  expect(section).toHaveTextContent(t.as_of);
  expect(section).toHaveTextContent(t.account_value.display!);
  expect(section).toHaveTextContent(t.cash_left.display!);
  expect(section).toHaveTextContent(t.worst_case_cash.display!);
  const grid = await within(section).findByRole("grid", { name: "Orders" });
  const steps = within(grid).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("gridcell")[0].textContent);
  expect(steps).toEqual(t.orders.map((o) => String(o.step)));
  const sides = t.orders.map((o) => o.side);
  expect(sides.lastIndexOf("sell")).toBeLessThan(sides.indexOf("buy"));
  expect(within(grid).getByRole("link", { name: t.orders[0].symbol })).toHaveAttribute("href", `#/campaigns/${CAMPAIGN_ID}/companies/${t.orders[0].symbol}`);
  expect(within(grid).getByText(t.orders[0].level_display.display!)).toBeInTheDocument();
  expect(within(grid).getByText("no range")).toBeInTheDocument();
  // the Close column carries the same unit as the limit level (pence for a GBp listing)
  for (const o of t.orders) expect(o.close.display).toContain(o.display_unit);
  expect(within(grid).getByText("455.00 GBp")).toBeInTheDocument();
});

test("shares and level copy buttons copy the plain values", async () => {
  const page = currentOrders();
  stubApi(page);
  const writeText = vi.fn(async () => {});
  const user = userEvent.setup();
  vi.spyOn(navigator.clipboard, "writeText").mockImplementation(writeText);
  await openOrders();
  const row = page.ticket!.orders[0];
  await user.click(await screen.findByRole("button", { name: `Copy level for ${row.symbol}` }));
  await waitFor(() => expect(writeText).toHaveBeenCalledWith(levelText(row)));
  await user.click(screen.getByRole("button", { name: `Copy shares for ${row.symbol}` }));
  await waitFor(() => expect(writeText).toHaveBeenCalledWith(row.shares_display));
});

test("levelText strips the unit and thousands separators", () => {
  const row = loadOrdersPage().ticket!.orders[0];
  const shown = (display: string) => ({ ...row, level_display: { raw: 1, display } });
  expect(levelText(shown("1,234.50 GBp"))).toBe("1234.50");
  expect(levelText(shown("12.30 USD"))).toBe("12.30");
});

test("a shortfall shows a warning with its notes", async () => {
  const page = currentOrders();
  stubApi(page);
  await openOrders();
  const alert = await screen.findByText(page.ticket!.shortfall[0]);
  expect(alert.closest("[role=alert]")).toHaveClass("MuiAlert-colorWarning");
});

test("skipped trades and notes are listed", async () => {
  const page = currentOrders();
  stubApi(page);
  const section = await openOrders();
  const skipped = page.ticket!.skipped[0];
  expect(await within(section).findByText(new RegExp(`${skipped.symbol}.*${skipped.reason}`))).toBeInTheDocument();
  expect(within(section).getByText(page.ticket!.notes[0])).toBeInTheDocument();
  expect(within(section).getByText(page.ticket!.placement)).toBeInTheDocument();
});

test("the level, offset and worst-case cash headers link to their glossary entries", async () => {
  stubApi(currentOrders());
  const section = await openOrders();
  await within(section).findByRole("grid", { name: "Orders" });
  await waitFor(() => {
    const hrefs = within(section).getAllByTestId("term-link").map((a) => a.getAttribute("href") ?? "");
    for (const term of ["marketable-limit", "limit-offset", "worst-case-cash"]) {
      expect(hrefs.some((h) => h.endsWith(`/glossary/${term}`))).toBe(true);
    }
  });
});

test("with no ticket the CLI commands are shown with copy buttons and there is no orders grid", async () => {
  const page = loadOrdersPageEmpty();
  stubApi(page);
  const section = await openOrders();
  expect(await within(section).findByText(/No order ticket yet\. /)).toBeInTheDocument();
  for (const c of page.commands) expect(within(section).getByText(c)).toBeInTheDocument();
  expect(within(section).getAllByRole("button", { name: /copy command/i })).toHaveLength(page.commands.length);
  expect(within(section).queryByRole("grid")).not.toBeInTheDocument();
});

test("a ticket built for another portfolio shows a stale notice naming both ids", async () => {
  const page = currentOrders();
  page.ticket!.portfolio_id = "oldportfolio";
  stubApi(page);
  const section = await openOrders();
  const notice = await within(section).findByTestId("orders-stale");
  expect(notice).toHaveTextContent("oldportfolio");
  expect(notice).toHaveTextContent(loadPortfolio().summary.portfolio_id);
});

test("an empty portfolio shows no orders section and makes no orders request", async () => {
  const fetchMock = stubApi(loadOrdersPage(), loadPortfolioEmpty());
  window.location.hash = campaignHash("/portfolio");
  renderThemed(<App />);
  await screen.findByTestId("portfolio-command");
  expect(screen.queryByTestId("orders-section")).not.toBeInTheDocument();
  expect(fetchMock.mock.calls.some(([p]) => String(p).endsWith("/orders"))).toBe(false);
});

test("a copy icon shows Copied for two seconds, then resets", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    stubApi(currentOrders());
    vi.spyOn(navigator.clipboard, "writeText").mockImplementation(async () => {});
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await openOrders();
    const button = await screen.findByRole("button", { name: /copy level for BP\.L/i });
    await user.click(button);
    await waitFor(() => expect(button).toHaveAttribute("title", "Copied"));
    await act(async () => { vi.advanceTimersByTime(COPIED_MS + 100); });
    expect(button).toHaveAttribute("title", "Copy level for BP.L");
  } finally {
    vi.useRealTimers();
  }
});

test("each CLI command has its own copy button name", async () => {
  const page = loadOrdersPageEmpty();
  stubApi(page);
  const section = await openOrders();
  for (const c of page.commands) {
    expect(await within(section).findByRole("button", { name: `Copy command: ${c}` })).toBeInTheDocument();
  }
});
