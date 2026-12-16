/**
 * Hash routing (works without server fallbacks): `#/` (home: campaigns, and runs outside
 * campaigns), `#/campaigns/<id>[/overview|companies|portfolio|runs|cost]` (a campaign), `#/runs/<run_id>`
 * (summary and candidate list), `#/backtests` and `#/backtests/<id>` (stored backtests), `#/runs/<run_id>/graph` and `#/runs/<run_id>/candidate/<id>`, and the glossary: `#/glossary[/<term>]` `#/campaigns/<id>/glossary[/<term>]` and
 * `#/runs/<run_id>/glossary[/<term>]` (hrefs are built by `generic/glossary`'s `glossaryHref`). The
 * summary, candidate and campaign routes carry a list's state in the hash query
 * (`generic/listState.ts`); the campaign's list state is its companies table's. The company page
 * is `#/campaigns/<id>/companies/<candidate>[/financials|price|verdicts|review|data]?<companies
 * list state>`. See documentation/design/frontend.md, App.
 */
import { useEffect, useState } from "react";
import { EMPTY_LIST, listFromQuery, listToQuery, type ListState } from "./generic/listState";

/** The campaign page's tabs, in display order; the first is the default. */
export const CAMPAIGN_TABS = ["overview", "companies", "portfolio", "runs", "cost"] as const;

/** One of the campaign page's tabs. */
export type CampaignTab = (typeof CAMPAIGN_TABS)[number];

/** The company page's tabs, in display order; the first is the default. */
export const COMPANY_TABS = ["overview", "financials", "price", "verdicts", "review", "data"] as const;

/** One of the company page's tabs. */
export type CompanyTab = (typeof COMPANY_TABS)[number];

/** A parsed location. */
export type Route =
  | { page: "home" }
  | { page: "backtests" }
  | { page: "backtest"; backtestId: string }
  | { page: "glossary"; campaignId?: string; runId?: string; term?: string }
  | { page: "campaign"; campaignId: string; tab: CampaignTab; list: ListState }
  | { page: "company"; campaignId: string; candidate: string; tab: CompanyTab; list: ListState }
  | { page: "summary"; runId: string; list: ListState }
  | { page: "graph"; runId: string }
  | { page: "candidate"; runId: string; id: string; list: ListState };

function glossaryRoute(scope: { campaignId?: string; runId?: string }, term?: string): Route {
  return { page: "glossary", ...scope, ...(term ? { term } : {}) };
}

/** Parse a `location.hash` into a route (unknown hashes mean home; an unknown campaign tab means overview). */
export function parseHash(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#/, "").split("?", 2);
  const parts = path.split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] === "backtests" && parts.length <= 2) return parts[1] ? { page: "backtest", backtestId: parts[1] } : { page: "backtests" };
  if (parts[0] === "glossary" && parts.length <= 2) return glossaryRoute({}, parts[1]);
  if (parts[0] === "campaigns" && parts[1] && parts[2] === "glossary" && parts.length <= 4) {
    return glossaryRoute({ campaignId: parts[1] }, parts[3]);
  }
  if (parts[0] === "campaigns" && parts[1] && parts[2] === "companies" && parts[3] && !parts[5]) {
    const tab = COMPANY_TABS.find((t) => t === parts[4]) ?? "overview";
    return { page: "company", campaignId: parts[1], candidate: parts[3], tab, list: listFromQuery(query) };
  }
  if (parts[0] === "campaigns" && parts[1] && !parts[3]) {
    const tab = CAMPAIGN_TABS.find((t) => t === parts[2]) ?? "overview";
    return { page: "campaign", campaignId: parts[1], tab, list: listFromQuery(query) };
  }
  if (parts[0] === "runs" && parts[1] && parts[2] === "glossary" && parts.length <= 4) {
    return glossaryRoute({ runId: parts[1] }, parts[3]);
  }
  if (parts[0] !== "runs" || !parts[1]) return { page: "home" };
  const runId = parts[1];
  if (parts[2] === "graph") return { page: "graph", runId };
  if (parts[2] === "candidate" && parts[3]) {
    return { page: "candidate", runId, id: parts[3], list: listFromQuery(query) };
  }
  return { page: "summary", runId, list: listFromQuery(query) };
}

/** The list state carried by a route (empty on routes without a list). */
export function routeList(route: Route): ListState {
  return route.page === "summary" || route.page === "candidate" || route.page === "campaign" || route.page === "company" ? route.list : EMPTY_LIST;
}

function withQuery(path: string, list: ListState): string {
  const q = listToQuery(list);
  return q ? `${path}?${q}` : path;
}

const runBase = (runId: string) => `#/runs/${encodeURIComponent(runId)}`;

/** Href of home. */
export function homeHref(): string {
  return "#/";
}

/** Href of the Backtests list. */
export function backtestsHref(): string {
  return "#/backtests";
}

/** Href of one stored backtest's page. */
export function backtestHref(id: string): string {
  return `#/backtests/${encodeURIComponent(id)}`;
}

const campaignBase = (id: string) => `#/campaigns/${encodeURIComponent(id)}`;

/** Href of a campaign page tab (default overview); `list` is the companies table's state. */
export function campaignHref(id: string, tab: CampaignTab = "overview", list: ListState = EMPTY_LIST): string {
  return withQuery(tab === "overview" ? campaignBase(id) : `${campaignBase(id)}/${tab}`, list);
}

/** Href of a company page (default overview tab) under its campaign, keeping the companies list state for Back/Previous/Next. */
export function companyHref(
  campaignId: string, candidate: string, list: ListState = EMPTY_LIST, tab: CompanyTab = "overview",
): string {
  const base = `${campaignBase(campaignId)}/companies/${encodeURIComponent(candidate)}`;
  return withQuery(tab === "overview" ? base : `${base}/${tab}`, list);
}

/** Href of a run's summary with list state. */
export function summaryHref(runId: string, list: ListState = EMPTY_LIST): string {
  return withQuery(runBase(runId), list);
}

/** Href of a run's plan graph. */
export function graphHref(runId: string): string {
  return `${runBase(runId)}/graph`;
}

/** Href for a candidate page, keeping the list state so Back/Previous/Next follow the same list. */
export function candidateHref(runId: string, id: string, list: ListState = EMPTY_LIST): string {
  return withQuery(`${runBase(runId)}/candidate/${encodeURIComponent(id)}`, list);
}

/** Change the hash without adding a history entry (for list state edits such as typing in search). */
export function replaceHash(href: string): void {
  window.location.replace(href);
}

/** The current route, following `hashchange`. */
export function useRoute(): Route {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return parseHash(hash);
}
