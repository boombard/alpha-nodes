import { DEFAULT_RETRY_AFTER_S, StoreBusy, getJson, getJsonWithHeaders, routePath } from "@/generic/data/client";
import { RUN, RUN_EVENTS } from "@/generic/data/routes";

afterEach(() => vi.unstubAllGlobals());

const respond = (status: number, body: unknown = {}, headers: Record<string, string> = {}) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status, headers })));

test("getJson returns the parsed body", async () => {
  respond(200, { a: 1 });
  expect(await getJson<{ a: number }>("/api/x")).toEqual({ a: 1 });
});

test("a 503 becomes StoreBusy carrying Retry-After", async () => {
  respond(503, {}, { "Retry-After": "7" });
  const error = await getJson("/api/x").catch((e: unknown) => e);
  expect(error).toBeInstanceOf(StoreBusy);
  expect((error as StoreBusy).retryAfterS).toBe(7);
});

test("a 503 without a usable Retry-After uses the default", async () => {
  respond(503);
  const error = (await getJson("/api/x").catch((e: unknown) => e)) as StoreBusy;
  expect(error.retryAfterS).toBe(DEFAULT_RETRY_AFTER_S);
});

test("a 404 is an error that names the path and status, not StoreBusy", async () => {
  respond(404);
  const error = await getJson("/api/missing").catch((e: unknown) => e);
  expect(error).toBeInstanceOf(Error);
  expect(error).not.toBeInstanceOf(StoreBusy);
  expect((error as Error).message).toMatch(/\/api\/missing.*404/);
});

test("routePath fills and encodes parameters", () => {
  expect(routePath(RUN, { run_id: "a/b c" })).toBe("/api/runs/a%2Fb%20c");
  expect(routePath(RUN_EVENTS, { run_id: "r1" })).toBe("/api/runs/r1/events");
  expect(routePath("/api/runs")).toBe("/api/runs");
});

test("routePath rejects a missing parameter", () => {
  expect(() => routePath(RUN, {})).toThrow(/run_id/);
});

test("getJsonWithHeaders returns the body with the response headers and fails like getJson", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response('{"a":1}', { headers: { "X-Test": "yes" } })));
  const { data, headers } = await getJsonWithHeaders<{ a: number }>("/api/x");
  expect(data).toEqual({ a: 1 });
  expect(headers.get("X-Test")).toBe("yes");
  vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 503, headers: { "Retry-After": "3" } })));
  expect(await getJsonWithHeaders("/api/x").catch((e: unknown) => e)).toBeInstanceOf(StoreBusy);
  vi.unstubAllGlobals();
});
