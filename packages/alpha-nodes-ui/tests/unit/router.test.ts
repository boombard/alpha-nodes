import { EMPTY_LIST } from "@/generic/listState";
import { candidateHref, graphHref, parseHash, runsHref, summaryHref } from "@/router";

test("run routes parse and round trip with the list state", () => {
  expect(parseHash("")).toEqual({ page: "runs" });
  expect(parseHash("#/")).toEqual({ page: "runs" });
  expect(parseHash("#/runs/r1")).toEqual({ page: "summary", runId: "r1", list: EMPTY_LIST });
  expect(parseHash("#/runs/r1/graph")).toEqual({ page: "graph", runId: "r1" });
  const list = { ...EMPTY_LIST, q: "a b", presets: ["flags"] };
  const href = candidateHref("r 1", "S/1", list);
  expect(parseHash(href)).toEqual({ page: "candidate", runId: "r 1", id: "S/1", list });
  expect(parseHash(summaryHref("r1", list))).toEqual({ page: "summary", runId: "r1", list });
});

test("hrefs", () => {
  expect(runsHref()).toBe("#/");
  expect(summaryHref("r1")).toBe("#/runs/r1");
  expect(graphHref("r1")).toBe("#/runs/r1/graph");
});

test("unknown hashes mean the runs list", () => {
  expect(parseHash("#/nonsense/x")).toEqual({ page: "runs" });
  expect(parseHash("#/runs")).toEqual({ page: "runs" });
});
