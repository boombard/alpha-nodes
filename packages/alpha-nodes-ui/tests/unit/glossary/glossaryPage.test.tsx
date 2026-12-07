import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "@/App";
import { parseHash } from "@/router";
import { glossaryHref } from "@/generic/glossary/GlossaryProvider";
import { CAMPAIGN_ID, loadGlossary } from "../helpers/fixture";
import { renderThemed } from "../helpers/render";

/** Serve `export` at /api/glossary and the campaign's glossary route with `origin`. */
function stubGlossary(origin: "snapshot" | "current" = "current", edit?: (g: ReturnType<typeof loadGlossary>) => void) {
  const g = loadGlossary();
  edit?.(g);
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    if (path === "/api/glossary" || path === `/api/campaigns/${CAMPAIGN_ID}/glossary` || path === "/api/runs/r1/glossary") {
      return new Response(JSON.stringify(g), { headers: { "X-Glossary-Origin": origin } });
    }
    return new Response("{}", { status: 404 });
  }));
  return g;
}
afterEach(() => vi.unstubAllGlobals());

const open = (hash: string) => { window.location.hash = hash; renderThemed(<App />); };

test("routes parse and build: #/glossary[/term] and #/campaigns/<id>/glossary[/term]", () => {
  expect(parseHash("#/glossary")).toEqual({ page: "glossary" });
  expect(parseHash("#/glossary/fcf")).toEqual({ page: "glossary", term: "fcf" });
  expect(parseHash("#/campaigns/c1/glossary/fcf")).toEqual({ page: "glossary", campaignId: "c1", term: "fcf" });
  expect(parseHash("#/runs/r1/glossary")).toEqual({ page: "glossary", runId: "r1" });
  expect(parseHash("#/runs/r1/glossary/fcf")).toEqual({ page: "glossary", runId: "r1", term: "fcf" });
  expect(parseHash("#/runs/r1/graph")).toEqual({ page: "graph", runId: "r1" });
  expect(glossaryHref()).toBe("#/glossary");
  expect(glossaryHref("fcf", undefined, "r 1")).toBe("#/runs/r%201/glossary/fcf");
  expect(glossaryHref("fcf", "c1", "r1")).toBe("#/runs/r1/glossary/fcf");
  expect(glossaryHref("fcf", "c 1")).toBe("#/campaigns/c%201/glossary/fcf");
});

test("entries are grouped by category and a draft entry shows its badge", async () => {
  const g = stubGlossary();
  open("#/glossary");
  const categories = [...new Set(g.entries.map((e) => e.category))];
  for (const c of categories) expect(await screen.findByRole("heading", { name: c })).toBeInTheDocument();
  const capex = screen.getByTestId("entry-capex");
  expect(within(capex).getByText("Capital expenditure")).toBeInTheDocument();
  expect(within(capex).getByText("draft")).toBeInTheDocument();
  expect(within(screen.getByRole("heading", { name: g.entries.find((e) => e.id === "capex")!.category }).closest("section")!).getByTestId("entry-capex")).toBeInTheDocument();
});

test("a verified entry shows a verified badge", async () => {
  stubGlossary("current", (g) => { g.entries.find((e) => e.id === "capex")!.status = "verified"; });
  open("#/glossary");
  expect(within(await screen.findByTestId("entry-capex")).getByText("verified")).toBeInTheDocument();
});

test("search filters by name, abbreviation and alias", async () => {
  stubGlossary();
  open("#/glossary");
  const search = await screen.findByRole("searchbox", { name: /search/i });
  await userEvent.type(search, "MDD"); // abbreviation of max-drawdown
  expect(screen.getByTestId("entry-max-drawdown")).toBeInTheDocument();
  expect(screen.queryByTestId("entry-capex")).toBeNull();
  await userEvent.clear(search);
  await userEvent.type(search, "loosely"); // alias of fcf
  expect(screen.getByTestId("entry-fcf")).toBeInTheDocument();
  expect(screen.queryByTestId("entry-max-drawdown")).toBeNull();
  await userEvent.clear(search);
  await userEvent.type(search, "capital expenditure");
  expect(screen.getByTestId("entry-capex")).toBeInTheDocument();
  await userEvent.clear(search);
  await userEvent.type(search, "zzzz-nothing");
  expect(screen.getByText(/no entries match/i)).toBeInTheDocument();
});

test("an entry renders its sections as Markdown with KaTeX and glossary links", async () => {
  stubGlossary();
  open("#/glossary");
  const entry = await screen.findByTestId("entry-debt-to-equity");
  expect(entry.querySelector(".katex")).not.toBeNull();
  expect(within(entry).getByRole("link", { name: "period window" })).toHaveAttribute("href", "#/glossary/period-window");
});

test("#/glossary/<term> scrolls to and highlights the entry", async () => {
  stubGlossary();
  const scroll = vi.fn();
  Element.prototype.scrollIntoView = scroll;
  open("#/glossary/fcf");
  const entry = await screen.findByTestId("entry-fcf");
  await waitFor(() => expect(entry).toHaveAttribute("data-highlighted", "true"));
  expect(scroll).toHaveBeenCalled();
  expect(screen.getByTestId("entry-capex")).not.toHaveAttribute("data-highlighted");
});

test("a campaign's glossary says when it is the current glossary, not a snapshot", async () => {
  stubGlossary("current");
  open(`#/campaigns/${CAMPAIGN_ID}/glossary`);
  expect(await screen.findByText("current glossary (this campaign has no snapshot)")).toBeInTheDocument();
});

test("a campaign's snapshot glossary has no such note", async () => {
  stubGlossary("snapshot");
  open(`#/campaigns/${CAMPAIGN_ID}/glossary`);
  await screen.findByTestId("entry-capex");
  expect(screen.queryByText(/no snapshot/)).toBeNull();
});

test("the home app bar links to the glossary", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response("[]")));
  open("#/");
  expect(await screen.findByRole("link", { name: "Glossary" })).toHaveAttribute("href", "#/glossary");
});

test("a failing glossary fetch shows an error on the page, not Loading forever", async () => {
  const log = vi.spyOn(console, "error").mockImplementation(() => {});
  vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 500 })));
  open("#/glossary");
  expect(await screen.findByText(/Could not load the glossary/)).toBeInTheDocument();
  expect(screen.queryByText("Loading…")).toBeNull();
  expect(log).toHaveBeenCalled();
  log.mockRestore();
});

test("the run glossary page renders the run's snapshot, without the current-glossary note", async () => {
  stubGlossary("snapshot", (g) => { g.entries = g.entries.filter((e) => e.id === "fcf"); });
  open("#/runs/r1/glossary/fcf");
  expect(await screen.findByTestId("entry-fcf")).toHaveAttribute("data-highlighted", "true");
  expect(screen.queryByTestId("entry-capex")).toBeNull();
  expect(screen.queryByText(/no snapshot/)).toBeNull();
  expect(fetch).toHaveBeenCalledWith("/api/runs/r1/glossary", expect.anything());
});

test("a run without a snapshot shows the current glossary with a note", async () => {
  stubGlossary("current");
  open("#/runs/r1/glossary");
  expect(await screen.findByText("current glossary (this run has no snapshot)")).toBeInTheDocument();
  expect(screen.getByTestId("entry-capex")).toBeInTheDocument();
});
