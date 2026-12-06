/**
 * Hash routing (works without server fallbacks): `#/` (the runs list), `#/runs/<run_id>` (summary
 * and candidate list), `#/runs/<run_id>/graph` and `#/runs/<run_id>/candidate/<id>`. The summary and
 * candidate routes carry the candidate list's state in the hash query (`generic/listState.ts`).
 * See documentation/design/frontend.md, App.
 */
import { useEffect, useState } from "react";
import { EMPTY_LIST, listFromQuery, listToQuery, type ListState } from "./generic/listState";

/** A parsed location. */
export type Route =
  | { page: "runs" }
  | { page: "summary"; runId: string; list: ListState }
  | { page: "graph"; runId: string }
  | { page: "candidate"; runId: string; id: string; list: ListState };

/** Parse a `location.hash` into a route (unknown hashes mean the runs list). */
export function parseHash(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#/, "").split("?", 2);
  const parts = path.split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] !== "runs" || !parts[1]) return { page: "runs" };
  const runId = parts[1];
  if (parts[2] === "graph") return { page: "graph", runId };
  if (parts[2] === "candidate" && parts[3]) {
    return { page: "candidate", runId, id: parts[3], list: listFromQuery(query) };
  }
  return { page: "summary", runId, list: listFromQuery(query) };
}

/** The list state carried by a route (empty on routes without a list). */
export function routeList(route: Route): ListState {
  return route.page === "summary" || route.page === "candidate" ? route.list : EMPTY_LIST;
}

function withQuery(path: string, list: ListState): string {
  const q = listToQuery(list);
  return q ? `${path}?${q}` : path;
}

const runBase = (runId: string) => `#/runs/${encodeURIComponent(runId)}`;

/** Href of the runs list. */
export function runsHref(): string {
  return "#/";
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
