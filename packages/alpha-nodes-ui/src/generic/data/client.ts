/**
 * The data client: JSON over the API route table. Reads throw `Error` on a non-2xx answer; writes
 * throw `ApiError` (status, the server's detail and any per-field messages). See
 * documentation/design/frontend.md, Server.
 */

/**
 * `GET path` as JSON typed as `T` (the caller names the contract model), with the response headers
 * (for routes that report metadata there, such as `X-Glossary-Origin`). Throws `Error` on a non-2xx answer.
 */
export async function getJsonWithHeaders<T>(path: string): Promise<{ data: T; headers: Headers }> {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`GET ${path} failed: ${response.status}`);
  return { data: (await response.json()) as T, headers: response.headers };
}

/** `GET path` as JSON typed as `T` (the caller names the contract model). Throws `Error` on a non-2xx answer. */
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

/**
 * A write action failed: `status` is the HTTP status, `detail` the server's message (FastAPI `detail`, or the
 * validation messages joined). `fields` maps a body field path ("cost.buy_bps.GB") to its validation message,
 * for a 422 whose errors name a field (empty otherwise).
 */
export class ApiError extends Error {
  constructor(public readonly status: number, public readonly detail: string, public readonly fields: Record<string, string> = {}) {
    super(detail);
    this.name = "ApiError";
  }
}

interface ValidationItem { loc?: unknown[]; msg?: string }

/** The `detail` and per-field messages of a failed response body: a string, or a validation list (`msg`s joined with "; ", `loc` below `body` as the field path). */
async function errorParts(response: Response): Promise<{ detail: string; fields: Record<string, string> }> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return { detail: body.detail, fields: {} };
    if (Array.isArray(body.detail)) {
      const items = body.detail as ValidationItem[];
      const fields: Record<string, string> = {};
      for (const item of items) {
        const path = (item.loc ?? []).slice(1).join(".");
        if (path && item.msg && !(path in fields)) fields[path] = item.msg;
      }
      return { detail: items.map((d) => d.msg ?? String(d)).join("; "), fields };
    }
  } catch {
    // not JSON: fall through to the status text
  }
  return { detail: `request failed: ${response.status}`, fields: {} };
}

/** Send a write request and parse the JSON answer as `T`; a non-2xx answer throws `ApiError`. */
async function send<T>(path: string, init: RequestInit): Promise<T> {
  const response = await fetch(path, { method: "POST", ...init });
  if (!response.ok) {
    const { detail, fields } = await errorParts(response);
    throw new ApiError(response.status, detail, fields);
  }
  return (await response.json()) as T;
}

/** `POST path` with `body` as JSON; the answer is typed as `T`. Throws `ApiError` on a non-2xx answer. */
export function postJson<T>(path: string, body: unknown): Promise<T> {
  return send<T>(path, {
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
  });
}

/** `PUT path` with `body` as JSON; the answer is typed as `T`. Throws `ApiError` on a non-2xx answer. */
export function putJson<T>(path: string, body: unknown): Promise<T> {
  return send<T>(path, {
    method: "PUT",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
  });
}

/** `POST path` as multipart form data, each of `files` under the form field `field`. Throws `ApiError` on a non-2xx answer. */
export function postForm<T>(path: string, field: string, files: File[]): Promise<T> {
  const form = new FormData();
  for (const file of files) form.append(field, file);
  return send<T>(path, { headers: { Accept: "application/json" }, body: form });
}
