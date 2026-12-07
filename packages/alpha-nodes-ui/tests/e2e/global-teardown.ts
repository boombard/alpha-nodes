/** Playwright global teardown: stop the server `global-setup.ts` started and remove its temp dir. */
import { rmSync } from "node:fs";
import type { E2eState } from "./global-setup";

export default function globalTeardown(): void {
  const state = (globalThis as { __e2e?: E2eState }).__e2e;
  if (!state) return;
  if (state.server.pid) {
    try { process.kill(-state.server.pid, "SIGTERM"); } catch { /* already gone */ }
  }
  rmSync(state.dir, { recursive: true, force: true });
}
