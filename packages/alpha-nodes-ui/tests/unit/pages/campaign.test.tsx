import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "@/App";
import { REFETCH_THROTTLE_MS } from "@/generic/live/useLiveView";
import { fmtCost } from "@/generic/format";
import { listFromQuery } from "@/generic/listState";
import type { CampaignTable, CampaignView } from "@/generic/types/contracts";
import { finalStageOf, orderedCompanyIds } from "@/pages/campaign/columns";
import { fmt } from "@/generic/format";
import { campaignHash, CAMPAIGN_ID, loadCampaignTable, loadCampaignView, runHash } from "../helpers/fixture";
import { renderThemed } from "../helpers/render";

const VIEW_PATH = `/api/campaigns/${CAMPAIGN_ID}`;
const TABLE_PATH = `${VIEW_PATH}/table`;

/** A stand-in EventSource recording its instances so a test can send a change notice to all of them. */
class FakeEventSource {
  static instances: FakeEventSource[] = [];
  onopen: (() => void) | null = null;
  onmessage: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(readonly url: string) { FakeEventSource.instances.push(this); }
  close() {}
}

/** Serve the campaign view and table like the API; returns the per-path fetch counts. */
function stubApi(view: CampaignView = loadCampaignView(), table: CampaignTable = loadCampaignTable()) {
  const calls: Record<string, number> = {};
  vi.stubGlobal("EventSource", FakeEventSource);
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    if (!path.endsWith("/glossary")) calls[path] = (calls[path] ?? 0) + 1; // the glossary is fetched once, not live
    if (path === VIEW_PATH) return new Response(JSON.stringify(view));
    if (path === TABLE_PATH) return new Response(JSON.stringify(table));
    return new Response("{}", { status: 404 });
  }));
  return calls;
}

beforeEach(() => { FakeEventSource.instances = []; });
afterEach(() => vi.unstubAllGlobals());

async function openCampaign(path = "") {
  window.location.hash = campaignHash(path);
  renderThemed(<App />);
}

/** Candidate ids shown by the companies grid, in row order. */
async function shownCandidates(): Promise<string[]> {
  const grid = await screen.findByRole("grid", { name: "Companies" });
  return within(grid).getAllByTestId("candidate-link").map((a) => a.textContent ?? "");
}

const acceptedIds = (view: CampaignView) => new Set(view.accepted);

test("the overview shows funnel counts and shortfall reasons", async () => {
  stubApi();
  await openCampaign();
  const view = loadCampaignView();
  for (const s of view.funnel) {
    const text = (await screen.findByTestId(`funnel-${s.stage}`)).textContent!;
    expect(text).toContain(`${s.entered} entered`);
    expect(text).toContain(`${s.passed} passed`);
    expect(text).toContain(`${s.rejected} rejected`);
  }
  expect(view.shortfall.length).toBeGreaterThan(0);
  for (const s of view.shortfall) {
    const row = screen.getByTestId(`shortfall-${s.stratum}`);
    expect(row).toHaveTextContent(s.reason);
    expect(row).toHaveTextContent(`${s.accepted} / ${s.target}`);
  }
  expect(screen.getByTestId("stop-reason")).toHaveTextContent(view.stop_reason!);
  expect(screen.getByText(view.brief!.purpose)).toBeInTheDocument();
  expect(screen.getByTestId("snapshot")).toHaveTextContent(`${view.members} members`);
  for (const note of view.snapshot_notes) expect(screen.getByText(note)).toBeInTheDocument();
});

test("the overview shows the config as key/value lines", async () => {
  stubApi();
  await openCampaign();
  const config = await screen.findByTestId("config");
  expect(config).toHaveTextContent("campaign:");
  expect(config).toHaveTextContent("registry: alpha_nodes.registry:build_registry");
});

test("the sector x country grid counts accepted / evaluated per cell", async () => {
  stubApi();
  await openCampaign();
  const view = loadCampaignView();
  const table = loadCampaignTable();
  const accepted = acceptedIds(view);
  const evaluated = new Map<string, { a: number; e: number }>();
  for (const r of table.rows) {
    const key = `${r.cells.sector.raw}-${r.cells.listing_country.raw}`;
    const c = evaluated.get(key) ?? { a: 0, e: 0 };
    c.e += 1;
    if (accepted.has(r.candidate)) c.a += 1;
    evaluated.set(key, c);
  }
  expect(evaluated.size).toBeGreaterThan(2);
  for (const [key, c] of evaluated) {
    expect(await screen.findByTestId(`grid-cell-${key}`)).toHaveTextContent(`${c.a} / ${c.e}`);
  }
  expect(screen.getAllByTestId(/^grid-cell-/)).toHaveLength(evaluated.size);
});

test("companies filter chips change the row count", async () => {
  stubApi();
  await openCampaign("/companies");
  const view = loadCampaignView();
  const table = loadCampaignTable();
  expect(await shownCandidates()).toHaveLength(table.rows.length);
  const chips = screen.getByRole("group", { name: "Company filters" });
  await userEvent.click(within(chips).getByRole("button", { name: "Accepted" }));
  await waitFor(() => expect(window.location.hash).toContain("preset=accepted"));
  expect(await shownCandidates()).toEqual(table.rows.filter((r) => acceptedIds(view).has(r.candidate)).map((r) => r.candidate));
  await userEvent.click(within(chips).getByRole("button", { name: "Rejected" }));
  await waitFor(() => expect(window.location.hash).toContain("preset=rejected"));
  expect(await shownCandidates()).toEqual(table.rows.filter((r) => r.outcome === "reject").map((r) => r.candidate));
  await userEvent.click(within(chips).getByRole("button", { name: "All" }));
  await waitFor(() => expect(window.location.hash).not.toContain("preset"));
  expect(await shownCandidates()).toHaveLength(table.rows.length);
});

