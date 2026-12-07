import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "@/App";
import { CitedValue } from "@/generic/CitedValue";
import type { CitedView } from "@/generic/types/contracts";
import { Facts } from "@/generic/Facts";
import { GlossaryProvider } from "@/generic/glossary/GlossaryProvider";
import { TermLabel } from "@/generic/glossary/TermLabel";
import { campaignHash, CAMPAIGN_ID, loadCampaignTable, loadCampaignView, loadGlossary } from "../helpers/fixture";
import { renderThemed } from "../helpers/render";
import accepted from "../../../fixtures/company-accepted.json";

const FCF = loadGlossary().entries.find((e) => e.id === "fcf")!;

/** Serve `routes` (path -> body or Response) like the API; anything else is a 404. */
function stub(routes: Record<string, unknown>) {
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    const hit = routes[path];
    if (hit === undefined) return new Response("{}", { status: 404 });
    return hit instanceof Response ? hit : new Response(JSON.stringify(hit));
  }));
}
const glossaryResponse = (origin: string) =>
  new Response(JSON.stringify(loadGlossary()), { headers: { "X-Glossary-Origin": origin } });

afterEach(() => vi.unstubAllGlobals());

test("a known term is a link to its entry with the summary as a tooltip", async () => {
  stub({ [`/api/campaigns/${CAMPAIGN_ID}/glossary`]: glossaryResponse("snapshot") });
  renderThemed(<GlossaryProvider scope={{ campaignId: CAMPAIGN_ID }}><TermLabel label="Free cash flow" term="fcf" /></GlossaryProvider>);
  const link = await screen.findByRole("link", { name: "Free cash flow" });
  expect(link).toHaveAttribute("href", `#/campaigns/${CAMPAIGN_ID}/glossary/fcf`);
  await userEvent.hover(link);
  expect(await screen.findByRole("tooltip")).toHaveTextContent(FCF.summary);
});

test("an unknown or null term is plain text", async () => {
  stub({ "/api/glossary": glossaryResponse("current") });
  renderThemed(
    <GlossaryProvider scope={{}}>
      <p><TermLabel label="Mystery" term="no-such-term" /></p><p><TermLabel label="Nothing" term={null} /></p><p><TermLabel label="Absent" term={undefined} /></p>
    </GlossaryProvider>,
  );
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  expect(screen.getByText("Mystery")).toBeInTheDocument();
  expect(screen.queryByRole("link")).toBeNull();
});

test("without a provider (or when the glossary cannot load) the label is plain text", async () => {
  renderThemed(<TermLabel label="Bare" term="fcf" />);
  expect(screen.queryByRole("link")).toBeNull();
  const log = vi.spyOn(console, "error").mockImplementation(() => {});
  stub({});
  renderThemed(<GlossaryProvider scope={{}}><TermLabel label="Failed load" term="fcf" /></GlossaryProvider>);
  await waitFor(() => expect(log).toHaveBeenCalled()); // the failure is logged, not swallowed
  expect(screen.getByText("Failed load")).toBeInTheDocument();
  expect(screen.queryByRole("link")).toBeNull();
  log.mockRestore();
});

test("a run's glossary scope fetches the run's glossary route", async () => {
  stub({ "/api/runs/r%201/glossary": glossaryResponse("snapshot") });
  renderThemed(<GlossaryProvider scope={{ runId: "r 1" }}><TermLabel label="FCF" term="fcf" /></GlossaryProvider>);
  expect(await screen.findByRole("link", { name: "FCF" })).toHaveAttribute("href", "#/runs/r%201/glossary/fcf");
});

test("Facts links a fact's label when it has a term", async () => {
  stub({ "/api/glossary": glossaryResponse("current") });
  renderThemed(<GlossaryProvider scope={{}}><Facts facts={[{ label: "FCF", term: "fcf", value: "1" }, { label: "Plain", value: "2" }]} /></GlossaryProvider>);
  expect(await screen.findByRole("link", { name: "FCF" })).toBeInTheDocument();
  expect(screen.getByText("Plain")).toBeInTheDocument();
});

const citedBase: CitedView = {
  id: "h:x", cite: "x", source_hash: "h", kind: "model", table: null, json_value: {}, display: null, terms: {}, chart: null,
};

test("a cited field with a term links to its entry", async () => {
  stub({ "/api/glossary": glossaryResponse("current") });
  const cited: CitedView = { ...citedBase, json_value: { fcf: 1, other: 2 }, terms: { fcf: "fcf" } };
  renderThemed(<GlossaryProvider scope={{}}><CitedValue cited={cited} /></GlossaryProvider>);
  expect(await screen.findByRole("link", { name: "fcf" })).toHaveAttribute("href", "#/glossary/fcf");
  expect(screen.getByText("other")).toBeInTheDocument();
});

test("a cited table column with a term links to its entry in the header", async () => {
  stub({ "/api/glossary": glossaryResponse("current") });
  const cited: CitedView = {
    ...citedBase, kind: "frame",
    table: { columns: ["fcf", "plain"], rows: [[1, 2]], total_rows: 1, truncated: false, units: {}, display_rows: null },
    terms: { fcf: "fcf" },
  } as unknown as CitedView;
  renderThemed(<GlossaryProvider scope={{}}><CitedValue cited={cited} /></GlossaryProvider>);
  expect(await screen.findByRole("link", { name: "fcf" })).toHaveAttribute("href", "#/glossary/fcf");
});

class FakeEventSource {
  onopen = null; onmessage = null; onerror = null;
  close() {}
}

function stubCampaign() {
  vi.stubGlobal("EventSource", FakeEventSource);
  const base = `/api/campaigns/${CAMPAIGN_ID}`;
  stub({
    [base]: loadCampaignView(),
    [`${base}/table`]: loadCampaignTable(),
    [`${base}/glossary`]: glossaryResponse("snapshot"),
    [`${base}/companies/BP.L`]: accepted,
  });
}

test("a campaign table header with a term links to the campaign's glossary entry", async () => {
  stubCampaign();
  window.location.hash = campaignHash("/companies");
  renderThemed(<App />);
  const link = await screen.findByRole("link", { name: "Debt to equity" });
  expect(link).toHaveAttribute("href", `#/campaigns/${CAMPAIGN_ID}/glossary/debt-to-equity`);
  expect(screen.getByText("Name")).toBeInTheDocument(); // a column without a term stays text
});

test("a statement line with a term links to its entry", async () => {
  stubCampaign();
  window.location.hash = campaignHash("/companies/BP.L/financials");
  renderThemed(<App />);
  const label = (accepted as { financials: { lines: { label: string; term: string }[] } }).financials.lines.find((l) => l.term === "revenue")!.label;
  const link = await screen.findByRole("link", { name: label });
  expect(link).toHaveAttribute("href", `#/campaigns/${CAMPAIGN_ID}/glossary/revenue`);
});
