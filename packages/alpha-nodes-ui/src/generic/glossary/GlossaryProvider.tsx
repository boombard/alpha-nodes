/**
 * The glossary in scope for a page: fetched once from the API and shared through context, so every
 * `TermLabel` below resolves its term against the same entries. Generic: it reads only
 * `GlossaryExport`. See documentation/design/frontend.md, Views (Glossary) and design/core/glossary-units.md, Glossary.
 */
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { CAMPAIGN_GLOSSARY, GLOSSARY, RUN_GLOSSARY } from "../data/routes";
import { getJsonWithHeaders, routePath, StoreBusy } from "../data/client";
import type { GlossaryEntry, GlossaryExport } from "../types/contracts";

/** Which glossary a page reads: a run's, a campaign's (snapshot, else current), or the current one (neither id). */
export interface GlossaryScope {
  campaignId?: string;
  runId?: string;
}

/** The glossary in scope: entries by term id, and whether they are a stored `snapshot` or the `current` glossary. */
export interface GlossaryState {
  entries: Map<string, GlossaryEntry>;
  origin: "snapshot" | "current";
  /** The scope's campaign and run, so links stay in that campaign's or run's glossary page. */
  campaignId?: string;
  runId?: string;
  /** Why the glossary could not be loaded, else null; labels stay plain text, the Glossary page shows it. */
  error: string | null;
}

const EMPTY: GlossaryState = { entries: new Map(), origin: "current", error: null };
const GlossaryContext = createContext<GlossaryState>(EMPTY);

/** API path of the glossary for `scope` (the run wins when both ids are given). */
function scopePath({ campaignId, runId }: GlossaryScope): string {
  if (runId) return routePath(RUN_GLOSSARY, { run_id: runId });
  if (campaignId) return routePath(CAMPAIGN_GLOSSARY, { campaign_id: campaignId });
  return GLOSSARY;
}

/**
 * Href of the glossary page: the run's when `runId` is given, else the campaign's when `campaignId`
 * is given (so links stay in that snapshot), else the current glossary; `term` scrolls to and
 * highlights that entry.
 */
export function glossaryHref(term?: string, campaignId?: string, runId?: string): string {
  const base = runId
    ? `#/runs/${encodeURIComponent(runId)}/glossary`
    : campaignId ? `#/campaigns/${encodeURIComponent(campaignId)}/glossary` : "#/glossary";
  return term ? `${base}/${encodeURIComponent(term)}` : base;
}

/**
 * Fetches the glossary for `scope` and provides it to `useGlossary`. While loading, or if the fetch
 * fails (logged, and `error` set), the glossary is empty, so term labels render as plain text (a
 * glossary problem never breaks the page that uses it). A busy store is retried like any view.
 */
export function GlossaryProvider({ scope, children }: { scope: GlossaryScope; children: ReactNode }) {
  const path = scopePath(scope);
  const [state, setState] = useState<GlossaryState>(EMPTY);
  useEffect(() => {
    let cancelled = false;
    let retry: ReturnType<typeof setTimeout> | undefined;
    setState(EMPTY);
    const load = () => {
      getJsonWithHeaders<GlossaryExport>(path)
        .then(({ data, headers }) => {
          if (cancelled) return;
          const origin = headers.get("X-Glossary-Origin") === "snapshot" ? "snapshot" : "current";
          setState({ entries: new Map(data.entries.map((e) => [e.id, e])), origin, campaignId: scope.campaignId, runId: scope.runId, error: null });
        })
        .catch((e: unknown) => {
          if (cancelled) return;
          if (e instanceof StoreBusy) {
            retry = setTimeout(load, e.retryAfterS * 1000);
            return;
          }
          const error = e instanceof Error ? e.message : String(e);
          console.error(`glossary: could not load ${path}: ${error}`);
          setState({ ...EMPTY, error });
        });
    };
    load();
    return () => { cancelled = true; clearTimeout(retry); };
  }, [path, scope.campaignId, scope.runId]);
  return <GlossaryContext.Provider value={state}>{children}</GlossaryContext.Provider>;
}

/** The glossary in scope (empty, origin "current", outside a `GlossaryProvider`). */
export function useGlossary(): GlossaryState {
  return useContext(GlossaryContext);
}