test("sorting by a numeric column orders by raw values with missing last", async () => {
  stubApi();
  const key = "profitability.roe_mean";
  const table = loadCampaignTable();
  const raw = (c: string) => table.rows.find((r) => r.candidate === c)!.cells[key].raw as number | null;
  expect(table.rows.some((r) => raw(r.candidate) == null)).toBe(true);
  expect(table.rows.filter((r) => raw(r.candidate) != null).length).toBeGreaterThan(1);
  await openCampaign(`/companies?sort=${key}:desc`);
  const shown = await shownCandidates();
  const present = shown.filter((c) => raw(c) != null);
  expect(present.map(raw)).toEqual([...present.map(raw)].sort((a, b) => (b as number) - (a as number)));
  expect(shown.slice(present.length).every((c) => raw(c) == null)).toBe(true);
});

test("a not-fetched cell says not fetched, not blank", async () => {
  stubApi();
  await openCampaign("/companies");
  await shownCandidates();
  const table = loadCampaignTable();
  const row = table.rows.find((r) => Object.values(r.cells).some((c) => c.status === "not_fetched"))!;
  const key = Object.keys(row.cells).find((k) => row.cells[k].status === "not_fetched")!;
  expect(await screen.findByTestId(`cell-${row.candidate}-${key}`)).toHaveTextContent("not fetched");
});

test("a company row opens the company page with the list state carried", async () => {
  stubApi();
  await openCampaign("/companies?preset=rejected");
  const link = (await screen.findAllByTestId("candidate-link"))[0];
  const id = link.textContent!;
  expect(link).toHaveAttribute("href", `#/campaigns/${CAMPAIGN_ID}/companies/${encodeURIComponent(id)}?preset=rejected`);
});

test("the grid order equals orderedCompanyIds for a filter and sort state", async () => {
  stubApi();
  const query = "preset=rejected&sort=balance_sheet.debt_to_equity:asc";
  await openCampaign(`/companies?${query}`);
  const shown = await shownCandidates();
  expect(shown.length).toBeGreaterThan(1);
  expect(shown).toEqual(orderedCompanyIds(loadCampaignTable(), listFromQuery(query), finalStageOf(loadCampaignView())));
});

test("the runs tab lists batches with runs linking to the run pages", async () => {
  stubApi();
  await openCampaign("/runs");
  const view = loadCampaignView();
  for (const r of view.runs) {
    const link = await screen.findByRole("link", { name: r.run_id });
    expect(link).toHaveAttribute("href", runHash().replace(/runs\/[^/]+/, `runs/${r.run_id}`));
    expect(link.closest("[data-testid^='run-row']")).toHaveTextContent(r.stage);
  }
  for (const b of new Set(view.runs.map((r) => r.batch))) expect(screen.getByText(`Batch ${b}`)).toBeInTheDocument();
});

test("the cost tab shows the campaign total and each run's cost", async () => {
  stubApi();
  await openCampaign("/cost");
  const view = loadCampaignView();
  expect(await screen.findByTestId("cost-total")).toHaveTextContent(fmtCost(view.llm_cost_usd));
  for (const r of view.runs) {
    expect(within(screen.getByTestId(`cost-${r.run_id}`)).getByText(fmtCost(r.llm_cost_usd))).toBeInTheDocument();
  }
});

test("a change notice refetches the view and the table once", async () => {
  const view = loadCampaignView();
  view.source = { ...view.source, live: true };
  const table = loadCampaignTable();
  table.source = { ...table.source, live: true };
  const calls = stubApi(view, table);
  await openCampaign();
  await screen.findByTestId("funnel-stage[0]");
  await waitFor(() => expect(FakeEventSource.instances).toHaveLength(2));
  expect(FakeEventSource.instances.every((e) => e.url === `${VIEW_PATH}/events`)).toBe(true);
  expect(calls).toEqual({ [VIEW_PATH]: 1, [TABLE_PATH]: 1 });
  act(() => FakeEventSource.instances.forEach((e) => e.onmessage?.()));
  await waitFor(() => expect(calls).toEqual({ [VIEW_PATH]: 2, [TABLE_PATH]: 2 }), { timeout: REFETCH_THROTTLE_MS + 2000 });
});

test("quick search matches the shown display text, in the grid and in the shared order", async () => {
  stubApi();
  const table = loadCampaignTable();
  const key = "momentum.total_return";
  const row = table.rows.find((r) => typeof r.cells[key].raw === "number" && r.cells[key].display)!;
  const display = row.cells[key].display!;
  expect(display).not.toBe(fmt(row.cells[key].raw as number, 2)); // so a raw-based search would miss it
  const q = encodeURIComponent(display);
  await openCampaign(`/companies?q=${q}`);
  const shown = await shownCandidates();
  expect(shown).toContain(row.candidate);
  expect(shown).toEqual(orderedCompanyIds(table, listFromQuery(`q=${q}`), finalStageOf(loadCampaignView())));
});

test("finalStageOf is review only when the campaign config has a review step", () => {
  const view = loadCampaignView();
  const campaign = view.config.campaign as Record<string, unknown>;
  campaign.review = null;
  expect(finalStageOf(view)).toBe("acceptance");
  campaign.review = { policy: "x" };
  expect(finalStageOf(view)).toBe("review");
});

test("with a review step and no review decision yet, a pass at acceptance is not accepted", () => {
  const table = loadCampaignTable();
  const row = table.rows.find((r) => r.outcome === "pass")!;
  row.stage = "acceptance";
  const state = listFromQuery("preset=accepted");
  expect(orderedCompanyIds(table, state, "review")).not.toContain(row.candidate);
  expect(orderedCompanyIds(table, state, "acceptance")).toContain(row.candidate);
});
