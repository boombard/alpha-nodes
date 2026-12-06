import { defineConfig } from "@playwright/test";

// Chromium only. The Playwright e2e against a served fixture store is TASK-107; this is its config
// stub so `pnpm e2e` has somewhere to grow. Not part of `pnpm test` or `uv run pytest`.
export default defineConfig({
  testDir: "tests/e2e",
  reporter: "list",
  outputDir: "node_modules/.cache/playwright-results", // keeps artifacts out of git status
  projects: [{ name: "chromium", use: { browserName: "chromium" } }],
});
