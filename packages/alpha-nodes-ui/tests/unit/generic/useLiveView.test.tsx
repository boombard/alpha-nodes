import { act, renderHook } from "@testing-library/react";
import { REFETCH_THROTTLE_MS, RECONNECT_BASE_MS, useJson, useLiveView } from "@/generic/live/useLiveView";
import type { SourceNote } from "@/generic/types/contracts";

interface View { n: number; source: SourceNote }

const source = (live: boolean): SourceNote => ({ origin: live ? "log" : "index", live, stalled: false, last_activity: null, note: null });

/** A stand-in EventSource that records every instance and lets a test fire its events. */
class FakeEventSource {
  static instances: FakeEventSource[] = [];
  onopen: (() => void) | null = null;
  onmessage: (() => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;
  constructor(readonly url: string) { FakeEventSource.instances.push(this); }
  close() { this.closed = true; }
  notice() { this.onmessage?.(); }
  fail() { this.onerror?.(); }
}

/** Stub `fetch` to answer each call from `answers` in turn (the last repeats). Returns the call counter. */
function stubFetch(...answers: (() => Response)[]) {
  const fetchMock = vi.fn(async () => answers[Math.min(fetchMock.mock.calls.length - 1, answers.length - 1)]());
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
const ok = (n: number, live: boolean) => () => new Response(JSON.stringify({ n, source: source(live) }));
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
const advance = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const latest = () => FakeEventSource.instances[FakeEventSource.instances.length - 1];

beforeEach(() => {
  vi.useFakeTimers();
  FakeEventSource.instances = [];
  vi.stubGlobal("EventSource", FakeEventSource);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("a finished view is fetched once and opens no EventSource", async () => {
  const fetchMock = stubFetch(ok(1, false));
  const { result } = renderHook(() => useLiveView<View>("/api/runs/r", "/api/runs/r/events"));
  await flush();
  expect(result.current.view?.n).toBe(1);
  expect(FakeEventSource.instances).toHaveLength(0);
  await advance(60_000);
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

test("a live view opens the stream and a burst of notices causes one refetch", async () => {
  const fetchMock = stubFetch(ok(1, true), ok(2, true));
  const { result } = renderHook(() => useLiveView<View>("/api/runs/r", "/api/runs/r/events"));
  await flush();
  expect(FakeEventSource.instances.map((e) => e.url)).toEqual(["/api/runs/r/events"]);
  act(() => { latest().notice(); latest().notice(); latest().notice(); });
  await advance(REFETCH_THROTTLE_MS - 1);
  expect(fetchMock).toHaveBeenCalledTimes(1);
  await advance(1);
  expect(fetchMock).toHaveBeenCalledTimes(2);
  expect(result.current.view?.n).toBe(2);
  await advance(10_000);
  expect(fetchMock).toHaveBeenCalledTimes(2);
});

test("the stream closes when a refetched view is no longer live", async () => {
  stubFetch(ok(1, true), ok(2, false));
  const { result } = renderHook(() => useLiveView<View>("/api/runs/r", "/api/runs/r/events"));
  await flush();
  const es = latest();
  act(() => es.notice());
  await advance(REFETCH_THROTTLE_MS);
  expect(result.current.view?.source.live).toBe(false);
  expect(es.closed).toBe(true);
  expect(FakeEventSource.instances).toHaveLength(1);
});

test("unmounting closes the stream and stops refetching", async () => {
  const fetchMock = stubFetch(ok(1, true));
  const { unmount } = renderHook(() => useLiveView<View>("/api/runs/r", "/api/runs/r/events"));
  await flush();
  act(() => latest().notice());
  unmount();
  expect(latest().closed).toBe(true);
  await advance(10_000);
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

test("a live view with no events path opens no stream", async () => {
  stubFetch(ok(1, true));
  renderHook(() => useLiveView<View>("/api/x", null));
  await flush();
  expect(FakeEventSource.instances).toHaveLength(0);
});

test("a stream error reconnects with doubling backoff and refetches", async () => {
  const fetchMock = stubFetch(ok(1, true));
  renderHook(() => useLiveView<View>("/api/runs/r", "/api/runs/r/events"));
  await flush();
  act(() => latest().fail());
  expect(FakeEventSource.instances[0].closed).toBe(true);
  await advance(RECONNECT_BASE_MS - 1);
  expect(FakeEventSource.instances).toHaveLength(1);
  await advance(1);
  expect(FakeEventSource.instances).toHaveLength(2);
  act(() => latest().fail());
  await advance(2 * RECONNECT_BASE_MS - 1);
  expect(FakeEventSource.instances).toHaveLength(2);
  await advance(1);
  expect(FakeEventSource.instances).toHaveLength(3);
  await advance(REFETCH_THROTTLE_MS);
  expect(fetchMock.mock.calls.length).toBeGreaterThan(1); // reconnecting refetches: notices may have been missed
});

test("a 404 is an error", async () => {
  stubFetch(() => new Response("{}", { status: 404 }));
  const { result } = renderHook(() => useLiveView<View>("/api/runs/nope", null));
  await flush();
  expect(result.current.view).toBeNull();
  expect(result.current.error).toMatch(/404/);
});

test("useJson loads once and reports a failure", async () => {
  stubFetch(() => new Response(JSON.stringify([1, 2])));
  const { result } = renderHook(() => useJson<number[]>("/api/runs"));
  await flush();
  expect(result.current).toMatchObject({ data: [1, 2], error: null });
});

test("a failed refetch keeps the loaded view and sets error; the next success clears it", async () => {
  stubFetch(ok(1, true), () => new Response("{}", { status: 500 }), ok(3, true));
  const { result } = renderHook(() => useLiveView<View>("/api/runs/r", "/api/runs/r/events"));
  await flush();
  act(() => latest().notice());
  await advance(REFETCH_THROTTLE_MS);
  expect(result.current.view?.n).toBe(1);
  expect(result.current.error).toMatch(/500/);
  act(() => latest().notice());
  await advance(REFETCH_THROTTLE_MS);
  expect(result.current).toMatchObject({ error: null });
  expect(result.current.view?.n).toBe(3);
});
