import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "@/App";
import { orderedCandidateIds } from "@/pages/runColumns";
import { listFromQuery } from "@/generic/listState";
import { loadRunList, loadToyRun, RUN_ID, runHash } from "../helpers/fixture";
import { renderThemed } from "../helpers/render";

/** Serve the fixtures like the API: the runs list and the toy run's view; anything else is a 404. */
function stubApi() {
  const run = loadToyRun();
  const fetchMock = vi.fn(async (path: string) => {
    if (path === "/api/runs") return new Response(JSON.stringify(loadRunList()));
    if (path === `/api/runs/${RUN_ID}`) return new Response(JSON.stringify(run));
    return new Response("{}", { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

test("the runs list shows every run and links to its summary", async () => {
  stubApi();
  renderThemed(<App />);
  const grid = await screen.findByRole("grid", { name: "Runs" });
  const link = await within(grid).findByRole("link", { name: RUN_ID });
  expect(link).toHaveAttribute("href", runHash());
  expect(loadRunList().length).toBeGreaterThan(1);
  expect(within(grid).getAllByRole("row").length).toBe(loadRunList().length + 1); // header + rows
});

test("a run's summary lists its candidates and shows the run header", async () => {
  stubApi();
  window.location.hash = runHash();
  renderThemed(<App />);
  const grid = await screen.findByRole("grid", { name: "Candidates" });
  for (const id of loadToyRun().candidates.map((c) => c.id)) {
    expect(await within(grid).findByRole("link", { name: id })).toHaveAttribute("href", runHash(`/candidate/${id}`));
  }
  expect(screen.getByText(`Run ${RUN_ID}`, { selector: "div" })).toBeInTheDocument();
});

test("the candidate page's Previous/Next follow the list order in the hash", async () => {
  stubApi();
  const query = "sort=share:asc";
  const order = orderedCandidateIds(loadToyRun(), listFromQuery(query));
  const middle = order[1];
  window.location.hash = runHash(`/candidate/${middle}?${query}`);
  renderThemed(<App />);
  expect(await screen.findByText(`2 of ${order.length}`)).toBeInTheDocument();
  const q = "?sort=share%3Aasc";
  expect(screen.getByRole("link", { name: /previous/i })).toHaveAttribute("href", runHash(`/candidate/${order[0]}${q}`));
  expect(screen.getByRole("link", { name: /next/i })).toHaveAttribute("href", runHash(`/candidate/${order[2]}${q}`));
  expect(screen.getByRole("link", { name: /back to list/i })).toHaveAttribute("href", runHash(q));
});

test("the plan graph renders one node per plan node name", async () => {
  stubApi();
  window.location.hash = runHash("/graph");
  const { container } = renderThemed(<App />);
  await screen.findByRole("heading", { name: "Plan graph" });
  const names = new Set(loadToyRun().plan.nodes.map((n) => n.key.name));
  await waitFor(() => expect(container.querySelectorAll(".react-flow__node")).toHaveLength(names.size));
});

test("a claim's cite opens the cited value (drill-down)", async () => {
  stubApi();
  window.location.hash = runHash("/candidate/S1");
  renderThemed(<App />);
  const cite = (await screen.findAllByRole("button", { name: "growth_rate" }))[0];
  await userEvent.click(cite);
  expect(within(screen.getByRole("dialog", { name: /growth_rate/ })).getByText(/0\.1244/)).toBeInTheDocument();
});

test("an unknown run shows an error", async () => {
  stubApi();
  window.location.hash = "#/runs/nope";
  renderThemed(<App />);
  expect(await screen.findByText(/Could not load the run: .*404/)).toBeInTheDocument();
});

test("a busy store shows 'store busy, retrying'", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 503, headers: { "Retry-After": "60" } })));
  window.location.hash = runHash();
  renderThemed(<App />);
  expect(await screen.findByText(/store busy, retrying/i)).toBeInTheDocument();
});

test("a failed refresh keeps the run page and shows an inline alert", async () => {
  const run = loadToyRun();
  run.source = { ...run.source, live: true };
  let calls = 0;
  class Es { onmessage: (() => void) | null = null; onerror = null; onopen = null; close() {} constructor() { esInstances.push(this); } }
  const esInstances: Es[] = [];
  vi.stubGlobal("EventSource", Es);
  vi.stubGlobal("fetch", vi.fn(async () =>
    ++calls === 1 ? new Response(JSON.stringify(run)) : new Response("{}", { status: 500 })));
  window.location.hash = runHash();
  renderThemed(<App />);
  await screen.findByRole("grid", { name: "Candidates" });
  esInstances[0].onmessage?.();
  expect(await screen.findByText(/Could not refresh the run: .*500/, {}, { timeout: 3000 })).toBeInTheDocument();
  expect(screen.getByRole("grid", { name: "Candidates" })).toBeInTheDocument();
});
