/**
 * The data client: JSON over the API route table. A 503 means the store is busy (a campaign
 * holds it): callers get `StoreBusy` with how long to wait, and retry. See
 * documentation/design/frontend.md, Server (`StoreLocked` is an expected state, not an error).
 */

/** The server answered 503: the store is held by another process; retry after `retryAfterS`. */
export class StoreBusy extends Error {
  constructor(public readonly retryAfterS: number) {
    super(`store busy, retry after ${retryAfterS} s`);
    this.name = "StoreBusy";
  }
}

/** Retry delay when a 503 carries no usable `Retry-After` header. */
export const DEFAULT_RETRY_AFTER_S = 2;

/**
 * `GET path` as JSON typed as `T` (the caller names the contract model), with the response headers
 * (for routes that report metadata there, such as `X-Glossary-Origin`). Throws `StoreBusy` on 503,
 * `Error` on any other failure.
 */
export async function getJsonWithHeaders<T>(path: string): Promise<{ data: T; headers: Headers }> {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (response.status === 503) {
    const wait = Number(response.headers.get("Retry-After"));
    throw new StoreBusy(Number.isFinite(wait) && wait > 0 ? wait : DEFAULT_RETRY_AFTER_S);
  }
  if (!response.ok) throw new Error(`GET ${path} failed: ${response.status}`);
  return { data: (await response.json()) as T, headers: response.headers };
}

/** `GET path` as JSON typed as `T` (the caller names the contract model). Throws `StoreBusy` on 503, `Error` on any other failure. */
export async function getJson<T>(path: string): Promise<T> {
  return (await getJsonWithHeaders<T>(path)).data;
}

/** Fill a route template's `{name}` parameters, URL-encoding each value; a missing parameter throws. */
export function routePath(template: string, params: Record<string, string> = {}): string {
  return template.replace(/\{(\w+)\}/g, (_m, name: string) => {
    if (!(name in params)) throw new Error(`route ${template} needs parameter ${name}`);
    return encodeURIComponent(params[name]);
  });
}
