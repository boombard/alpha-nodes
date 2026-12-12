import { cleanup, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "@/App";
import { EMPTY_LIST, listToQuery } from "@/generic/listState";
import type { CompanyView } from "@/generic/types/contracts";
import { finalStageOf, orderedCompanyIds } from "@/pages/campaign/columns";
import { statusText } from "@/pages/company/status";
import { headline } from "@/pages/company/VerdictStrip";
import { campaignHash, CAMPAIGN_ID, loadCampaignTable, loadCampaignView } from "../helpers/fixture";
import { renderThemed } from "../helpers/render";
import accepted from "../../../fixtures/company-accepted.json";
import priceReject from "../../../fixtures/company-price-reject.json";
import metricReject from "../../../fixtures/company-metric-reject.json";
import { companyHref, parseHash } from "@/router";

const load = (v: unknown) => structuredClone(v) as unknown as CompanyView;
const loadAccepted = () => load(accepted);
const loadPriceReject = () => load(priceReject);

/** A stand-in EventSource (the live hooks open one per view). */
class FakeEventSource {
  onopen: (() => void) | null = null;
  onmessage: (() => void) | null = null;
  onerror: (() => void) | null = null;
  close() {}
}

/** Serve the company view (by candidate), the campaign table and the campaign view like the API. */
function stubApi(companies: CompanyView[]) {
  vi.stubGlobal("EventSource", FakeEventSource);
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    const base = `/api/campaigns/${CAMPAIGN_ID}`;
    if (path === base) return new Response(JSON.stringify(loadCampaignView()));
    if (path === `${base}/table`) return new Response(JSON.stringify(loadCampaignTable()));
    const c = companies.find((x) => path === `${base}/companies/${encodeURIComponent(x.candidate)}`);
    return c ? new Response(JSON.stringify(c)) : new Response("{}", { status: 404 });
  }));
}
afterEach(() => vi.unstubAllGlobals());

async function openCompany(view: CompanyView, tab = "", query = "", others: CompanyView[] = []) {
  stubApi([view, ...others]);
  window.location.hash = `${campaignHash(`/companies/${encodeURIComponent(view.candidate)}${tab}`)}${query}`;
  renderThemed(<App />);
  await screen.findByRole("heading", { level: 1 });
}

test("accepted company: the header shows name, venue, currencies and the business summary", async () => {
  const view = loadAccepted();
  await openCompany(view);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toContain(view.header.name);
  expect(screen.getByTestId("ticker").textContent).toBe("BP.L");
  expect(screen.getByTestId("profile-profile.exchange").textContent).toBe("XLON");
  for (const key of ["profile.trading_currency", "profile.reporting_currency"]) {
    const fact = view.header.profile.find((f) => f.key === key)!;
    expect(screen.getByTestId(`profile-${key}`).textContent).toBe(fact.display);
  }
  expect(screen.getByTestId("business-summary").textContent).toBe(view.header.business_summary);
  expect(screen.getByTestId("data-date").textContent).toContain(view.header.data_date!);
  expect(screen.getByTestId("profile-profile.sector").textContent).toBe("Energy");
  const metric = view.header.key_metrics.find((m) => m.key === "momentum.total_return")!;
  expect(screen.getByTestId("metric-momentum.total_return").textContent).toBe(metric.display);
  expect(screen.getByTestId("outcome-chip").textContent).toBe("pass");
  expect(screen.getByTestId("headline").textContent).toBe("Passed at review: no rejecting flags");  // rule named like its stage: said once
  expect(screen.getByTestId("lens-price_behaviour").textContent).toMatch(/^stance 1, confidence /);
  expect(screen.getByTestId("overall-stance").textContent).toBe(String(view.verdict.overall_stance!.toFixed(2)));
  expect(screen.getByTestId("review-flags").textContent).toBe("0");
});

test("the details are on Overview only, below the tabs; every tab has the identity header and the verdict strip", async () => {
  const view = loadAccepted();
  await openCompany(view);
  expect(screen.getByTestId("business-summary")).toBeInTheDocument();
  expect(screen.getByTestId("metric-momentum.total_return")).toBeInTheDocument();
  expect(screen.getByTestId("compact-line")).toBeInTheDocument();
  const tabs = screen.getByRole("tablist");
  expect(tabs.compareDocumentPosition(screen.getByTestId("business-summary")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(tabs.compareDocumentPosition(screen.getByTestId("ticker")) & Node.DOCUMENT_POSITION_PRECEDING).toBeTruthy();
  for (const [label, path] of [["Financials", "financials"], ["Price", "price"], ["Verdicts & claims", "verdicts"], ["Review", "review"], ["Data", "data"]]) {
    await userEvent.click(screen.getByRole("tab", { name: label }));
    await waitFor(() => expect(window.location.hash).toContain(`/${path}`));
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain(view.header.name);
    expect(screen.getByTestId("ticker").textContent).toBe("BP.L");
    expect(screen.getByTestId("compact-line").textContent).toBe("Exchange XLON · Trading currency GBP · Reporting currency USD");
    expect(screen.queryByTestId("business-summary")).toBeNull();
    expect(screen.queryByTestId("metric-momentum.total_return")).toBeNull();
    expect(screen.queryByTestId("data-date")).toBeNull();
    expect(screen.getByTestId("outcome-chip")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: `Campaign ${CAMPAIGN_ID}` })).toBeInTheDocument();
  }
});

