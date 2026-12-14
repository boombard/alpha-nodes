import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "@/App";
import { confirmBody, flaggedRows, parseAmount, unresolvedRows } from "@/pages/campaign/DraftReview";
import type { HoldingsDraftView, OrderTicketPage } from "@/generic/types/contracts";
import {
  campaignHash, CAMPAIGN_ID, loadCampaignTable, loadCampaignView, loadGlossary, loadHoldingsDraft, loadOrdersPage,
  loadOrdersPageEmpty, loadPortfolio,
} from "../helpers/fixture";
import { renderThemed } from "../helpers/render";

const VIEW_PATH = `/api/campaigns/${CAMPAIGN_ID}`;
const png = (name = "a.png") => new File(["x"], name, { type: "image/png" });

interface Api { orders?: OrderTicketPage; draft?: HoldingsDraftView; importResponse?: () => Promise<Response>; confirmResponse?: () => Promise<Response> }

/** Serve the Portfolio tab's routes plus the two write actions; `importResponse`/`confirmResponse` override their answers. */
function stubApi({ orders = { ...loadOrdersPageEmpty(), import_enabled: true }, draft = loadHoldingsDraft(), importResponse, confirmResponse }: Api = {}) {
  vi.stubGlobal("EventSource", class { onopen = null; onmessage = null; onerror = null; close() {} });
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const path = url.split("?")[0]; // the routes also take ?account= (accounts.test.tsx)
    const method = init?.method ?? "GET";
    if (path === `${VIEW_PATH}/holdings/import` && method === "POST") return importResponse ? importResponse() : new Response(JSON.stringify(draft));
    if (path === `${VIEW_PATH}/holdings/confirm` && method === "POST") return confirmResponse ? confirmResponse() : new Response(JSON.stringify(loadOrdersPage().ticket));
    if (path === VIEW_PATH) return new Response(JSON.stringify(loadCampaignView()));
    if (path === `${VIEW_PATH}/table`) return new Response(JSON.stringify(loadCampaignTable()));
    if (path === `${VIEW_PATH}/glossary`) return new Response(JSON.stringify(loadGlossary()));
    if (path === `${VIEW_PATH}/portfolio`) return new Response(JSON.stringify(loadPortfolio()));
    if (path === `${VIEW_PATH}/orders`) return new Response(JSON.stringify(orders));
    return new Response("{}", { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const posts = (fetchMock: ReturnType<typeof stubApi>, suffix?: string) =>
  fetchMock.mock.calls.filter(([p, i]) => (i as RequestInit | undefined)?.method === "POST" && (!suffix || String(p).split("?")[0].endsWith(suffix)));

afterEach(() => vi.unstubAllGlobals());

async function openOrders() {
  window.location.hash = campaignHash("/portfolio");
  renderThemed(<App />);
  return screen.findByTestId("orders-section");
}

/** Open the tab, stage one screenshot and read it; returns the review table. */
async function toReview(user: ReturnType<typeof userEvent.setup>) {
  await openOrders();
  await user.upload(await screen.findByLabelText("Screenshots"), png());
  await user.click(screen.getByRole("button", { name: /Read 1 screenshot/ }));
  return screen.findByRole("table", { name: "Parsed holdings" });
}

const rowOf = (table: HTMLElement, name: string) => within(table).getByText(name).closest("tr") as HTMLElement;
const accountInput = () => screen.getByLabelText(/Account value/);
const accept = () => screen.getByRole("button", { name: "Accept" });

describe("pure helpers", () => {
  const draft = loadHoldingsDraft();
  const [ok, unmatched, mismatch, noQuote] = draft.rows;

  test("unresolvedRows names rows with no symbol that are not skipped", () => {
    expect(unresolvedRows(draft.rows, {})).toEqual([unmatched.name_shown]);
    expect(unresolvedRows(draft.rows, { [unmatched.name_shown]: { skip: true } })).toEqual([]);
    expect(unresolvedRows(draft.rows, { [unmatched.name_shown]: { symbol: "ZZZ" } })).toEqual([]);
  });

  test("flaggedRows names mismatch and no_quote rows not skipped or re-mapped", () => {
    expect(flaggedRows(draft.rows, {})).toEqual([mismatch.name_shown, noQuote.name_shown]);
    expect(flaggedRows(draft.rows, { [mismatch.name_shown]: { skip: true }, [noQuote.name_shown]: { symbol: "HHH2" } })).toEqual([]);
  });

  test("parseAmount accepts positive numbers with commas only", () => {
    expect(parseAmount("50,000")).toBe(50000);
    for (const bad of ["", "0", "-5", "abc"]) expect(parseAmount(bad)).toBeNull();
  });

  test("confirmBody sends changed symbols, skips as null and only changed quantities", () => {
    const body = confirmBody(draft, {
      [unmatched.name_shown]: { symbol: "ZZZ", quantity: 9 },
      [mismatch.name_shown]: { skip: true, quantity: 1 },
      [ok.name_shown]: { symbol: ok.symbol!, quantity: ok.quantity },
      [noQuote.name_shown]: { quantity: "0" },
    }, 50000);
    expect(body).toEqual({ draft_id: draft.draft_id, edits: { [unmatched.name_shown]: "ZZZ", [mismatch.name_shown]: null, [ok.name_shown]: ok.symbol }, quantities: { [unmatched.name_shown]: 9 }, account_value: 50000 });
  });
});

test("a non-positive or non-numeric quantity blocks Accept and shows helper text", async () => {
  const user = userEvent.setup();
  const table = await (async () => { stubApi(); return toReview(user); })();
  await user.click(within(rowOf(table, "Odd Name Ltd")).getByRole("switch", { name: "Skip Odd Name Ltd" }));
  await user.type(accountInput(), "50000");
  expect(accept()).toBeEnabled();
  const tr = rowOf(table, "Foxtrot Inc");
  const qty = within(tr).getByLabelText("Quantity for Foxtrot Inc");
  await user.clear(qty);
  expect(qty).toHaveValue(null);
  expect(within(tr).getByText("Enter a quantity above 0")).toBeInTheDocument();
  expect(accept()).toBeDisabled();
  await user.type(qty, "0");
  expect(accept()).toBeDisabled();
  await user.clear(qty);
  await user.type(qty, "3");
  expect(accept()).toBeEnabled();
});

test("Cancel returns to the staged files with Read available again", async () => {
  const user = userEvent.setup();
  stubApi();
  await toReview(user);
  await user.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("table", { name: "Parsed holdings" })).not.toBeInTheDocument();
  expect(screen.getByText(/a\.png/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Read 1 screenshot/ })).toBeInTheDocument();
});

test("re-picking a row's own symbol is sent as an edit", async () => {
  const user = userEvent.setup();
  const fetchMock = stubApi();
  const table = await toReview(user);
  await user.click(within(rowOf(table, "Odd Name Ltd")).getByRole("switch", { name: "Skip Odd Name Ltd" }));
  await user.type(accountInput(), "50000");
  const box = within(rowOf(table, "BP PLC")).getByRole("combobox");
  await user.clear(box);
  await user.type(box, "bp");
  await user.click(await screen.findByRole("option", { name: /BP\.L, / }));
  expect(screen.getByTestId("flagged-summary")).not.toHaveTextContent("BP PLC");
  await user.click(accept());
  await waitFor(() => expect(posts(fetchMock, "/confirm")).toHaveLength(1));
  const body = JSON.parse(String((posts(fetchMock, "/confirm")[0][1] as RequestInit).body));
  expect(body.edits["BP PLC"]).toBe("BP.L");
});

test("files are staged, not posted, until Read is clicked", async () => {
  const fetchMock = stubApi();
  const user = userEvent.setup();
  await openOrders();
  await user.upload(await screen.findByLabelText("Screenshots"), [png("a.png"), png("b.png")]);
  expect(screen.getByText(/a\.png/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Read 2 screenshots" })).toBeInTheDocument();
  expect(posts(fetchMock)).toHaveLength(0);
});

test("more than max_images files, or a non-image, are refused without a request", async () => {
  const fetchMock = stubApi();
  const user = userEvent.setup({ applyAccept: false });
  await openOrders();
  const input = await screen.findByLabelText("Screenshots");
  await user.upload(input, Array.from({ length: 6 }, (_v, i) => png(`${i}.png`)));
  expect(await screen.findByText(/At most 5 screenshots/)).toBeInTheDocument();
  await user.upload(input, new File(["x"], "a.pdf", { type: "application/pdf" }));
  expect(await screen.findByText(/a\.pdf is not a PNG or JPEG/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /^Read/ })).not.toBeInTheDocument();
  expect(posts(fetchMock)).toHaveLength(0);
});

test("reading shows progress, then the review table with every parsed row", async () => {
  let release!: (r: Response) => void;
  stubApi({ importResponse: () => new Promise<Response>((resolve) => { release = resolve; }) });
  const user = userEvent.setup();
  await openOrders();
  await user.upload(await screen.findByLabelText("Screenshots"), png());
  await user.click(screen.getByRole("button", { name: /Read 1 screenshot/ }));
  expect(await screen.findByRole("progressbar", { name: "Reading screenshots" })).toBeInTheDocument();
  release(new Response(JSON.stringify(loadHoldingsDraft())));
  const table = await screen.findByRole("table", { name: "Parsed holdings" });
  expect(within(table).getAllByRole("row")).toHaveLength(1 + loadHoldingsDraft().rows.length);
  expect(screen.queryByRole("progressbar", { name: "Reading screenshots" })).not.toBeInTheDocument();
});

test("rows that are not ok are marked with their status and note", async () => {
  const user = userEvent.setup();
  stubApi();
  const table = await toReview(user);
  for (const row of loadHoldingsDraft().rows.filter((r) => r.status !== "ok")) {
    const tr = rowOf(table, row.name_shown);
    expect(tr).toHaveAttribute("data-status", row.status);
    expect(within(tr).getByText(row.status).closest("[title]")).toHaveAttribute("title", row.note);
  }
  expect(rowOf(table, "Foxtrot Inc")).not.toHaveAttribute("data-status");
});

test("IG value and value at close both carry their currency", async () => {
  const user = userEvent.setup();
  stubApi();
  const table = await toReview(user);
  const bp = within(rowOf(table, "BP PLC"));
  expect(bp.getByText("500.00 GBP")).toBeInTheDocument();
  expect(bp.getByText("455.00 GBP")).toBeInTheDocument();
});

test("the account value input is empty, the note is shown, and Accept is disabled without a value", async () => {
  const user = userEvent.setup();
  stubApi();
  await toReview(user);
  expect(accountInput()).toHaveValue("");
  expect(screen.getByText(loadHoldingsDraft().account_value_note!)).toBeInTheDocument();
  expect(accept()).toBeDisabled();
});

test("a suggested account value prefills the input", async () => {
  const draft = loadHoldingsDraft();
  draft.suggested_account_value = { raw: 42000, display: "42,000.00" };
  const user = userEvent.setup();
  stubApi({ draft });
  await toReview(user);
  expect(accountInput()).toHaveValue("42000");
});

test("Accept is disabled until every unmatched row has a symbol or is skipped", async () => {
  const user = userEvent.setup();
  stubApi();
  const table = await toReview(user);
  await user.type(accountInput(), "50,000");
  expect(accept()).toBeDisabled();
  await user.click(within(rowOf(table, "Odd Name Ltd")).getByRole("switch", { name: "Skip Odd Name Ltd" }));
  expect(accept()).toBeEnabled();
});

test("picking a member resolves an unmatched row; a typed non-member symbol is accepted upper-cased", async () => {
  const user = userEvent.setup();
  stubApi();
  const table = await toReview(user);
  await user.type(accountInput(), "50000");
  const box = within(rowOf(table, "Odd Name Ltd")).getByRole("combobox");
  await user.type(box, "bp");
  await user.click(await screen.findByRole("option", { name: /BP\.L, / }));
  expect(accept()).toBeEnabled();
  await user.clear(box);
  await user.type(box, "etf1{Enter}");
  expect(box).toHaveValue("ETF1");
  expect(within(rowOf(table, "Odd Name Ltd")).getByText("not in this campaign's screen")).toBeInTheDocument();
  expect(accept()).toBeEnabled();
});

test("skipping a row explains that it is dropped from holdings", async () => {
  const user = userEvent.setup();
  stubApi();
  const table = await toReview(user);
  const tr = rowOf(table, "Odd Name Ltd");
  await user.click(within(tr).getByRole("switch", { name: "Skip Odd Name Ltd" }));
  expect(within(tr).getByText(/dropped from your holdings/)).toBeInTheDocument();
  await user.hover(within(tr).getByRole("switch", { name: "Skip Odd Name Ltd" }));
  expect(await screen.findByText(/Drops this position from your holdings: the ticket will treat it as not held/)).toBeInTheDocument();
});

test("a corrected quantity is marked edited and sent in quantities", async () => {
  const user = userEvent.setup();
  const fetchMock = stubApi();
  const table = await toReview(user);
  const tr = rowOf(table, "Foxtrot Inc");
  const qty = within(tr).getByLabelText("Quantity for Foxtrot Inc");
  await user.clear(qty);
  await user.type(qty, "25");
  expect(within(tr).getByText("edited")).toBeInTheDocument();
  await user.click(within(rowOf(table, "Odd Name Ltd")).getByRole("switch", { name: "Skip Odd Name Ltd" }));
  await user.type(accountInput(), "50000");
  await user.click(accept());
  await waitFor(() => expect(posts(fetchMock, "/confirm")).toHaveLength(1));
  const body = JSON.parse(String((posts(fetchMock, "/confirm")[0][1] as RequestInit).body));
  expect(body.quantities).toEqual({ "Foxtrot Inc": 25 });
});

test("flagged rows are named above Accept", async () => {
  const user = userEvent.setup();
  stubApi();
  await toReview(user);
  const note = screen.getByTestId("flagged-summary");
  expect(note).toHaveTextContent("2 rows flagged: check them before accepting");
  expect(note).toHaveTextContent("BP PLC");
  expect(note).toHaveTextContent("Hotel Group");
});

test("nothing is posted to confirm before Accept", async () => {
  const user = userEvent.setup();
  const fetchMock = stubApi();
  await toReview(user);
  await user.type(accountInput(), "50000");
  expect(posts(fetchMock, "/confirm")).toHaveLength(0);
});

test("Accept posts draft id, edits, quantities and account value, then shows the returned ticket", async () => {
  const user = userEvent.setup();
  const fetchMock = stubApi();
  const table = await toReview(user);
  const draft = loadHoldingsDraft();
  await user.click(within(rowOf(table, "Odd Name Ltd")).getByRole("switch", { name: "Skip Odd Name Ltd" }));
  await user.type(accountInput(), "50,000");
  await user.click(accept());
  const grid = await screen.findByRole("grid", { name: "Orders" });
  const sent = JSON.parse(String((posts(fetchMock, "/confirm")[0][1] as RequestInit).body));
  expect(sent).toEqual(confirmBody(draft, { "Odd Name Ltd": { skip: true } }, 50000));
  const first = loadOrdersPage().ticket!.orders[0];
  expect(within(grid).getByText(first.level_display.display!)).toBeInTheDocument();
  expect(await screen.findByText("Holdings saved; order ticket built")).toBeInTheDocument();
  expect(screen.queryByRole("table", { name: "Parsed holdings" })).not.toBeInTheDocument();
});

const fail = (status: number, detail: string) => async () => new Response(JSON.stringify({ detail }), { status });

async function acceptWith(user: ReturnType<typeof userEvent.setup>) {
  const table = await toReview(user);
  await user.click(within(rowOf(table, "Odd Name Ltd")).getByRole("switch", { name: "Skip Odd Name Ltd" }));
  await user.type(accountInput(), "50000");
  await user.click(accept());
}

test("a failed confirm shows the server's detail and keeps the review for a retry", async () => {
  const user = userEvent.setup();
  stubApi({ confirmResponse: fail(500, "the ticket could not be built") });
  await acceptWith(user);
  expect(await screen.findByText(/the ticket could not be built/)).toBeInTheDocument();
  expect(screen.getByRole("table", { name: "Parsed holdings" })).toBeInTheDocument();
  expect(accept()).toBeEnabled();
});

test("a 404 on confirm says the draft expired and returns to the drop zone", async () => {
  const user = userEvent.setup();
  stubApi({ confirmResponse: fail(404, "unknown draft") });
  await acceptWith(user);
  expect(await screen.findByText(/This draft has expired \(drafts last one hour\)/)).toBeInTheDocument();
  expect(screen.queryByRole("table", { name: "Parsed holdings" })).not.toBeInTheDocument();
  expect(screen.getByTestId("drop-zone")).toBeInTheDocument();
});

test.each([[400, "no API key set"], [413, "image too large"], [422, "could not read the screenshot"]])(
  "an import error shows the server's message (%i)",
  async (status, detail) => {
    const user = userEvent.setup();
    stubApi({ importResponse: fail(status, detail) });
    await openOrders();
    await user.upload(await screen.findByLabelText("Screenshots"), png());
    await user.click(screen.getByRole("button", { name: /Read 1 screenshot/ }));
    expect(await screen.findByText(detail)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Read 1 screenshot/ })).toBeInTheDocument();
  },
);

test("with import disabled the drop zone is disabled and shows the note and the commands", async () => {
  const page = loadOrdersPageEmpty();
  stubApi({ orders: page });
  const section = await openOrders();
  expect(await within(section).findByText(page.import_note!)).toBeInTheDocument();
  expect(within(section).getByTestId("drop-zone")).toHaveAttribute("aria-disabled", "true");
  expect(within(section).getByLabelText("Screenshots")).toBeDisabled();
  for (const c of page.commands) expect(within(section).getByText(c)).toBeInTheDocument();
  expect(within(section).getByText("No order ticket yet. Use the command line:")).toBeInTheDocument();
  expect(within(section).queryByText(/Drop your IG/)).not.toBeInTheDocument();
});
