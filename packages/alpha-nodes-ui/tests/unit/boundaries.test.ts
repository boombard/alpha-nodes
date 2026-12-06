import { ESLint } from "eslint";
import { writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";

const ROOT = resolve(__dirname, "../..");

/** Lint `code` as if it were the file `src/generic/<name>`, with the project's ESLint config. */
async function lintAsGeneric(code: string, name = "planted.ts") {
  const eslint = new ESLint({ cwd: ROOT });
  const [result] = await eslint.lintText(code, { filePath: join(ROOT, "src", "generic", name) });
  return result.messages;
}

test("a src/generic import from src/pages is reported", async () => {
  const messages = await lintAsGeneric('import { RunsPage } from "../pages/Runs";\nexport const x = RunsPage;\n');
  expect(messages.map((m) => m.ruleId)).toContain("no-restricted-imports");
});

test("the alias form and the app shell are reported too", async () => {
  expect((await lintAsGeneric('import "@/pages/RunSummary";\n')).map((m) => m.ruleId)).toContain("no-restricted-imports");
  expect((await lintAsGeneric('import { useRoute } from "../router";\nexport { useRoute };\n')).map((m) => m.ruleId)).toContain("no-restricted-imports");
});

test("a generic-to-generic import is fine", async () => {
  expect(await lintAsGeneric('import { fmt } from "./format";\nexport const f = fmt;\n')).toEqual([]);
});

test("the real src/generic tree has no violations", async () => {
  const eslint = new ESLint({ cwd: ROOT });
  const results = await eslint.lintFiles(["src/generic/**/*.{ts,tsx}"]);
  const problems = results.flatMap((r) => r.messages.map((m) => `${r.filePath}: ${m.message}`));
  expect(problems).toEqual([]);
});

