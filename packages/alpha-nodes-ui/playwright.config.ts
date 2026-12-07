import { defineConfig } from "@playwright/test";

// Chromium only. `global-setup.ts` builds a replayed finance campaign store and serves it with
// `alpha-nodes serve`; the specs run against that URL. Not part of `pnpm test` or `uv run pytest`.
export default defineConfig({
  testDir: "tests/e2e",
  globalSetup: "./tests/e2e/global-setup.ts",
  globalTeardown: "./tests/e2e/global-teardown.ts",
  reporter: "list",
  outputDir: "node_modules/.cache/playwright-results", // keeps artifacts out of git status
  projects: [{ name: "chromium", use: { browserName: "chromium" } }],
});
