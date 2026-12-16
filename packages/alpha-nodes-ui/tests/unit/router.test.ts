import { EMPTY_LIST } from "@/generic/listState";
import { backtestHref, backtestsHref, campaignHref, candidateHref, companyHref, graphHref, homeHref, parseHash, routeList, summaryHref } from "@/router";

test("run routes parse and round trip with the list state", () => {
  expect(parseHash("")).toEqual({ page: "home" });
  expect(parseHash("#/")).toEqual({ page: "home" });
  expect(parseHash("#/runs/r1")).toEqual({ page: "summary", runId: "r1", list: EMPTY_LIST });
  expect(parseHash("#/runs/r1/graph")).toEqual({ page: "graph", runId: "r1" });
  const list = { ...EMPTY_LIST, q: "a b", presets: ["flags"] };
  const href = candidateHref("r 1", "S/1", list);
  expect(parseHash(href)).toEqual({ page: "candidate", runId: "r 1", id: "S/1", list });
  expect(parseHash(summaryHref("r1", list))).toEqual({ page: "summary", runId: "r1", list });
});

test("hrefs", () => {
  expect(homeHref()).toBe("#/");
  expect(summaryHref("r1")).toBe("#/runs/r1");
  expect(graphHref("r1")).toBe("#/runs/r1/graph");
});

test("unknown hashes mean home", () => {
  expect(parseHash("#/nonsense/x")).toEqual({ page: "home" });
  expect(parseHash("#/runs")).toEqual({ page: "home" });
});

test("campaign routes parse the tab and the list state, and round trip", () => {
  const list = { ...EMPTY_LIST, q: "uk", presets: ["accepted"], sort: { field: "valuation.pe", dir: "asc" as const } };
  expect(parseHash("#/campaigns/c1")).toEqual({ page: "campaign", campaignId: "c1", tab: "overview", list: EMPTY_LIST });
  expect(parseHash("#/campaigns/c1/cost")).toEqual({ page: "campaign", campaignId: "c1", tab: "cost", list: EMPTY_LIST });
  expect(parseHash("#/campaigns/c1/portfolio")).toEqual({ page: "campaign", campaignId: "c1", tab: "portfolio", list: EMPTY_LIST });
  expect(parseHash("#/campaigns/c1/bogus")).toEqual({ page: "campaign", campaignId: "c1", tab: "overview", list: EMPTY_LIST });
  expect(campaignHref("c 1")).toBe("#/campaigns/c%201");
  expect(campaignHref("c1", "runs")).toBe("#/campaigns/c1/runs");
  const href = campaignHref("c1", "companies", list);
  expect(parseHash(href)).toEqual({ page: "campaign", campaignId: "c1", tab: "companies", list });
  expect(routeList(parseHash(href))).toEqual(list);
});

test("companyHref addresses a company under its campaign and carries the list state", () => {
  const list = { ...EMPTY_LIST, presets: ["rejected"] };
  expect(companyHref("c1", "VOD.L")).toBe("#/campaigns/c1/companies/VOD.L");
  expect(companyHref("c1", "VOD.L", list)).toBe("#/campaigns/c1/companies/VOD.L?preset=rejected");
});

test("backtest routes parse and round trip", () => {
  expect(parseHash("#/backtests")).toEqual({ page: "backtests" });
  expect(parseHash("#/backtests/bt-1")).toEqual({ page: "backtest", backtestId: "bt-1" });
  expect(parseHash(backtestsHref())).toEqual({ page: "backtests" });
  expect(parseHash(backtestHref("bt 1"))).toEqual({ page: "backtest", backtestId: "bt 1" });
});
