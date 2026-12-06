/**
 * The live hook: fetch a view once and, while the view says it is live, keep it fresh from the
 * server's change notices. There is no client-side reducer: a notice only triggers a refetch of
 * the whole view (F21). See documentation/design/frontend.md, Events log (Live updates).
 */
import { useEffect, useState } from "react";
import { StoreBusy, getJson } from "../data/client";
import type { SourceNote } from "../types/contracts";

/** Refetch at most this often: a burst of notices causes one refetch. */
export const REFETCH_THROTTLE_MS = 1000;
/** First EventSource reconnect delay; it doubles up to `RECONNECT_MAX_MS`. */
export const RECONNECT_BASE_MS = 1000;
export const RECONNECT_MAX_MS = 30000;

/** What a page renders from: the view (null until loaded), a load error, and whether the store is busy (retrying). */
export interface LiveView<T> {
  view: T | null;
  error: string | null;
  busy: boolean;
}

/** What a `createLoader` reports back. */
interface LoaderCallbacks<T> {
  onData: (data: T) => void;
  onBusy: () => void;
  onError: (message: string) => void;
  /** After every attempt (success, busy or error), unless disposed. */
  onSettled?: () => void;
}

/**
 * The one fetch loop behind both hooks: fetch `path`; on `StoreBusy` report busy and retry after
 * `Retry-After`; on any other failure report the error. `load` is guarded: a call while another
 * is in flight is ignored, and a pending retry is cleared when a load starts, so two loads never
 * overlap (a throttle timer and a retry timer cannot both fetch).
 */
function createLoader<T>(path: string, cb: LoaderCallbacks<T>) {
  let disposed = false;
  let inFlight = false;
  let retry: ReturnType<typeof setTimeout> | undefined;
  const load = async (): Promise<void> => {
    if (disposed || inFlight) return;
    clearTimeout(retry);
    retry = undefined;
    inFlight = true;
    try {
      const data = await getJson<T>(path);
      if (!disposed) cb.onData(data);
    } catch (e) {
      if (disposed) return;
      if (e instanceof StoreBusy) {
        cb.onBusy();
        retry = setTimeout(() => void load(), e.retryAfterS * 1000);
      } else {
        cb.onError(e instanceof Error ? e.message : String(e));
      }
    } finally {
      inFlight = false;
      if (!disposed) cb.onSettled?.();
    }
  };
  return {
    load,
    /** Whether a fetch is running right now. */
    isInFlight: () => inFlight,
    dispose: () => { disposed = true; clearTimeout(retry); },
  };
}

/**
 * The view at `viewPath`, kept fresh while `view.source.live`.
 *
 * Fetches once; a 503 (`StoreBusy`) sets `busy` and retries after `Retry-After`. If the view is
 * live and `eventsPath` is given, opens an `EventSource` there and refetches at most once a second
 * per burst of notices. The stream closes on unmount or as soon as a refetched view is no longer
 * live; a finished view never opens one. On an EventSource error it reconnects with backoff (and
 * refetches, since notices may have been missed). A failed refetch keeps the loaded `view` and sets
 * `error`; the next successful load clears it.
 */
export function useLiveView<T extends { source: SourceNote }>(
  viewPath: string,
  eventsPath: string | null,
): LiveView<T> {
  const [state, setState] = useState<LiveView<T>>({ view: null, error: null, busy: false });

  useEffect(() => {
    let disposed = false;
    let source: EventSource | null = null;
    let throttle: ReturnType<typeof setTimeout> | undefined;
    let reconnect: ReturnType<typeof setTimeout> | undefined;
    let backoff = RECONNECT_BASE_MS;
    let dirty = false;
    setState({ view: null, error: null, busy: false });

    const closeStream = () => {
      source?.close();
      source = null;
      clearTimeout(reconnect);
      reconnect = undefined;
    };

    const openStream = () => {
      if (disposed || !eventsPath || source || reconnect !== undefined) return; // reconnect pending: it will open one
      const es = new EventSource(eventsPath);
      source = es;
      es.onopen = () => { backoff = RECONNECT_BASE_MS; };
      es.onmessage = () => {
        backoff = RECONNECT_BASE_MS;
        schedule();
      };
      es.onerror = () => {
        closeStream();
        if (disposed) return;
        reconnect = setTimeout(() => {
          reconnect = undefined;
          openStream();
          schedule();
        }, backoff);
        backoff = Math.min(backoff * 2, RECONNECT_MAX_MS);
      };
    };

    const loader = createLoader<T>(viewPath, {
      onData: (view) => {
        setState({ view, error: null, busy: false });
        if (view.source.live) openStream();
        else closeStream();
      },
      onBusy: () => setState((s) => ({ ...s, busy: true })),
      onError: (error) => setState((s) => ({ ...s, error, busy: false })),
      onSettled: () => { if (dirty) { dirty = false; schedule(); } },
    });

    /** Coalesce notices: one refetch per throttle window; a notice during a fetch re-arms afterwards. */
    const schedule = () => {
      if (disposed) return;
      if (loader.isInFlight()) { dirty = true; return; }
      if (throttle === undefined) {
        throttle = setTimeout(() => { throttle = undefined; void loader.load(); }, REFETCH_THROTTLE_MS);
      }
    };

    void loader.load();
    return () => {
      disposed = true;
      loader.dispose();
      closeStream();
      clearTimeout(throttle);
    };
  }, [viewPath, eventsPath]);

  return state;
}

/**
 * A JSON value fetched once (for list pages that do not go live): the same fetch loop as
 * `useLiveView` (busy/retry, error), no event stream.
 */
export function useJson<T>(path: string): { data: T | null; error: string | null; busy: boolean } {
  const [state, setState] = useState<{ data: T | null; error: string | null; busy: boolean }>({
    data: null, error: null, busy: false,
  });
  useEffect(() => {
    setState({ data: null, error: null, busy: false });
    const loader = createLoader<T>(path, {
      onData: (data) => setState({ data, error: null, busy: false }),
      onBusy: () => setState((s) => ({ ...s, busy: true })),
      onError: (error) => setState({ data: null, error, busy: false }),
    });
    void loader.load();
    return loader.dispose;
  }, [path]);
  return state;
}
