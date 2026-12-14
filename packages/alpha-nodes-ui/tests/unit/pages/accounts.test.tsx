import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "@/App";
import { ApiError, putJson } from "@/generic/data/client";
import type { AccountUpdate, AccountView, OrderTicketPage } from "@/generic/types/contracts";
import { campaignHash, CAMPAIGN_ID, loadAccounts, loadCampaignTable, loadCampaignView, loadGlossary, loadOrdersPage, loadPortfolio } from "../helpers/fixture";
import { renderThemed } from "../helpers/render";

const VIEW_PATH = `/api/campaigns/${CAMPAIGN_ID}`;
const [FIXTURE, ISA] = loadAccounts();

interface Api { putResponse?: (body: AccountUpdate) => Response }

/** Serve the Portfolio tab, the accounts and the orders page per `?account=`; PUT answers per `putResponse` (default: echo the body as the account). */
function stubApi({ putResponse }: Api = {}) {
  vi.stubGlobal("EventSource", class { onopen = null; onmessage = null; onerror = null; close() {} });
  const fetchMock = vi.fn(async (path: string, init?: RequestInit) => {
    const [base, query = ""] = path.split("?");
    const method = init?.method ?? "GET";
    if (base === "/api/accounts") return new Response(JSON.stringify(loadAccounts()));
    if (base.startsWith("/api/accounts/") && method === "PUT") {
      const body = JSON.parse(String(init?.body)) as AccountUpdate;
      return putResponse ? putResponse(body) : new Response(JSON.stringify({ ...FIXTURE, ...body }));
    }
    if (base === `${VIEW_PATH}/orders`) {
      const chosen = loadAccounts().find((a) => a.account_id === new URLSearchParams(query).get("account")) ?? FIXTURE;
      const page: OrderTicketPage = { ...loadOrdersPage(), account: chosen, ticket: chosen === FIXTURE ? loadOrdersPage().ticket : null };
      return new Response(JSON.stringify(page));
    }
    if (base === VIEW_PATH) return new Response(JSON.stringify(loadCampaignView()));
    if (base === `${VIEW_PATH}/table`) return new Response(JSON.stringify(loadCampaignTable()));
    if (base === `${VIEW_PATH}/glossary`) return new Response(JSON.stringify(loadGlossary()));
    if (base === `${VIEW_PATH}/portfolio`) return new Response(JSON.stringify(loadPortfolio()));
    return new Response("{}", { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

async function openOrders() {
  window.location.hash = campaignHash("/portfolio");
  renderThemed(<App />);
  return screen.findByTestId("orders-section");
}

const saveButton = () => screen.getByRole("button", { name: "Save" });

async function openEditor(user: ReturnType<typeof userEvent.setup>) {
  await openOrders();
  await user.click(await screen.findByRole("button", { name: "Edit account" }));
  return screen.findByRole("dialog", { name: /Edit account fixture/ });
}

test("the picker lists the accounts by name and defaults to the orders page's account", async () => {
  stubApi();
  const section = await openOrders();
  const picker = await within(section).findByRole("combobox", { name: "Account" });
  await waitFor(() => expect(picker).toHaveTextContent("fixture"));
  await userEvent.click(picker);
  const names = within(screen.getByRole("listbox")).getAllByRole("option").map((o) => o.textContent);
  expect(names).toEqual(["fixture", "isa"]);
});

test("choosing another account reloads the orders with ?account= and shows that account's ticket state", async () => {
  const fetchMock = stubApi();
  const user = userEvent.setup();
  const section = await openOrders();
  await within(section).findByTestId("order-ticket");
  await user.click(await within(section).findByRole("combobox", { name: "Account" }));
  await user.click(within(screen.getByRole("listbox")).getByRole("option", { name: "isa" }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(`${VIEW_PATH}/orders?account=isaaccount`, expect.anything()));
  await waitFor(() => expect(within(section).queryByTestId("order-ticket")).not.toBeInTheDocument());
  expect(within(section).getByRole("combobox", { name: "Account" })).toHaveTextContent("isa");
});

test("the edit form shows the account's settings and Save is disabled until something changes", async () => {
  stubApi();
  const user = userEvent.setup();
  const dialog = await openEditor(user);
  expect(within(dialog).getByLabelText("Base currency")).toHaveValue("GBP");
  expect(within(dialog).getByLabelText("Minimum trade value")).toHaveValue("500");
  expect(within(dialog).getByLabelText("Buy bps GB")).toHaveValue("50");
  expect(within(dialog).getByLabelText("Flat fee GB")).toHaveValue("5");
  expect(within(dialog).getByLabelText("FX bps")).toHaveValue("0");
  expect(within(dialog).getByLabelText("Range window")).toHaveValue("20");
  expect(saveButton()).toBeDisabled();
  await user.clear(within(dialog).getByLabelText("Minimum trade value"));
  await user.type(within(dialog).getByLabelText("Minimum trade value"), "750");
  expect(saveButton()).toBeEnabled();
  await user.clear(within(dialog).getByLabelText("Minimum trade value"));
  await user.type(within(dialog).getByLabelText("Minimum trade value"), "500");
  expect(saveButton()).toBeDisabled();
});

test("saving PUTs the whole account with the edit and closes the form", async () => {
  const fetchMock = stubApi();
  const user = userEvent.setup();
  const dialog = await openEditor(user);
  await user.clear(within(dialog).getByLabelText("Sell bps GB"));
  await user.type(within(dialog).getByLabelText("Sell bps GB"), "12.5");
  await user.click(within(dialog).getByRole("checkbox", { name: "Fractional GB" }));
  await user.click(saveButton());
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  const put = fetchMock.mock.calls.find(([, i]) => (i as RequestInit | undefined)?.method === "PUT")!;
  expect(put[0]).toBe("/api/accounts/fixtureaccount");
  const { account_id: _id, created_at: _c, updated_at: _u, ...rest } = FIXTURE;
  const expected: AccountUpdate = structuredClone(rest);
  expected.cost.sell_bps.GB = 12.5;
  expected.cost.fractional = { GB: true };
  expect(JSON.parse(String((put[1] as RequestInit).body))).toEqual(expected);
});

test("unchecking Fractional US saves an empty fractional map (a country left out is whole-share)", async () => {
  const fetchMock = stubApi();
  const user = userEvent.setup();
  await openOrders();
  await user.click(await screen.findByRole("combobox", { name: "Account" }));
  await user.click(within(screen.getByRole("listbox")).getByRole("option", { name: "isa" }));
  await user.click(await screen.findByRole("button", { name: "Edit account" }));
  const dialog = await screen.findByRole("dialog", { name: /Edit account isa/ });
  const box = within(dialog).getByRole("checkbox", { name: "Fractional US" });
  expect(box).toBeChecked();
  await user.click(box);
  await user.click(saveButton());
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  const put = fetchMock.mock.calls.find(([, i]) => (i as RequestInit | undefined)?.method === "PUT")!;
  expect(put[0]).toBe("/api/accounts/isaaccount");
  expect((JSON.parse(String((put[1] as RequestInit).body)) as AccountUpdate).cost.fractional).toEqual({});
});

test("a 422 shows each message on its field and keeps the form open", async () => {
  stubApi({
    putResponse: () => new Response(JSON.stringify({ detail: [
      { loc: ["body", "cost", "buy_bps", "GB"], msg: "Input should be greater than or equal to 0", type: "greater_than_equal" },
      { loc: ["body", "execution", "range_window"], msg: "Input should be greater than or equal to 2", type: "greater_than_equal" },
    ] }), { status: 422 }),
  });
  const user = userEvent.setup();
  const dialog = await openEditor(user);
  await user.clear(within(dialog).getByLabelText("Range window"));
  await user.type(within(dialog).getByLabelText("Range window"), "1");
  await user.click(saveButton());
  expect(await within(dialog).findByText("Input should be greater than or equal to 2")).toBeInTheDocument();
  expect(within(dialog).getByLabelText("Range window")).toBeInvalid();
  expect(within(dialog).getByLabelText("Buy bps GB")).toBeInvalid();
  expect(within(dialog).getByText("Input should be greater than or equal to 0")).toBeInTheDocument();
});

test("a 400 with a plain detail shows it on the form", async () => {
  stubApi({ putResponse: () => new Response(JSON.stringify({ detail: "base currency must match the portfolio" }), { status: 400 }) });
  const user = userEvent.setup();
  const dialog = await openEditor(user);
  await user.clear(within(dialog).getByLabelText("Base currency"));
  await user.type(within(dialog).getByLabelText("Base currency"), "USD");
  await user.click(saveButton());
  expect(await within(dialog).findByText("base currency must match the portfolio")).toBeInTheDocument();
});

test("a number that does not parse blocks Save and names the field", async () => {
  stubApi();
  const user = userEvent.setup();
  const dialog = await openEditor(user);
  await user.clear(within(dialog).getByLabelText("FX bps"));
  await user.type(within(dialog).getByLabelText("FX bps"), "abc");
  expect(within(dialog).getByLabelText("FX bps")).toBeInvalid();
  expect(saveButton()).toBeDisabled();
});

test("the import and confirm routes carry the chosen account", async () => {
  const fetchMock = stubApi();
  const user = userEvent.setup();
  const section = await openOrders();
  await user.click(await within(section).findByRole("combobox", { name: "Account" }));
  await user.click(within(screen.getByRole("listbox")).getByRole("option", { name: "isa" }));
  await within(section).findByText(/No order ticket yet/);
  await user.upload(await screen.findByLabelText("Screenshots"), new File(["x"], "a.png", { type: "image/png" }));
  await user.click(screen.getByRole("button", { name: /Read 1 screenshot/ }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(`${VIEW_PATH}/holdings/import?account=isaaccount`, expect.anything()));
});

test("putJson sends the body and throws ApiError with per-field messages from a 422", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: [{ loc: ["body", "cost", "flat_fee", "GB"], msg: "bad", type: "x" }, { loc: ["body"], msg: "whole", type: "y" }] }), { status: 422 })));
  const error = (await putJson("/api/accounts/x", { a: 1 }).catch((e: unknown) => e)) as ApiError;
  expect(error).toBeInstanceOf(ApiError);
  expect(error.fields).toEqual({ "cost.flat_fee.GB": "bad" });
  expect(error.detail).toBe("bad; whole");
});

test("the account type used here is the generated contract", () => {
  const view: AccountView = ISA;
  expect(view.cost.fractional).toEqual({ US: true });
});
