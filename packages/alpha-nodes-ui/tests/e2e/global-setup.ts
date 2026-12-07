/**
 * Playwright global setup: build the replayed finance campaign store with
 * `packages/alpha_nodes/tests/web/make_e2e_store.py` into a temp dir, serve it with
 * `uv run alpha-nodes serve --store <dir> --no-open --port <free port>`, and wait for `/api/campaigns`.
 * Exposes the URL as `E2E_BASE_URL` (workers inherit it) and the campaign id as `E2E_CAMPAIGN_ID`;
 * `global-teardown.ts` stops the server and removes the dir. See documentation/design/frontend.md, Demo gate.
 */
import { spawn, execFileSync, type ChildProcess } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const REPO = resolve(import.meta.dirname, "../../../..");

/** What teardown needs, kept on `globalThis` (setup and teardown run in the same process). */
export interface E2eState { server: ChildProcess; dir: string }

/** A port nothing is listening on. */
function freePort(): Promise<number> {
  return new Promise((ok, fail) => {
    const s = createServer();
    s.once("error", fail);
    s.listen(0, "127.0.0.1", () => {
      const { port } = s.address() as { port: number };
      s.close(() => ok(port));
    });
  });
}

/** Poll `url` until it answers 200, or fail after `ms` (or when the server process exits). */
async function waitFor(url: string, server: ChildProcess, ms: number): Promise<void> {
  const deadline = Date.now() + ms;
  while (Date.now() < deadline) {
    if (server.exitCode !== null) throw new Error(`alpha-nodes serve exited with code ${server.exitCode}`);
    try {
      if ((await fetch(url)).ok) return;
    } catch { /* not listening yet */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error(`${url} did not answer within ${ms} ms`);
}

export default async function globalSetup(): Promise<void> {
  const dir = mkdtempSync(join(tmpdir(), "alpha-nodes-e2e-"));
  const out = execFileSync(
    "uv", ["run", "python", "packages/alpha_nodes/tests/web/make_e2e_store.py", join(dir, "store")],
    { cwd: REPO, encoding: "utf8", env: { ...process.env, PYDANTIC_AI_NO_BANNER: "1" } },
  );
  process.env.E2E_CAMPAIGN_ID = out.trim().split("\n").at(-1);
  const port = await freePort();
  const server = spawn(
    "uv", ["run", "alpha-nodes", "serve", "--store", join(dir, "store"), "--no-open", "--port", String(port)],
    { cwd: REPO, stdio: "ignore", detached: true }, // own process group, so teardown stops uv and its child
  );
  (globalThis as { __e2e?: E2eState }).__e2e = { server, dir };
  process.env.E2E_BASE_URL = `http://127.0.0.1:${port}`;
  await waitFor(`${process.env.E2E_BASE_URL}/api/campaigns`, server, 60_000);
}
