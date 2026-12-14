import { ApiError, DEFAULT_RETRY_AFTER_S, StoreBusy, postForm, postJson, getJson, getJsonWithHeaders, routePath } from "@/generic/data/client";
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

test("postJson sends JSON and returns the body", async () => {
  const fetchMock = vi.fn(async () => new Response('{"ok":true}'));
  vi.stubGlobal("fetch", fetchMock);
  expect(await postJson<{ ok: boolean }>("/api/x", { a: 1 })).toEqual({ ok: true });
  const [path, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
  expect(path).toBe("/api/x");
  expect(init.method).toBe("POST");
  expect(init.body).toBe('{"a":1}');
});

test("postForm sends each file under the field", async () => {
  const fetchMock = vi.fn(async () => new Response("{}"));
  vi.stubGlobal("fetch", fetchMock);
  await postForm("/api/x", "images", [new File(["a"], "a.png"), new File(["b"], "b.png")]);
  const init = (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1];
  expect((init.body as FormData).getAll("images").map((f) => (f as File).name)).toEqual(["a.png", "b.png"]);
});

test("a non-2xx answer throws ApiError with the detail", async () => {
  respond(409, { detail: "store is held" });
  const error = (await postJson("/api/x", {}).catch((e: unknown) => e)) as ApiError;
  expect(error).toBeInstanceOf(ApiError);
  expect(error.status).toBe(409);
  expect(error.detail).toBe("store is held");
});

test("a validation 422 joins the messages", async () => {
  respond(422, { detail: [{ msg: "field required" }, { msg: "bad value" }] });
  const error = (await postJson("/api/x", {}).catch((e: unknown) => e)) as ApiError;
  expect(error.detail).toBe("field required; bad value");
});