test("a cite shown in a key metric switches to Overview and highlights the metric in the full header", async () => {
  const view = loadAccepted();
  const id = Object.keys(view.verdicts.cited).find((k) => k.endsWith("profitability.roe_mean"))!;
  expect(view.verdicts.anchors[id]).toBe("overview#profitability.roe_mean");
  Element.prototype.scrollIntoView = vi.fn();
  await openCompany(view, "/verdicts");
  expect(screen.queryByTestId("metric-profitability.roe_mean")).toBeNull();
  await userEvent.click(await screen.findByRole("button", { name: "show profitability.roe_mean in Overview" }));
  const metric = await screen.findByTestId("metric-profitability.roe_mean");
  const target = document.getElementById("overview-profitability.roe_mean")!;
  expect(target.contains(metric)).toBe(true);
  await waitFor(() => expect(target).toHaveAttribute("data-highlighted", "true"));
});

test("key metrics no stage of the campaign uses are hidden; those explaining a rejection stay", async () => {
  const accepted = loadAccepted();
  // The price metrics are now computed by the viewer, so mark one metric as no stage's.
  const target = accepted.header.key_metrics.find((m) => m.key === "fundamental_trend.revenue_cagr_3y")!;
  target.status = { state: "not_fetched", stage: null, lenses: [], error: null, derived: [] };
  const unused = accepted.header.key_metrics.filter((m) => m.status.state === "not_fetched" && m.status.stage == null);
  expect(unused.length).toBeGreaterThan(0);
  await openCompany(accepted);
  for (const m of unused) expect(screen.queryByTestId(`metric-${m.key}`)).toBeNull();
  expect(screen.getByTestId("metric-momentum.total_return")).toBeInTheDocument();
  cleanup();
  const rejected = loadPriceReject();
  const explained = rejected.header.key_metrics.find((m) => m.status.state === "not_fetched" && m.status.stage != null)!;
  await openCompany(rejected);
  expect(screen.getByTestId(`metric-${explained.key}`).textContent).toMatch(/^Not fetched at this stage \(rejected at stage\[0\]/);
});

test("a long business summary is clamped with a Show more / Show less toggle, still as text", async () => {
  const view = loadAccepted();
  view.header.business_summary = `${"A long description <b>in html</b>. ".repeat(20)}`;
  await openCompany(view);
  const summary = screen.getByTestId("business-summary");
  expect(summary).toHaveAttribute("data-clamped", "true");
  expect(summary.textContent).toBe(view.header.business_summary);
  await userEvent.click(screen.getByRole("button", { name: "Show more" }));
  expect(summary).toHaveAttribute("data-clamped", "false");
  await userEvent.click(screen.getByRole("button", { name: "Show less" }));
  expect(summary).toHaveAttribute("data-clamped", "true");
  expect(document.querySelector("b")).toBeNull();
});

test("a short business summary has no toggle", async () => {
  const view = loadAccepted();
  view.header.business_summary = "Short.";
  await openCompany(view);
  expect(screen.queryByRole("button", { name: /Show (more|less)/ })).toBeNull();
});

test("the headline names a rule once when it matches the stage, and says no decision for an undecided company", () => {
  const v = loadAccepted().verdict;
  expect(headline({ ...v, stopped_at: "review", rule: "review", reason: "ok" })).toBe("Passed at review: ok");
  expect(headline({ ...v, outcome: "reject", stopped_at: "stage[1]", rule: "metric_gate", reason: "thin" })).toBe("Rejected at stage[1] by metric_gate: thin");
  expect(headline({ ...v, outcome: null, stopped_at: null, rule: null, reason: null })).toBe("No decision yet");
});

test("the Review tab shows the fit and gaps points", async () => {
  const view = loadAccepted();
  await openCompany(view, "/review");
  const review = view.review.review!;
  expect(review.fit?.length).toBeGreaterThan(0);
  expect(review.gaps?.length).toBeGreaterThan(0);
  expect(await screen.findByText(review.summary)).toBeInTheDocument();
  expect(screen.getByText(review.fit![0].text)).toBeInTheDocument();
  expect(screen.getByText(review.gaps![0].text)).toBeInTheDocument();
});

test("the business summary is text, never HTML", async () => {
  const view = loadAccepted();
  view.header.business_summary = "<img src=x onerror=alert(1)><b>bold</b>";
  await openCompany(view);
  expect(screen.getByTestId("business-summary").textContent).toBe(view.header.business_summary);
  expect(document.querySelector("img[src='x']")).toBeNull();
});

test("financials: one row per line, one column per period, display strings, currency and scale in the caption", async () => {
  const view = loadAccepted();
  view.financials.lines[0].caveats[1] = ["revenue uses this older period"];
  await openCompany(view, "/financials");
  const table = await screen.findByRole("table", { name: "Financial statements" });
  const f = view.financials;
  expect(within(table).getAllByRole("columnheader")).toHaveLength(1 + f.periods.length);
  const bodyRows = within(table).getAllByRole("row").slice(1);
  expect(bodyRows).toHaveLength(f.lines.length);
  const revenue = f.lines[0];
  f.periods.forEach((p, i) => {
    expect(screen.getByTestId(`financials-${revenue.key}-${p}`).textContent).toContain(revenue.display[i]!);
  });
  expect(table.querySelector("caption")!.textContent).toContain(`${f.currency}, ${f.scale}`);
  expect(table.querySelector("caption")!.textContent).toContain(f.periods[0]);
  expect(screen.getByTestId(`caveat-${revenue.key}-${f.periods[1]}`).getAttribute("aria-label")).toContain("older period");
  expect(document.getElementById(`financials-${revenue.key}`)).not.toBeNull();
});

test("price tab renders the charts and facts; valuation shown", async () => {
  const view = loadAccepted();
  await openCompany(view, "/price");
  await waitFor(() => expect(screen.getByText(view.price.charts[0].title)).toBeInTheDocument());
  expect(screen.getByText(view.price.charts[1].title)).toBeInTheDocument();
  const fact = view.price.facts[0];
  expect(screen.getByTestId(`fact-${fact.key}`).textContent).toBe(fact.display);
});

test("a valuation chart with no value shows a note; one with a single value is drawn; every point reason is listed (BP.L)", async () => {
  const view = loadAccepted();
  const [pe, ey] = view.price.valuation_charts;
  expect(Object.values(pe.series).flat().filter((y) => y != null)).toHaveLength(0);
  expect(Object.values(ey.series).flat().filter((y) => y != null)).toHaveLength(1);
  await openCompany(view, "/price");
  const notes = await screen.findAllByTestId("chart-note");
  expect(notes.map((n) => n.textContent)).toEqual([
    `${pe.title}: no values to draw (0 of ${pe.x.length} periods have one).`,
  ]);
  expect(screen.getByText(ey.title)).toBeInTheDocument(); // one value is drawn as a point
  for (const chart of [pe, ey]) {
    for (const [i, note] of Object.values(chart.notes ?? {})[0].entries()) {
      if (note) expect(screen.getAllByText(`${chart.x[i]}: ${note}`).length).toBeGreaterThan(0);
    }
  }
  expect(screen.getByText(view.price.charts[0].title)).toBeInTheDocument();
});

test("a drawn valuation chart lists its noted points under the line", async () => {
  const view = loadAccepted();
  const drawn = {
    title: "Drawn",
    x: ["2023-03-31", "2024-03-30", "2025-03-31"],
    series: { pe: [10, null, 12] },
    notes: { pe: [null, "no price on or before 2024-03-30", null] },
  };
  view.price.valuation_charts = [drawn];
  await openCompany(view, "/price");
  expect(screen.getByText("Drawn")).toBeInTheDocument();
  expect(screen.queryByTestId("chart-note")).toBeNull();
  expect(screen.getByText("2024-03-30: no price on or before 2024-03-30")).toBeInTheDocument();
});

test("fact labels use glossary names, not humanised field names", async () => {
  const view = loadAccepted();
  await openCompany(view, "/price");
  const labels = [...view.price.facts, ...view.price.valuation_facts].map((f) => f.label);
  for (const bad of ["Ma", "Pct above ma", "Ma slope", "Annualised", "Pe", "Fx rate"]) expect(labels).not.toContain(bad);
  expect(labels).toContain("Realised volatility");
});

test("header shows each attribute once, with consistent labels", async () => {
  const view = loadAccepted();
  await openCompany(view);
  expect(screen.getAllByText("Sector")).toHaveLength(1);
  expect(screen.getAllByText("Exchange")).toHaveLength(1);
  expect(screen.queryByTestId("attr-sector")).toBeNull();
  expect(screen.queryByTestId("attr-exchange")).toBeNull();
  expect(screen.queryByTestId("attr-company_country")).toBeNull();
  expect(screen.getByTestId("attr-listing_country").textContent).toBe("GB");
  expect(screen.getByText("Listing country")).toBeInTheDocument();
  expect(screen.getByText("Company country")).toBeInTheDocument();
  expect(screen.getByTestId("attr-un_region").textContent).toBe("Europe");
  expect(screen.getByText("UN region")).toBeInTheDocument();
});

test("the statement has one units caption", async () => {
  const view = loadAccepted();
  await openCompany(view, "/financials");
  await screen.findByRole("table", { name: "Financial statements" });
  expect(screen.queryByText(/amounts in/)).toBeNull();
  expect(view.financials.notes).toEqual([]);
});

test("verdicts tab shows the claims; review tab shows the review", async () => {
  const view = loadAccepted();
  await openCompany(view, "/verdicts");
  const claim = view.verdicts.candidate!.record.dossier.verdicts[0].claims![0];
  expect(await screen.findByText(claim.text)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("tab", { name: "Review" }));
  expect(await screen.findByLabelText("Review")).toHaveTextContent(view.review.review!.summary);
});

test("price-gate reject: Price filled; Financials says not fetched at this stage and has no table", async () => {
  const view = loadPriceReject();
  await openCompany(view, "/financials");
  const text = statusText(view.financials.status, view.verdict)!;
  expect(text).toMatch(/^Not fetched at this stage \(rejected at stage\[0\], /);
  expect((await screen.findAllByText(text)).length).toBeGreaterThan(0);
  expect(screen.queryByRole("table", { name: "Financial statements" })).toBeNull();
  expect(screen.getByTestId("lens-quality_value").textContent).toBe("not run (stage[2])");
  expect(screen.getByTestId("headline").textContent).toMatch(/^Rejected at stage\[0\] by lens_gate: /);
  await userEvent.click(screen.getByRole("tab", { name: "Price" }));
  await waitFor(() => expect(screen.getByText(view.price.charts[0].title)).toBeInTheDocument());
});

test("metric-gate reject: Financials filled, strip names stage[1] and metric_gate, lenses not run at their stages", async () => {
  const view = load(metricReject);
  await openCompany(view, "/financials");
  expect(await screen.findByRole("table", { name: "Financial statements" })).toBeInTheDocument();
  expect(screen.getByTestId("outcome-chip").textContent).toBe("reject");
  expect(screen.getByTestId("headline").textContent).toMatch(/^Rejected at stage\[1\] by metric_gate: /);
  // A node-stage reject has no dossier: each lens is "not run" at the stage that runs it.
  expect(screen.getByTestId("lens-price_behaviour").textContent).toBe("not run (stage[0])");
  expect(screen.getByTestId("lens-quality_value").textContent).toBe("not run (stage[2])");
});

test("statusText covers each state", () => {
  const v = loadPriceReject().verdict;
  const s = { state: "ok" as const, stage: null, lenses: [], error: null, derived: [] };
  expect(statusText(s, v)).toBeNull();
  expect(statusText({ ...s, state: "failed", error: "boom" }, v)).toBe("Failed: boom");
  expect(statusText({ ...s, state: "unavailable", error: "store in use" }, v)).toBe("Unavailable: store in use");
  expect(statusText({ ...s, state: "not_fetched" }, v)).toBe("Not fetched (no stage of this campaign uses it)");
  expect(statusText({ ...s, state: "not_fetched", stage: "stage[1]", lenses: ["a", "b"] }, v))
    .toBe("Not fetched at this stage (rejected at stage[0], a, b)");
  const notYet = { ...s, state: "not_fetched" as const, stage: "stage[1]", lenses: ["a"] };
  for (const outcome of [null, "pass" as const]) {
    expect(statusText(notYet, { ...v, outcome, stopped_at: null })).toBe("Not fetched yet (a at stage[1])");
  }
  expect(statusText({ ...notYet, lenses: [] }, { ...v, outcome: null, stopped_at: null })).toBe("Not fetched yet (stage[1])");
});

test("every non-ok section shows its text and no empty table or chart", async () => {
  const view = loadAccepted();
  view.financials.status = { state: "failed", stage: null, lenses: [], error: "fetch broke", derived: [] };
  view.price.status = { state: "unavailable", stage: null, lenses: [], error: "store in use", derived: [] };
  view.data.status = { state: "failed", stage: null, lenses: [], error: "no data", derived: [] };
  await openCompany(view, "/financials");
  expect(await screen.findByText("Failed: fetch broke")).toBeInTheDocument();
  expect(screen.queryByRole("table", { name: "Financial statements" })).toBeNull();
  await userEvent.click(screen.getByRole("tab", { name: "Price" }));
  expect(await screen.findByText("Unavailable: store in use")).toBeInTheDocument();
  expect(screen.queryByText(view.price.charts[0].title)).toBeNull();
  await userEvent.click(screen.getByRole("tab", { name: "Data" }));
  expect(await screen.findByText("Failed: no data")).toBeInTheDocument();
});

test("profile unavailable shows its reason next to the attrs", async () => {
  const view = loadAccepted();
  view.header.profile_status = { state: "unavailable", stage: null, lenses: [], error: "source store in use by a running campaign", derived: [] };
  await openCompany(view);
  expect(screen.getByTestId("profile-status").textContent).toContain("Unavailable: source store in use by a running campaign");
  expect(screen.getByTestId("attr-sector").textContent).toBe("Energy");
});

test("a cite with an anchor on another tab switches to it and highlights the value", async () => {
  const view = loadAccepted();
  const cited = view.verdicts.cited;
  const id = Object.keys(cited).find((k) => k.endsWith("profitability.roe_mean"))!;
  view.verdicts.anchors[id] = "financials#revenue";
  await openCompany(view, "/verdicts");
  const scroll = vi.fn();
  Element.prototype.scrollIntoView = scroll;
  await userEvent.click(await screen.findByRole("button", { name: "show profitability.roe_mean in Financials" }));
  await waitFor(() => expect(window.location.hash).toContain("/financials"));
  const row = await screen.findByTestId("financials-revenue");
  await waitFor(() => expect(row).toHaveAttribute("data-highlighted", "true"));
  expect(row.id).toBe("financials-revenue");
  await waitFor(() => expect(scroll).toHaveBeenCalledTimes(1));
  expect(scroll.mock.contexts[0]).toBe(row);
});

test("The campaign breadcrumb, Previous and Next follow the sorted, filtered order; k of n counts the filtered list", async () => {
  const table = loadCampaignTable();
  const list = { ...EMPTY_LIST, presets: ["rejected"], sort: { field: "candidate", dir: "desc" as const } };
  const ids = orderedCompanyIds(table, list, finalStageOf(loadCampaignView()));
  expect(ids.length).toBeGreaterThan(2);
  expect(ids.length).toBeLessThan(table.rows.length);
  expect(ids).not.toContain("BP.L");
  const mid = ids[1];
  const view = { ...loadAccepted(), candidate: mid };
  await openCompany(view, "", `?${listToQuery(list)}`);
  expect(screen.getByTestId("position").textContent).toBe(`2 of ${ids.length}`);
  const hrefOf = (name: string) => screen.getByRole("link", { name }).getAttribute("href");
  expect(hrefOf("Previous")).toBe(companyHref(CAMPAIGN_ID, ids[0], list));
  expect(hrefOf("Next")).toBe(companyHref(CAMPAIGN_ID, ids[2], list));
  expect(hrefOf(`Campaign ${CAMPAIGN_ID}`)).toBe(`#/campaigns/${CAMPAIGN_ID}/companies?${listToQuery(list)}`);
});

test("the company route parses its tab and list state", () => {
  const list = { ...EMPTY_LIST, presets: ["rejected"] };
  expect(parseHash(companyHref("c1", "VOD.L", list, "financials")))
    .toEqual({ page: "company", campaignId: "c1", candidate: "VOD.L", tab: "financials", list });
  expect(parseHash("#/campaigns/c1/companies/VOD.L"))
    .toEqual({ page: "company", campaignId: "c1", candidate: "VOD.L", tab: "overview", list: EMPTY_LIST });
});

test("price tab says which nodes the viewer computed; nothing when all were stored", async () => {
  const view = loadAccepted();
  view.price.status.derived = ["momentum", "price_chart"];
  await openCompany(view, "/price");
  await waitFor(() => expect(screen.getByTestId("derived-note").textContent).toMatch(/momentum, price_chart/));
});

test("price tab has no computed-by-viewer note when the run stored everything", async () => {
  const view = loadAccepted();
  view.price.status.derived = [];
  await openCompany(view, "/price");
  await waitFor(() => expect(screen.getByText(view.price.charts[0].title)).toBeInTheDocument());
  expect(screen.queryByTestId("derived-note")).toBeNull();
});
