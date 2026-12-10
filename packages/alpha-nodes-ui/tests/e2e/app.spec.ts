/**
 * End to end: the served app over the replayed finance campaign store (see `global-setup.ts`).
 * Covers home, the campaign page, an accepted company, a price-gate reject, a claim's cite jump and
 * a glossary link, and fails on any page error. See documentation/design/frontend.md, Demo gate.
 */
import { expect, test, type Page } from "@playwright/test";

test.use({ baseURL: process.env.E2E_BASE_URL });

/** The drawn charts: MUI X Charts renders each as an SVG layer. */
const CHART = (page: Page) => page.locator("svg.MuiChartsSvgLayer-root");
const CAMPAIGN = () => process.env.E2E_CAMPAIGN_ID ?? "";
const company = (candidate: string, tab = "") => `/#/campaigns/${CAMPAIGN()}/companies/${candidate}${tab ? `/${tab}` : ""}`;

/** Page errors and console errors seen so far, asserted empty at the end of each test. */
let problems: string[];

test.beforeEach(({ page }: { page: Page }) => {
  problems = [];
  page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
  page.on("console", (m) => { if (m.type() === "error") problems.push(`console: ${m.text()}`); });
});

test.afterEach(() => {
  expect(problems).toEqual([]);
});

test("home lists the campaign and the toy run outside campaigns", async ({ page }) => {
  await page.goto("/");
  const row = page.getByRole("row").filter({ has: page.getByRole("link", { name: CAMPAIGN() }) });
  await expect(row.getByRole("gridcell", { name: "2 / 4", exact: true })).toBeVisible(); // accepted / target
  await page.getByText("Runs outside campaigns").click();
  const runs = page.getByRole("grid", { name: "Runs outside campaigns" });
  await expect(runs.getByRole("link")).toHaveCount(1); // the toy run; the campaign's own runs are not listed
});

test("campaign page shows funnel and grid; the rejected chip narrows the companies", async ({ page }) => {
  await page.goto(`/#/campaigns/${CAMPAIGN()}`);
  await expect(page.getByLabel("Stage funnel")).toBeVisible();
  await expect(page.getByLabel("Sector by listing country")).toBeVisible();

  await page.getByRole("tab", { name: "Companies" }).click();
  const candidates = page.getByTestId("candidate-link");
  await expect(candidates).toHaveCount(5);
  await page.getByRole("group", { name: "Company filters" }).getByText("Rejected", { exact: true }).click();
  await expect(candidates).toHaveCount(3);
  await expect(page.getByRole("link", { name: "BP.L" })).toHaveCount(0);
});

test("an accepted company shows summary, statements, price chart and claims", async ({ page }) => {
  await page.goto(company("BP.L"));
  await expect(page.getByTestId("business-summary")).toContainText("integrated energy company");

  await page.getByRole("tab", { name: "Financials" }).click();
  await expect(page.getByRole("table", { name: "Financial statements" })).toBeVisible();
  await expect(page.getByTestId("financials-revenue")).toBeVisible();

  await page.getByRole("tab", { name: "Price" }).click();
  await expect(CHART(page).first()).toBeVisible();

  await page.getByRole("tab", { name: "Verdicts & claims" }).click();
  await expect(page.getByText("12-1 momentum: 75th percentile (Q4) of 4 pool peers, pool fallback")).toBeVisible();
});

test("a price-gate reject has a Price chart and an unfetched Financials tab", async ({ page }) => {
  await page.goto(company("SAP.DE", "price"));
  await expect(CHART(page).first()).toBeVisible();

  await page.getByRole("tab", { name: "Financials" }).click();
  await expect(page.getByText("Not fetched at this stage")).toBeVisible();
  await expect(page.getByRole("table", { name: "Financial statements" })).toHaveCount(0);
});

test("a cite's show-in action switches tab and highlights the value; a term link opens its glossary entry", async ({ page }) => {
  await page.goto(company("BP.L", "verdicts"));
  await page.getByRole("button", { name: /^show .* in Price$/ }).first().click();
  await expect(page).toHaveURL(/\/price/);
  await expect(page.locator("[data-highlighted='true']")).toBeVisible();

  await page.getByRole("tab", { name: "Financials" }).click();
  await page.getByTestId("term-link").first().click();
  await expect(page).toHaveURL(/glossary\/.+/);
  await expect(page.locator("[data-testid^='entry-']").first()).toBeVisible();
});
