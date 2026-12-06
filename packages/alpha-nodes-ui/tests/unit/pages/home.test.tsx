import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "@/App";
import { fmtCost } from "@/generic/format";
import { CAMPAIGN_ID, loadCampaigns, loadRunList, RUN_ID, runHash } from "../helpers/fixture";
import { renderThemed } from "../helpers/render";

/** Serve the home page's two lists like the API. */
function stubApi(overrides: Record<string, () => Response> = {}) {
  const answers: Record<string, () => Response> = {
    "/api/campaigns": () => new Response(JSON.stringify(loadCampaigns())),
    "/api/runs": () => new Response(JSON.stringify(loadRunList())),
    ...overrides,
  };
  vi.stubGlobal("fetch", vi.fn(async (path: string) => answers[path]?.() ?? new Response("{}", { status: 404 })));
}

afterEach(() => vi.unstubAllGlobals());

const bodyRows = (grid: HTMLElement) => within(grid).getAllByRole("row").slice(1);

test("campaigns are listed newest first with accepted/target and cost", async () => {
  stubApi();
  renderThemed(<App />);
  const grid = await screen.findByRole("grid", { name: "Campaigns" });
  const items = loadCampaigns().sort((a, b) => (b.started_at ?? "").localeCompare(a.started_at ?? ""));
  const rows = bodyRows(grid);
  expect(rows).toHaveLength(items.length);
  items.forEach((item, i) => {
    expect(within(rows[i]).getByRole("link", { name: item.campaign_id })).toHaveAttribute("href", `#/campaigns/${item.campaign_id}`);
  });
  const finance = rows[items.findIndex((i) => i.campaign_id === CAMPAIGN_ID)];
  const item = items.find((i) => i.campaign_id === CAMPAIGN_ID)!;
  expect(within(finance).getByText(`${item.accepted} / ${item.target_total}`)).toBeInTheDocument();
  expect(within(finance).getByText(String(item.evaluated))).toBeInTheDocument();
  expect(within(finance).getByText(fmtCost(item.llm_cost_usd))).toBeInTheDocument();
  expect(within(finance).getByText(item.brief!.purpose)).toBeInTheDocument();
});

test("a stalled campaign shows stalled", async () => {
  stubApi();
  renderThemed(<App />);
  const grid = await screen.findByRole("grid", { name: "Campaigns" });
  const stalled = loadCampaigns().find((c) => c.source.stalled)!;
  const row = bodyRows(grid).find((r) => within(r).queryByRole("link", { name: stalled.campaign_id }))!;
  expect(within(row).getByTestId("source-chip")).toHaveTextContent(/stalled/);
});

test("runs outside campaigns are collapsed and expand to the campaign-less runs only", async () => {
  stubApi();
  renderThemed(<App />);
  await screen.findByRole("grid", { name: "Campaigns" });
  expect(screen.queryByRole("grid", { name: "Runs outside campaigns" })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /runs outside campaigns/i }));
  const grid = await screen.findByRole("grid", { name: "Runs outside campaigns" });
  const standalone = loadRunList().filter((r) => r.campaign_id == null);
  expect(bodyRows(grid)).toHaveLength(standalone.length);
  expect(within(grid).getByRole("link", { name: RUN_ID })).toHaveAttribute("href", runHash());
});

test("a busy store shows the retry note", async () => {
  stubApi({ "/api/campaigns": () => new Response("busy", { status: 503, headers: { "Retry-After": "30" } }) });
  renderThemed(<App />);
  expect(await screen.findByText(/store busy, retrying/i)).toBeInTheDocument();
  await act(async () => {});
  await waitFor(() => expect(screen.queryByRole("grid", { name: "Campaigns" })).not.toBeInTheDocument());
});
