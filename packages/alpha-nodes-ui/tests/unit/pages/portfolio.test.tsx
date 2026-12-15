import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "@/App";
import type { BarSeriesOption } from "echarts/charts";
import { groupChart, portfolioLines, sectorColors, sideLabel, weightChart } from "@/pages/campaign/Portfolio";
import { campaignHash, CAMPAIGN_ID, loadCampaignTable, loadCampaignView, loadOrdersPageEmpty, loadPortfolio, loadPortfolioEmpty } from "../helpers/fixture";
import { renderThemed } from "../helpers/render";

const VIEW_PATH = `/api/campaigns/${CAMPAIGN_ID}`;

/** Serve the campaign pages, the portfolio route (the fixture, or the empty state) and the (ticketless) orders route. */
function stubApi(portfolio: unknown = loadPortfolio()) {
  vi.stubGlobal("EventSource", class { onopen = null; onmessage = null; onerror = null; close() {} });
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    if (path === VIEW_PATH) return new Response(JSON.stringify(loadCampaignView()));
    if (path === `${VIEW_PATH}/table`) return new Response(JSON.stringify(loadCampaignTable()));
    if (path === `${VIEW_PATH}/portfolio`) return new Response(JSON.stringify(portfolio));
    if (path === `${VIEW_PATH}/orders`) return new Response(JSON.stringify(loadOrdersPageEmpty()));
    return new Response("{}", { status: 404 });
  }));
}

afterEach(() => vi.unstubAllGlobals());

async function openPortfolio() {
  window.location.hash = campaignHash("/portfolio");
  renderThemed(<App />);
  return screen.findByTestId("portfolio-summary");
}

test("the tab shows the summary facts and the holdings from the fixture", async () => {
  stubApi();
  const p = loadPortfolio();
  const summary = await openPortfolio();
  expect(summary).toHaveTextContent(p.summary.formation_date);
  expect(summary).toHaveTextContent(p.summary.policy);
  expect(summary).toHaveTextContent(p.summary.ex_ante_vol.display!);
  expect(summary).toHaveTextContent(p.summary.total_trade_cost.display!);
  expect(summary).toHaveTextContent(p.summary.binding[0]);
  const grid = await screen.findByRole("grid", { name: "Holdings" });
  const row = p.rows[0];
  expect(within(grid).getByText(row.symbol)).toBeInTheDocument();
  expect(within(grid).getByText(row.weight.display!)).toBeInTheDocument();
  expect(screen.getByTestId(`not-held-${p.not_held[0].symbol}`)).toHaveTextContent(p.not_held[0].reason);
  expect(screen.getByText(p.notes[0])).toBeInTheDocument();
  expect(screen.getByRole("grid", { name: "Evidence" })).toBeInTheDocument();
});

test("a prior-flagged row shows a prior chip, other flags show as plain chips", async () => {
  stubApi();
  await openPortfolio();
  const grid = await screen.findByRole("grid", { name: "Holdings" });
  const prior = within(grid).getByTestId("flag-prior_used");
  expect(prior).toHaveAttribute("data-prior", "true");
  expect(prior).toHaveAttribute("href", `#/campaigns/${CAMPAIGN_ID}/glossary/${loadPortfolio().terms.prior}`);
  expect(within(grid).getByTestId("flag-no_rank:earnings_yield")).toHaveAttribute("data-prior", "false");
});

test("a holding links to the company page", async () => {
  stubApi();
  await openPortfolio();
  const grid = await screen.findByRole("grid", { name: "Holdings" });
  expect(within(grid).getByRole("link", { name: "BP.L" })).toHaveAttribute("href", `#/campaigns/${CAMPAIGN_ID}/companies/BP.L`);
});

test("the trade list copy button copies side, shares and symbol lines", async () => {
  stubApi();
  const writeText = vi.fn(async () => {});
  const user = userEvent.setup();
  vi.spyOn(navigator.clipboard, "writeText").mockImplementation(writeText);
  await openPortfolio();
  await user.click(await screen.findByRole("button", { name: /copy trades/i }));
  await waitFor(() => expect(writeText).toHaveBeenCalledWith("sell, 40, OLD.L\nbuy, 1000.5, BP.L"));
});

test("portfolioLines lists every trade, full exits first as stored", () => {
  expect(portfolioLines(loadPortfolio().trades)).toBe("sell, 40, OLD.L\nbuy, 1000.5, BP.L");
});

test("the trade list shows a full exit of a holding with no target weight", async () => {
  stubApi();
  await openPortfolio();
  const grid = await screen.findByRole("grid", { name: "Trades" });
  expect(within(grid).getByText("OLD.L")).toBeInTheDocument();
  expect(within(grid).getByText("sell (exit)")).toBeInTheDocument();
  expect(within(grid).getByText("BP.L")).toBeInTheDocument();
  expect(sideLabel(loadPortfolio().trades[1])).toBe("buy");
});

test("the empty state shows the build command", async () => {
  stubApi(loadPortfolioEmpty());
  window.location.hash = campaignHash("/portfolio");
  renderThemed(<App />);
  const cmd = await screen.findByTestId("portfolio-command");
  expect(cmd).toHaveTextContent(loadPortfolioEmpty().command);
  expect(screen.getByRole("button", { name: /copy command/i })).toBeInTheDocument();
});

/** A portfolio with names in two sectors (and one without a sector). */
function multiSector() {
  const p = loadPortfolio();
  const base = p.rows[0];
  p.rows = [
    { ...base, symbol: "BP.L", sector: "Energy" },
    { ...base, symbol: "SHEL.L", sector: "Energy" },
    { ...base, symbol: "SAP.DE", sector: "Technology" },
    { ...base, symbol: "ODD", sector: null },
  ];
  p.summary.sector_weights = ["Energy", "Technology", "Unknown"].map((label) => ({ label, weight: base.weight }));
  return p;
}

const colorOf = (s: BarSeriesOption | undefined) => (s?.itemStyle as { color?: string } | undefined)?.color;

test("a sector has the same colour in the names chart and the sector chart, and the names chart has a legend", () => {
  const p = multiSector();
  const map = sectorColors(p.rows, p.summary.sector_weights);
  expect(new Set(map.values()).size).toBe(3);
  const names = weightChart(p.rows, map);
  const series = names.series as BarSeriesOption[];
  expect(series.map((s) => s.name).sort()).toEqual(["Energy", "Technology", "Unknown"]);
  expect((names.legend as { show?: boolean }).show).toBe(true);
  const sectorBars = (groupChart(p.summary.sector_weights, map).series as BarSeriesOption[])[0].data as { name: string; itemStyle: { color: string } }[];
  expect(sectorBars.map((d) => d.name).sort()).toEqual(["Energy", "Technology", "Unknown"]);
  for (const d of sectorBars) {
    expect(colorOf(series.find((s) => s.name === d.name))).toBe(d.itemStyle.color);
    expect(d.itemStyle.color).toBe(map.get(d.name));
  }
});

test("more than 12 sectors still each get a distinct colour", () => {
  const rows = Array.from({ length: 15 }, (_, i) => ({ ...loadPortfolio().rows[0], symbol: `S${i}`, sector: `Sector ${i}` }));
  const colors = [...sectorColors(rows, []).values()];
  expect(colors).toHaveLength(15);
  expect(new Set(colors).size).toBe(15);
});
